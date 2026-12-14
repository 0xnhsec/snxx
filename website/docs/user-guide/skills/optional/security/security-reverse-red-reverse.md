---
title: "Red Reverse — Reverse compiled binaries, native code, and obfuscation"
sidebar_label: "Red Reverse"
description: "Reverse compiled binaries, native code, and obfuscation"
---

{/* This page is auto-generated from the skill's SKILL.md by website/scripts/generate-skill-docs.py. Edit the source SKILL.md, not this page. */}

# Red Reverse

Reverse compiled binaries, native code, and obfuscation.

## Skill metadata

| | |
|---|---|
| Source | Optional — install with `snxx skills install official/security/red-reverse` |
| Path | `optional-skills/security/reverse/red-reverse` |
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

# Red Reverse


This is the first consolidated module for the RedWolf modularization. It replaces the need to load a dozen separate reverse-engineering skills for a typical binary-analysis task, while keeping the detailed playbooks in `references/`.

The source material is `zhaoxuya520/reverse-skill` at commit `4b8c6ec` (MIT). The twelve references are copies; their individual headers record the exact source path. Most references retain the source language (primarily Chinese). Links to files outside this pilot were converted to code paths; normalize the language before wide use.

---

## 1. Authorization and safety gate

This skill is for **authorized** work only: a local sample you own, an isolated lab, a CTF/crackme/wargame, a training target, or an explicitly authorized engagement.

Before ACT, confirm all of the following:

1. **Target and scope are explicit.** You know the sample path or target identity and why it is in scope.
2. **Authorization is recorded.** For an engagement, the scope/authorization note exists. For a local sample, the sample is identified as local/offline.
3. **The environment is appropriate.** Prefer an isolated VM or disposable analysis host. Do not execute an unknown sample on a production host.
4. **The original is read-only.** Hash it, copy it, and analyze the copy. Never patch, rename, or execute the original in place.
5. **No uncontrolled network.** Do not let a sample contact the internet unless the scope explicitly allows it and the environment is contained.

Stop at read-only triage if any of these are missing. Do not use “it is probably a CTF” as a substitute for authorization when the target is not actually local or explicitly scoped.

Additional boundaries:

- Do not upload samples to public decompiler or sandbox services without explicit approval.
- Do not use this module to build credential theft, persistence, or destructive capability against a real target.
- If the task is exploitation after the binary is understood, hand off to `red-offensive`.
- If the task is malware behavior/IR rather than code understanding, hand off to `red-forensics`.

---

## 2. When to use this module

Use it when the main job is to understand a compiled or obfuscated artifact:

- PE/ELF/Mach-O, DLL/SO/DYLIB, firmware, or an embedded image;
- .NET/C#, Go, Rust, Swift, Kotlin/JVM, or other compiled languages;
- packed, virtualized, control-flow-flattened, or otherwise obfuscated code;
- a mobile package where the real work is in native code;
- a custom protocol or binary format that must be reconstructed;
- two versions of a binary where symbols or functions must be migrated;
- a suspicious binary where the first question is “what does it do?”

Trigger phrases (the index shows only the first line of this description, so match on these after loading):

- “reverse engineer [binary]”
- “analyze this binary”
- “decompile [file]”
- “find the password in this binary”
- “bypass anti-debug”
- “deobfuscate [binary]”
- “compare binary versions”
- “analyze a .NET binary”
- “analyze a Go or Rust binary”
- “firmware reverse engineering”
- “protocol reverse engineering”

## 3. When not to use it

| Situation | Use instead |
|---|---|
| Live web/API, no source access | `web-pentest` |
| Source code, API schema, or dependency review | `red-web` |
| Firmware extraction, filesystem unpacking, emulation, or device/radio work | `red-hardware` |
| Disk, memory, PCAP, or log forensics | `red-forensics` |
| Exploit development after the vulnerability is understood | `red-offensive` |
| Pure crypto/decoding with no binary to reverse | A crypto/stego workflow; not this module |
| CTF contest orchestration across many categories | `red-ctf` |
| Deep single-sample malware/firmware case where a dedicated playbook is better | The `re-code` pilot; keep it separate for now |

---

## 4. Quick routing

Read only the references needed for the current phase. Do not load all twelve by default.

