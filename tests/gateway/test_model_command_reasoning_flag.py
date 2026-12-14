"""Gateway ``/model <m> --reasoning <level>``: the effort rides with the pick through the same
applier ``/reasoning`` uses (session override by default, ``agent.reasoning_effort`` on --global)."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from gateway.config import Platform
from gateway.slash_commands_model import _ModelSwitchContext
from snxx_cli.model_switch import ModelSwitchResult


def _runner():
    from gateway.run import GatewayRunner

    runner = object.__new__(GatewayRunner)
    calls = {}
    runner._switch_cached_agent_model = lambda *_a, **_k: None
    runner._record_model_switch = AsyncMock(return_value=None)  # None = config write succeeded
    runner._model_switch_confirmation = AsyncMock(return_value="switched")
    runner._apply_reasoning_selection = (
        lambda session_key, platform_key, value, persist_global=False:
        calls.setdefault("applied", (session_key, platform_key, value, persist_global)) and "effort set")
    return runner, calls


def _ctx(**overrides) -> _ModelSwitchContext:
    fields = dict(
        session_key="telegram:chat-1",
        source=SimpleNamespace(platform=Platform.TELEGRAM, chat_id="chat-1"),
        config_path=None,
        persist_global=False,
        current_model="old-model",
        current_provider="openai-codex",
    )
    fields.update(overrides)
    return _ModelSwitchContext(**fields)


@pytest.mark.asyncio
async def test_model_pick_with_reasoning_applies_the_effort_for_the_session():
    """/model X --reasoning high applies the effort through the /reasoning applier, in the
    session's scope (not the global one)."""
    runner, calls = _runner()
    ctx = _ctx(reasoning_effort="high")
    result = ModelSwitchResult(success=True, new_model="new-model", target_provider="openai-codex")

    reply = await runner._commit_model_switch_locked(
        result, ctx, source=ctx.source, picker=False)

    assert calls["applied"] == ("telegram:chat-1", "telegram", "high", False)
    assert "effort set" in reply


@pytest.mark.asyncio
async def test_model_pick_with_reasoning_global_scope_persists_the_effort():
    """--global rides the pick into the global scope: the applier is told to persist."""
    runner, calls = _runner()
    ctx = _ctx(reasoning_effort="high", persist_global=True)
    result = ModelSwitchResult(success=True, new_model="new-model", target_provider="openai-codex")

    await runner._commit_model_switch_locked(result, ctx, source=ctx.source, picker=False)

    assert calls["applied"] == ("telegram:chat-1", "telegram", "high", True)
