---
title: "Bbp Source Review — Prove source-code bounty findings with Git evidence"
sidebar_label: "Bbp Source Review"
description: "Prove source-code bounty findings with Git evidence"
---

{/* This page is auto-generated from the skill's SKILL.md by website/scripts/generate-skill-docs.py. Edit the source SKILL.md, not this page. */}

# Bbp Source Review

Prove source-code bounty findings with Git evidence.

## Skill metadata

| | |
|---|---|
| Source | Optional — install with `snxx skills install official/security/bbp-source-review` |
| Path | `optional-skills/security/appsec/bbp-source-review` |
| Version | `0.1.0` |
| Author | 0xnhsec (RedWolf), Snxx Agent |
| License | MIT |
| Platforms | linux, macos, windows |

## Reference: full SKILL.md

:::info
The following is the complete skill definition that SNXX loads when this skill is triggered. This is what the agent sees as instructions when the skill is active.
:::

# BBP Source Review

Use this skill after a source-code hypothesis exists and before a BBP/SRC/H1 report is
drafted. It does not replace exploitation skills: `red-web` and `web-pentest` find the
defect; this skill proves **which revision contains it, when it appeared, whether a
release shipped it, and what fixes it**.

The rule is simple: **for a GitHub source target, Git history is evidence, not
background reading.** A code excerpt from the default branch is not a version claim.

> **Untested is not failed.** This skill also applies to lab scripts: a PowerShell or
> payload harness that was not executed on the required host is `UNTESTED`, not
> `FAILED`. Never convert absence of a run into a negative result.

## When to Use

Use when the target is a source repository or a release built from one:

- HackerOne/BBP/SRC report where the asset is `github.com/...`;
- "the bug is in `main`/`develop`" but no release or tag is named;
- a fix commit, advisory, CVE, or patch diff is involved;
- a finding needs `affected versions`, `fixed-in`, or a regression window;
- a duplicated/CVE-already-known claim must be checked before submission;
- a binary/submodule component needs provenance rather than a guessed source line.

Do not use for a black-box web target with no source access; use `web-pentest`.
Do not use for binary comprehension; use `red-reverse`.

**Phase gate.** This skill runs in `validation` or `reporting`, never as the discovery
step. Read the engagement `AGENTS.md` first; in `enumeration`, the hypothesis must already
exist before this skill is loaded.

## Prerequisites

- An authorized target and a scope record (`red-opsec` or the program policy).
- A local checkout of the exact repository, with `git` available.
- The revision the target actually runs (tag or commit), not only `main`.
- The finding's repository-relative file path and line number.
- `scripts/git_evidence.py` in this skill.
- For releases/submodules: network access to read tags and submodule gitlinks; never
  fetch or rewrite the worktree during evidence collection.

## How to Run

Set `SKILL_DIR` to the `skill_dir` returned by `skill_view('bbp-source-review')`; do not assume
the agent's current working directory is the skill directory.


1. Pin the revision and check the worktree:

   ```bash
   git -C "$SNXX_CASE/source" rev-parse HEAD
   git -C "$SNXX_CASE/source" describe --tags --always --dirty
   git -C "$SNXX_CASE/source" status --porcelain
   ```

2. Record Git evidence for the finding:

   ```bash
   python "$SKILL_DIR/scripts/git_evidence.py" \
     --repo "$SNXX_CASE/source" \
     --commit <tag-or-sha> \
     --path <repo-relative-file> \
     --line <line> \
     --tag <release-tag> \
     --fix-commit <fix-sha> \
     --out "$SNXX_CASE/evidence/git-finding.json"
   ```

3. Attach the JSON to the ops ledger (if `bbp-ops-flow` is installed):

   ```bash
   python "$SKILL_DIR/scripts/ops_ledger.py" --db "$SNXX_CASE/ops.db" evidence add \
     --finding <id> --kind git --file "$SNXX_CASE/evidence/git-finding.json" \
     --commit <tag-or-sha> --note "git history gate"
   ```

4. Write the report with the template and run the report gate below.

## Quick Reference

| Question | Required evidence |
|---|---|
| Which commit has the bug? | `git show <commit>:<path>` + blob/SHA-256 |
| When was it introduced? | `git blame -L` + `git log --follow -- <path>` |
| Did a release ship it? | `git show <tag>:<path>` and `git tag --contains <commit>` |
| What fixed it? | `git diff <fix>^ <fix> -- <path>`; fix commit |
| Is only `main` affected? | content at each release tag, not `merge-base` |
| Is it a duplicate? | Git log, advisory/CVE search, issue/PR history |
| Is it in the deployed build? | tag/commit matched to the build; state the evidence |

## Procedure

### 1. Pin the target

Record the repo URL, branch, HEAD, audited commit/tag, dirty state, and the release the
target claims to run. If the report says "latest", resolve `latest` to a commit before
continuing. If the source is a submodule, record the parent gitlink (`git ls-tree`) and
the submodule commit; do not infer content from the parent alone.

### 2. Establish the finding's coordinate

Record `path`, `line`, function, and the exact source text at the pinned commit. Use
`read_file` for context and `git show` for the authoritative bytes. Never quote from
working-tree edits as release evidence; if the worktree is dirty, say so.

### 3. Walk history

