# Planner / Worker Flow

## Roles

- **Operator** — owns authorization, scope, and final submission.
- **Planner** — reads the ledger, turns a goal into one bounded intent, and never
  executes the whole chain itself.
- **Worker** — one `delegate_task` child, one intent, real tools, writes facts/evidence.
- **Reporter** — reads confirmed evidence and renders the deliverable.

SNXX has no separate server loop. The primary agent wakes when the operator or a worker
completion arrives; it creates the next intent only when its dependency is satisfied.

## State machine

```text
open -> running -> done
  |         |        |
  |         +-> blocked
  +-> cancelled
```

Finding:

```text
proposed -> confirmed -> submitted
   |           |
   +-> dormant +-> retracted
   +-> duplicate
```

`confirmed` requires evidence. `dormant` means the code/state exists but the required
target state does not; it is not a submission.

## One-intent rule

An intent must state:

- asset(s) it touches;
- one question;
- one expected observation;
- stop condition.

Bad: "audit the API". Good: "verify whether `GET /v1/export` checks tenant id in
`ExportHandler` at commit X; expected: cross-tenant response or 403; stop after one
control request."

## Shared todo

Keep a short list in the case directory (`TODO.md`) or the `intents` table:

```text
[✔] pin repo/tag
[▶] inspect auth middleware
[ ] prove cross-tenant request
[ ] check release tag
[ ] write report
```

The planner updates it after every fact. Workers must not create new directions; they
return a fact or a negative result.

## Handoff

A worker completion carries:

- intent id;
- command/request;
- raw output or file hash;
- fact statement;
- confidence;
- cleanup state.

The planner records it, then decides whether a new intent is justified. No evidence =
no new direction.
