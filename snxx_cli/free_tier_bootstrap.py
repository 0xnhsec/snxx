"""Who carries inference, recorded once at boot and announced with ``setup.ready``.

This standalone build has no vendor free tier: the record answers "is a provider
configured, and which one carries inference" — nothing else. It exists so a
client learns that the setup state SETTLED (the ``setup.ready`` broadcast)
instead of polling for it, and so ``setup.status`` can answer from the record
when one exists.

``reconcile_record`` lets a provider configured AFTER boot count: a record that
says "nothing configured" is re-inventoried once the profile's ``config.yaml`` /
``.env`` moved, and replaced (plus ``setup.ready``) when something now carries
inference. A record that already says "configured" is never re-probed, so the
answer only moves false -> true.

The record is the LAUNCH profile's: a call scoped to another profile's home (a
dashboard write with ``?profile=B``) leaves it alone, or B's providers would
open the launch gate.
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import asdict, dataclass, field, replace
from typing import Any, Optional

logger = logging.getLogger("snxx_cli.setup")

# The desktop's first ``setup.status`` waits this long for the record before falling back to a live probe.
SETUP_READY_WAIT_SECONDS = 8.0
SETUP_READY_EVENT = "setup.ready"


@dataclass(frozen=True)
class SetupRecord:
    """What the inventory found: one shape for every reader, no version field (renderer and
    backend ship together)."""

    provider_configured: bool      # something can carry inference
    inference_provider: str        # ``resolve_provider("auto")``'s answer, "" when nothing resolves
    other_providers: bool          # the inventory found something usable besides the launch profile's pin
    error: str = ""                # why the inventory failed, when it did; "" otherwise
    finished_at: float = field(default_factory=time.time)

    def as_payload(self) -> dict[str, Any]:
        """The ``setup.ready`` broadcast shape. This build has no vendor free tier and no
        hosted identity, so those answers are flat ``False`` — the fields stay on the wire so an
        older client keeps reading the shape it knows."""
        payload = asdict(self)
        payload["free_tier_account"] = False
        payload["free_tier_route"] = False
        payload["has_identity"] = False

        return payload


_lock = threading.Lock()
_record: Optional[SetupRecord] = None
_done = threading.Event()
_started = False
# ``(mtime_ns, size)`` of the files the inventory reads, taken by the inventory that built the
# current record; ``reconcile_record`` re-inventories only when they moved.
_inventory_stamp: Optional[tuple] = None
_INVENTORY_FILES = ("config.yaml", ".env", "auth.json")


def current_record() -> Optional[SetupRecord]:
    """The record, or None until the first bootstrap finishes."""
    return _record


def wait_for_record(timeout: float = SETUP_READY_WAIT_SECONDS) -> Optional[SetupRecord]:
    """Block up to ``timeout`` seconds for a bootstrap that is IN FLIGHT, then return whatever it
    produced, reconciled with any provider configured since (:func:`reconcile_record`). Returns
    None at once when no bootstrap ever started in this process (a bare ``tui_gateway`` under
    test, a server without the boot hook): the caller falls back to its live probe instead of
    paying the wait for nothing."""
    if not _started:
        return None
    _done.wait(timeout)

    return reconcile_record()


def reconcile_record() -> Optional[SetupRecord]:
    """Let a provider configured AFTER boot count: a record that says ``provider_configured:
    false`` is re-inventoried once ``config.yaml`` / ``.env`` / ``auth.json`` moved since the
    inventory that built it, and replaced (+ ``setup.ready``) when something now carries
    inference. A record that already says ``True`` is never re-probed, so the answer only moves
    false -> true here. Every write path that assigns the main model (the Models page, a picker
    key save) calls this for the immediate broadcast; ``setup.status`` calls it for writes this
    process never saw (``snxx setup`` / ``snxx model`` from a shell, a hand edit).

    The record is the LAUNCH profile's: a call scoped to another profile's home (a dashboard
    write with ``?profile=B``) leaves it alone, or B's providers would open the launch gate."""
    global _record
    record = _record
    if record is None or record.provider_configured:
        return record
    from snxx_constants import get_process_snxx_home, snxx_home_key
    if snxx_home_key() != snxx_home_key(get_process_snxx_home()) or _inventory_stamp == _config_stamp():
        return record
    if not _inventory_other_providers():
        return _record
    refreshed = replace(record, provider_configured=True, other_providers=True,
                        inference_provider=_resolve_inference(), finished_at=time.time())
    with _lock:
        if _record is not record:  # a retry replaced it meanwhile; its inventory is newer
            return _record
        _record = refreshed
    _due_changed()
    _broadcast(refreshed)

    return refreshed


