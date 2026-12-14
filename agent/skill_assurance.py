"""Skill assurance metadata and risk-focused inventory.

Assurance is documentation, not an AV gate. A red-team skill is allowed to be
detectable; the metadata records what it touches, how it is contained, and
which evidence supports the review. The scanner only reports gaps and
contradictions so an operator can decide what to run.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Iterable, Mapping

from agent.skill_provider import FilesystemSkillProvider, SkillRecord

STATUSES = ("reviewed", "lab-only", "unreviewed")
DETECTION_EXPECTATIONS = ("none", "telemetry-expected", "av-expected", "edr-expected")
RISK_TAGS = frozenset({
    "red-team", "redteam", "offensive", "exploit", "malware", "c2", "pentest",
    "penetration-testing", "adversary-emulation", "edr-evasion",
})


def _text(value: Any) -> str:
    return str(value or "").strip()


def _items(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        raw: Iterable[Any] = value.replace("\n", ",").split(",")
    elif isinstance(value, (list, tuple, set, frozenset)):
        raw = value
    else:
        raw = (value,)
    return tuple(item for part in raw if (item := _text(part)))


def _assurance_metadata(frontmatter: Mapping[str, Any]) -> Mapping[str, Any]:
    metadata = frontmatter.get("metadata")
    if isinstance(metadata, Mapping):
        direct = metadata.get("snxx_assurance")
        if isinstance(direct, Mapping):
            return direct
        snxx = metadata.get("snxx")
        if isinstance(snxx, Mapping) and isinstance(snxx.get("assurance"), Mapping):
            return snxx["assurance"]
    top = frontmatter.get("assurance")
    return top if isinstance(top, Mapping) else {}


def _tags(frontmatter: Mapping[str, Any]) -> tuple[str, ...]:
    metadata = frontmatter.get("metadata")
    snxx = metadata.get("snxx") if isinstance(metadata, Mapping) else None
    raw = snxx.get("tags") if isinstance(snxx, Mapping) else None
    return tuple(tag.lower() for tag in _items(raw or frontmatter.get("tags")))


@dataclass(frozen=True)
class SkillAssurance:
    status: str = "unreviewed"
    reviewed_by: str = ""
    reviewed_at: str = ""
    privileges: tuple[str, ...] = ()
    detection_expectation: str = ""
    containment: tuple[str, ...] = ()
    lab_harness: tuple[str, ...] = ()
    evidence: str = ""

    @property
    def recorded(self) -> bool:
        """True when any assurance metadata exists, even an explicit ``unreviewed``."""
        return bool(
            self.status != "unreviewed"
            or self.reviewed_by
            or self.reviewed_at
            or self.privileges
            or self.detection_expectation
            or self.containment
            or self.lab_harness
            or self.evidence
        )

    @classmethod
    def from_frontmatter(cls, frontmatter: Mapping[str, Any]) -> SkillAssurance:
        raw = _assurance_metadata(frontmatter)
        status = _text(raw.get("status")).lower()
        if status not in STATUSES:
            status = "unreviewed"
        detection = _text(raw.get("detection_expectation")).lower()
        if detection not in DETECTION_EXPECTATIONS:
            detection = ""
        return cls(
            status=status,
            reviewed_by=_text(raw.get("reviewed_by")),
            reviewed_at=_text(raw.get("reviewed_at")),
            privileges=_items(raw.get("privileges")),
            detection_expectation=detection,
            containment=_items(raw.get("containment")),
            lab_harness=_items(raw.get("lab_harness")),
            evidence=_text(raw.get("evidence")),
        )

    def errors(self) -> list[str]:
        errors: list[str] = []
        if self.status == "reviewed":
            if not self.reviewed_by:
                errors.append("reviewed status needs reviewed_by")
            if not self.reviewed_at:
                errors.append("reviewed status needs reviewed_at")
            elif not _valid_date(self.reviewed_at):
                errors.append("reviewed_at must be YYYY-MM-DD")
        if self.status == "lab-only" and not self.containment:
            errors.append("lab-only status needs containment")
        if self.evidence and not (self.evidence.startswith("references/") or "://" in self.evidence):
            errors.append("evidence must be a references/ path or URL")
        return errors


def _valid_date(value: str) -> bool:
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


@dataclass(frozen=True)
class AssuranceRow:
    record: SkillRecord
    assurance: SkillAssurance
    errors: tuple[str, ...] = field(default_factory=tuple)

    @property
    def tags(self) -> tuple[str, ...]:
        return _tags(self.record.frontmatter)

    @property
    def risk(self) -> bool:
        category = self.record.category.lower()
        metadata = self.record.frontmatter.get("metadata")
        redwolf = metadata.get("redwolf") if isinstance(metadata, Mapping) else None
        return bool(
            category.startswith("security")
            or category.startswith("red-team")
            or RISK_TAGS.intersection(self.tags)
            or isinstance(redwolf, Mapping)
        )


def scan_records(records: Iterable[SkillRecord], *, risk_only: bool = False) -> list[AssuranceRow]:
    rows: list[AssuranceRow] = []
    for record in records:
        assurance = SkillAssurance.from_frontmatter(record.frontmatter)
        row = AssuranceRow(
            record=record,
            assurance=assurance,
            errors=tuple(assurance.errors()),
        )
        if risk_only and not row.risk:
            continue
        rows.append(row)
    return sorted(rows, key=lambda row: (row.record.category, row.record.name))


def scan_roots(roots: Iterable[Any], *, risk_only: bool = False) -> list[AssuranceRow]:
    return scan_records(FilesystemSkillProvider(roots).list_skills(), risk_only=risk_only)


def summary(rows: Iterable[AssuranceRow]) -> dict[str, int]:
    counts = {status: 0 for status in STATUSES}
    invalid = 0
    for row in rows:
        counts[row.assurance.status] = counts.get(row.assurance.status, 0) + 1
        if row.errors:
            invalid += 1
    counts["invalid"] = invalid
    counts["total"] = sum(counts[status] for status in STATUSES)
    return counts


__all__ = [
    "DETECTION_EXPECTATIONS",
    "RISK_TAGS",
    "STATUSES",
    "AssuranceRow",
    "SkillAssurance",
    "scan_records",
    "scan_roots",
    "summary",
]
