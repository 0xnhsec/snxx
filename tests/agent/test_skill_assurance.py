"""Assurance metadata is reported, never used as an install/load gate."""

from pathlib import Path

from agent.skill_assurance import scan_roots, summary
from agent.skill_provider import FilesystemSkillProvider


def _write(root: Path, rel: str, frontmatter: str) -> None:
    path = root / rel / "SKILL.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\n{frontmatter}\n---\n\n# Skill\n", encoding="utf-8")


def test_reviewed_skill_needs_reviewer_and_date(tmp_path):
    _write(tmp_path, "security/red-demo", """
name: red-demo
description: Demo red skill.
metadata:
  snxx_assurance:
    status: reviewed
    privileges: [network]
""")

    row = scan_roots([tmp_path])[0]
    assert row.assurance.status == "reviewed"
    assert any("reviewed_by" in error for error in row.errors)
    assert any("reviewed_at" in error for error in row.errors)


def test_reviewed_skill_with_date_is_valid_and_risk_classified(tmp_path):
    _write(tmp_path, "security/red-demo", """
name: red-demo
description: Demo red skill.
metadata:
  snxx:
    tags: [red-team]
  snxx_assurance:
    status: reviewed
    reviewed_by: operator
    reviewed_at: '2026-10-26'
    privileges: [network, local-files]
    detection_expectation: telemetry-expected
    containment: [scope, cleanup]
""")

    row = scan_roots([tmp_path])[0]
    assert row.risk
    assert row.errors == ()
    assert row.assurance.detection_expectation == "telemetry-expected"


def test_unreviewed_and_lab_only_gaps_are_reported(tmp_path):
    _write(tmp_path, "security/red-unreviewed", """
name: red-unreviewed
description: No metadata.
""")
    _write(tmp_path, "security/red-lab", """
name: red-lab
description: Lab only.
metadata:
  snxx_assurance:
    status: lab-only
""")

    rows = scan_roots([tmp_path], risk_only=True)
    counts = summary(rows)
    assert counts["unreviewed"] == 1
    assert counts["lab-only"] == 1
    assert counts["invalid"] == 1
    lab = next(row for row in rows if row.record.name == "red-lab")
    assert any("containment" in error for error in lab.errors)


def test_non_risk_skills_are_filtered_unless_requested(tmp_path):
    _write(tmp_path, "creative/demo", """
name: demo
description: A writing skill.
""")
    _write(tmp_path, "security/red-demo", """
name: red-demo
description: A red skill.
""")

    assert [row.record.name for row in scan_roots([tmp_path], risk_only=True)] == ["red-demo"]
    assert [row.record.name for row in scan_roots([tmp_path])] == ["demo", "red-demo"]


def test_provider_lists_records_without_the_tool_registry(tmp_path):
    _write(tmp_path, "security/red-demo", """
name: red-demo
description: Demo.
""")

    records = FilesystemSkillProvider([tmp_path]).list_skills()
    assert records[0].name == "red-demo"
    assert records[0].category == "security"
    assert records[0].relative_path == "security/red-demo/SKILL.md"
