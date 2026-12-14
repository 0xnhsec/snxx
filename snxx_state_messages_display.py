"""Display projection for SessionDB transcripts: compaction-generation dedupe, display-order
backfill, and the page read every display surface shares. Split out of ``snxx_state_messages``
(the facade) so transcript writes keep their own file."""
import hashlib
from typing import Any, Optional

from agent.context_compressor import MODEL_ONLY_DISPLAY_METADATA_KEY, split_user_originated_turn
from snxx_state_common import _json_or, _placeholders
from snxx_state_identity import _stable_tool_key, _uid_list
from snxx_state_messages import (
    DISPLAY_VISIBLE_SQL, _DISPLAY_ACTIVE_CLAUSE, _DISPLAY_INDEX_MISSING_SQL, _MESSAGE_SCHEMA_KEYS)


class SessionMessageDisplayMixin:
    """Display-history reads: identity keys, generation dedupe, ordered pages, row decoding."""

    def _display_dedupe_key(self, row) -> tuple[Any, ...]:
        """Historical display identity, including normalized live content from user handoff carriers."""
        dedupe_content = row["content"]
        if row["role"] == "user":
            handoff, live_view = split_user_originated_turn({
                "role": "user", "content": self._decode_content(row["content"]),
                "display_kind": row["display_kind"],
                "display_metadata": self._decode_display_metadata(row["display_metadata"])})
            if handoff is not None and live_view is not None:
                dedupe_content = self._encode_content(live_view.get("content"))
        return _stable_tool_key(row) or (
            row["role"], dedupe_content, row["timestamp"], row["tool_call_id"], row["tool_calls"], row["tool_name"])

    def _is_model_only_row(self, row) -> bool:
        """Python twin of :data:`DISPLAY_VISIBLE_SQL`."""
        return bool((self._decode_display_metadata(row["display_metadata"]) or {}).get(MODEL_ONLY_DISPLAY_METADATA_KEY))

    @staticmethod
    def _display_identity(key: tuple[Any, ...]) -> bytes:
        """Fixed-width durable identity for indexed display-generation lookup."""
        return hashlib.sha256(repr(key).encode("utf-8", "surrogatepass")).digest()

    def _dedupe_display_generations(self, rows, *, drop_removed: bool = False):
        """Collapse compaction generations so each logical message appears once (the protected tail is copied
        into each generation: same role/content/timestamp, different ``active``/id); prefer the live row, then
        the newest. The ONE definition every display projection shares. *rows* must be ordered by ``id``.

        *drop_removed*: *rows* also hold the removed rows (``active=0, compacted=0``: rewound, or replaced by a
        newer copy) and ``compacted``. A message whose newest copy is removed is not shown, so a rewind in a
        compression child never brings back the parent's copy. Copies share the display key or ``message_uid``
        (a micro-compaction merge also stands for the rows it absorbed)."""
        seen: dict[tuple[Any, ...], Any] = {}
        first_id: dict[tuple[Any, ...], int] = {}
        removed: dict[Any, bool] = {}  # copy identity -> its newest copy is removed (rows come in id order)
        identities: dict[tuple[Any, ...], list[Any]] = {}
        removed_ts: set[Any] = set()
        if drop_removed:
            rows = rows if isinstance(rows, list) else list(rows)
            # Every display key carries the row's timestamp third, so a live row can share a removed row's identity
            # only at one of the removed rows' timestamps; hash just those (a sha256 per live row cost a warm
            # 30k-row resume ~0.17 s, RT-39). No removed row at all: nothing can hide a copy.
            removed_ts = {row["timestamp"] for row in rows if not row["active"] and not row["compacted"]}
            drop_removed = bool(removed_ts)
        for row in rows:
            copies, key = None, None
            if drop_removed:
                # A removed row is read without its body (``_removed_identity_rows``): its stored display identity.
                gone = not row["active"] and not row["compacted"]
                stored = row["display_identity"] if gone else None
                key = None if stored else self._display_dedupe_key(row)
                hashed = stored or (self._display_identity(key) if key is not None and (
                    gone or row["timestamp"] in removed_ts) else None)
                copies = [*((hashed,) if hashed else ()), *(
                    ("uid", uid) for uid in (row["message_uid"], *_uid_list(row["absorbed_message_uids"])) if uid)]
                removed.update(dict.fromkeys(copies, gone))
                if gone:
                    continue
            if self._is_model_only_row(row):
                continue
            key = key or self._display_dedupe_key(row)
            cur = seen.get(key)
            if cur is None or (row["active"], row["id"]) > (cur["active"], cur["id"]):
                seen[key] = row
                identities[key] = copies
            first_id[key] = min(first_id.get(key, row["id"]), row["id"])
        # Order by the logical message's FIRST row, not the chosen representative's: a protected-tail
        # copy in a newer generation has a higher id than messages emitted after the original.
        keys = sorted(seen, key=first_id.__getitem__)
        if drop_removed:
            keys = [key for key in keys if not any(removed[copy] for copy in identities[key])]
        return [seen[key] for key in keys]

    def _reconcile_display_orders(self, conn, session_id: str) -> None:
        """Re-fold split display generations by the recomputed display key.

        A compaction generation that computed the display identity differently (or cloned
        without inheriting it) leaves one logical message in two ``display_order`` groups,
        and ``GROUP BY display_order`` then projects it twice (#122167). Folding by the same
        recomputed key :meth:`_dedupe_display_generations` uses keeps every display projection
        on one definition of a logical message; the live copy wins its group via the read
        path's ``ORDER BY candidate.active DESC, candidate.id DESC``. Writes only on drift."""
        first_id: dict[bytes, int] = {}
        last_id = 0
        while True:
            rows = conn.execute(
                "SELECT id, role, content, timestamp, tool_call_id, tool_calls, tool_name, "
                "display_kind, display_metadata, display_order, display_identity "
                "FROM messages INDEXED BY idx_messages_session_id "
                "WHERE session_id = ? AND id > ? AND (active = 1 OR compacted = 1) "
                "ORDER BY id LIMIT 1000",
                (session_id, last_id))
            batch_start = last_id
            updates = []
            for row in rows:
                last_id = row["id"]
                identity = self._display_identity(self._display_dedupe_key(row))
                # A row already holding this identity keeps its stored slot (an in-place prune changes a
                # row's content, not its place); otherwise the slot is the identity's first row.
                kept = row["display_order"] if row["display_identity"] == identity else None
                order = first_id.setdefault(identity, last_id if kept is None else kept)
                if order != row["display_order"] or identity != row["display_identity"]:
                    updates.append((order, identity, last_id))
            rows.close()
            if last_id == batch_start:
                break
            conn.executemany(
                "UPDATE messages SET display_order = ?, display_identity = ? WHERE id = ?", updates)

    def _ensure_display_order(self, session_id: str) -> bool:
        """Backfill one legacy session once, preserving the pre-index display identity exactly."""
        with self._read_ctx() as conn:
            columns = set(self._message_column_names(conn))
        if not {"display_order", "display_identity"} <= columns:
            return False
        if self._read_one(_DISPLAY_INDEX_MISSING_SQL, (session_id,)) is None:
            return True
        if getattr(self, "read_only", False):
            return False

        def _do(conn):
            missing = conn.execute(_DISPLAY_INDEX_MISSING_SQL, (session_id,)).fetchone()
            if missing is None:
                return True
            self._reconcile_display_orders(conn, session_id)
            return True

        return bool(self._execute_write(_do))

    def _legacy_display_page(self, session_id: str, *, active_clause: str, limit: Optional[int], offset: int,
                             latest: bool) -> list[Any]:
        """Project a legacy read-only display page without retaining transcript payloads."""
        representatives: dict[bytes, tuple[int, int]] = {}
        with self._read_ctx() as conn:
            conn.execute("BEGIN")
            try:
                has_session_index = conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type = 'index' AND name = ?",
                    ("idx_messages_session_id",),
                ).fetchone() is not None
                index_hint = "INDEXED BY idx_messages_session_id" if has_session_index else "NOT INDEXED"
                rows = conn.execute(
                    "SELECT id, role, content, timestamp, tool_call_id, tool_calls, tool_name, active, "
                    f"display_kind, display_metadata FROM messages {index_hint} "
                    f"WHERE session_id = ?{active_clause} ORDER BY id ASC",
                    (session_id,))
                for row in rows:
                    if self._is_model_only_row(row):
                        continue
                    identity = self._display_identity(self._display_dedupe_key(row))
                    current = representatives.get(identity)
                    candidate = (row["active"], row["id"])
                    if current is None or candidate > current:
                        representatives[identity] = candidate
                rows.close()

                identities = list(representatives)
                identities = identities[::-1][offset:][:limit][::-1] if latest else identities[offset:][:limit]
                selected_ids = [representatives[identity][1] for identity in identities]
                selected = {}
                for start in range(0, len(selected_ids), 900):
                    chunk = selected_ids[start:start + 900]
                    selected.update({row["id"]: row for row in conn.execute(
                        f"SELECT * FROM messages WHERE session_id = ?{active_clause} "
                        f"AND id IN ({_placeholders(chunk)})",
                        (session_id, *chunk))})
                return [selected[row_id] for row_id in selected_ids if row_id in selected]
            finally:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")

    def _row_to_message_dict(self, row, *, warn_context: str, summary_flag: bool) -> dict[str, Any]:
        """``dict(row)`` with content/tool_calls/display_metadata decoded; *summary_flag* keeps
        ``_compressed_summary`` only as ``True``."""
        msg = dict(row)
        msg.pop("display_identity", None)
        msg.pop("display_order", None)
        if summary_flag and msg.pop("_compressed_summary", 0):
            msg["_compressed_summary"] = True
        msg["content"] = self._decode_content(msg["content"])
        if msg.get("tool_calls"):
            msg["tool_calls"] = _json_or(
                msg["tool_calls"], [], f"Failed to deserialize tool_calls in {warn_context}, falling back to []")
        if msg.get("display_metadata") is not None:
            msg["display_metadata"] = self._decode_display_metadata(msg["display_metadata"])
        # A `SELECT *` picks up every column, including any BLOB added to the schema later; the
        # JSON encoder that serves these dicts over HTTP fails outright on raw bytes. Drop them
        # here, once, rather than needing a new named pop for each future binary column. Known
        # columns are exempt: popping `content` because a row holds bytes turns a decode problem
        # into a KeyError for every msg["content"] reader downstream.
        for key, value in list(msg.items()):
            if key not in _MESSAGE_SCHEMA_KEYS and isinstance(value, (bytes, bytearray)):
                msg.pop(key)
        return msg

    @staticmethod
    def _display_rows_from_conn(conn, session_id: str, *, limit: Optional[int] = None,
                                offset: int = 0, latest: bool = False):
        """One display-history projection for normal reads and transactional verification."""
        direction = "DESC" if latest else "ASC"
        return conn.execute(
            f"""WITH page AS (
                   SELECT display_order FROM messages
                   WHERE session_id = ? AND (active = 1 OR compacted = 1){DISPLAY_VISIBLE_SQL}
                   GROUP BY display_order ORDER BY display_order {direction}
                   LIMIT ? OFFSET ?
               )
               SELECT chosen.* FROM page
               JOIN messages AS chosen ON chosen.id = (
                   SELECT candidate.id FROM messages AS candidate
                   WHERE candidate.session_id = ?
                     AND candidate.display_order = page.display_order
                     AND (candidate.active = 1 OR candidate.compacted = 1){DISPLAY_VISIBLE_SQL}
                   ORDER BY candidate.active DESC, candidate.id DESC LIMIT 1
               )
               ORDER BY page.display_order ASC""",
            (session_id, -1 if limit is None else limit, offset, session_id),
        ).fetchall()

    def display_message_count(self, session_id: str) -> int:
        """Rows a display read of this segment paints: one per ``display_order`` group of
        ``_display_rows_from_conn``'s set. Unindexed legacy rows count as one group (the read
        backfills them), so the count is zero exactly when the read paints nothing."""
        row = self._read_one(
            "SELECT COUNT(*) FROM (SELECT DISTINCT display_order FROM messages"
            f" WHERE session_id = ?{_DISPLAY_ACTIVE_CLAUSE}{DISPLAY_VISIBLE_SQL})", (session_id,))
        return int(row[0])

    def _display_messages_from_conn(self, conn, session_id: str) -> Optional[list[dict[str, Any]]]:
        """Exact display snapshot on an already-held transaction; None means fail closed."""
        if conn.execute("SELECT 1 FROM sessions WHERE id = ? LIMIT 1", (session_id,)).fetchone() is None:
            return None
        if conn.execute(_DISPLAY_INDEX_MISSING_SQL, (session_id,)).fetchone():
            return None
        return [
            self._row_to_message_dict(row, warn_context="verified delete", summary_flag=True)
            for row in self._display_rows_from_conn(conn, session_id)
        ]

    @staticmethod
    def _active_clause(include_inactive: bool, include_compacted: bool) -> str:
        """Audit: every row; display: active plus compaction-archived (never Undo/Rewind rows); default: live."""
        return "" if include_inactive else (_DISPLAY_ACTIVE_CLAUSE if include_compacted else " AND active = 1")
