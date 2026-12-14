"""Session-accounting context for auxiliary LLM calls, plus the sessionless ledger.

Aux calls (vision, compression, title generation, web_extract, session_search, ...) go
through ``agent.auxiliary_client`` which has no session handle, so their usage was
historically discarded. The agent loop publishes ``(session_db, session_id)`` here
(mirroring ``agent.request_context``) and the aux client records usage at its single
response-validation chokepoint. ContextVar semantics isolate concurrent agents, propagate
to worker threads via ``tools.thread_context`` and to asyncio tasks automatically.

When no session is bound (background curator forks, gateway hygiene compaction,
CLI/cron one-shots) the usage is not dropped: it lands in the sessionless ledger at
``$SNXX_HOME/usage/ledger.jsonl`` so ``snxx tokens`` still reports every token the
process spent. ``accounting_scope`` binds a session explicitly around off-turn work.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import threading
import time
from contextvars import ContextVar
from pathlib import Path
from typing import Any, Iterator, Optional

logger = logging.getLogger(__name__)

# (session_db, session_id) for the active agent turn, or None outside one.
_accounting: ContextVar[Optional[tuple]] = ContextVar("aux_accounting_context", default=None)

# MoA advisor/aggregator usage is already folded into conversation_loop's
# update_token_counts delta (tokens AND cost); recording it here would double-count.
_EXCLUDED_TASKS = frozenset({"moa_reference", "moa_aggregator"})

# Sessionless ledger: append-only JSONL, rotated once past this size.
_LEDGER_MAX_BYTES = 32 * 1024 * 1024
_ledger_lock = threading.Lock()


def set_accounting_context(session_db: Any, session_id: Optional[str]):
    """Publish the active session's accounting handles; returns the token for ``reset_accounting_context``.

    ``None`` handles (no DB / no session id) clear the context.
    """
    if session_db is None or not session_id:
        return _accounting.set(None)
    return _accounting.set((session_db, session_id))


def reset_accounting_context(token) -> None:
    """Restore the previous accounting context (pair with ``set_...``)."""
    try:
        _accounting.reset(token)
    except Exception:
        _accounting.set(None)


@contextlib.contextmanager
def accounting_scope(session_db: Any, session_id: Optional[str]) -> Iterator[None]:
    """Bind (session_db, session_id) for the duration of a block. Off-turn work that bills to a
    known session — gateway hygiene compaction, curator forks — wraps itself in this so aux
    calls made on copied contexts still land in the session ledger."""
    token = set_accounting_context(session_db, session_id)
    try:
        yield
    finally:
        reset_accounting_context(token)


def ledger_path() -> Path:
    """``$SNXX_HOME/usage/ledger.jsonl`` — sessionless spend shared by every surface."""
    from snxx_constants import get_snxx_home

    return get_snxx_home() / "usage" / "ledger.jsonl"


def record_usage_ledger(entry: dict[str, Any]) -> None:
    """Append one sessionless usage event. Best-effort and never raises: accounting must not
    break the call it measures."""
    try:
        record = {"ts": time.time(), **entry}
        path = ledger_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        with _ledger_lock:
            with contextlib.suppress(OSError):
                if path.stat().st_size > _LEDGER_MAX_BYTES:
                    path.replace(path.with_suffix(".jsonl.1"))
            line = json.dumps(record, separators=(",", ":"), default=str) + "\n"
            fd = os.open(path, os.O_APPEND | os.O_CREAT | os.O_WRONLY, 0o600)
            try:
                os.write(fd, line.encode("utf-8"))
            finally:
                os.close(fd)
    except Exception:
        logger.debug("Sessionless usage ledger write failed (non-fatal)", exc_info=True)


def read_usage_ledger(*, since: float | None = None, limit: int | None = None) -> list[dict[str, Any]]:
    """Read sessionless usage events plus the rotated generation. Malformed lines are skipped."""
    entries: list[dict[str, Any]] = []
    try:
        paths = [ledger_path(), ledger_path().with_suffix(".jsonl.1")]
        for path in paths:
            if not path.is_file():
                continue
            with path.open("r", encoding="utf-8-sig", errors="replace") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        entry = json.loads(line)
                    except ValueError:
                        continue
                    if since is not None and float(entry.get("ts") or 0) < since:
                        continue
                    entries.append(entry)
    except Exception:
        logger.debug("Sessionless usage ledger read failed (non-fatal)", exc_info=True)
    entries.sort(key=lambda e: float(e.get("ts") or 0))
    if limit is not None and limit > 0:
        entries = entries[-limit:]
    return entries


def _usage_fields(response: Any, task: str, provider: Optional[str], base_url: Optional[str]) -> Optional[dict[str, Any]]:
    """Normalize a response into a ledger/DB field dict, or None when it carries no usage."""
    from agent.usage_pricing import estimate_usage_cost, normalize_usage, with_served_service_tier

    raw_usage = getattr(response, "usage", None)
    if raw_usage is None:
        return None
    usage = with_served_service_tier(normalize_usage(raw_usage, provider=provider), response)
    if not (
        usage.input_tokens or usage.output_tokens
        or usage.cache_read_tokens or usage.cache_write_tokens
        or usage.reasoning_tokens
    ):
        return None
    model = str(getattr(response, "model", "") or "") or "unknown"
    estimated_cost = None
    try:
        cost = estimate_usage_cost(model, usage, provider=provider, base_url=base_url)
        if cost.amount_usd is not None:
            estimated_cost = float(cost.amount_usd)
    except Exception:
        logger.debug("Usage cost estimation failed", exc_info=True)
    return {
        "task": task, "model": model, "provider": provider, "base_url": base_url,
        "input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens,
        "cache_read_tokens": usage.cache_read_tokens, "cache_write_tokens": usage.cache_write_tokens,
        "reasoning_tokens": usage.reasoning_tokens, "estimated_cost_usd": estimated_cost,
        "source": "auxiliary",
    }


def record_aux_usage(
    response: Any, task: Optional[str], *, provider: Optional[str] = None,
    base_url: Optional[str] = None,
) -> None:
    """Record an auxiliary response's token usage against the ambient session, falling back to
    the sessionless ledger outside a turn.

    Strictly best-effort (accounting must never break an aux call). No-ops for
    main-loop-accounted tasks (``_EXCLUDED_TASKS``) or without usage. The model is read from
    ``response.model`` (accurate after aux provider fallback); *provider*/*base_url* reflect
    the originally-resolved route.
    """
    try:
        if not task or task in _EXCLUDED_TASKS:
            return
        fields = _usage_fields(response, task, provider, base_url)
        if fields is None:
            return
        ctx = _accounting.get()
        if ctx is None:
            record_usage_ledger({**fields, "session_id": None})
            return
        session_db, session_id = ctx
        session_db.record_auxiliary_usage(
            session_id, task, model=fields["model"], billing_provider=provider, billing_base_url=base_url,
            input_tokens=fields["input_tokens"], output_tokens=fields["output_tokens"],
            cache_read_tokens=fields["cache_read_tokens"], cache_write_tokens=fields["cache_write_tokens"],
            reasoning_tokens=fields["reasoning_tokens"], estimated_cost_usd=fields["estimated_cost_usd"],
        )
    except Exception:
        logger.debug("Aux usage recording failed (non-fatal)", exc_info=True)