| Signal | Read first | Why |
|---|---|---|
| New unknown sample, no hypothesis | `00-reverse-engineering.md`, then `01-re-agent-workflow.md` | Broad map and staged workflow |
| Need stage gates, handoff, or evidence discipline | `01-re-agent-workflow.md` | Triage → static → dynamic → synthesis |
| Non-PE format: script, Office, APK, WASM, PDF, Java, installer | `02-nonpe-format-cookbook.md` | Format-specific recipes |
| OLLVM, control-flow flattening, opaque predicates | `03-ollvm-deobfuscation.md` | Deobfuscation tool selection |
| LLM-assisted decompilation or semantic recovery | `04-ai-assisted-re.md` | Current AI-RE techniques and limits |
| IDA Pro is available or the task is IDA-specific | `05-ida-reverse.md` | IDA/MCP workflow and Windows caveats |
| Free/headless/batch decompilation, no IDA | `06-ghidra-reverse.md` | Ghidra GUI/headless |
| Binary Ninja IL, data flow, or cross-checking | `07-binary-ninja-reverse.md` | HLIL/MLIL/LLIL and API |
| CLI-only environment, automation, r2pipe | `08-radare2.md` | radare2 reconnaissance and scripting |
| Two versions, missing symbols, patch diff | `09-binary-diff.md` | Symbol migration and structured diff |
| .NET/C# assembly, dnSpyEx, de4dot, Sharp* tooling | `10-dotnet-reverse.md` | Managed-code workflow |
| Stripped Go/Rust, runtime recovery, panic strings | `11-go-rust-reverse.md` | Go/Rust-specific recovery |

Phase 2 candidates are listed in section 10. Until they are added, use the source repository for macOS, JavaScript, DSL/VM, protocol, thick-client, and browser-extension cases.

---

## 5. Prerequisites

- `terminal` — always available; the primary triage surface.
- Static tools (any subset, host-provided): `file`, `strings`, `readelf`, `objdump`, `nm`, `rabin2`/`r2` (radare2).
- Decompilers (optional, pick one per task): IDA Pro (`ida-reverse` MCP), Ghidra (`ghidra-reverse` MCP), Binary Ninja (`binary-ninja-reverse` MCP).
- Dynamic work (optional, lab only): `frida`, `ltrace`, `strace` — never on an untrusted sample outside an isolated VM.
- Language-specific: `.NET` → `ilspycmd`/`dnSpy`; Go → `go tool objdump`; Rust → `rustfilt`.
- Python 3 for the helper scripts shipped with this module.

If a decompiler is missing, fall back to `terminal` triage and say which conclusions stay unverified.

---

## 6. Tool mapping

Which Snxx tool carries each step. Prefer the native tools over raw shell utilities; run third-party CLIs inside `terminal`.

| Step | Snxx tool |
|---|---|
| Triage a file (type, headers, sections, strings) | `terminal` — `file`, `strings`, `readelf`, `objdump` |
| Read a saved listing or decompiler export | `read_file` |
| Look for a symbol/pattern across sources | `search_files` (sources) · `terminal` + `strings` (binaries) |
| Disassemble / decompile | `terminal` (`r2 -N`, `objdump`) or the vendor MCP (`ida-reverse`, `ghidra-reverse`, `binary-ninja-reverse`) |
| Trace or hook (lab only) | `terminal` — `frida`, `ltrace`, `strace` |
| Compare two builds | `terminal` (diff of the two artifacts) + `read_file` for each side |
| Write the report into the case dir | `write_file` / `patch`, then `read_file` to verify |
| Parallel triage of several samples | `delegate_task` |

---

## 7. Core workflow

### R0 — Scope and evidence setup

- Record target path/identity, hash, size, source, and authorization status.
- Work on a copy; keep the original read-only.
- Create or reuse an evidence directory. Name evidence items (`E-*`) and findings (`F-*`) so the final report can trace them.
- Record tool versions and command lines. If a step cannot be reproduced, say so.

### R1 — Triage (time-boxed)

Goal: identify the artifact type and the cheapest path to an answer.

```bash
file target
sha256sum target
strings -a -n 4 target | head -100
rabin2 -I target          # if radare2 is installed
readelf -h target         # ELF
objdump -f target         # PE/ELF overview
checksec --file=target    # ELF hardening, if available
```

Look for:

- format, architecture, bitness, endianness, packing/entropy signals;
- plaintext flags, URLs, error messages, library names, runtime fingerprints;
- .NET CLR, Go build IDs, Rust panic strings, Swift/Objective-C metadata;
- anti-debug, anti-VM, anti-DBI, self-modifying code, or VM dispatch loops;
- whether a dynamic shortcut (ltrace/strace/Frida/angr) is likely to answer faster.

If triage gives a unique next step, continue. If two or more evidence-supported branches lead to different actions, stop and present the smallest decision menu.

### R2 — Static analysis

