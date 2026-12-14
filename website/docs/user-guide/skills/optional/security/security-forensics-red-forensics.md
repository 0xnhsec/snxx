---
title: "Red Forensics — Run incident response, malware, and threat-hunting work"
sidebar_label: "Red Forensics"
description: "Run incident response, malware, and threat-hunting work"
---

{/* This page is auto-generated from the skill's SKILL.md by website/scripts/generate-skill-docs.py. Edit the source SKILL.md, not this page. */}

# Red Forensics

Run incident response, malware, and threat-hunting work.

## Skill metadata

| | |
|---|---|
| Source | Optional — install with `snxx skills install official/security/red-forensics` |
| Path | `optional-skills/security/forensics/red-forensics` |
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

# Red Forensics


This module consolidates the DFIR, malware-behavior, threat-hunting, threat-intelligence, and case-review skills from `reverse-skill`. It is about **what happened and how we know**, not about building an exploit or decompiling a binary for its own sake.

The five references are copies at commit `4b8c6ec` (MIT). Source scripts and nested references are not copied; they are named as code paths.

> `re-code` remains a **separate pilot** focused on deep single-sample malware/IR reverse engineering. Use `red-forensics` for incident chronology and evidence; use `re-code` when the core task is a deep reverse of one sample.

---

## 1. Authorization and evidence gate

This module handles sensitive evidence. Before analysis, confirm:

1. **Authority** — you are authorized to acquire and analyze the evidence, or it is your own lab data.
2. **Scope** — which hosts, accounts, time range, and data sources are in scope.
3. **Preservation** — originals are write-blocked or copied with verified hashes; analysis happens on copies.
4. **Chain of custody** — who acquired what, when, from where, and where it is stored.
5. **Privacy** — minimize access to unrelated personal data; redact in the report.
6. **Containment** — malware is executed only in an isolated lab, never on the evidence host.

Stop if preservation or authority is missing. Do not “clean up” a host before imaging it unless containment requires it, and document the trade-off.

Hard boundaries:

- Never analyze the only copy of evidence in place.
- Never run an unknown sample on a production or evidence host.
- Do not upload evidence to a public sandbox without explicit approval.
- Do not attribute an intrusion to a named actor without corroborated intelligence.
- Do not state a timeline conclusion that is not supported by at least one timestamped artifact.

---

## 2. When to use this module

Use it when the main job is to reconstruct behavior, chronology, or evidence:

- incident triage and scoping;
- disk, memory, registry, event-log, and browser artifact analysis;
- PCAP and network-session reconstruction;
- malware behavior, persistence, C2, and IOC extraction;
- timeline correlation across hosts and data sources;
- threat hunting with hypotheses and detection validation;
- threat-intelligence enrichment and source corroboration;
- case-package review and Evidence → Finding → Path traceability.

Trigger phrases (the index shows only the first line of this description, so match on these after loading):

- “incident response”
- “digital forensics”
- “memory dump analysis”
- “disk or log timeline”
- “PCAP investigation”
- “malware analysis”
- “extract IOCs”
- “YARA or Sigma rule”
- “threat hunting”
- “threat intelligence enrichment”
- “case review and evidence traceability”

## 3. When not to use it

| Situation | Use instead |
|---|---|
| Deep decompilation of one sample, unpacking, or code recovery | `red-reverse` or the `re-code` pilot |
| Exploit development or privilege escalation | `red-offensive` |
| Web/API vulnerability testing | `red-web` |
| Firmware/hardware/mobile-native extraction | `red-hardware` |
| CTF forensics challenge with flag/sandbox rules | `red-ctf` (`06-forensics-and-malware` / `05-crypto-stego-and-archive`) |
| Pure reporting of a non-security engineering case | `docs-generator` / `case-review` outside this module |

Boundary rule: **red-forensics explains behavior and evidence**; **red-reverse explains code**; **red-offensive changes state**.

---

## 4. Quick routing

