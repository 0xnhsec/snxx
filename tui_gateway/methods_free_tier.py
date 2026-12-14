"""Free-tier JSON-RPC handlers.

This standalone build has no vendor free tier. The RPC names stay registered so older clients get
an explicit unavailable answer instead of an unknown-method error.
"""

from .method_ctx import HandlerRegistry, bind_module

_registry = HandlerRegistry()
method = _registry.method
_profile_scoped = _registry.profile_scoped

_UNAVAILABLE = {
    "has_guest": False,
    "enabled": False,
    "available": False,
    "notice_pending": False,
    "model": "",
    "label": "",
}


@method("free_tier.status")
@_profile_scoped
def _(rid, params: dict) -> dict:
    return dict(_UNAVAILABLE)


@method("free_tier.provision")
@_profile_scoped
def _(rid, params: dict) -> dict:
    return {**_UNAVAILABLE, "ok": False, "error": "free tier is not part of this build"}


@method("free_tier.ack_notice")
@_profile_scoped
def _(rid, params: dict) -> dict:
    return {"ok": True}


@method("free_tier.claim_nudge")
@_profile_scoped
def _(rid, params: dict) -> dict:
    return {**_UNAVAILABLE, "due_in": None}


@method("free_tier.challenge_result")
@_profile_scoped
def _(rid, params: dict) -> dict:
    return {"ok": True, "accepted": False}


def register(server) -> None:
    bind_module(globals(), server, skip=("_",))
