"""The /opsec surface keeps parsing, validation and rendering in one place."""

import json

from agent.execution_profile import ExecutionProfile
from snxx_cli import opsec


def test_parse_values_are_typed_and_choice_checked():
    assert opsec._parse_value("dry_run", "on") is True
    assert opsec._parse_value("scope", "a.test, b.test") == ["a.test", "b.test"]
    assert opsec._parse_value("egress", "allowlist") == "allowlist"
    assert opsec._parse_value("notes", '"two words"') == "two words"


def test_bad_values_are_refused():
    for key, value in (("dry_run", "maybe"), ("egress", "open"), ("name", '" "')):
        try:
            opsec._parse_value(key, value)
        except ValueError:
            pass
        else:  # pragma: no cover - failure message is clearer than a bare assert
            raise AssertionError(f"{key}={value!r} should be refused")


def test_format_profile_surfaces_contradictions():
    profile = ExecutionProfile.from_config({"require_authorization": True})

    text = opsec.format_profile(profile)
    assert "Authorization: (not recorded)" in text
    assert "mutating tools are disabled" in text
    assert "authorization is empty" in text


def test_json_is_machine_readable(monkeypatch):
    monkeypatch.setattr(opsec, "load_profile", lambda: ExecutionProfile())
    raw = json.loads(opsec.handle_command("json"))
    assert raw["name"] == "default"
    assert isinstance(raw["scope"], list)


def test_unknown_subcommand_is_a_usage_error():
    assert "Unknown /opsec subcommand" in opsec.handle_command("nope")
