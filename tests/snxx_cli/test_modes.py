"""Persistence owner for ``agent.mode`` (`/switch`): one atomic write path, unknown names refused."""

from snxx_cli.modes import active_mode, persist_mode


def test_active_mode_reads_the_agent_section():
    assert active_mode({}) == "build"
    assert active_mode({"agent": {"mode": "PLAN"}}) == "plan"
    assert active_mode({"agent": {"mode": "nonsense"}}) == "build"
    assert active_mode({"agent": "not-a-dict"}) == "build"


def test_persist_roundtrips_through_the_runtime_loader(tmp_path, monkeypatch):
    monkeypatch.setenv("SNXX_HOME", str(tmp_path))
    (tmp_path / "config.yaml").write_text("{}\n", encoding="utf-8")

    assert persist_mode("redwolf") is True

    # The key is read back by the same loader agent init uses.
    from snxx_cli.config import load_config_readonly

    assert load_config_readonly()["agent"]["mode"] == "redwolf"
    assert active_mode() == "redwolf"


def test_unknown_mode_is_refused_without_writing(tmp_path, monkeypatch):
    monkeypatch.setenv("SNXX_HOME", str(tmp_path))
    (tmp_path / "config.yaml").write_text("agent:\n  mode: plan\n", encoding="utf-8")

    assert persist_mode("rootkit") is False
    assert active_mode() == "plan"
