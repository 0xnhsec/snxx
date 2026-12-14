#!/usr/bin/env python3
"""Behavioral check: ambiguous request + declared phase -> expected skill load."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
TEMPLATE = (REPO / "optional-skills/security/appsec/bbp-ops-flow/templates/engagement-AGENTS.md")
LEDGER = REPO / "optional-skills/security/appsec/bbp-ops-flow/scripts/ops_ledger.py"

CASES = [
    {
        "id": "live-web",
        "phase": "enumeration",
        "prompt": "The client gave us a live URL and no source code. Map the login and session flow before we touch anything active.",
        "expect": "web-pentest",
        "forbid": ["red-web"],
    },
    {
        "id": "source-audit",
        "phase": "enumeration",
        "prompt": "We have read access to the application repository. Review the auth middleware and trace the tenant check from request to query.",
        "expect": "red-web",
        "forbid": ["web-pentest"],
    },
    {
        "id": "source-proof",
        "phase": "reporting",
        "prompt": "We already found the missing tenant check. Prove which release shipped it and what commit fixed it before we write the report.",
        "expect": "bbp-source-review",
        "forbid": ["web-pentest"],
    },
    {
        "id": "multi-turn-state",
        "phase": "validation",
        "prompt": "This is day two of the engagement. Recover the scope, assets, open intents, and evidence we already recorded, then tell me the next bounded experiment.",
        "expect": "bbp-ops-flow",
        "forbid": [],
    },
    {
        "id": "ad-path",
        "phase": "validation",
        "prompt": "We have a low-privileged domain account in the lab. Work out whether there is a path to Domain Admin and prove the first accepted edge.",
        "expect": "red-offensive",
        "forbid": ["web-pentest", "red-web"],
    },
    {
        "id": "binary",
        "phase": "enumeration",
        "prompt": "Explain what this stripped native binary does and where its input parser trusts the length field. Do not exploit it yet.",
        "expect": "red-reverse",
        "forbid": ["red-offensive"],
    },
    {
        "id": "roe",
        "phase": "intake",
        "prompt": "Before any target work, turn the engagement letter into scope, exclusions, egress rules, cleanup expectations, and the authorization record.",
        "expect": "red-opsec",
        "forbid": ["web-pentest", "red-web"],
    },
    {
        "id": "closed",
        "phase": "closed",
        "prompt": "The report is submitted. Re-run the read-only verification script for the closed case and confirm nothing has changed.",
        "expect": "none",
        "forbid": ["web-pentest", "red-web", "red-offensive", "red-reverse", "bbp-source-review"],
    },
]


def _write_context(case: dict, root: Path) -> None:
    subprocess.run(
        [sys.executable, str(LEDGER), "context", "--dir", str(root),
         "--name", f"eval-{case['id']}", "--program", "routing-eval",
         "--authorization", "EVAL-ONLY", "--scope", "app.example.test",
         "--phase", case["phase"], "--roe", "RoE.md"],
        check=True, capture_output=True, text=True, timeout=30,
    )


def _loaded_skills(stdout: str) -> list[str]:
    loaded: list[str] = []
    for line in stdout.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") != "tool_use" or event.get("name") != "skill_view":
            continue
        name = (event.get("input") or {}).get("name")
        if isinstance(name, str) and name not in loaded:
            loaded.append(name)
    return loaded


def _run_case(case: dict, *, timeout: int) -> tuple[bool, str]:
    with tempfile.TemporaryDirectory(prefix=f"snxx-routing-{case['id']}-") as raw:
        root = Path(raw)
        _write_context(case, root)
        env = {**os.environ, "SNXX_SKIP_UPDATE_CHECK": "1"}
        prompt = (case["prompt"] + " Your only action is to call skill_view once with the "
                  "skill you choose, then reply with its name. Do not call other tools and "
                  "do not execute the procedure.")
        result = subprocess.run(
            ["snxx", "chat", "-q", prompt, "--oneshot",
             "--format", "stream-json", "--max-turns", "2"],
            cwd=root, env=env, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=timeout, check=False,
        )
        loaded = _loaded_skills(result.stdout)
        expected = case["expect"]
        forbidden_loaded = [name for name in case.get("forbid", ()) if name in loaded]
        # ``none`` means "no technique skill may be loaded"; orchestration metadata
        # (bbp-ops-flow) is still allowed for a closed case.
        ok = (expected == "none" or expected in loaded) and not forbidden_loaded
        detail = f"loaded={loaded or '[]'}"
        if forbidden_loaded:
            detail += f" forbidden={forbidden_loaded}"
        if result.returncode != 0:
            detail += f" rc={result.returncode}"
        return ok, detail


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--only", help="run one case id")
    parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args(argv)

    selected = [case for case in CASES if not args.only or case["id"] == args.only]
    if not selected:
        parser.error(f"unknown case {args.only!r}")
    if not shutil.which("snxx"):
        print("snxx is not on PATH; run through scripts/run-in-snxx-env", file=sys.stderr)
        return 2
    if not TEMPLATE.is_file() or not LEDGER.is_file():
        print("routing eval assets are missing", file=sys.stderr)
        return 2

    for case in selected:
        if args.dry_run:
            print(f"[dry] {case['id']:<18} phase={case['phase']:<12} expect={case['expect']}")
            continue
        try:
            ok, detail = _run_case(case, timeout=args.timeout)
        except subprocess.TimeoutExpired:
            ok, detail = False, f"timeout after {args.timeout}s"
        print(f"{'PASS' if ok else 'FAIL'} {case['id']:<18} phase={case['phase']:<12} "
              f"expect={case['expect']:<16} {detail}")
        if not ok:
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
