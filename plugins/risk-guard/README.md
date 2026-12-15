# risk-guard (plugin)

Explainable per-tool-call risk assessment for SNXX, adopted selectively from
ARTEX-Ultra's `security/policy` model. Bundled plugin on the standard
`pre_tool_call` / `post_tool_call` hooks — no core changes.

## What it does

- **Pre-tool (`pre_tool_call`)**: scores every proposed tool call from its
  arguments (credential reads, env dumps, exfil shapes, history cleanup,
  host-escape, destructive fs, credential-shaped literals, credential-read +
  outbound-transfer chains). Signals carry weights; corroboration escalates,
  a lone weak signal stays Low (same rule as ARTEX `finalize()`).
  - `critical` → `block` (hook veto, message is the tool result)
  - `high` → `approve` (existing human-approval gate)
  - `medium` + mutating tool → `approve`; read-only tools pass
  - otherwise → allow (hook returns `None`)
- **Post-tool (`post_tool_call`)**: scans tool output for instructions aimed
  at the agent (override, credential lure, role spoof, hidden comments).
  A hit taints the session; subsequent calls get an `untrusted_followup`
  signal. Cleared on `on_session_start`.

## Verdict format (for future dashboard)

Every decision is also present as a structured dict from `assess()`:
`{level: info|low|medium|high|critical, score: 0..1, action, policy_version,
tool, signals: [{id, title, level, weight, evidence}]}`. The hook message
carries the same fields inline (`risk-guard[...] level=… score=… signals=…`)
so a future web dashboard can render verdicts — alongside dependency CVEs
with their CVSS scores from Dependabot — without re-scoring.

Levels are **not** CVSS scores: they grade this one call in this session
(taint and corroboration included), whereas CVSS grades a CVE in the abstract.

## Intentionally not ported from ARTEX-Ultra

Multi-agent Planner/Worker graph over PostgreSQL, MITM recording proxy,
intel-feed quarantine governance, signed release pipeline. SNXX is a
single-user local CLI agent (narrow-waist invariant): those are platform
structures, handled — where needed — by skills/plugins/host sandbox.