- Map entry points, imports/exports, strings, sections, and cross-references.
- Use the best available decompiler: IDA (`05`), Ghidra (`06`), Binary Ninja (`07`), or radare2 (`08`).
- Name functions and types as you learn; keep a hypothesis log.
- For obfuscated code, switch to `03` before spending hours on manual cleanup.
- For non-PE formats, use `02` to avoid forcing a PE workflow onto a script, document, or package.
- For .NET or Go/Rust, use `10` or `11` early; generic decompilation is often the wrong entry point.

### R3 — Dynamic analysis

- Use only an isolated environment and a copy of the sample.
- Prefer the least invasive observation first: `ltrace`, `strace`, debugger breakpoints, then instrumentation.
- Capture inputs, outputs, memory at comparison points, and any generated files.
- Do not let the sample modify the host or contact the network unless the scope allows it.
- If dynamic tooling is not in this pilot, use the source repository's `tools-dynamic.md`, `anti-analysis.md`, and `patterns*.md` until Phase 2 adds them.

### R4 — Deep dive

Choose one or more:

- deobfuscation and control-flow recovery (`03`);
- custom VM/bytecode lifting (source repo: `dsl-vm-reverse`);
- protocol/format reconstruction (`protocol-reverse` in Phase 2);
- binary diff and symbol migration (`09`);
- language/runtime recovery (`10`, `11`, or source `languages*.md`);
- mobile/firmware/hardware pivot → `red-hardware`.

### R5 — Synthesis and report

Produce:

- a short answer to the original question;
- the evidence chain for each claim;
- the commands/scripts needed to reproduce the result;
- unresolved unknowns and confidence;
- the smallest next action if the task is not complete.

Do not claim “the binary is safe,” “the sample is benign,” or “the flag is X” without evidence. Absence of observed behavior is not proof of absence.

---

## 8. Evidence contract

Use a simple, consistent record:

| Item | Meaning |
|---|---|
| `E-*` | Evidence: command output, hash, screenshot, memory dump, trace, decompiler export |
| `F-*` | Finding: an interpretation supported by one or more evidence items |
| `P-*` | Path: the chain from evidence to finding to the final answer |

Every finding must point to evidence. Every report claim must point to a finding or explicitly say “unknown.” Record:

- sample hash and size;
- tool name/version and exact command;
- input and environment assumptions;
- timestamp and operator;
- output location;
- whether the step is reproducible.

---

## 9. Output contract

A complete `red-reverse` result should contain:

1. **Scope and authorization** — what was analyzed and why it is allowed.
2. **Sample metadata** — hash, format, architecture, compiler/runtime hints.
3. **Method** — triage, static, dynamic, and any tool pivots.
4. **Evidence** — commands, outputs, and artifacts.
5. **Findings** — each with confidence and evidence links.
6. **Limitations** — what was not tested, what is assumed, what remains unknown.
7. **Handoff** — next module if the task moves beyond reverse engineering.

Suggested report skeleton:

```text
# Reverse Engineering Report
## Scope and authorization
## Sample metadata
## Executive answer
## Method
## Evidence
## Findings
## Limitations
## Handoff / next actions
```

---

## 10. Tool selection

| Tool | Use it when | Reference |
|---|---|---|
| IDA Pro | Interactive decompilation, mature HLIL, existing IDA workflow | `05-ida-reverse.md` |
| Ghidra | Free/open, headless batch, no IDA license | `06-ghidra-reverse.md` |
| Binary Ninja | IL/data-flow analysis, API automation, independent cross-check | `07-binary-ninja-reverse.md` |
| radare2 | CLI-only, automation, r2pipe, quick recon | `08-radare2.md` |
| BinDiff/Diaphora-style diff | Two versions, symbol migration, patch analysis | `09-binary-diff.md` |
| dnSpyEx/de4dot | .NET/C# managed code | `10-dotnet-reverse.md` |
| GoReSym/runtime tooling | Stripped Go/Rust | `11-go-rust-reverse.md` |
| LLM-assisted decompilation | Semantic recovery, verification loops | `04-ai-assisted-re.md` |

Rules:

- Prefer local/offline tools.
- Do not upload a sample to a public service just to get a decompilation.
- Cross-check a surprising decompiler result with a second tool before acting on it.
- If a GUI tool is unavailable, use Ghidra headless or radare2 rather than guessing addresses.

---

## 11. Reference index

