---
title: "Red Web — Review code for web, API, DB, LLM, and supply-chain flaws"
sidebar_label: "Red Web"
description: "Review code for web, API, DB, LLM, and supply-chain flaws"
---

{/* This page is auto-generated from the skill's SKILL.md by website/scripts/generate-skill-docs.py. Edit the source SKILL.md, not this page. */}

# Red Web

Review code for web, API, DB, LLM, and supply-chain flaws.

## Skill metadata

| | |
|---|---|
| Source | Optional — install with `snxx skills install official/security/red-web` |
| Path | `optional-skills/security/appsec/red-web` |
| Version | `0.1.0` |
| Author | 0xnhsec (RedWolf), sources by zhaoxuya520/reverse-skill |
| License | MIT |
| Platforms | linux, macos, windows |

## Reference: full SKILL.md

:::info
The following is the complete skill definition that SNXX loads when this skill is triggered. This is what the agent sees as instructions when the skill is active.
:::

--
-

# Red Web


This module consolidates the web/API/AppSec skills from `reverse-skill`: API security, bug-bounty workflow, source audit, database, email, LLM/agent, and supply-chain security. It is the AppSec counterpart to the existing SNXX `web-pentest` skill, not a replacement for it.

The seven references are copies at commit `4b8c6ec` (MIT). Source scripts, payload corpora, and nested references are not copied; they are named as code paths.

> `Web-Pentesting-Skills` remains a **separate manual merge** into the existing SNXX `optional-skills/security/web-pentest`. It is intentionally not folded into this module.

---

## 1. Authorization gate

This module is for **authorized** work only. Before sending a test request, confirm:

1. **Scope** — exact domains, paths, API versions, accounts, and excluded endpoints.
2. **Authorization** — engagement letter, bug-bounty program rules, or ownership of the lab target.
3. **Program rules** — rate limits, forbidden payloads, account/data handling, disclosure timeline.
4. **Test accounts** — use accounts you control. Do not touch real user data unless the program explicitly allows it.
5. **Stop conditions** — outage risk, destructive payloads, third-party dependencies, and out-of-scope redirects.

Stop if any are missing. “The site is public” is not authorization.

Hard boundaries:

- Do not run destructive payloads (`DROP`, mass delete, ransomware-like writes) on production.
- Do not exfiltrate real personal data; use the minimum canary proof.
- Do not test third-party services reached through the target unless they are in scope.
- Do not use automated scanners at a rate that violates the program rules.
- Do not publish a finding before the agreed disclosure date.

---

## 2. When to use this module

Use it when the main job is a web/API/application defect:

- REST, GraphQL, WebSocket, SOAP, or custom HTTP API discovery and authorization testing;
- authentication, session, JWT, OAuth/OIDC **application flow**, CSRF, and access-control bugs;
- injection classes: SQLi, NoSQLi, command, template, XXE, deserialization, path traversal, file upload;
- request smuggling, host-header routing, cache poisoning, and normalization gaps;
- source-code audit and SAST triage;
- database exposure and authorization review;
- email authentication (SPF/DKIM/DMARC), BEC patterns, and mailbox token abuse;
- LLM/agent prompt injection, tool abuse, RAG exposure, and memory poisoning;
- dependency, build, registry, and CI/CD supply-chain review;
- bug-bounty/SRC **source-code** intake, audit, and report drafting (live-target hunting belongs to `web-pentest`).

Trigger phrases (the index shows only the first line of this description, so match on these after loading):

- “API security assessment”
- “GraphQL or WebSocket testing”
- “bug bounty source audit”
- “SQL injection or SSRF”
- “review this code for vulnerabilities”
- “database security review”
- “email security or SPF DKIM DMARC”
- “LLM or agent security”
- “supply chain or dependency review”

## 3. When not to use it

| Situation | Use instead |
|---|---|
| AD, Kerberos, AD CS, NTLM relay, cloud IAM, Kubernetes | `red-offensive` |
| Enterprise SAML/OIDC federation trust across tenants or clouds | `red-offensive` (`02-identity-federation`) |
| Binary, firmware, mobile-native, or obfuscated code | `red-reverse` |
| Malware behavior, IR, disk/memory/PCAP forensics | `red-forensics` |
| Android/iOS app, firmware, hardware, OT, RF, Wi-Fi | `red-hardware` |
| CTF/AWD challenge with flags and sandbox assumptions | `red-ctf` |
| Live-target web/API pentest with no source access | `web-pentest` (this module starts when source/config/schema is readable) |

Boundary rule: **red-web proves the application defect from readable code/config/schema**; **red-offensive proves identity/cloud/network access**; **red-reverse explains the code**. Routing rule: if the only observable is a live URL and no source is readable, stop and use `web-pentest`; if both are available, `web-pentest` starts from the observable behavior and `red-web` confirms the mechanism.

---

## 4. Quick routing