| Signal | Read first | Why |
|---|---|---|
| New incident, unknown scope, need a plan | `00-digital-forensics.md` | Evidence triage and artifact workflow |
| Suspicious sample, behavior, persistence, C2, IOCs | `01-malware-analysis.md` | Static/dynamic/behavioral malware method |
| Hypothesis-driven hunt, detection coverage | `02-threat-hunting.md` | Hunt loop and Sigma/YARA validation |
| IOC enrichment, actor/campaign context | `03-threat-intelligence.md` | Source corroboration and confidence |
| Case package, traceability, report handoff | `04-case-review.md` | Evidence → Finding → Path review |

If the sample is the whole case and the question is “what does this code do,” start with `01`, then hand off to `red-reverse`/`re-code` for deep code recovery.

---

## 5. Prerequisites

- `terminal` — always available; every forensic tool runs here.
- Memory: `volatility3` (`vol.py`).
- YARA/Sigma: `yara`, `sigma-cli`/`pySigma`.
- Network: `tshark` for PCAP, `zeek` when the capture has flow logs.
- Logs/artifacts: `jq`, `ripgrep`; timeline work benefits from `ripgrep` over raw JSON.
- Disk/hashes: `sleuthkit` for images, `sha256sum` for evidence integrity.
- A case directory as the write target; evidence itself stays read-only.

Hash before and after every step that could touch an artifact, and record it in the evidence register.

---

## 6. Tool mapping

Which Snxx tool carries each step. Prefer the native tools over raw shell utilities; run third-party CLIs inside `terminal`.

| Step | Snxx tool |
|---|---|
| Run the forensic tool (volatility, yara, sigma, tshark) | `terminal` |
| Read an artifact, log, or hex excerpt | `read_file` |
| Pivot across a log set for one indicator | `search_files` |
| Hash the artifact before and after any step | `terminal` — `sha256sum` |
| Write the timeline, evidence register, and findings | `write_file` / `patch`, then `read_file` to verify |
| Triage several artifacts in parallel | `delegate_task` |

---

## 7. Core workflow

### F0 — Acquire and preserve

- Record authority, scope, and data sources.
- Hash every image, dump, capture, and export; store the hash with the artifact.
- Work on copies; keep originals read-only.
- Record acquisition time, host, operator, tool, and method.
- Create an evidence register with `E-*`, `F-*`, and `P-*` identifiers.

### F1 — Triage and scoping

- Establish the time window and the first known-bad event.
- Identify the hosts, accounts, and network flows that matter.
- Prefer high-signal artifacts first: process execution, persistence, authentication, network egress, and file writes.
- Separate “confirmed compromised” from “suspicious but unproven.”
- If the scope is still unknown, state the next acquisition needed rather than guessing.

### F2 — Analyze

- Correlate at least two independent artifact types for a behavioral claim.
- For malware, combine static metadata, dynamic behavior, and host/network artifacts.
- For PCAP, reconstruct the session and map it to a process/host where possible.
- For memory, record the profile, symbols, and volatility version.
- For logs, preserve the original format and timezone; normalize only in a derived copy.

### F3 — Build the timeline

- Use UTC in the working timeline; record source timezone and conversion.
- Include both attacker and defender actions.
- Mark inferred timestamps explicitly; do not silently fill gaps.
- Identify the earliest decisive artifact and the stage where it appears.
- Reconcile conflicting timestamps instead of picking the convenient one.

### F4 — Findings and confidence

- Each finding cites evidence IDs and states confidence.
- Separate observation (“process X wrote Y”) from interpretation (“this is lateral movement”).
- For attribution, distinguish technical indicators from actor attribution; the latter needs corroborated intelligence.
- Record what was not available and how that limits the conclusion.

### F5 — Report and handoff

- Produce an executive summary, timeline, findings, evidence index, and containment recommendations.
- Include detection opportunities (Sigma/YARA candidates) with false-positive notes.
- Preserve the evidence package and hash manifest.
- Hand off to `red-reverse`/`re-code` for deep code questions, or `red-offensive` for authorized remediation testing.

---

## 8. Evidence contract

| Item | Meaning |
|---|---|
| `E-*` | Evidence: image, dump, PCAP, log export, registry hive, memory sample |
| `F-*` | Finding: interpretation supported by evidence |
| `P-*` | Path: chronology or causal chain from evidence to finding |
| `H-*` | Hash/manifest entry for integrity |

Every artifact needs a source, acquisition time, hash, and storage location. Every finding needs at least one `E-*`. Every timeline entry needs a timestamp, source, and confidence.

