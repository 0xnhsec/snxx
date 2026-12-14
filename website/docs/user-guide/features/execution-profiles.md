---
title: Execution profiles
sidebar_position: 26
---

# Execution profiles

An execution profile is the written envelope for a session: who authorized the work, which
targets are in scope, how traffic may leave the host, how output is redacted, and what must be
cleaned up. It is intentionally **declarative**. A few fields are enforced by removing tools;
the rest are instructions the model must follow, and the report should say which is which.

Use it for red-team engagements, CTF/lab work, or any session where you want a plan-only
(dry-run) surface. The profile lives in `~/.snxx/config.yaml` under `agent.execution_profile`.

## Why it is frozen per session

Like [`agent.mode`](../configuration.md#agent-mode), the profile contributes a stable block to
the system prompt and can remove hard tools. Rewriting either mid-conversation would invalidate
the prompt-cache prefix, so `snxx opsec` and `/opsec` apply to the **next** session. Run `/new`
after editing.

## Inspect and edit

```bash
snxx opsec show
snxx opsec json
snxx opsec validate

snxx opsec set authorization "SOW-2026-042, signed 2026-10-20"
snxx opsec set scope "app.example.test,10.20.0.0/24"
snxx opsec set out_of_scope "billing.example.test,prod-db"
snxx opsec set egress allowlist
snxx opsec set allowed_hosts "proxy.example.test"
snxx opsec set cleanup artifacts
snxx opsec set require_authorization true
snxx opsec validate
```

The same commands work in chat as `/opsec ...`. List fields accept comma-separated values.
`reset` returns the profile to its inert defaults.

## Fields

| Field | Effect |
|---|---|
| `name` | Label used in the prompt block and reports. |
| `authorization` | Written authorization reference, ticket, or lab ownership statement. |
| `scope` | In-scope domains, IP ranges, accounts, repositories, and environments. |
| `out_of_scope` | Explicit exclusions; overlapping a scope entry is a validation error. |
| `egress` | `inherit` (host/tool policy), `deny` (instruction not to initiate external connections), or `allowlist` (requires `allowed_hosts`). |
| `allowed_hosts` | Hosts permitted when `egress: allowlist`. |
| `redaction` | `off`, `secrets`, `pii`, or `strict` for captured output. |
| `cleanup` | `none`, `artifacts`, or `session`. |
| `dry_run` | Removes mutating tools from the session surface. |
| `require_authorization` | Removes mutating tools when `authorization` is empty. |
| `deny_tools` | Extra tool names removed from the session surface. |
| `notes` | Short operator note included in the prompt block. |

## Enforcement boundary

`dry_run` and a required-but-missing authorization switch the session to a **positive
read-only allowlist** (`agent/tool_policy.py`, `READ_ONLY_TOOLS`). The surface is intersected
with that list after core, memory, context-engine, and plugin tools have loaded, so a new tool
is excluded until someone reviews it as observational. `terminal`, `execute_code`, file writes,
browser interaction/JavaScript, delegation, memory writes, cron, kanban mutations, media
generation, and the `tool_call` bridge are not on the list. `plan` mode uses the same policy.
`deny_tools` adds explicit exclusions on top.

`scope` overlap detection normalizes CIDRs and domains, but `egress` and `redaction` are
**advisory** unless the host has a network/sandbox layer that enforces them. Do not tell a
client that `egress: deny` is a network sandbox when it is only a prompt instruction. For C2,
use an external plugin or MCP adapter; the core ships no beacon. See the bundled `red-opsec`
skill for a rules-of-engagement template and an adapter contract.

## Related

- [Agent modes](../configuration.md#agent-mode) — `plan`, `build`, `redwolf`
- [Skills assurance](./skills.md#skill-assurance) — metadata for red-team skills
- [Docker egress proxy](./browser.md) — actual network isolation when configured
