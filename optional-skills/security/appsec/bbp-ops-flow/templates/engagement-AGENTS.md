# Engagement Context — {{ENGAGEMENT}}

<!-- snxx-engagement-state
phase: {{PHASE}}
updated: {{UPDATED}}
-->

This file is the **phase authority** for every session whose cwd is this engagement
directory. Read it before choosing a skill or issuing an active request. The phase is
declared here, not inferred from the user's latest message.

## Authorization

- **Program:** {{PROGRAM}}
- **Instrument:** {{AUTHORIZATION}}
- **Rules of engagement:** {{ROE}}
- **In scope:**
{{SCOPE}}
- **Out of scope:**
{{OUT_OF_SCOPE}}

An action is allowed only when the target is in scope **and** the current phase permits
it. A chat sentence is not an authorization record for a high-impact action.

## Current phase

**Phase: `{{PHASE}}`**

| Phase | Allowed | Exit when |
|---|---|---|
| `intake` | Read the RoE, normalize scope, initialize the ledger, write this file | scope and authorization recorded |
| `recon` | Passive/read-only discovery; no exploitation | asset inventory has stable IDs |
| `enumeration` | Non-destructive probing of in-scope assets; hypothesis capture | candidate defect has a reproducible observation |
| `validation` | Proof-of-concept against the candidate, minimum impact; evidence capture | PoC passes or the hypothesis is retired |
| `reporting` | Version/Git evidence, severity, remediation, submission text | report is complete and reviewed |
| `closed` | Re-test scripts and read-only verification only | operator reopens with a new phase |

Do not perform `validation` work while the phase says `recon` or `enumeration`. If the
user asks for an action outside the current phase, say which phase it belongs to and ask
the operator to transition (or run `phase <name>` yourself when the operator has directed
the transition).

## Skill routing (first match wins)

| Order | Skill | Use for | Do not use for |
|---|---|---|---|
| 1 | `red-opsec` | RoE, authorization, egress, cleanup, closeout | finding a defect; running a technique |
| 2 | `bbp-ops-flow` | multi-turn state, scope/assets/intents/findings/evidence ledger | a single one-shot question; technique guidance |
| 3 | `web-pentest` | live web/API target with no source access; black-box recon and proof-based exploitation | source-only review; binary reversing |
| 4 | `red-web` | source code, SAST, API schema, DB/email/LLM/supply-chain review | live-url-only black-box testing; AD/cloud access |
| 5 | `red-offensive` | AD/Kerberos, cloud/K8s, exploit development, attack paths | web app defects; binary comprehension |
| 6 | `red-reverse` | understanding a binary, firmware, or obfuscated code | exploitation after the defect is understood |
| 7 | `bbp-source-review` | turning a **source-code defect that already exists** into Git/version/release evidence and a report | discovering the defect; black-box targets |
| 8 | `windows-exploitation` | Windows host-level execution, injection, evasion, local privilege | AD identity paths (use `red-offensive`) |

### Overlap rules (enforced, not advisory)

- **`web-pentest` vs `red-web`:** if the only observable is a live URL, use
  `web-pentest`. If source/config/dependency is readable, use `red-web`. If both are
  available, start with `web-pentest` for the observable behavior, then use `red-web` to
  confirm the mechanism. Never load both for the same question in one turn.
- **`bbp-source-review` is not a discovery skill.** It starts after a concrete
  source-code hypothesis exists. Do not load it to "look for bugs".
- **`bbp-ops-flow` is orchestration, not a technique skill.** It records state; it does
  not replace `web-pentest`, `red-web`, `red-offensive`, or `red-reverse`.
- **`red-offensive` vs `red-reverse`:** `red-reverse` explains the artifact;
  `red-offensive` proves access once the behavior is understood.
- **`red-opsec` gates active work; it does not perform it.** If authorization or scope is
  missing, stop at `red-opsec` and do not transition to `enumeration`.

## Phase transitions

| From | To | Requires |
|---|---|---|
| `intake` | `recon` | authorization + scope recorded in this file and the ledger |
| `recon` | `enumeration` | asset inventory recorded; no unresolved scope ambiguity |
| `enumeration` | `validation` | one candidate with a reproducible observation |
| `validation` | `reporting` | PoC result recorded (pass **or** retired negative) |
| `reporting` | `closed` | report written; evidence hashes recorded; cleanup confirmed |
| any | `intake` | operator explicitly reopens the engagement |

Only `scripts/ops_ledger.py phase <name> --dir .` changes the phase line. Do not hand-edit
the phase while a turn is in progress.

## Evidence rules

- Record every active request in the ledger before drawing a conclusion from it.
- A finding is `proposed` until evidence exists; never mark it `confirmed` without a
  ledger evidence row.
- Prefer the smallest proof: one canary record, one ranged request, one screenshot.
- Name evidence by ID (`E01`, `E02`, ...) and keep raw artifacts outside git.
- A negative result is evidence too. Record the exact request and the control response.
- If the phase does not allow the next action, stop and report the mismatch instead of
  silently doing it.