| # | Reference | Covers |
|---|---|---|
| 00 | `00-reverse-engineering.md` | Broad RE map, quick wins, tool pointers, initial analysis, common patterns |
| 01 | `01-re-agent-workflow.md` | Stage gates, transition handoff, evidence discipline, anti-analysis recipes |
| 02 | `02-nonpe-format-cookbook.md` | Scripts, Office, APK, WASM, PDF, Java, installers, and other non-PE formats |
| 03 | `03-ollvm-deobfuscation.md` | OLLVM/control-flow flattening tool selection and deobfuscation workflow |
| 04 | `04-ai-assisted-re.md` | LLM decompilation, multi-agent verification, semantic recovery limits |
| 05 | `05-ida-reverse.md` | IDA Pro/MCP workflow, Windows scripts, common failure modes |
| 06 | `06-ghidra-reverse.md` | Ghidra GUI/headless, auto-analysis, batch decompilation |
| 07 | `07-binary-ninja-reverse.md` | Binary Ninja HLIL/MLIL/LLIL, API, MCP/HTTP |
| 08 | `08-radare2.md` | radare2 reconnaissance, functions, patching, automation |
| 09 | `09-binary-diff.md` | Cross-version symbol migration and structured binary diff |
| 10 | `10-dotnet-reverse.md` | .NET/C#, dnSpyEx, de4dot, Sharp* tools, obfuscators |
| 11 | `11-go-rust-reverse.md` | Stripped Go/Rust runtime recognition and recovery |

Reference headers contain the exact source path, source commit, and license note. References are copied with a source header and link normalization; files outside this pilot are named as code paths.

---

## 12. Known gaps (Phase 2)

The first module intentionally does not include:

- macOS/Mach-O (`macos-reverse`);
- JavaScript/front-end reversing (`js-reverse`);
- DSL/custom VM reversing (`reverse-engineering/dsl-vm-reverse`);
- protocol reversing (`protocol-reverse`);
- thick-client analysis (`thick-client`);
- browser-extension analysis (`browser-extension-reverse`);
- dynamic tooling, anti-analysis, pattern libraries, and language deep-dives from the source `references/` and sibling files;
- internal tool cheatsheets and scripts (`ida-mcp-cheatsheet.md`, `radare2/cheatsheet.md`, `dotnet-reverse/references/*`);
- APK/mobile/firmware/hardware deep-dives → `red-hardware`; this module keeps only the code-level view.

Do not silently claim full coverage of the 88-skill `reverse-skill` repository. This module is a **12-reference Phase 1** and should be reviewed before expansion.

---

## 13. Adoption notes
**Opt-in / opt-out.** This module is an *optional* skill: it is not active until it is
installed (`snxx skills install official/<category>/<path>`) and it can be switched off again
without uninstalling — add its name to `skills.disabled` in `config.yaml`:

```yaml
skills:
  disabled: [red-reverse]
```

`skills.disabled` matches the declared frontmatter name, and it is applied on every
`skills_list` / `skill_view` call, so a disabled module stays out of the index and out of
the model's reach. `skills.platform_disabled` does the same per platform.


Installed path:

<!-- ascii-guard-ignore -->
```text
optional-skills/security/reverse/red-reverse/
├── SKILL.md
└── references/
    ├── 00-reverse-engineering.md
    ├── ...
    └── 11-go-rust-reverse.md
```
<!-- ascii-guard-ignore-end -->

Open items (post-adoption):

1. Phase 2 references (macOS/Mach-O, JavaScript, DSL/VM, protocol, thick client, browser extension, per-language deep dives) are not included yet.
2. Most references keep the source language (primarily Chinese); normalize before wide use.
3. Source scripts and nested references are named as code paths, not copied.
4. `re-code` stays a separate skill (the deep RE pilot) and is not folded into this module.
5. `web-pentest` merge stays separate; web testing is not folded into this module.

---

## 14. Review checklist

- [x] `SKILL.md` and 12 references exist.
- [x] Source repo, commit, license, and per-file provenance are recorded.
- [x] Frontmatter matches the SNXX schema (description &lt;= 60 chars, tags, resolvable `related_skills`).
- [x] `## Prerequisites` and `## 6. Tool mapping` name the native Snxx tools.
- [x] The authorization gate is explicit and hard to skip.
- [x] The opt-in/opt-out example names THIS module.
- [x] Contract test: `tests/skills/test_red-reverse_skill.py`.
- [x] No source script was executed; no `external_dirs` is used.
- [x] Phase 1 scope and Phase 2 gaps are stated.
- [x] Remaining: Phase 2 references (macOS/Mach-O, JavaScript, DSL/VM, protocol, thick client, browser extension, per-language deep dives) are not included yet.
- [x] Remaining: Most references keep the source language (primarily Chinese); normalize before wide use.
