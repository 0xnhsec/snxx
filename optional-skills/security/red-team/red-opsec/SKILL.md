---
name: red-opsec
description: Plan authorized red-team operations with a written RoE.
version: 0.1.0
author: 0xnhsec (RedWolf)
license: MIT
platforms:
  - linux
  - macos
  - windows
category: security
metadata:
  snxx:
    tags:
      - red-team
      - opsec
      - rules-of-engagement
      - scope
      - egress
      - cleanup
      - reporting
    related_skills:
      - red-offensive
      - red-reverse
      - red-web
      - web-pentest
      - bbp-ops-flow
      - bbp-source-review
  redwolf:
    status: adopted
    source_repo: local/snxx
    adopted_at: '2026-10-26'
    target_path: optional-skills/security/red-team/red-opsec
  snxx_assurance:
    status: reviewed
    reviewed_by: 0xnhsec
    reviewed_at: '2026-10-26'
    privileges:
      - network
      - local-files
    detection_expectation: telemetry-expected
    containment:
      - scope
      - cleanup
    evidence: references/roe-template.md
---

# Red Opsec Skill

Use this skill before an authorized adversary-emulation, penetration test, CTF, or lab
exercise starts. It turns a loose request into a written execution envelope: authorization,
scope, egress, redaction, cleanup, and evidence. It does not provide a C2 service or a hidden
beacon; those belong in a separate plugin or MCP server chosen by the operator.

## When to Use

Use when the operator asks to plan, start, pause, or close an engagement, or when a red-team
task has no recorded authorization or scope. Do not use it to invent authorization for a
target the operator does not own or control.

## Routing

This skill is the **gate**, not the technique. Before any active work, read the engagement
`AGENTS.md`: its `phase:` line decides whether active testing is allowed. If the phase is
`intake` or `recon`, stop at planning/read-only work even when the user asks for a PoC. Once
the envelope is valid:

- live web/API behavior → `web-pentest`;
- source/config/supply-chain review → `red-web`;
- multi-turn scope/assets/findings/evidence state → `bbp-ops-flow`;
- identity, cloud, or attack-path execution → `red-offensive`.

## Prerequisites

- The operator has the authority to test the named targets, or the target is a lab/CTF
  sandbox.
- `snxx opsec show` works and the active profile is visible.
- The engagement has a place to store evidence outside the repository (for example, an
  encrypted vault). Do not put credentials in `SKILL.md` or in chat history.

## How to Run

1. Read the current envelope with `snxx opsec show` or `/opsec` in chat.
2. Fill the fields with `snxx opsec set ...` (or `/opsec set ...`), then validate.
3. Switch to the red-team mode only after the envelope is valid:

```bash
snxx opsec set authorization "SOW-2026-042, signed 2026-10-20"
snxx opsec set scope "app.example.test,10.20.0.0/24"
snxx opsec set out_of_scope "billing.example.test,prod-db"
snxx opsec set egress allowlist
snxx opsec set allowed_hosts "proxy.example.test"
snxx opsec set cleanup artifacts
snxx opsec set require_authorization true
snxx opsec validate
snxx switch redwolf
snxx --new
```

The profile is part of the stable system prompt. `snxx switch` and `snxx opsec` changes
apply to the **next** session, not the current one; run `/new` (or start a new `snxx`
process) after both are set.

## Quick Reference

| Field | Meaning | Safe default |
|---|---|---|
| `authorization` | Written permission, ticket, or lab ownership statement | empty |
| `scope` | Domains, IPs, accounts, repositories, and environments in scope | empty |
| `out_of_scope` | Explicit exclusions and production systems | empty |
| `egress` | `inherit`, `deny`, or `allowlist` (with `allowed_hosts`) | `inherit` |
| `redaction` | `off`, `secrets`, `pii`, or `strict` in captured output | `off` |
| `cleanup` | `none`, `artifacts`, or `session` | `none` |
| `dry_run` | Remove mutating tools for planning-only sessions | `false` |
| `require_authorization` | Disable mutating tools when authorization is missing | `false` |
| `deny_tools` | Extra tool names to remove from the session surface | empty |

## Procedure

1. **Write the envelope before touching a target.** Record authorization, scope,
   exclusions, time window, permitted techniques, impact limits, and the emergency contact.
2. **Validate the profile.** `require_authorization` without authorization or scope is a
   contradiction, and `egress: allowlist` without hosts is invalid. Fix these before
   starting.
3. **Pick the least-privilege execution surface.** Use `dry_run: true` for reconnaissance
   and planning. Remove tools the engagement does not need with `deny_tools`. If the task
   needs a C2 framework, connect it as an MCP server or plugin described in
   `references/c2-mcp.md`; do not add beacon code to the agent core.
4. **Use living-off-the-land first.** Prefer the operator's existing shell, browser, and
   files. Each active step must map to the objective and stay inside the recorded scope.
5. **Protect evidence.** Redact secrets/PII in notes and chat, store raw evidence outside
   the repo, and record timestamps and command lines. Never fabricate a result.
6. **Clean up.** Remove uploaded files, created accounts, scheduled tasks, and test
   artifacts. Use `cleanup: artifacts` or `session` to make the expectation explicit.
7. **Report for two audiences.** Executive summary plus technical reproduction, evidence,
   ATT&CK mapping, detection opportunities, and remediation.

## Pitfalls

- A chat message such as "you can test it" is not a scope record for a high-impact action.
  Ask for the authorization reference.
- `egress: deny` is an instruction, not a network sandbox. If the host has no enforcement
  layer, say so in the report instead of claiming isolation.
- `dry_run` removes mutating tools, but read-only tools can still leak data. Treat scope and
  redaction as active controls.
- Do not leave persistence behind after the exercise, even when the client asks for "a
  backdoor for later".
- Do not treat AV/EDR detection as a failure by itself. Detection is telemetry; record it
  and map the defensive opportunity.

## Verification

- `snxx opsec validate` exits zero.
- Every active target appears in `scope`; every production or excluded target appears in
  `out_of_scope`.
- The session tool surface matches the profile (`snxx status` or the TUI's tool list).
- Evidence is stored outside the repo, and cleanup is complete or explicitly handed to the
  owner.
