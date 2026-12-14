"""Contract for the SNXX identity/persona single source of truth."""

from agent.prompt_builder import DEFAULT_AGENT_IDENTITY
from agent.prompt_builder import load_soul_md
from agent.snxx_persona import SNXX_AGENT_ID, SNXX_AGENT_KIND, SNXX_PERSONA, SNXX_PERSONA_VERSION
from snxx_cli.default_soul import DEFAULT_SOUL_MD, _LEGACY_SHORT_SOUL_MD, is_legacy_template_soul


def test_persona_is_wired_into_both_identity_slots():
    assert DEFAULT_AGENT_IDENTITY == SNXX_PERSONA
    assert DEFAULT_SOUL_MD == SNXX_PERSONA


def test_persona_carries_a_stable_agent_id_and_version():
    assert SNXX_AGENT_ID == "snxx-redteam"
    assert SNXX_AGENT_KIND == "offensive-security/agentic-coding"
    assert f"[agent-id: {SNXX_AGENT_ID}" in SNXX_PERSONA
    assert f"persona: {SNXX_PERSONA_VERSION}" in SNXX_PERSONA
    assert f"kind: {SNXX_AGENT_KIND}" in SNXX_PERSONA


def test_persona_is_a_behaviour_contract_not_a_trait_list():
    text = SNXX_PERSONA
    assert "Rule precedence" in text
    assert "AGENTS.md" in text
    assert "authorization" in text.lower()
    assert "Never fabricate" in text
    assert "Prompt caching is sacred" in text
    assert "offensive security" in text.lower()
    # Lineage is acknowledged without letting either ancestor define the rules.
    assert "upstream" in text
    assert "OpenCode" in text


def test_previous_one_paragraph_default_is_upgradeable():
    assert is_legacy_template_soul(_LEGACY_SHORT_SOUL_MD)
    assert is_legacy_template_soul(_LEGACY_SHORT_SOUL_MD.replace("\u2014", "--"))


def test_persona_loads_as_the_user_soul(tmp_path):
    (tmp_path / "SOUL.md").write_text(SNXX_PERSONA, encoding="utf-8")

    loaded = load_soul_md(home_override=tmp_path) or ""

    assert not loaded.startswith("[BLOCKED")
    assert f"agent-id: {SNXX_AGENT_ID}" in loaded
    assert "Rule precedence" in loaded
