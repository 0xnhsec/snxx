---
title: "Bbp Ops Flow — Phase-gated BBP engagement state and skill routing"
sidebar_label: "Bbp Ops Flow"
description: "Phase-gated BBP engagement state and skill routing"
---

{/* This page is auto-generated from the skill's SKILL.md by website/scripts/generate-skill-docs.py. Edit the source SKILL.md, not this page. */}

# Bbp Ops Flow

Phase-gated BBP engagement state and skill routing.

## Skill metadata

| | |
|---|---|
| Source | Optional — install with `snxx skills install official/security/bbp-ops-flow` |
| Path | `optional-skills/security/appsec/bbp-ops-flow` |
| Version | `0.1.0` |
| Author | 0xnhsec (RedWolf), Snxx Agent |
| License | MIT |
| Platforms | linux, macos, windows |

## Reference: full SKILL.md

:::info
The following is the complete skill definition that SNXX loads when this skill is triggered. This is what the agent sees as instructions when the skill is active.
:::

# BBP Ops Flow

A small ARTEX-style flow for SNXX without a second Go/Postgres/Next.js platform:
engagement → scope → assets → intents → facts → findings → evidence → report.

The state is one SQLite ledger per engagement. SNXX remains the agent; `delegate_task`
is the worker pool; the TUI/CLI is the operator surface. No background server is
required.

## When to Use

Use when a BBP/SRC engagement spans more than one turn or more than one hypothesis:

- multiple assets or repositories;
- a serial chain (recon → fact → finding → report);
- several workers that must not repeat each other;
- a report that needs evidence, versions, and cleanup;
- a handoff between sessions.

For a single code-review question with no state, use `bbp-source-review` directly.
For a black-box web test, use `web-pentest`.

## Prerequisites

- An authorized program and a scope record; otherwise stop at `red-opsec`.
- A case directory outside the target repository.
- `scripts/ops_ledger.py` from this skill.
- The existing SNXX terminal/browser tools and, optionally, `delegate_task`.
- For source findings, `bbp-source-review` and its `git_evidence.py`.
- Optional traffic: a HAR export or a local capture proxy. Do not expose a proxy to the
  internet.

Docker is not the missing piece: SNXX already has `snxx-agent:local`. An ops run only
needs a mounted case directory (and optional proxy container), not a second backend:

```bash
docker run -it --rm \
  -v "$HOME/.snxx:/opt/data" \
  -v "$CASE:/case" \
  snxx-agent:local
```

The installed skill and its scripts live under `/opt/data/skills/security/appsec/bbp-ops-flow/`;
the case stays under `/case`. Postgres/Next.js are not required for this flow.

## How to Run

Set `SKILL_DIR` to the `skill_dir` returned by `skill_view('bbp-ops-flow')`; do not assume
the agent's current working directory is the skill directory.


```bash
CASE="$HOME/bbp/cases/acme"
mkdir -p "$CASE/evidence"

python "$SKILL_DIR/scripts/ops_ledger.py" --db "$CASE/ops.db" init \
  --name "acme-q4" --program "HackerOne" --authorization "SOW-42" \
  --scope "github.com/acme/api" --out-of-scope "third-party-saas" \
  --dir "$CASE" --phase intake --roe "$CASE/roe.md"

python "$SKILL_DIR/scripts/ops_ledger.py" --db "$CASE/ops.db" asset add \
  --type repo --value "acme/api" --source "program scope"

python "$SKILL_DIR/scripts/ops_ledger.py" --db "$CASE/ops.db" intent add \
  --title "audit auth middleware" --goal "find a boundary crossing"

python "$SKILL_DIR/scripts/ops_ledger.py" --db "$CASE/ops.db" finding add \
  --title "tenant check skipped on export" --class "authorization" \
  --severity high --affected "v1.8-v1.9" --fixed-in "v2.0"
```

Then attach evidence and generate the report:

```bash
python "$SKILL_DIR/scripts/ops_ledger.py" --db "$CASE/ops.db" evidence add \
  --finding 1 --kind git --file "$CASE/evidence/git-finding.json" \
  --commit "<sha>" --note "git history gate"

python "$SKILL_DIR/scripts/ops_ledger.py" --db "$CASE/ops.db" finding status 1 confirmed
python "$SKILL_DIR/scripts/ops_ledger.py" --db "$CASE/ops.db" report --out "$CASE/report.md"
```

## Quick Reference

| Step | Command |
|---|---|
| Create engagement + phase context | `ops_ledger.py init ... --dir <case> --phase <phase>` |
| Add phase context to an existing case | `ops_ledger.py context --dir <case> ...` |
| Change phase | `ops_ledger.py phase <phase> --dir <case>` |
| Add scope | `ops_ledger.py scope add --kind in|out <value>` |
| Add asset | `ops_ledger.py asset add --type repo --value ...` |
| Add intent | `ops_ledger.py intent add --title ... --goal ... --assigned-worker ... --depends-on ...` |
| Record fact | `ops_ledger.py fact add --statement ...` |
| Verify evidence chain | `ops_ledger.py evidence verify --finding <id>` |
| Add finding | `ops_ledger.py finding add --title ... --severity ...` |
| Add evidence | `ops_ledger.py evidence add --finding ... --kind git|http|file|command` |
| Import HAR | `ops_ledger.py traffic import-har --finding ... --file ...` |
| Release gate | `ops_ledger.py finding status <id> confirmed` (requires evidence) |
| Report | `ops_ledger.py report --out report.md` |

