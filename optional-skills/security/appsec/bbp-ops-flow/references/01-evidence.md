# Evidence Handoff

## Source-code finding

Run `bbp-source-review/scripts/git_evidence.py` against the pinned checkout. Attach its
JSON to the finding:

```bash
python "$SKILL_DIR/scripts/ops_ledger.py" --db "$CASE/ops.db" evidence add \
  --finding 1 --kind git --file "$CASE/evidence/git-finding.json" \
  --commit "<sha>" --note "blame/log/tags/fix"
```

Required JSON fields:

```text
repo.commit, repo.describe, repo.dirty
file.path, file.blob, file.sha256
blame.stdout + stdout_sha256
history.stdout + stdout_sha256
tags_containing[]
explicit_tags.<tag>.file_sha256
fix.diff (if a fix exists)
```

## HTTP evidence

Preferred order:

1. HAR/scoped capture with request and response;
2. a minimal curl transcript with status/headers/body hash;
3. screenshot + operator note only when the first two are impossible.

Import a HAR after filtering hosts against `scope --kind in`:

```bash
python "$SKILL_DIR/scripts/ops_ledger.py" --db "$CASE/ops.db" traffic import-har \
  --finding 1 --file "$CASE/evidence/scoped.har"
```

The ledger stores method/URL/status and SHA-256 of the request/response objects. Keep
the original HAR under `evidence/`; do not put real tokens or PII in the ledger note.

## Command/file evidence

```bash
python "$SKILL_DIR/scripts/ops_ledger.py" --db "$CASE/ops.db" evidence add \
  --finding 1 --kind command --file "$CASE/evidence/run.log" \
  --command "<exact command>" --note "local harness, not remote"
```

`--file` hashes the file. `--command` is a short reproducible command, not a transcript.
Large logs stay on disk; the hash makes them immutable for the report.

## Report gate

Before `finding status <id> confirmed`:

- source finding: Git JSON attached; pinned commit + tag content; negative control;
- HTTP finding: request/response or scoped HAR; baseline/proof roles;
- local harness: label local vs remote in the finding summary;
- untested script: `UNTESTED`, not `FAILED`.

The report is generated with `ops_ledger.py report`; review it against
`bbp-source-review/references/02-report-gate.md`.
