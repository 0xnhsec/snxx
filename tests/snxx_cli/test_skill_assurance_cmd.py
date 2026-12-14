"""`snxx skills assurance` renders a matrix and strict mode is opt-in."""

import json

from snxx_cli import skill_assurance


def _write(root, rel, extra=""):
    path = root / rel / "SKILL.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "---\nname: " + rel.rsplit("/", 1)[-1] + "\ndescription: Demo.\n" + extra + "---\n\n# Demo\n",
        encoding="utf-8",
    )


def test_matrix_prints_status_and_metadata(tmp_path, capsys):
    _write(tmp_path, "security/red-good", """
metadata:
  snxx_assurance:
    status: reviewed
    reviewed_by: operator
    reviewed_at: '2026-10-26'
    privileges: [network]
    detection_expectation: telemetry-expected
    containment: [scope]
""")

    assert skill_assurance.run(roots=[str(tmp_path)]) is True
    out = capsys.readouterr().out
    assert "red-good" in out
    assert "reviewed" in out
    assert "telemetry-expected" in out
    assert "1 reviewed" in out


def test_strict_mode_fails_on_unreviewed_risk_skill(tmp_path, capsys):
    _write(tmp_path, "security/red-unknown")

    assert skill_assurance.run(roots=[str(tmp_path)], strict=True) is False
    assert "unreviewed" in capsys.readouterr().out


def test_json_mode_is_scriptable(tmp_path, capsys):
    _write(tmp_path, "security/red-unknown")

    assert skill_assurance.run(roots=[str(tmp_path)], as_json=True) is True
    rows = json.loads(capsys.readouterr().out)
    assert rows[0]["name"] == "red-unknown"
    assert rows[0]["status"] == "unreviewed"
    assert rows[0]["risk"] is True


def test_name_filter_selects_one_skill(tmp_path, capsys):
    _write(tmp_path, "security/red-a")
    _write(tmp_path, "security/red-b")

    skill_assurance.run("red-b", roots=[str(tmp_path)])
    out = capsys.readouterr().out
    assert "red-b" in out
    assert "red-a" not in out


def test_all_includes_non_risk_skills(tmp_path, capsys):
    _write(tmp_path, "creative/writing")

    skill_assurance.run(roots=[str(tmp_path)], include_all=True)
    assert "writing" in capsys.readouterr().out
