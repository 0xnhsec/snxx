"""Behaviour contract for the adopted `re-code` skill (optional-skills/security/reverse).

The skill ships a real skill tree (references, scripts, assets); this pins the parts a
reviewer would otherwise have to re-check by hand: the frontmatter SNXX reads, the
description window, the reference/script inventory, and the absence of machine-local
paths. Stdlib + pytest only, no network.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest
import snxx_yaml as yaml

REPO = Path(__file__).resolve().parents[2]
SKILL = REPO / "optional-skills" / "security" / "reverse" / "re-code"

MARKETING = re.compile(
    r"\b(powerful|comprehensive|seamless|revolutionary|cutting-edge|state-of-the-art)\b",
    re.IGNORECASE,
)
MACHINE_LOCAL = re.compile(r"/home/(?!runner\b)[a-z0-9_-]+/|[A-Z]:\\+Users\\+(?!<)")
REQUIRED_FIELDS = ("name", "description", "version", "author", "license", "platforms")


def _frontmatter() -> tuple[dict, str]:
    content = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    m = re.search(r"\n---\s*\n", content[3:])
    assert m, "unclosed frontmatter"
    fm = yaml.safe_load(content[3:m.start() + 3])
    assert isinstance(fm, dict)
    return fm, content


def test_skill_dir_exists():
    assert (SKILL / "SKILL.md").is_file()


def test_required_frontmatter_fields():
    fm, _ = _frontmatter()
    missing = [f for f in REQUIRED_FIELDS if f not in fm]
    assert not missing, f"missing frontmatter fields: {missing}"
    assert (fm.get("metadata") or {}).get("snxx", {}).get("tags"), "no tags"


def test_name_matches_directory():
    fm, _ = _frontmatter()
    assert fm.get("name") == "re-code"


def test_description_hardline():
    fm, _ = _frontmatter()
    desc = str(fm.get("description") or "")
    assert len(desc) <= 60, f"description {len(desc)} chars (hardline 60)"
    assert desc.rstrip().endswith("."), "description must end with a period"
    assert not MARKETING.search(desc)


def test_related_skills_resolve():
    fm, _ = _frontmatter()
    shipped = {p.parent.name for p in (REPO / "optional-skills").rglob("SKILL.md")}
    shipped |= {p.parent.name for p in (REPO / "skills").rglob("SKILL.md")}
    related = (fm.get("metadata") or {}).get("snxx", {}).get("related_skills") or []
    dangling = [r for r in related if r not in shipped]
    assert not dangling, f"dangling related_skills: {dangling}"


def test_no_machine_local_paths():
    """SKILL.md only, like the repo contract — reference/asset files may quote example
    paths (a report template quoting a public Windows profile path is evidence, not a leak)."""
    m = MACHINE_LOCAL.search((SKILL / "SKILL.md").read_text(encoding="utf-8"))
    assert not m, f"machine-local path {m.group(0)!r}"


def test_references_are_present_and_referenced():
    content = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    refs = {p.name for p in (SKILL / "references").glob("*.md")}
    assert len(refs) >= 10, f"expected the reference set, found {len(refs)}"
    for ref in sorted(refs):
        assert ref in content, f"reference not mentioned in SKILL.md: {ref}"


def test_scripts_are_present():
    scripts = sorted(p.name for p in (SKILL / "scripts").glob("*.py"))
    assert len(scripts) >= 5, f"expected the helper scripts, found {scripts}"


def test_opt_in_note_present():
    content = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    assert "Opt-in / opt-out" in content, "the opt-in/opt-out note must be in the skill"
    assert "skills.disabled" in content
