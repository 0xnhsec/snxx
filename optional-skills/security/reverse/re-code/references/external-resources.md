# External Resources — Expansion Pack from `zhaoxuya520/reverse-skill`

This skill is intentionally self-contained — every reference doc under `references/` is enough to handle the core red team / malware analysis workflows this skill targets. But for advanced or specialized scenarios, this file routes you to the [zhaoxuya520/reverse-skill](https://github.com/zhaoxuya520/reverse-skill) project — a 48-module skill ecosystem maintained by the community that covers much more ground than any single skill could.

The upstream project is bilingual (Chinese + English). Several of its key modules have been adapted into English and added as references in this skill (see "Already Integrated" below). The remaining modules are listed here as pointers — when a task calls for them, consult the upstream directly.

## Repository Location

The upstream repo is public: <https://github.com/zhaoxuya520/reverse-skill>. Clone it
read-only wherever you keep third-party sources (outside the SNXX tree) and read the
module you need from its `skills/<module-name>/` directory.

Modules that SNXX already ships as native skills — `red-reverse`, `red-offensive`,
`red-web`, `red-forensics`, `red-hardware` — are the ones to prefer over the upstream
copies: they are the same material, already in English, already in this tree.

## Already Integrated (English Adaptations in This Skill)

Three modules from the upstream were adapted into English references in this skill:

| Upstream module | This skill's reference | Coverage |
|---|---|---|
| `edr-bypass-re/` | `references/edr-evasion.md` | EDR fingerprinting, hook extraction, unhook, direct/indirect syscall, ETW patch, AMSI bypass, call stack spoof |
| `dotnet-reverse/` | `references/dotnet-malware.md` | dnSpyEx workflow, de4dot deobfuscation, ConfuserEx / SmartAssembly / .NET Reactor handling, IL patching, Sharp* tool analysis |
| `mobile-reverse/` | `references/mobile-re.md` | Android APK + iOS IPA RE, Frida + Objection, SSL pinning bypass, root/jailbreak detection bypass, no-root deployment |

For these three topics, this skill is now self-sufficient. The upstream references are still useful as supplementary material (the upstream has more detail on some edge cases).

## Module Routing Table (48 modules in upstream)

When a task needs something beyond this skill's core scope, look up the right module below and consult the upstream module (`skills/<module>/`) or the matching SNXX module.

### Reverse Engineering Core

| Module | Triggers / Use when... | Upstream path | Local status |
|---|---|---|---|
| `reverse-engineering/` | GDB / Frida / angr / Unicorn / Qiling / anti-analysis / multi-language platform RE / CTF pattern library | `skills/reverse-engineering/` | Not integrated (our `references/static-analysis.md` covers native RE; our `references/dynamic-analysis.md` covers Frida/angr/unicorn) |
| `apk-reverse/` | Android APK unpack, jadx decompile, smali edit, Frida hook, repack and sign | `skills/apk-reverse/` | Partially covered by our `references/mobile-re.md` § Android |
| `dotnet-reverse/` | Managed PE RE, dnSpyEx + de4dot deobfuscation (ConfuserEx / SmartAssembly / Babel), IL patch, Sharp* red team tool analysis | `skills/dotnet-reverse/` | **Integrated** as `references/dotnet-malware.md` |
| `ida-reverse/` | IDA Pro MCP HTTP server (72 tools): decompile, disassemble, data-flow trace, xref | `skills/ida-reverse/` | Not integrated (our `references/tools-reference.md` has IDA keyboard shortcuts) |
| `ghidra-reverse/` | Open-source decompilation, headless, Ghidra MCP (entry point when IDA unavailable) | `skills/ghidra-reverse/` | Not integrated (our `references/tools-reference.md` has Ghidra headless basics) |
| `radare2/` | CLI binary recon, disassemble, patch: r2 / rabin2 / rasm2 / radiff2 | `skills/radare2/` | Not integrated (our `references/tools-reference.md` has r2 command quick reference) |
| `js-reverse/` | Browser-side signature locating, encrypted param analysis, runtime sampling, Node env reproduction | `skills/js-reverse/` | Not integrated (out of scope for this skill — see upstream) |
| `macos-reverse/` | macOS / Mach-O signatures, ObjC/Swift, LaunchAgent, macOS sample | `skills/macos-reverse/` | Not integrated (out of scope — see upstream for macOS-specific work) |
| `go-rust-reverse/` | Stripped Go/Rust binaries, pclntab, panic strings | `skills/go-rust-reverse/` | Not integrated (out of scope — see upstream for Go/Rust-specific patterns) |
| `browser-extension-reverse/` | Chrome/Firefox extensions, MV3 workers, permission surfaces | `skills/browser-extension-reverse/` | Not integrated (out of scope — see upstream) |
| `binary-diff/` | Symbol migration across versions, missing PDB derivation, batch function rename after updates | `skills/binary-diff/` | Not integrated (out of scope — see upstream) |
| `thick-client/` | Desktop C/S apps, local storage, IPC, update channels | `skills/thick-client/` | Not integrated (out of scope — see upstream) |

### Malware & Threat Analysis

| Module | Triggers / Use when... | Upstream path | Local status |
|---|---|---|---|
| `malware-analysis/` | Sample analysis six phases, YARA/Sigma, anti-analysis detection, sandbox orchestration | `skills/malware-analysis/` | **Heavily covered** by our `SKILL.md` 5-phase workflow + `references/yara-signature.md` |
| `edr-bypass-re/` | Red team: reverse EDR's hook table / ETW / AMSI, then write unhook / indirect syscall / ETW patch / call stack spoof | `skills/edr-bypass-re/` | **Integrated** as `references/edr-evasion.md` |
| `protocol-reverse/` | Custom binary protocols / Protobuf / gRPC / PCAP framing | `skills/protocol-reverse/` | Partially covered by our `references/c2-reversing.md` (more focus on C2; upstream is more general) |
| `threat-intelligence/` | Open-source IOC enrichment, campaign correlation, independent verification, intel handoff | `skills/threat-intelligence/` | Partially covered by our `references/campaign-mapping.md` (focuses on attribution; upstream also covers OSINT pipeline) |
| `threat-hunting/` | Hypothesis-driven hunting, Sigma detection engineering, blue-team validation | `skills/threat-hunting/` | Not integrated (blue-team focus; our skill is red-team-RE-anchored) |

### Exploitation & Firmware

| Module | Triggers / Use when... | Upstream path | Local status |
|---|---|---|---|
| `pwn-chain/` | From RE to usable exploit: stack/heap/kernel pwn, pwntools, libc-database, CTF-to-real-remote stabilization | `skills/pwn-chain/` | Not integrated (out of scope — see upstream for exploit dev workflow) |
| `patch-diff-exploit/` | N-day: locate vuln from vendor patch, write PoC, weaponize (vs `binary-diff` which is symbol migration) | `skills/patch-diff-exploit/` | Not integrated (out of scope — see upstream) |
| `firmware-pentest/` | OWASP FSTM 9 phases: extract → EMBA automation → Firmadyne/QEMU emulation → AFL++ fuzz → real-device exploit | `skills/firmware-pentest/` | Partially covered by our `references/triage.md §1.7`, `references/static-analysis.md §"Firmware RE"`, `references/dynamic-analysis.md §"Firmware emulation"` (upstream is deeper — full OWASP FSTM with EMBA + AFL++) |
| `hardware-security/` | UART/JTAG/SWD, read-only extraction, firmware handoff | `skills/hardware-security/` | Not integrated (out of scope — see upstream for hardware-level work) |

### Mobile

| Module | Triggers / Use when... | Upstream path | Local status |
|---|---|---|---|
| `mobile-reverse/` | Android + iOS: Frida/Objection dynamic instrumentation, SSL Pinning/Root/jailbreak detection bypass, OWASP MASTG | `skills/mobile-reverse/` | **Integrated** as `references/mobile-re.md` |
| `apk-reverse/` | Android-specific deep dive: smali modification, repack-and-sign, Frida hooks at smali level | `skills/apk-reverse/` | Partially covered (our `references/mobile-re.md` covers APK workflow; upstream is Android-only-deep) |

### Pentest, Adversary Simulation & Attack Chains

| Module | Triggers / Use when... | Upstream path | Local status |
|---|---|---|---|
| `attack-chain/` | Multi-stage attack path planning and execution command center; full pentest, HW exercise, external-to-DC chain | `skills/attack-chain/` | Not integrated (out of scope — our skill is per-sample RE, not multi-stage operation) |
| `pentest-tools/` | Nmap/Nuclei/SQLMap/FFUF/Hashcat/Pentest Swarm etc., 20+ tools exposed to AI via MCP | `skills/pentest-tools/` | Not integrated (out of scope — pentest tool orchestration, not RE) |
| `windows-ad/` | Kerberos, AD CS, BloodHound, relay and domain paths | `skills/windows-ad/` | Not integrated (out of scope — AD pentest) |
| `cloud-k8s/` | IMDS/IAM, container escape surface, Kubernetes RBAC | `skills/cloud-k8s/` | Not integrated (out of scope — cloud pentest) |
| `ot-ics/` | Purdue zones, PLC/SCADA, passive-first assessment | `skills/ot-ics/` | Not integrated (out of scope — OT/ICS) |
| `wifi-wireless/` | Authorized wireless assessment, handshake/PMKID, lab rules | `skills/wifi-wireless/` | Not integrated (out of scope — wireless) |
| `radio-sdr/` | Authorized RF research, default receive-only | `skills/radio-sdr/` | Not integrated (out of scope — RF) |

### Code Audit, Supply Chain & Software Security

| Module | Triggers / Use when... | Upstream path | Local status |
|---|---|---|---|
| `code-audit/` | Semgrep/CodeQL, white-box, dangerous API and auth review | `skills/code-audit/` | Not integrated (out of scope — source code SAST, not binary RE) |
| `supply-chain-security/` | SBOM/SCA/CI-CD pipeline: dependency scan, container security, build integrity, vulnerability reachability | `skills/supply-chain-security/` | Not integrated (out of scope — supply chain) |

### API, Email, Identity, Database

| Module | Triggers / Use when... | Upstream path | Local status |
|---|---|---|---|
| `api-security/` | REST/GraphQL/WebSocket full-protocol: BOLA/IDOR, JWT/OAuth attacks, 10-phase methodology | `skills/api-security/` | Not integrated (out of scope — API pentest) |
| `email-security/` | Phishing tear-down, SPF/DKIM/DMARC, BEC | `skills/email-security/` | Not integrated (out of scope — email infra) |
| `identity-federation/` | SAML/OIDC/OAuth SSO flow and misconfig | `skills/identity-federation/` | Not integrated (out of scope — federation) |
| `database-security/` | MySQL/PG/MSSQL/Mongo/Redis exposure and config | `skills/database-security/` | Not integrated (out of scope — DB pentest) |

### LLM/AI & Specialized

| Module | Triggers / Use when... | Upstream path | Local status |
|---|---|---|---|
| `llm-security/` | OWASP LLM + ASI Top 10: prompt injection, tool abuse, memory poisoning, agent hijack, system prompt extraction | `skills/llm-security/` | Not integrated (out of scope — AI security testing) |
| `browser-automation/` | Browser actions (Playwright) + Windows desktop app actions (OpenReverse UIA/CUA) + network observation | `skills/browser-automation/` | Not integrated (out of scope — UI automation) |

### Forensics, Reporting & Documentation

| Module | Triggers / Use when... | Upstream path | Local status |
|---|---|---|---|
| `digital-forensics/` | Memory/disk timeline, PCAP trace, IR preservation | `skills/digital-forensics/` | Not integrated (out of scope — IR forensics, not RE) |
| `case-review/` | Validate scope, Evidence→Finding→Path traceability, workitems, timeline, artifact hash | `skills/case-review/` | Not integrated (out of scope — case review for the upstream's ops contract) |
| `docs-generator/` | Auto-generate RE reports, pentest reports, CTF writeups, signature-RE reports after task completion | `skills/docs-generator/` | Partially covered by our `assets/report-template.md` (upstream is more elaborate) |
| `diagram-generator/` | Generate Mermaid/Graphviz/PlantUML diagrams from natural language | `skills/diagram-generator/` | Partially covered by our `scripts/attack_flow.py` (kill chain diagram only; upstream is general-purpose) |

### CTF, Ops & Other

| Module | Triggers / Use when... | Upstream path | Local status |
|---|---|---|---|
| `ctf-sandbox/` | Single PRIMARY entry; downstream still in sidecar `../CTF-Sandbox-Orchestrator/` | `skills/ctf-sandbox/` | Not integrated (out of scope — CTF sandbox orchestration) |
| `field-journal/` | Per-engagement journal; appended after each engagement | `skills/field-journal/` | Not integrated (out of scope — upstream's engagement-journal system) |
| `ops/` | Scope / evidence chain / roles / timeline / identity / skill supply chain | `skills/ops/` | Not integrated (out of scope — upstream's operating contract) |

## How To Use The Upstream

When the task calls for a module that's "Not integrated" in the table above:

1. **Read the upstream `SKILL.md` first** — it sets the workflow contract for that module.
2. **Then read the relevant `references/*.md` files** in that module's directory.
3. **Adapt the workflow to your task** — the upstream uses a stricter ops contract (auth/scope gating, evidence→finding→path traceability, case-review) that you can apply selectively.

Example flow:

```
User: "I need to do a 1-day exploit on this kernel patch I just got."

This skill's role: identify this is patch-diff-exploit work (out of scope for our 5-phase RE workflow)
→ consult the upstream `patch-diff-exploit` module, or the `red-offensive` skill
→ read references in that module's references/ directory
→ adapt that workflow to the user's specific patch
→ produce output (PoC, advisory) per the upstream's workflow
```

## What This Skill Does NOT Pull From The Upstream

The upstream has features this skill intentionally does NOT replicate:

- **Strict ops contract** — upstream gates all target ACT on `auth=granted` + valid network profile; this skill uses the authorized-research posture from `references/ethics-roe.md`.
- **Case-review and field-journal** — upstream maintains per-engagement journals and case review; this skill uses a case log inside the engagement directory for simpler cross-agent coordination.
- **MCP-first tooling** — upstream exposes tools (dnSpy, IDA, Ghidra, Burp) via MCP servers; this skill assumes the user has the tools installed locally and just needs the workflow + commands.
- **Tool-index bootstrap** — upstream generates `tool-index.md` per machine; this skill lists tools inline in `references/tools-reference.md`.

If you need any of those features, adopt the upstream directly (it's MIT licensed, drop-in to any AI coding agent that supports skills).

## Why Two Skills instead Of One?

The two projects serve different audiences:

| | This skill (`re-code`) | Upstream (`zhaoxuya520/reverse-skill`) |
|---|---|---|
| **Audience** | Red teamer needing a single, self-contained RE skill | Multi-tool AI coding agent operator wanting a 48-module ecosystem |
| **Posture** | Authorized research with explicit scope | Authorized red team / purple team only (stricter auth gating) |
| **Scope** | Per-sample RE workflow: triage → static → dynamic → campaign → reporting | Per-engagement: scope → route → execute → evidence → case-review → report |
| **Languages** | English (with bilingual upstream as expansion pack) | Bilingual (Chinese + English) |
| **Tool assumption** | User has tools installed locally | Tools exposed via MCP; bootstrap will install if missing |
| **Best for** | "I have a sample, walk me through RE'ing it" | "I have an engagement, walk me through the full case lifecycle" |

Use this skill as the entry point; use the upstream when this skill routes you to it.

## Keeping The Upstream Updated

The upstream is actively maintained. To refresh the local clone:

```bash
cd <path where you cloned the upstream repo>
git pull origin main
```

After pulling, check `CHANGELOG.md` for new modules or reference updates that may be worth adapting into this skill.

## License

The upstream `zhaoxuya520/reverse-skill` is MIT licensed (see the upstream `LICENSE`). The English adaptations in this skill's `references/edr-evasion.md`, `references/dotnet-malware.md`, and `references/mobile-re.md` are derivative works attributed per the MIT license requirements.

This skill itself is also MIT licensed (consistent with the upstream).