| Signal | Read first | Why |
|---|---|---|
| REST/GraphQL/WebSocket API, authz, rate limits | `00-api-security.md` | API discovery and authorization method |
| Bug bounty/SRC, program intake, recon, report | `01-src-hunter.md` | Five-phase hunter workflow and playbooks |
| White-box source review, SAST, dangerous APIs | `02-code-audit.md` | Code-audit patterns and verification |
| Source-code BBP report, git history, release/version proof | `bbp-source-review` | Git-first evidence and report gate |
| Multi-turn engagement state: scope, assets, intents, findings, evidence | `bbp-ops-flow` | SQLite ops ledger and planner/worker flow |
| Database exposure, SQL authz, UDF/command paths | `03-database-security.md` | DB-specific assessment |
| SPF/DKIM/DMARC, phishing, BEC, mailbox tokens | `04-email-security.md` | Email trust and header analysis |
| Prompt injection, RAG, agent tools, model supply chain | `05-llm-security.md` | LLM/agent threat model |
| SBOM, SCA, CI/CD, registry, build integrity | `06-supply-chain-security.md` | Supply-chain assessment |

If the task spans API and source code, start with the surface the user can actually observe, then use code only to confirm the mechanism.

---

## 5. Prerequisites

- `terminal` — always available; used for local tooling (static analysis, dependency scans, request replay).
- Static analysis: `semgrep`, `bandit`, `trivy`, `osv-scanner` or `pip-audit`/`npm audit` — whichever the target stack needs.
- Live testing: `httpx`/`requests` for request replay; `sqlmap` only when the program rules allow it.
- `browser_navigate` for SPA surfaces and JavaScript bundle retrieval.
- Test accounts you control, plus the program rules (rate limit, forbidden payloads) before any request.
- MCP: `check-jsr` for JS registry advisories when the stack uses it.

`web-pentest` covers live-target recon and proof-based exploitation; this module covers the code, API, and supply-chain side.

---

## 6. Tool mapping

Which Snxx tool carries each step. Prefer the native tools over raw shell utilities; run third-party CLIs inside `terminal`.

| Step | Snxx tool |
|---|---|
| Fetch a page, JS bundle, or OpenAPI/schema | `browser_navigate` (rendered surface) · `web_extract` (static file) |
| Replay a request with a specific header/body | `terminal` — `httpx`/`curl` with a canary account |
| Read the application source | `read_file` · `search_files` for the sink/tracer pattern |
| Static analysis and dependency scan | `terminal` — `semgrep`, `bandit`, `trivy`, `osv-scanner` |
| Read an advisory for a dependency or framework | `web_extract` |
| Capture and store the evidence request/response | `write_file` / `patch` into the case dir |
| Review several areas in parallel | `delegate_task` |

---

## 7. Core workflow

### W0 — Intake and scope

- Record program/engagement, targets, exclusions, accounts, and allowed techniques.
- Capture the application version, environment, and authentication model.
- Define the impact question: “Can account A read/modify B’s data?” is better than “find bugs.”
- Set a rate limit and a stop condition before scanning.

### W1 — Surface discovery

- Map hosts, routes, API schemas, JavaScript bundles, mobile/API pairs, and auth flows.
- Use the browser’s real traffic as the source of truth; do not guess endpoints from naming alone.
- Record every discovered surface with method, auth requirement, and observed response shape.
- Prefer passive/source-map/OpenAPI discovery before fuzzing.

### W2 — Map trust boundaries

- Identify where the client controls a value the server trusts: IDs, roles, tenant, URL, redirect, file path, template, or tool argument.
- Compare the UI gate with the server-side enforcement; the difference is the bug.
- For APIs, test object-level, function-level, and tenant-level authorization separately.
- For LLM/agent systems, map retrieval sources, tool permissions, memory writes, and output sinks.

### W3 — Deep test

- Start with the cheapest discriminating request; widen only when the response supports it.
- Use test accounts and canary data.
- Verify a suspected injection with a safe proof before attempting impact.
- For source audit, trace from a user-controlled source to a dangerous sink; do not report a grep hit as a vulnerability.
- For supply chain, prove the artifact the runtime actually consumes, not just a manifest entry.

### W4 — Evidence and reproduction

- Capture the raw request/response, timestamps, account, and environment.
- Record the exact payload and the minimum reproduction steps.
- Distinguish “confirmed,” “likely,” and “unverified.”
- Remove test data and rotate any test credentials you created.

### W5 — Report and disclosure

- State impact in business terms and the precondition for exploitation.
- Include a remediation that addresses the root cause, not just the payload.
- Respect the program’s disclosure timeline and redaction rules.
- Hand off to `red-offensive` if the finding becomes an identity/cloud path.

---

## 8. Evidence contract

| Item | Meaning |
|---|---|
| `E-*` | Evidence: request/response, screenshot, log, code path, SBOM line, header chain |
| `F-*` | Finding: an interpretation supported by evidence |
| `P-*` | Proof: the minimum sequence that demonstrates impact |
| `R-*` | Remediation: root-cause fix and verification step |