## Phase router (mandatory)

`init --dir <case>` (or `context --dir <case>` for a case that already exists) writes
`<case>/AGENTS.md` from
[`templates/engagement-AGENTS.md`](https://github.com/0xnhsec/snxx/blob/main/optional-skills/security/appsec/bbp-ops-flow/templates/engagement-AGENTS.md). Because the context
loader reads `AGENTS.md` from the session cwd, that file is the phase authority: it names
the current phase, the allowed actions, the skill priority order, and the overlap rules.
**Read it before loading a security skill; do not infer the phase from the last message.**

| Phase | Primary skill | Secondary | Forbidden |
|---|---|---|---|
| `intake` | `red-opsec` | `bbp-ops-flow` | any target request |
| `recon` | `web-pentest` (live) / `red-web` (source) | `external-attack-surface-recon` | exploitation |
| `enumeration` | `web-pentest` / `red-web` / `red-offensive` / `red-reverse` by target type | `bbp-ops-flow` | PoC against unvalidated candidates |
| `validation` | the same skill that found the candidate | `bbp-source-review` only for Git/version proof | new asset discovery |
| `reporting` | `bbp-source-review` (source) / `bbp-ops-flow` report | `red-opsec` closeout | new active requests |
| `closed` | none | re-test scripts | any active request |

The first matching skill wins. A second overlapping skill is loaded only to confirm a
mechanism, never to re-decide which skill owns the task. If the requested action belongs
to another phase, stop and ask for the transition.

**Non-interactive sessions.** The context file is loaded from the session cwd, so a
gateway/TUI session must bind the engagement root as its cwd/project, and a cron job must
set `workdir` to the engagement root. A messaging session with no bound cwd runs in the
gateway's directory and will not see the engagement phase; fix the binding instead of
asking the model to guess.

## Procedure

### P0 — Scope and authorization

Create the engagement only after the program name, authorization reference, scope, and
out-of-scope list are recorded. The ledger is not a substitute for a RoE. Pass `--dir` so
the generated `AGENTS.md` carries the same scope into every later session; if the two
disagree, stop and fix the ledger first.

### P1 — Assets

Add repos, tags, hosts, endpoints, accounts, and build identifiers. Keep the asset graph
flat for now; the value is deduplication and a stable ID, not a graph database.

### P2 — Intents

An intent is one bounded experiment with one expected observation. The primary agent
acts as planner; workers are `delegate_task` children with one intent each. Assign a
worker identity with `--assigned-worker` and order dependent work with `--depends-on`;
the ledger is the deconfliction surface, so workers do not repeat an intent another
worker owns. Do not give a worker the whole engagement.

### P3 — Facts and findings

A fact is an observed, source-backed statement. A finding is a candidate with a class,
severity, affected range, and status. Never write a finding directly from a model claim;
attach evidence first.

### P4 — Evidence

Attach Git JSON, command output, HTTP/HAR, file hashes, or a source path. The ledger
stores hashes and references, not large secrets. Each new evidence row links to the
previous row's chain hash; `evidence verify` and `report` refuse a broken chain. For
source targets, run
`bbp-source-review` and attach its JSON. For HTTP, import a scoped HAR.

### P5 — Report

`report` emits Markdown. Review it against `bbp-source-review/references/02-report-gate.md`.
A finding with no evidence remains `proposed`; a `confirmed` transition is refused.

### P6 — Retest and close

Record the retest result as a new fact/evidence row. A fixed build moves the finding to
`retracted` or `submitted`; do not delete history. Move the phase to `reporting` while
writing, then `closed` only after the report, hashes, and cleanup are recorded.

## Pitfalls

- **Scope is not a target list only.** It includes program rules, exclusions, rate limits,
  account handling, and disclosure timing.
- **Planner is not a worker.** Do not let the planner also execute every experiment; it
  creates intents and reads the ledger.
- **Worker output is not evidence.** A worker's prose must be backed by a command,
  response, file hash, or Git object.
- **A HAR is not automatically in scope.** Filter the hosts against `scope --kind in`
  before importing.
- **No evidence, no confirmed.** The ledger enforces this at the transition.
- **Do not turn a source hypothesis into a release claim.** Hand off to
  `bbp-source-review` for version/history evidence.
- **Do not grow a web platform prematurely.** SQLite + CLI is enough for one operator;
  Postgres/Next.js are separate deployment decisions.

## Verification

- `ops_ledger.py status` shows scope/assets/intents/facts/findings/evidence counts.
- `<case>/AGENTS.md` exists, names the current phase, and its scope matches the ledger.
- `ops_ledger.py phase <phase> --dir <case>` updates exactly one phase line.
- Every `confirmed` finding has at least one evidence row.
- Every source finding has a Git evidence JSON with a pinned commit and tag content.
- Report contains scope, affected versions, evidence, and limitations.
- No file outside the case directory and database is modified.

## References

- [00-flow.md](https://github.com/0xnhsec/snxx/blob/main/optional-skills/security/appsec/bbp-ops-flow/references/00-flow.md) — planner/worker lifecycle and status model.
- [01-evidence.md](https://github.com/0xnhsec/snxx/blob/main/optional-skills/security/appsec/bbp-ops-flow/references/01-evidence.md) — Git/HAR evidence handoff and report gate.
