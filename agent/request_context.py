"""Ambient request context shared by the agent loop, auxiliary calls and kanban/goal workers.

Two ContextVars carry routing affinity (OpenRouter's sticky ``session_id``, xAI's
``x-grok-conv-id``): the active conversation id and the declared affinity scope. A host that mints
one physical session per response publishes the scope it declared for the whole chat, so delegate
trees and background workers keep sharing their parent's sticky key.
"""

from __future__ import annotations

from contextvars import ContextVar
from typing import Optional

# Ambient conversation id (attribution/routing): published at turn entry.
_conversation_id: ContextVar[Optional[str]] = ContextVar("snxx_conversation_id", default=None)

# Declared affinity scope: usually equal to the conversation id; only the declared value is
# published, so consumers fall back to the conversation id when unset.
_affinity_scope: ContextVar[Optional[str]] = ContextVar("snxx_affinity_scope", default=None)


def _reset_var(var: ContextVar, token) -> None:
    """Reset ``var``; a token from another Context (reset on a different thread) falls back to
    clearing rather than raising in cleanup paths."""
    try:
        var.reset(token)
    except Exception:
        var.set(None)


def set_affinity_scope(scope: Optional[str]):
    """Publish the declared routing/affinity scope; returns the ContextVar token."""
    return _affinity_scope.set(scope or None)


def reset_affinity_scope(token) -> None:
    """Restore the previous affinity scope (pair with ``set_affinity_scope``)."""
    _reset_var(_affinity_scope, token)


def get_affinity_scope() -> Optional[str]:
    return _affinity_scope.get()


def set_conversation_context(conversation_id: Optional[str]):
    """Publish the active conversation id for ambient call routing; returns the token.

    Called by the agent loop at turn entry with the session-lineage ROOT id (so the key survives
    context-compression rotation). ``None`` clears.
    """
    return _conversation_id.set(conversation_id or None)


def reset_conversation_context(token) -> None:
    """Restore the previous conversation context (pair with ``set_conversation_context``)."""
    _reset_var(_conversation_id, token)


def get_conversation_context() -> Optional[str]:
    return _conversation_id.get()
