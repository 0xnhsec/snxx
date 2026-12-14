"""Behaviour contract for the adopted `red-forensics` module (optional-skills/security).

Same rules SNXX enforces on `skills/` + `optional-skills/`
(`tests/skills/test_authoring_standards.py`), applied to the staging modules so a
module is adoption-ready before it is copied into the tree. Stdlib + pytest only,
no network, no SNXX writes.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import pytest
import snxx_yaml as yaml

SNXX_REPO = Path(os.environ.get("SNXX_REPO", str(Path(__file__).resolve().parents[2])))
STAGING = SNXX_REPO / "optional-skills/security/forensics/red-forensics"
MODULE_PATH = "optional-skills/security/forensics/red-forensics"

MARKETING = re.compile(
    r"\b(powerful|comprehensive|seamless|revolutionary|cutting-edge|state-of-the-art)\b",
    re.IGNORECASE,
)
MACHINE_LOCAL = re.compile(r"/home/(?!runner\b)[a-z0-9_-]+/|[A-Z]:\\+Users\\+(?!<)")
SHELL_FENCE_OPEN = re.compile(r"^\s*(`{3,}|~{3,})\s*(bash|sh|shell|zsh|console)\b", re.IGNORECASE)
CONTINUATION_THEN_COMMENT = re.compile(r"\\\s+#")
NATIVE_TOOL = re.compile(
    r"`(terminal|web_extract|read_file|patch|search_files|write_file|browser_navigate|delegate_task|vision_analyze)`"
)
REQUIRED_FIELDS = ("name", "description", "version", "author", "license", "platforms")
DESC_LIMIT = 60
SIZE_LIMIT = 100_000
# SNXX reads the skill index description truncated to this window
INDEX_DESC_LIMIT = 60


def module_path(name: str) -> Path:
    """The adopted module directory (the tree it is tested from)."""
    return SNXX_REPO / MODULE_PATH


def frontmatter(path: Path) -> tuple[dict, str]:
    content = path.read_text(encoding="utf-8")
    assert content.startswith("---\n"), f"{path}: SKILL.md must start with ---"
    m = re.search(r"\n---\s*\n", content[3:])
    assert m, f"{path}: unclosed frontmatter"
    fm = yaml.safe_load(content[3:m.start() + 3])
    assert isinstance(fm, dict), f"{path}: frontmatter must be a YAML mapping"
    return fm, content


def installed_skill_names() -> set[str]:
    """Skill names SNXX would know: the installed tree plus the staged modules."""
    names = set()
    for tree in ("skills", "optional-skills"):
        for p in (SNXX_REPO / tree).rglob("SKILL.md"):
            names.add(p.parent.name)
    for p in STAGING.glob("*/SKILL.md"):
        names.add(p.parent.name)
    return names


def shell_fence_lines(content: str):
    fence = None
    for i, line in enumerate(content.splitlines(), 1):
        if fence is None:
            m = SHELL_FENCE_OPEN.match(line)
            if m:
                fence = m.group(1)
            continue
        if line.strip().startswith(fence):
            fence = None
            continue
        yield i, line


# ── the checks ────────────────────────────────────────────────────────────


def test_required_frontmatter_fields():
    fm, _ = frontmatter(module_path("red-forensics") / "SKILL.md")
    missing = [f for f in REQUIRED_FIELDS if f not in fm]
    assert not missing, f"missing frontmatter fields: {missing}"


def test_name_matches_directory():
    fm, _ = frontmatter(module_path("red-forensics") / "SKILL.md")
    assert fm.get("name") == "red-forensics"


def test_description_hardline():
    fm, _ = frontmatter(module_path("red-forensics") / "SKILL.md")
    desc = str(fm.get("description") or "")
    assert len(desc) <= DESC_LIMIT, f"description {len(desc)} chars (hardline {DESC_LIMIT})"
    assert desc.rstrip().endswith("."), "description must end with a period"
    assert not MARKETING.search(desc), f"marketing word: {MARKETING.search(desc).group(0)!r}"


def test_description_fits_the_index_window():
    """The index truncates the description; nothing important may live past the cut."""
    fm, _ = frontmatter(module_path("red-forensics") / "SKILL.md")
    desc = str(fm.get("description") or "")
    assert len(desc) <= INDEX_DESC_LIMIT


def test_tags_present():
    fm, _ = frontmatter(module_path("red-forensics") / "SKILL.md")
    snxx = (fm.get("metadata") or {}).get("snxx") or {}
    assert snxx.get("tags") or fm.get("tags"), "no tags (metadata.snxx.tags or top-level tags)"


def test_related_skills_resolve():
    fm, _ = frontmatter(module_path("red-forensics") / "SKILL.md")
    snxx = (fm.get("metadata") or {}).get("snxx") or {}
    universe = installed_skill_names()
    dangling = [r for r in (snxx.get("related_skills") or []) if r not in universe]
    assert not dangling, f"dangling related_skills: {dangling}"


def test_no_unread_frontmatter_fields():
    """SNXX reads neither ``triggers`` nor ``toolsets`` — routing must live in the body."""
    fm, _ = frontmatter(module_path("red-forensics") / "SKILL.md")
    for field in ("triggers", "toolsets"):
        assert field not in fm, f"frontmatter field {field!r} is never read by SNXX"


def test_trigger_phrases_survive_in_the_body():
    _, content = frontmatter(module_path("red-forensics") / "SKILL.md")
    assert "Trigger phrases" in content, "trigger phrases must survive in the body"


def test_required_sections_present():
    _, content = frontmatter(module_path("red-forensics") / "SKILL.md")
    for heading in ("## 2. When to use this module", "## 5. Prerequisites", "## 6. Tool mapping"):
        assert heading in content, f"missing section {heading!r}"


def test_native_tool_names_used():
    _, content = frontmatter(module_path("red-forensics") / "SKILL.md")
    found = set(NATIVE_TOOL.findall(content))
    assert found, "no native Snxx tool named in backticks (authoring rule 2)"


def test_no_machine_local_paths():
    _, content = frontmatter(module_path("red-forensics") / "SKILL.md")
    m = MACHINE_LOCAL.search(content)
    assert not m, f"machine-local path {m.group(0)!r}"


def test_size_limit():
    _, content = frontmatter(module_path("red-forensics") / "SKILL.md")
    assert len(content) <= SIZE_LIMIT, f"SKILL.md {len(content)} chars > {SIZE_LIMIT}"


def test_shell_snippets_paste_safe():
    _, content = frontmatter(module_path("red-forensics") / "SKILL.md")
    bad = [
        f"SKILL.md:{i}: {line.strip()}"
        for i, line in shell_fence_lines(content)
        if CONTINUATION_THEN_COMMENT.search(line)
    ]
    assert not bad, "comment after a line-continuation backslash:\n" + "\n".join(bad)


def test_references_exist_and_are_referenced():
    root = module_path("red-forensics")
    _, content = frontmatter(root / "SKILL.md")
    refs = {p.name for p in (root / "references").glob("*.md")}
    assert refs, "no references"
    for ref in sorted(refs):
        assert ref in content, f"reference not mentioned in SKILL.md: {ref}"
    # no link leaves the module
    for m in re.finditer(r"\]\(([^)]+)\)", content):
        target = m.group(1)
        if target.startswith(("http://", "https://", "#", "mailto:")):
            continue
        assert not target.startswith("../"), f"link leaves the module: {target}"
        assert (root / target).exists(), f"broken link: {target}"


def test_module_is_adopted_in_the_snxx_tree():
    """The module ships inside the tree it is tested from."""
    assert (SNXX_REPO / "optional-skills" / "security").exists()
    assert module_path("red-forensics").is_dir()