Use `git_evidence.py`; keep its JSON under `evidence/`. Read the raw `blame`, `log
--follow`, tag content, and fix diff. Label each claim `read` or `executed` and record
the command that produced it.

### 4. Check version and deployment

- `git tag --contains <commit>` answers "is this in a tagged history".
- `git show <tag>:<path>` answers "is the vulnerable content in that release".
- `git describe --contains <commit>` / release notes map the tag to a product version.
- A tag can contain the commit yet not be deployed; the report must name the deployed
  build or state that it is unknown.

### 5. Check duplicates, fixes, and negative controls

Read the fix commit and its parent. Run the same content check on the previous tag.
If an advisory/CVE/PR exists, cite it and compare its affected range. A duplicate or a
patched release is a valid **negative result**; do not turn it into a submission.

### 6. Classify the finding

Use one status consistently:

| Status | Meaning |
|---|---|
| `hypothesis` | source shape is plausible; version/reachability not proven |
| `proven` | source and version/reachability evidence pass; report ready |
| `dormant` | code defect exists but the required state is absent on the target |
| `retracted` | vendor fix/negative control shows the claim is wrong |
| `duplicate` | already reported/advisory/CVE |
| `submitted` | accepted into the program's submission flow |

A code defect that exists but is not deployed is not `proven`; it is `dormant` or a
lab-only result.

### 7. Report

Use [templates/bbp-report.md](https://github.com/0xnhsec/snxx/blob/main/optional-skills/security/appsec/bbp-source-review/templates/bbp-report.md). The report must contain the
pinned revision, file/line, history commands, release comparison, fix/duplicate check,
negative control, and limitations. Mark untested harnesses explicitly.

## Git Evidence Gate

A GitHub-source finding cannot be marked `confirmed` unless all of these are recorded:

- [ ] repo and remote (credentials redacted);
- [ ] pinned commit and `git describe`;
- [ ] `git show <commit>:<path>` content and SHA-256;
- [ ] `git blame` for the affected line;
- [ ] `git log --follow` for the path;
- [ ] at least one released tag's content (`git show <tag>:<path>`);
- [ ] `git tag --contains <commit>` (or an explicit statement that no tag contains it);
- [ ] fix commit diff or an explicit "no fix found" note;
- [ ] duplicate/advisory/issue check;
- [ ] negative control (parent commit, previous release, or revert);
- [ ] clean/dirty worktree label.

If the finding is not source-code, mark those fields `N/A` with the reason. Do not leave
them blank.

## Report Gate

The report must answer:

1. What exact source bytes are wrong?
2. Which commit introduced the wrong bytes, and which release shipped them?
3. What state/configuration reaches the sink?
4. Is the input attacker-controlled or privileged?
5. What is the smallest reproducible proof?
6. What negative control failed, and what did it rule out?
7. What fix, duplicate, or vendor position exists?
8. What remains untested?

A report that cannot answer (2), (3), or (6) is not ready for submission.

## Pitfalls

- **Ancestry is not content.** `merge-base --is-ancestor` does not prove the vulnerable
  lines survived into a release; inspect `git show <tag>:<path>`.
- **HEAD is not a release.** A bug on `develop` can be absent from the deployed tag.
- **A fix commit is not a regression.** Read both parent and child; a guard added in the
  same commit can be the fix, not the bug.
- **README titles are not code.** Verify the path and line, not a project summary.
- **Submodules are not parent files.** Record the gitlink and submodule commit.
- **Local harness success is not remote reachability.** Keep local, source, and live
  evidence separate.
- **A duplicate is a result.** Record it and stop; do not resubmit a known CVE.
- **PowerShell/MSVC not run means `UNTESTED`, not `FAILED`.** State the missing host.

## Verification

- `git_evidence.py` output is valid JSON and has `repo.commit`, `file.sha256`,
  `blame`, `history`, and `tags_containing`.
- The report contains every Git Evidence Gate item or an explicit `N/A` reason.
- The negative control is recorded with its own command/output.
- `bbp-ops-flow` evidence and finding statuses agree with the report.
- The report says what is read vs executed and what remains untested.
- `report_lint.py report.md` exits zero; filler, hedged statuses, emoji and missing
  evidence pointers are fixed before handoff.

## References

- [00-git-history.md](https://github.com/0xnhsec/snxx/blob/main/optional-skills/security/appsec/bbp-source-review/references/00-git-history.md) — commands and evidence matrix.
- [01-version-and-release.md](https://github.com/0xnhsec/snxx/blob/main/optional-skills/security/appsec/bbp-source-review/references/01-version-and-release.md) — tag content,
  release mapping, submodules, duplicate checks.
- [02-report-gate.md](https://github.com/0xnhsec/snxx/blob/main/optional-skills/security/appsec/bbp-source-review/references/02-report-gate.md) — status model and submission gate.
- [03-report-style.md](https://github.com/0xnhsec/snxx/blob/main/optional-skills/security/appsec/bbp-source-review/references/03-report-style.md) — no-filler language contract.
- [03-ops-ledger.md](https://github.com/0xnhsec/snxx/blob/main/optional-skills/security/appsec/bbp-source-review/references/03-ops-ledger.md) — optional state handoff to
  `bbp-ops-flow`.
- [templates/bbp-report.md](https://github.com/0xnhsec/snxx/blob/main/optional-skills/security/appsec/bbp-source-review/templates/bbp-report.md) — report skeleton.
