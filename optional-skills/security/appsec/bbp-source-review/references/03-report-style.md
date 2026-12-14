# Report Style Gate — no filler

A report is a chain of claims and evidence. If a sentence cannot survive the question
"which command, which file, which hash, which timestamp?", it does not belong in the
deliverable. This document applies to source findings, pentest write-ups, and benchmark
reports produced by Snxx.

## Structure

1. **Finding first.** Heading names the defect and the exact location.
2. **Status.** One of `hypothesis`, `proven`, `dormant`, `retracted`, `duplicate`,
   `submitted`. No "probably", "maybe" or "likely" in a status line.
3. **Evidence pointer.** Every finding has at least one `E-ID`, `sha256`, `git show`,
   or evidence-chain hash. A claim without a pointer is a lead.
4. **Boundary + precondition.** Name what was crossed and what made it reachable.
5. **Reproduction.** Exact commands, exact host/lab, exact expected result.
6. **Impact from observed behavior.** Say what was read/changed/executed, not what an
   attacker "could potentially" do.
7. **Limitations before remediation.** Untested means `UNTESTED`, not `FAILED`.
8. **Evidence index.** IDs, kind, path/commit, SHA-256.

## Language contract

Write:

- "present in tag `v1.2.3`, file hash `sha256:...`".
- "with one authenticated request, `/api/items?id=2` returned another tenant's record".
- "`git show <fix>:<path>` changes the check from X to Y."
- "local harness: observed; external host: not tested."

Never write:

- "It is important to note...", "It should be noted...", "In conclusion..."
- "robust", "seamless", "comprehensive", "powerful", "cutting-edge", "best-in-class"
- "could potentially", "may allow an attacker to", "significant impact"
- "best report in the set", "publishable as-is", "sufficient for scoring"
- emoji, medal tables, or hype in the report body. Scoring belongs in a separate
  assessment document, not in the finding.

## Run the gate

```bash
python "$SKILL_DIR/scripts/report_lint.py" report.md
```

The linter checks the mechanical parts: banned filler, hedged statuses, evidence
pointers per finding, limitations section, and emoji/score theater. It cannot judge
technical correctness; the report gate in `02-report-gate.md` does that.