Every finding needs a reproducible proof or an explicit “unverified” label. Redact cookies, tokens, personal data, and internal hostnames in the final report.

---

## 9. Output contract

```text
# Web/API Security Report
## Scope and authorization
## Executive answer
## Surface map
## Findings (F-*)
## Proof of impact (P-*)
## Evidence (E-*)
## Remediation (R-*)
## Limitations
## Disclosure / handoff
```

---

## 10. Module boundaries and handoffs

| If the task becomes... | Hand off to |
|---|---|
| AD/Entra/Okta tenant trust, cloud role assumption, K8s RBAC | `red-offensive` |
| Binary/native code, obfuscation, firmware, mobile-native | `red-reverse` or `red-hardware` |
| Malware/IR/forensic timeline | `red-forensics` |
| CTF web challenge with a flag and sandbox rules | `red-ctf` |
| A general web-pentest request in SNXX | Existing `web-pentest` skill (after the manual merge) |

Do not use `red-ctf` playbooks on a production program; CTF assumptions about flags and sandbox ownership do not apply.

---

## 11. Reference index

| # | Reference | Covers |
|---|---|---|
| 00 | `00-api-security.md` | REST/GraphQL/WebSocket discovery, authn/authz, rate limits, CI/CD API testing |
| 01 | `01-src-hunter.md` | SRC/bug-bounty intake, recon, enumeration, 19 attack playbooks, reporting |
| 02 | `02-code-audit.md` | SAST, Semgrep/CodeQL patterns, dangerous APIs, fix verification |
| 03 | `03-database-security.md` | PostgreSQL/MySQL/MSSQL/Mongo/Redis exposure and authz |
| 04 | `04-email-security.md` | SPF/DKIM/DMARC, phishing/BEC, mailbox token abuse |
| 05 | `05-llm-security.md` | Prompt injection, tool abuse, RAG, memory poisoning, model supply chain |
| 06 | `06-supply-chain-security.md` | SBOM, SCA, CI/CD, image/build integrity, dependency provenance |

Reference headers record the source path, commit, and license. The `src-hunter` payload corpus and the other skills’ nested references are not copied; use the source repository when a payload or script is actually needed.

---

## 12. Safety and limitations

- The source `src-hunter` skill is partly Chinese and references a large payload corpus not included here.
- The source `pentest-tools` tree is several megabytes; this module copies only the `src-hunter` playbook.
- Tool availability differs: Burp/ZAP, Semgrep, CodeQL, sqlmap, and cloud CLIs are not bundled.
- A scanner hit is not a finding. Manual confirmation and impact proof are required.
- This module does not replace the existing SNXX `web-pentest` skill or the separate `Web-Pentesting-Skills` merge.

---

## 13. Adoption notes
**Opt-in / opt-out.** This module is an *optional* skill: it is not active until it is
installed (`snxx skills install official/<category>/<path>`) and it can be switched off again
without uninstalling — add its name to `skills.disabled` in `config.yaml`:

```yaml
skills:
  disabled: [red-web]
```

`skills.disabled` matches the declared frontmatter name, and it is applied on every
`skills_list` / `skill_view` call, so a disabled module stays out of the index and out of
the model's reach. `skills.platform_disabled` does the same per platform.


Installed path:

<!-- ascii-guard-ignore -->
```text
optional-skills/security/appsec/red-web/
├── SKILL.md
└── references/
    ├── 00-api-security.md
    ├── ...
    └── 06-supply-chain-security.md
```
<!-- ascii-guard-ignore-end -->

Open items (post-adoption):

1. The relationship with the existing `optional-skills/security/web-pentest` is settled: this module is the code/API/supply-chain side, `web-pentest` stays the live-target side.
2. The `Web-Pentesting-Skills` merge landed in `web-pentest` (one entry point).
3. The Chinese `src-hunter` sections still need normalization; the payload corpus is not copied.

---

## 14. Review checklist

- [x] `SKILL.md` and 7 references exist.
- [x] Source repo, commit, license, and per-file provenance are recorded.
- [x] Frontmatter matches the SNXX schema (description &lt;= 60 chars, tags, resolvable `related_skills`).
- [x] `## Prerequisites` and `## 6. Tool mapping` name the native Snxx tools.
- [x] The authorization gate is explicit and hard to skip.
- [x] The opt-in/opt-out example names THIS module.
- [x] Contract test: `tests/skills/test_red-web_skill.py`.
- [x] No source script was executed; no `external_dirs` is used.
- [x] Routing distinguishes offensive identity/cloud work and the existing `web-pentest`.
- [x] Remaining: The relationship with the existing `optional-skills/security/web-pentest` is settled: this module is the code/API/supply-chain side, `web-pentest` stays the live-target side.
- [x] Remaining: The `Web-Pentesting-Skills` merge landed in `web-pentest` (one entry point).
