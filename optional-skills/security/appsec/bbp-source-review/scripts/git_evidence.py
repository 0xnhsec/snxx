#!/usr/bin/env python3
"""Collect read-only Git evidence for a source-code finding.

Never mutates the repository, never fetches, and never runs a hook. The output is
JSON so a report can cite exact commit/blob hashes and raw command output instead
of a prose claim like "the fix is in the release tag".
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterable

MAX_OUTPUT = 200_000
_CREDENTIAL_RE = re.compile(r"(https?://)([^/@\s]+)@")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _clean_remote(value: str) -> str:
    return _CREDENTIAL_RE.sub(r"\1***@", value.strip())


def _run(repo: Path, args: Iterable[str], timeout: int = 30) -> dict[str, Any]:
    argv = ["git", "-C", str(repo), *[str(arg) for arg in args]]
    try:
        result = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {
            "argv": argv,
            "returncode": 127,
            "stdout": "",
            "stderr": str(exc),
            "stdout_sha256": _sha256(b""),
        }
    stdout = result.stdout or ""
    stderr = result.stderr or ""
    return {
        "argv": argv,
        "returncode": result.returncode,
        "stdout": stdout[-MAX_OUTPUT:],
        "stderr": stderr[-20_000:],
        "stdout_sha256": _sha256(stdout.encode("utf-8")),
    }


def _rev(repo: Path, rev: str) -> str | None:
    result = _run(repo, ["rev-parse", "--verify", f"{rev}^{{commit}}"])
    return result["stdout"].strip() if result["returncode"] == 0 and result["stdout"].strip() else None


def _show(repo: Path, commit: str, path: str) -> str | None:
    result = _run(repo, ["show", f"{commit}:{path}"])
    return result["stdout"] if result["returncode"] == 0 else None


def _blob(repo: Path, commit: str, path: str) -> str | None:
    result = _run(repo, ["rev-parse", f"{commit}:{path}"])
    return result["stdout"].strip() if result["returncode"] == 0 else None


def _excerpt(text: str, line: int | None, radius: int = 8) -> str:
    rows = text.splitlines()
    if line is None:
        return "\n".join(rows[: min(len(rows), radius * 2 + 1)])
    start = max(0, line - radius - 1)
    end = min(len(rows), line + radius)
    return "\n".join(f"{index + 1:>6}  {rows[index]}" for index in range(start, end))


def _file_evidence(repo: Path, commit: str, path: str, line: int | None) -> dict[str, Any] | None:
    content = _show(repo, commit, path)
    if content is None:
        return None
    data = content.encode("utf-8")
    return {
        "path": path,
        "blob": _blob(repo, commit, path),
        "sha256": _sha256(data),
        "bytes": len(data),
        "line_count": len(content.splitlines()),
        "line": line,
        "excerpt": _excerpt(content, line),
    }


def _tags(repo: Path, commit: str) -> dict[str, Any]:
    result = _run(repo, ["tag", "--contains", commit, "--sort=version:refname"])
    return {
        "command": result,
        "tags": [line.strip() for line in result["stdout"].splitlines() if line.strip()],
    }


def _fix_diff(repo: Path, fix_commit: str, path: str) -> dict[str, Any]:
    parent = _rev(repo, f"{fix_commit}^")
    result = _run(repo, ["diff", f"{parent}..{fix_commit}", "--", path]) if parent else _run(repo, ["diff", f"{fix_commit}^", "--", path])
    return {
        "commit": fix_commit,
        "parent": parent,
        "diff": result,
        "before_sha256": _sha256((_show(repo, parent, path) or "").encode("utf-8")) if parent else None,
        "after_sha256": _sha256((_show(repo, fix_commit, path) or "").encode("utf-8")),
    }


def collect(
    repo: Path,
    commit: str = "HEAD",
    path: str | None = None,
    line: int | None = None,
    tags: Iterable[str] = (),
    fix_commit: str | None = None,
) -> dict[str, Any]:
    repo = repo.expanduser().resolve()
    if not (repo / ".git").exists() and not (repo / ".git").is_file():
        raise ValueError(f"not a git checkout: {repo}")
    if path:
        rel = Path(path)
        if rel.is_absolute() or ".." in rel.parts:
            raise ValueError("path must be relative to the repository and must not contain '..'")
        path = rel.as_posix()
    if line is not None and line < 1:
        raise ValueError("line must be >= 1")

    full = _rev(repo, commit)
    if not full:
        raise ValueError(f"unknown revision: {commit}")
    head = _run(repo, ["rev-parse", "HEAD"])
    branch = _run(repo, ["branch", "--show-current"])
    status = _run(repo, ["status", "--porcelain"])
    describe = _run(repo, ["describe", "--tags", "--always", "--dirty"])
    subject = _run(repo, ["show", "-s", "--format=%s%n%an%n%aI", full])
    remote = _run(repo, ["remote", "get-url", "origin"])
    commit_tags = _tags(repo, full)

    payload: dict[str, Any] = {
        "schema": 1,
        "generated_at": datetime.now(UTC).isoformat(),
        "repo": {
            "root": str(repo),
            "remote": _clean_remote(remote["stdout"]) if remote["returncode"] == 0 else "",
            "head": head["stdout"].strip() if head["returncode"] == 0 else "",
            "branch": branch["stdout"].strip() if branch["returncode"] == 0 else "",
            "commit": full,
            "requested_commit": commit,
            "describe": describe["stdout"].strip() if describe["returncode"] == 0 else "",
            "subject": subject["stdout"].strip() if subject["returncode"] == 0 else "",
            "dirty": bool(status["stdout"].strip()) if status["returncode"] == 0 else None,
        },
        "commands": {
            "head": head,
            "branch": branch,
            "status": status,
            "describe": describe,
            "tag_contains": commit_tags["command"],
        },
        "tags_containing": commit_tags["tags"],
        "file": None,
        "blame": None,
        "history": None,
        "explicit_tags": {},
        "fix": None,
        "warnings": [],
    }
    if path:
        file_evidence = _file_evidence(repo, full, path, line)
        if file_evidence is None:
            payload["warnings"].append(f"path does not exist at {full}: {path}")
        else:
            payload["file"] = file_evidence
        if line is not None:
            payload["blame"] = _run(repo, ["blame", "-L", f"{line},{line}", "--", path])
        payload["history"] = _run(repo, ["log", "--follow", "--format=%H%x09%aI%x09%an%x09%s", "--", path])
    for tag in tags:
        tag = tag.strip()
        if not tag:
            continue
        tag_commit = _rev(repo, tag)
        tag_content = _show(repo, tag, path) if path and tag_commit else None
        payload["explicit_tags"][tag] = {
            "commit": tag_commit,
            "contains_requested": bool(tag_commit and _run(repo, ["merge-base", "--is-ancestor", full, tag_commit])["returncode"] == 0),
            "file_sha256": _sha256(tag_content.encode("utf-8")) if tag_content is not None else None,
        }
    if fix_commit and path:
        fixed = _rev(repo, fix_commit)
        if not fixed:
            payload["warnings"].append(f"unknown fix commit: {fix_commit}")
        else:
            payload["fix"] = _fix_diff(repo, fixed, path)
    return payload


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo", default=".", help="git checkout (default: current directory)")
    parser.add_argument("--commit", default="HEAD", help="revision to audit (default: HEAD)")
    parser.add_argument("--path", help="repository-relative file path")
    parser.add_argument("--line", type=int, help="line number for blame/excerpt")
    parser.add_argument("--tag", action="append", default=[], help="tag to compare; repeatable")
    parser.add_argument("--fix-commit", help="commit that claims to fix the finding")
    parser.add_argument("--out", help="write JSON here instead of stdout")
    args = parser.parse_args(argv)

    try:
        payload = collect(
            Path(args.repo),
            commit=args.commit,
            path=args.path,
            line=args.line,
            tags=args.tag,
            fix_commit=args.fix_commit,
        )
    except ValueError as exc:
        print(f"git-evidence: {exc}", file=sys.stderr)
        return 2

    rendered = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    if args.out:
        out = Path(args.out).expanduser()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(rendered, encoding="utf-8")
        print(f"wrote {out}", file=sys.stderr)
    else:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
