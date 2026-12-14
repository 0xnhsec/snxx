"""The "official" Skills Hub catalog is read from a configurable repo.

A fork that ships its own optional skills must be able to serve ITS catalog; a
packaged install otherwise keeps listing the upstream repo and never shows the
fork's own modules. ``skills.hub_repo`` (config.yaml) names the repo; empty keeps
the shipped default.
"""
from __future__ import annotations

from tools.skills_hub_official import OptionalSkillSource


def test_default_repo_when_nothing_is_configured():
    """SNXX is NOT published: the shipped default is no live repo at all — the local
    ``optional-skills/`` tree IS the official catalog."""
    assert OptionalSkillSource.OFFICIAL_REPO == ""
    assert OptionalSkillSource.official_repo() == ""


def test_configured_repo_wins(tmp_path, monkeypatch):
    monkeypatch.setenv("SNXX_HOME", str(tmp_path))
    (tmp_path / "config.yaml").write_text(
        "skills:\n  hub_repo: 0xnhsec/snxx\n", encoding="utf-8")

    assert OptionalSkillSource.official_repo() == "0xnhsec/snxx"


def test_blank_configured_repo_falls_back_to_the_default(tmp_path, monkeypatch):
    monkeypatch.setenv("SNXX_HOME", str(tmp_path))
    (tmp_path / "config.yaml").write_text("skills:\n  hub_repo: ''\n", encoding="utf-8")

    assert OptionalSkillSource.official_repo() == ""


def test_default_config_carries_the_key():
    from snxx_cli.config_defaults import DEFAULT_CONFIG

    assert "hub_repo" in DEFAULT_CONFIG["skills"]
