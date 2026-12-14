"""``snxx skills assurance`` — risk-skill assurance matrix (metadata, not a gate)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable

from agent.skill_assurance import AssuranceRow, scan_records, scan_roots, summary

def _roots(explicit: Iterable[str] | None) -> list[Path]:
    if explicit:
        return [Path(root).expanduser() for root in explicit]
    from snxx_constants import get_skills_dir

    return [get_skills_dir()]


def _row_payload(row: AssuranceRow) -> dict[str, Any]:
    return {
        "name": row.record.name,
        "category": row.record.category,
        "path": row.record.relative_path,
        "risk": row.risk,
        "status": row.assurance.status,
        "reviewed_by": row.assurance.reviewed_by,
        "reviewed_at": row.assurance.reviewed_at,
        "privileges": list(row.assurance.privileges),
        "detection_expectation": row.assurance.detection_expectation,
        "containment": list(row.assurance.containment),
        "lab_harness": list(row.assurance.lab_harness),
        "evidence": row.assurance.evidence,
        "errors": list(row.errors),
    }


def _cell(value: str, width: int) -> str:
    return value if len(value) <= width else value[: max(1, width - 1)] + "…"


def format_table(rows: list[AssuranceRow]) -> str:
    if not rows:
        return "No skills found in the selected roots."
    headers = ("STATUS", "SKILL", "PRIVILEGES", "DETECTION", "CONTAINMENT")
    body = [
        (
            row.assurance.status,
            row.record.name,
            ", ".join(row.assurance.privileges) or "—",
            row.assurance.detection_expectation or "—",
            ", ".join(row.assurance.containment) or "—",
        )
        for row in rows
    ]
    widths = [max(len(headers[i]), *(len(line[i]) for line in body)) for i in range(len(headers))]
    lines = ["  ".join(_cell(head, widths[i]).ljust(widths[i]) for i, head in enumerate(headers))]
    lines.append("  ".join("-" * width for width in widths))
    lines.extend("  ".join(_cell(value, widths[i]).ljust(widths[i]) for i, value in enumerate(line)) for line in body)
    counts = summary(rows)
    lines.extend([
        "",
        f"{counts['total']} skill(s): {counts['reviewed']} reviewed, "
        f"{counts['lab-only']} lab-only, {counts['unreviewed']} unreviewed, {counts['invalid']} invalid.",
        "Assurance is documentation, not an AV gate: detectable techniques are allowed when the engagement permits them.",
    ])
    for row in rows:
        for error in row.errors:
            lines.append(f"! {row.record.name}: {error}")
    return "\n".join(lines)


def run(
    name: str | None = None,
    *,
    as_json: bool = False,
    strict: bool = False,
    include_all: bool = False,
    roots: Iterable[str] | None = None,
) -> bool:
    """Print the matrix; return False when strict mode finds a gap."""
    rows = scan_roots(_roots(roots), risk_only=not include_all)
    if name:
        rows = [row for row in rows if row.record.name == name or row.record.relative_path == name]
    if as_json:
        print(json.dumps([_row_payload(row) for row in rows], indent=2, sort_keys=True))
    else:
        print(format_table(rows))
    if not strict:
        return True
    return not any(row.errors or row.assurance.status == "unreviewed" for row in rows)


def run_for_records(records, *, as_json: bool = False) -> str:
    """Small helper for tests and future callers that already own a provider."""
    rows = scan_records(records)
    if as_json:
        return json.dumps([_row_payload(row) for row in rows], indent=2, sort_keys=True)
    return format_table(rows)


__all__ = ["format_table", "run", "run_for_records"]