def reset_for_tests() -> None:
    """Forget the record (a test that inventories a different home)."""
    global _record, _started, _inventory_stamp
    with _lock:
        _record = None
        _started = False
        _inventory_stamp = None
        _done.clear()


def _config_stamp() -> tuple:
    from snxx_constants import get_snxx_home
    home = get_snxx_home()
    stamp = []
    for name in _INVENTORY_FILES:
        try:
            st = (home / name).stat()
            stamp.append((st.st_mtime_ns, st.st_size))
        except OSError:
            stamp.append(None)

    return tuple(stamp)


def _inventory_other_providers() -> bool:
    """Is anything usable configured? Asks the resolver ladder itself (the thing that picks the
    provider for a turn). Stamps the config files BEFORE reading them, so a write that lands
    during the inventory is seen by the next :func:`reconcile_record`."""
    global _inventory_stamp
    from snxx_cli.auth import resolve_provider
    _inventory_stamp = _config_stamp()
    try:
        return bool(resolve_provider("auto"))
    except Exception as exc:
        logger.debug("setup bootstrap: nothing carries inference (%s)", exc)

        return False


def _resolve_inference() -> str:
    from snxx_cli.auth import resolve_provider
    try:
        return str(resolve_provider("auto") or "")
    except Exception:
        return ""


def _build_record() -> SetupRecord:
    """One inventory pass into a record. Reads only: nothing is created here."""
    configured = _inventory_other_providers()

    return SetupRecord(
        provider_configured=configured,
        inference_provider=_resolve_inference() if configured else "",
        other_providers=configured,
    )


def run_bootstrap(*, announce: bool = True) -> SetupRecord:
    """Inventory -> resolve inference -> record -> broadcast. Idempotent per process: a second
    call returns the existing record. Never raises. ``announce=False`` skips the ``setup.ready``
    event."""
    global _record, _started
    with _lock:
        if _record is not None:
            return _record
        if _started:
            _done.wait(SETUP_READY_WAIT_SECONDS)
            if _record is not None:
                return _record
        _started = True

    try:
        record = _build_record()
    except Exception:  # a failed inventory is a record that says "nothing configured"
        logger.warning("setup bootstrap: the inventory failed", exc_info=True)
        record = SetupRecord(provider_configured=False, inference_provider="", other_providers=False,
                             error="inventory_failed")
    with _lock:
        _record = record
        _done.set()
    if announce:
        _broadcast(record)

    return record


def refresh_record(*, announce: bool = True) -> Optional[SetupRecord]:
    """Rebuild the launch profile's record (a provider was just assigned), so ``setup.status``
    and the ``setup.ready`` listeners move with it. None before the first bootstrap."""
    global _record
    if _record is None:
        return None
    record = _build_record()
    with _lock:
        _record = record
    _due_changed()
    if announce:
        _broadcast(record)

    return record


def _due_changed() -> None:
    from snxx_cli import onboarding_due
    onboarding_due.invalidate()


def _broadcast(record: SetupRecord) -> None:
    try:
        from tui_gateway.server import _broadcast_global_event
        _broadcast_global_event(SETUP_READY_EVENT, record.as_payload())
    except Exception as exc:  # no server process (plain CLI): nobody to tell
        logger.debug("setup.ready not broadcast: %s", exc)


def start_background_bootstrap() -> threading.Thread:
    """The server entry: run on a daemon thread so the inventory never delays the socket."""
    from agent.memory_provider import spawn_context_thread

    thread = spawn_context_thread(run_bootstrap, name="setup-bootstrap")
    thread.start()

    return thread
