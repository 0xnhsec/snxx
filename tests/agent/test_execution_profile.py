"""Execution-profile parsing, enforcement, and prompt contract."""

from types import SimpleNamespace

from agent.execution_profile import (
    ExecutionProfile,
    execution_profile_tool_drops,
    load_execution_profile,
)


def test_default_profile_is_inert():
    profile = ExecutionProfile.from_config(None)

    assert profile.is_default
    assert profile.tool_drops() == frozenset()
    assert profile.prompt_block() == ""


def test_profile_parses_envelope_and_lists():
    profile = ExecutionProfile.from_config({
        "name": "acme-q3",
        "authorization": "SOW-42",
        "scope": ["app.acme.test", "10.20.0.0/24"],
        "out_of_scope": "billing.acme.test, prod-db",
        "egress": "allowlist",
        "allowed_hosts": ["proxy.acme.test"],
        "redaction": "strict",
        "cleanup": "artifacts",
        "dry_run": "yes",
        "deny_tools": "delegate_task, cronjob",
        "notes": "ticket SEC-7",
    })

    assert profile.name == "acme-q3"
    assert profile.scope == ("app.acme.test", "10.20.0.0/24")
    assert profile.out_of_scope == ("billing.acme.test", "prod-db")
    assert profile.allowed_hosts == ("proxy.acme.test",)
    assert profile.dry_run is True
    assert profile.deny_tools == frozenset({"delegate_task", "cronjob"})
    assert profile.validation_errors() == []


def test_unknown_choice_falls_back_to_safe_default():
    profile = ExecutionProfile.from_config({"egress": "wild-west", "redaction": "?", "cleanup": "?"})

    assert profile.egress == "inherit"
    assert profile.redaction == "off"
    assert profile.cleanup == "none"


def test_required_authorization_without_scope_is_invalid_and_read_only():
    profile = ExecutionProfile.from_config({"require_authorization": True})

    assert profile.authorization_blocked()
    assert profile.read_only
    assert profile.tool_drops() == frozenset()
    assert any("authorization is empty" in e for e in profile.validation_errors())
    assert any("scope is empty" in e for e in profile.validation_errors())


def test_allowlist_requires_hosts_and_scope_overlap_is_rejected():
    profile = ExecutionProfile.from_config({
        "scope": ["a.test"],
        "out_of_scope": ["a.test"],
        "egress": "allowlist",
    })

    errors = profile.validation_errors()
    assert any("allowed_hosts" in e for e in errors)
    assert any("overlap" in e for e in errors)


def test_scope_overlap_normalizes_cidrs_domains_wildcards_and_urls():
    profile = ExecutionProfile.from_config({
        "scope": ["10.0.0.0/8", "*.app.test", "https://api.example.test:443/path"],
        "out_of_scope": ["10.1.2.3", "app.test", "api.example.test"],
    })

    assert ("10.0.0.0/8", "10.1.2.3") in profile.scope_overlaps()
    assert ("*.app.test", "app.test") in profile.scope_overlaps()
    assert ("https://api.example.test:443/path", "api.example.test") in profile.scope_overlaps()
    assert len(profile.scope_overlaps()) == 3
    assert any("overlap" in e for e in profile.validation_errors())


def test_scope_overlap_does_not_match_domain_suffix_lookalikes():
    profile = ExecutionProfile.from_config({
        "scope": ["example.test", "10.0.0.0/8"],
        "out_of_scope": ["notexample.test", "11.0.0.0/8"],
    })

    assert profile.scope_overlaps() == []


def test_dry_run_uses_read_only_policy_and_prompt_states_the_envelope():
    profile = ExecutionProfile.from_config({
        "name": "lab",
        "scope": ["lab.test"],
        "dry_run": True,
        "redaction": "secrets",
    })

    assert profile.read_only
    assert profile.tool_drops() == frozenset()
    block = profile.prompt_block()
    assert "## Execution profile: lab" in block
    assert "In scope: lab.test" in block
    assert "Dry run: ON" in block
    assert "Redaction: secrets" in block


def test_load_reads_agent_execution_profile_and_read_only_state():
    cfg = {"agent": {"execution_profile": {"name": "x", "dry_run": True}}}
    profile = load_execution_profile(cfg)
    agent = SimpleNamespace(execution_profile=profile)

    assert profile.name == "x"
    assert profile.read_only
    assert execution_profile_tool_drops(agent) == frozenset()
    assert execution_profile_tool_drops(SimpleNamespace()) == frozenset()
