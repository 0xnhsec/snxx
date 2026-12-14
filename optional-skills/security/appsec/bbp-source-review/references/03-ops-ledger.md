# Optional Ops Handoff

`bbp-ops-flow` is the stateful companion: it stores engagement, scope, assets,
intents, facts, findings, evidence, and traffic in SQLite. This skill can be used alone;
the ledger only makes a multi-session flow auditable.

## Suggested mapping

```text
engagement        = program + authorization + scope
asset             = repo/tag/build/submodule
intent            = one bounded question or experiment
fact              = an observed, source-backed statement
finding           = a candidate with class/severity/status
evidence          = Git JSON, command log, HTTP capture, file hash
traffic           = request/response bound to a finding
```

## Commands

```bash
# one database per engagement
python "$SKILL_DIR/scripts/ops_ledger.py" --db "$CASE/ops.db" init \
  --name "<case>" --program "<program>" --authorization "<ref>" \
  --scope "github.com/org/repo" --out-of-scope "third-party hosts"

python "$SKILL_DIR/scripts/ops_ledger.py" --db "$CASE/ops.db" asset add \
  --type repo --value "org/repo" --source "git remote"

python "$SKILL_DIR/scripts/ops_ledger.py" --db "$CASE/ops.db" finding add \
  --title "<title>" --class "<class>" --severity high \
  --affected "<tag-range>" --fixed-in "<tag-or-none>"

python "$SKILL_DIR/scripts/ops_ledger.py" --db "$CASE/ops.db" evidence add \
  --finding 1 --kind git --file "$CASE/evidence/git-finding.json" \
  --commit "<sha>" --note "blame/log/tag content"

# confirmed is refused until evidence exists
python "$SKILL_DIR/scripts/ops_ledger.py" --db "$CASE/ops.db" finding status 1 confirmed
python "$SKILL_DIR/scripts/ops_ledger.py" --db "$CASE/ops.db" report --out "$CASE/report.md"
```

The script is local and read/write only to the chosen SQLite file and the files it is
given. It does not contact a target.
