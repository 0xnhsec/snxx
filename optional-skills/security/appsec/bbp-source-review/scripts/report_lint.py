#!/usr/bin/env python3
"""Lint a security write-up for filler and unsupported claims.

This is a report gate, not a prose beautifier. It fails when the draft contains
phrases that hide a missing fact, emoji/score theater in the deliverable, a finding
with no evidence pointer, a hedged status, or no limitations section. It does not
judge style beyond those verifiable properties.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

BANNED = (
    "it is important to note", "it should be noted", "in conclusion", "to summarize",
    "delve", "leverage", "utilize", "in order to", "due to the fact that",
    "a wide range of", "ever-evolving", "landscape", "realm", "testament",
    "best-in-class", "cutting-edge", "best report", "publishable as-is",
    "sufficient for scoring", "reads as a", "could potentially", "may allow an attacker",
    "seamless", "robust", "comprehensive", "powerful", "clearly", "obviously",
    "simply", "trivial", "easy to", "notable", "significant", "foster", "unlock",
)
STATUS_HEDGE = re.compile(r"status:.*\b(probably|maybe|likely|possibly)\b", re.IGNORECASE)
FINDING_HEAD = re.compile(r"^#{2,4}\s+(?:F-\d+|Finding\b)", re.IGNORECASE)
EVIDENCE = re.compile(r"(?:\bE\d+\b|sha256|git show|chain=)", re.IGNORECASE)
EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")


def lint(text: str) -> list[str]:
    problems: list[str] = []
    lines = text.splitlines()
    for number, line in enumerate(lines, 1):
        lower = line.lower()
        for phrase in BANNED:
            if phrase in lower:
                problems.append(f"line {number}: filler/unsupported phrase {phrase!r}")
                break
        if STATUS_HEDGE.search(line):
            problems.append(f"line {number}: hedged status; use hypothesis/proven/dormant/retracted/duplicate")
        if EMOJI.search(line):
            problems.append(f"line {number}: emoji/score theater in report body")

    if not any(re.match(r"^##\s+Limitations\b", line, re.IGNORECASE) for line in lines):
        problems.append("missing '## Limitations' section")

    findings: list[tuple[int, list[str]]] = []
    for index, line in enumerate(lines):
        if FINDING_HEAD.match(line):
            block: list[str] = []
            for candidate in lines[index + 1:]:
                if re.match(r"^#{2,3}\s", candidate):
                    break
                block.append(candidate)
            findings.append((index + 1, block))
    for number, block in findings:
        if not EVIDENCE.search("\n".join(block)):
            problems.append(f"finding at line {number}: no evidence pointer (E-ID, sha256, git show, chain=)")
    return problems


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--strict", action="store_true", help="exit non-zero on any finding (default)")
    args = parser.parse_args(argv)
    text = args.report.read_text(encoding="utf-8-sig")
    problems = lint(text)
    for problem in problems:
        print(problem)
    if problems:
        print(f"{len(problems)} report-gate finding(s); do not send this draft.")
        return 1
    print("report gate ok")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
