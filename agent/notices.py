"""Driver-agnostic out-of-band notices.

``AIAgent.notice_callback`` / ``notice_clear_callback`` receive an :class:`AgentNotice`; each
driver (CLI status line, TUI notification, gateway push) renders it its own way.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class AgentNotice:
    """One out-of-band notice. ``kind``/``ttl_ms`` stay expressive so a config can switch sticky
    notices to TTL without changing producers."""

    text: str
    level: str = "info"            # info | warn | error | success
    kind: str = "sticky"           # sticky | ttl
    ttl_ms: Optional[int] = None   # honored only when kind == "ttl"
    key: Optional[str] = None      # dedupe / fired-once-latch / clear key
    id: Optional[str] = None
