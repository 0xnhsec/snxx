"""Read-only skill provider seam.

The existing skills tool owns interactive loading (caching, disabled state, plugin
namespaces, security warnings). This provider is the small, dependency-light read
surface used by auditing features: enumerate ``SKILL.md`` records and read them
without importing the tool registry. Keeping it here lets the assurance scanner
and future consumers share one parser instead of each walking the tree.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping, Protocol

from agent.skill_utils import iter_skill_index_files, parse_frontmatter


@dataclass(frozen=True)
class SkillRecord:
    """One discovered skill, before any enable/disable or platform filtering."""

    name: str
    description: str
    path: Path
    root: Path
    category: str
    frontmatter: Mapping[str, Any] = field(default_factory=dict)

    @property
    def skill_dir(self) -> Path:
        return self.path.parent

    @property
    def relative_path(self) -> str:
        try:
            return self.path.relative_to(self.root).as_posix()
        except ValueError:
            return self.path.name

    def read_text(self) -> str:
        return self.path.read_text(encoding="utf-8-sig", errors="replace")


class SkillProvider(Protocol):
    """Minimal read-only provider an audit can depend on."""

    def list_skills(self) -> list[SkillRecord]: ...


class FilesystemSkillProvider:
    """Walk filesystem roots for ``SKILL.md`` files.

    Roots are explicit so a caller can audit the active profile, a checkout's
    ``optional-skills`` tree, or a test fixture without touching global state.
    """

    def __init__(self, roots: Iterable[Path] | None = None):
        self.roots = tuple(Path(root) for root in (roots or ()))

    def list_skills(self) -> list[SkillRecord]:
        records: list[SkillRecord] = []
        seen: set[Path] = set()
        for root in self.roots:
            if not root.is_dir():
                continue
            for path in iter_skill_index_files(root, "SKILL.md"):
                resolved = path.resolve()
                if resolved in seen:
                    continue
                seen.add(resolved)
                try:
                    frontmatter, _body = parse_frontmatter(path.read_text(encoding="utf-8-sig", errors="replace"))
                except OSError:
                    continue
                rel_parent = path.parent.relative_to(root)
                category = "/".join(rel_parent.parts[:-1]) if len(rel_parent.parts) > 1 else ""
                records.append(SkillRecord(
                    name=str(frontmatter.get("name") or path.parent.name),
                    description=str(frontmatter.get("description") or ""),
                    path=path,
                    root=root,
                    category=category,
                    frontmatter=frontmatter,
                ))
        return sorted(records, key=lambda record: (record.category, record.name, str(record.path)))


__all__ = ["FilesystemSkillProvider", "SkillProvider", "SkillRecord"]
