"""Invariant: the opt-in/opt-out example must name THIS skill.

A copy-paste slip in one module's example (every module shipped the same
`disabled: [red-web]` line) silently disables the wrong skill for whoever copies
it. The example is documentation the operator acts on, so it is pinned here.

Applies to every skill that documents a `skills.disabled` example.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest
import snxx_yaml as yaml

REPO = Path(__file__).resolve().parents[2]

# Skills that document the opt-out switch. A skill without the example simply is
# not part of this contract.
CANDIDATES = [
    REPO / "optional-skills" / "security" / "reverse" / "red-reverse",
    REPO / "optional-skills" / "security" / "red-team" / "red-offensive",
    REPO / "optional-skills" / "security" / "appsec" / "red-web",
    REPO / "optional-skills" / "security" / "forensics" / "red-forensics",
    REPO / "optional-skills" / "security" / "mobile-hardware" / "red-hardware",
    REPO / "optional-skills" / "security" / "reverse" / "re-code",
]

_EXAMPLE_RE = re.compile(r"disabled:\s*\[([^\]\n]+)\]")


def _declared_name(skill_dir: Path) -> str:
    content = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    m = re.search(r"\n---\s*\n", content[3:])
    fm = yaml.safe_load(content[3:m.start() + 3])
    return str(fm.get("name") or skill_dir.name)


@pytest.mark.parametrize("skill_dir", CANDIDATES, ids=lambda p: p.name)
def test_opt_out_example_names_this_skill(skill_dir: Path):
    content = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    if "skills.disabled" not in content:
        pytest.skip(f"{skill_dir.name} documents no opt-out example")

    name = _declared_name(skill_dir)
    examples = {m.group(1).strip().strip("\"'") for m in _EXAMPLE_RE.finditer(content)}

    assert examples, f"{skill_dir.name}: mentions skills.disabled but shows no example"
    assert name in examples, (
        f"{skill_dir.name}: the opt-out example names {sorted(examples)} instead of {name!r} — "
        "an operator copying it would disable the wrong skill"
    )


@pytest.mark.parametrize("skill_dir", CANDIDATES, ids=lambda p: p.name)
def test_no_pre_adoption_prose(skill_dir: Path):
    """An adopted skill must not read like a proposal."""
    content = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    banned = (
        "Before adoption",
        "before actual SNXX adoption",
        "not created yet",
        "in staging",
        "staging profile",
        "staging module",
    )
    hits = [b for b in banned if b in content]
    assert not hits, f"{skill_dir.name}: pre-adoption prose left in the tree: {hits}"