---

## 9. Output contract

```text
# DFIR Report
## Authority and scope
## Executive summary
## Evidence register (E-*, H-*)
## Timeline (UTC)
## Findings (F-*)
## Detection opportunities
## Limitations and confidence
## Containment / remediation
## Handoff
```

---

## 10. Module boundaries and handoffs

| If the task becomes... | Hand off to |
|---|---|
| “Decompile this sample and recover the algorithm” | `red-reverse` or `re-code` |
| “Build an exploit from this vulnerability” | `red-offensive` |
| “Test the web app that was breached” | `red-web` |
| “Extract the firmware or mobile package” | `red-hardware` |
| “This is a CTF forensics challenge” | `red-ctf` |
| “Review the finished case package” | `04-case-review.md` (this module) |

Do not use CTF flag assumptions in a real incident, and do not treat a real incident as a sandbox.

---

## 11. Reference index

| # | Reference | Covers |
|---|---|---|
| 00 | `00-digital-forensics.md` | Memory, disk, timeline, PCAP, artifact triage, evidence preservation |
| 01 | `01-malware-analysis.md` | Static/dynamic/behavioral analysis, IOCs, YARA/Sigma, anti-analysis |
| 02 | `02-threat-hunting.md` | Hypothesis-driven hunting, SIEM queries, detection validation |
| 03 | `03-threat-intelligence.md` | IOC enrichment, source preservation, corroboration, attribution limits |
| 04 | `04-case-review.md` | Scope readiness, Evidence → Finding → Path traceability, report handoff |

Reference headers record the source path, commit, and license. Nested references and scripts are named as code paths and are not included.

---

## 12. Safety and limitations

- Evidence handling is jurisdiction- and policy-sensitive; follow the organization’s legal/IR process.
- The source skills do not include a full artifact parser suite; Volatility, plaso, Zeek, and similar tools are external dependencies.
- Malware execution is never automatic. Use an isolated lab and explicit approval.
- Threat-intelligence sources can be wrong or stale; corroborate before attribution.
- This module does not replace `re-code` for deep single-sample reverse engineering.

---

## 13. Adoption notes
**Opt-in / opt-out.** This module is an *optional* skill: it is not active until it is
installed (`snxx skills install official/<category>/<path>`) and it can be switched off again
without uninstalling — add its name to `skills.disabled` in `config.yaml`:

```yaml
skills:
  disabled: [red-forensics]
```

`skills.disabled` matches the declared frontmatter name, and it is applied on every
`skills_list` / `skill_view` call, so a disabled module stays out of the index and out of
the model's reach. `skills.platform_disabled` does the same per platform.


Installed path:

<!-- ascii-guard-ignore -->
```text
optional-skills/security/forensics/red-forensics/
├── SKILL.md
└── references/
    ├── 00-digital-forensics.md
    ├── ...
    └── 04-case-review.md
```
<!-- ascii-guard-ignore-end -->

Open items (post-adoption):

1. The split against the `re-code` pilot is settled: `re-code` is the malware/RE depth, this module is DFIR and case handling.
2. Add an evidence-handling appendix if the organization has legal or chain-of-custody rules.
3. Tool dependencies (Volatility, plaso, Zeek, YARA, Sigma) are host-provided, never auto-installed.

---

## 14. Review checklist

- [x] `SKILL.md` and 5 references exist.
- [x] Source repo, commit, license, and per-file provenance are recorded.
- [x] Frontmatter matches the SNXX schema (description &lt;= 60 chars, tags, resolvable `related_skills`).
- [x] `## Prerequisites` and `## 6. Tool mapping` name the native Snxx tools.
- [x] The authorization gate is explicit and hard to skip.
- [x] The opt-in/opt-out example names THIS module.
- [x] Contract test: `tests/skills/test_red-forensics_skill.py`.
- [x] No source script was executed; no `external_dirs` is used.
- [x] `re-code` is documented as a separate skill.
- [x] Remaining: The split against the `re-code` pilot is settled: `re-code` is the malware/RE depth, this module is DFIR and case handling.
- [x] Remaining: Add an evidence-handling appendix if the organization has legal or chain-of-custody rules.
