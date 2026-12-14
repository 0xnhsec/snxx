---
title: "Red Hardware — Assess mobile apps, firmware, hardware, OT/ICS, and RF"
sidebar_label: "Red Hardware"
description: "Assess mobile apps, firmware, hardware, OT/ICS, and RF"
---

{/* This page is auto-generated from the skill's SKILL.md by website/scripts/generate-skill-docs.py. Edit the source SKILL.md, not this page. */}

# Red Hardware

Assess mobile apps, firmware, hardware, OT/ICS, and RF.

## Skill metadata

| | |
|---|---|
| Source | Optional — install with `snxx skills install official/security/red-hardware` |
| Path | `optional-skills/security/mobile-hardware/red-hardware` |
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

# Red Hardware


This module consolidates the mobile, firmware, hardware, OT/ICS, RF/SDR, and Wi-Fi skills from `reverse-skill`. It covers device and embedded trust boundaries; deep native-code analysis still belongs to `red-reverse`.

The seven references are copies at commit `4b8c6ec` (MIT). Source scripts, firmware images, and nested references are not copied.

---

## 1. Authorization and physical-safety gate

This module can affect physical devices, radio spectrum, and industrial processes. Before any active step, confirm:

1. **Asset authority** — you own the device/lab, or the site owner authorized the assessment in writing.
2. **Physical safety** — no test on a live medical, vehicular, utility, or safety system without a written safety plan and a rollback.
3. **RF authority** — transmission, jamming, and replay are legal/regulatory actions. Confirm the spectrum license, shielded lab, or explicit approval. Never jam or spoof outside a shielded lab.
4. **OT/ICS change control** — passive-first; no writes to PLCs, no firmware updates, and no network scans that can disturb legacy controllers without approval.
5. **Device risk** — unlocking, flashing, or probing can brick a device. Use a sacrificial unit and a recovery image.
6. **Privacy** — mobile app data may contain real user data; use test accounts and redact.

Stop if any are missing. “It is just a spare router” still needs ownership and a recovery plan.

Hard boundaries:

- Do not transmit on licensed spectrum without authorization.
- Do not connect an unknown device to a production network to “see what it does.”
- Do not bypass secure boot or flash firmware on a device you cannot restore.
- Do not run active OT scans without confirming the protocol and the maintenance window.
- Do not publish extracted credentials or user data.

---

## 2. When to use this module

Use it when the main job is a device, package, or embedded system:

- Android APK/AAB and iOS IPA triage, storage, transport, and platform protections;
- mobile native libraries and JNI/Objective-C/Swift boundaries;
- firmware images, partition tables, boot chains, update packages, and embedded configs;
- UART/JTAG/SWD discovery, debug pads, and secure-boot overview;
- OT/ICS Purdue-model zoning, PLC/SCADA exposure, and industrial protocols;
- RF/SDR signal identification and lab-only replay feasibility;
- Wi-Fi capture, WPA handshake analysis, rogue-AP research, and lab-only deauth testing.

Trigger phrases (the index shows only the first line of this description, so match on these after loading):

- “reverse an APK or IPA”
- “mobile app security assessment”
- “firmware extraction or emulation”
- “hardware debug interface UART JTAG”
- “OT or ICS security assessment”
- “radio SDR signal analysis”
- “Wi-Fi capture or wireless assessment”
- “IoT device security”

## 3. When not to use it

| Situation | Use instead |
|---|---|
| Deep binary decompilation of a native library | `red-reverse` |
| Web/API backend used by the mobile app | `red-web` |
| AD, cloud, Kubernetes, or enterprise identity | `red-offensive` |
| Malware/IR/forensic timeline | `red-forensics` |
| CTF mobile/firmware challenge with a flag | `red-ctf` (`07-mobile-ios-android`, `09-firmware-layout`) |
| Pure protocol RE with no device | `red-reverse` (Phase 2 protocol reference) |

Boundary rule: **red-hardware owns the device/platform layer**; **red-reverse owns the code layer**.

---

## 4. Quick routing

| Signal | Read first | Why |
|---|---|---|
| APK/AAB, smali, Frida, repackaging | `00-apk-reverse.md` | Android workflow and tooling |
| iOS/IPA, Objective-C/Swift, Keychain, deeplinks | `01-mobile-reverse.md` | iOS runtime and storage |
| Firmware image, partitions, boot chain, emulation | `02-firmware-pentest.md` | OWASP FSTM-style firmware workflow |
| UART/JTAG/SWD, debug pads, secure boot | `03-hardware-security.md` | Physical interface triage |
| PLC/SCADA, Purdue model, industrial protocols | `04-ot-ics.md` | Safe passive-first OT assessment |
| RF capture, SDR, replay feasibility | `05-radio-sdr.md` | Signal identification and lab constraints |
| Wi-Fi capture, handshake, rogue AP, deauth | `06-wifi-wireless.md` | Wireless assessment boundaries |

If the package is mobile but the real work is in a native `.so`, start with `00`/`01` for platform context, then hand off the native code to `red-reverse`.

---

## 5. Prerequisites

- `terminal` — always available; the primary surface for device and RF tooling.
- Mobile: `adb`, `frida`, `apktool`, `jadx`.
- Firmware: `binwalk`, `unblob`, `qemu-system-*`, plus a decompiler for the extracted filesystem (Ghidra/IDA).
- Hardware/bench: UART/JTAG adapter (`openocd`, `pyftdi`), and a **bench rig that is not mains-connected** for the electrical steps.
- RF: `rtl-sdr`, `hackrf`, `gqrx`/`inspectrum`, plus the target's SDR firmware.
- `web_extract` for vendor advisories and firmware release notes.

Never power a device from a live mains circuit while probing it; see the safety gate in section 1.

---

## 6. Tool mapping

Which Snxx tool carries each step. Prefer the native tools over raw shell utilities; run third-party CLIs inside `terminal`.

| Step | Snxx tool |
|---|---|
| Pull an APK/IPA, list device state | `terminal` — `adb`, `frida` |
| Extract and decompile firmware | `terminal` — `binwalk`, `unblob`, then a decompiler MCP |
| Capture/decrypt RF traffic | `terminal` — `rtl-sdr`, `hackrf`, `gqrx` |
| Read a vendor advisory or datasheet | `web_extract` |
| Inspect a saved artifact (dump, config, capture) | `read_file` |
| Hunt for a device/credential pattern across the case dir | `search_files` |
| Write findings and the bench notes | `write_file` / `patch`, then `read_file` to verify |
| Bench steps in parallel across devices | `delegate_task` |

---

## 7. Core workflow

### H0 — Authorization, lab, and recovery

- Record asset ownership, site authorization, RF/OT approvals, and the maintenance window.
- Prepare a sacrificial device or a restorable image; verify the recovery path before probing.
- Isolate the lab network and the RF shield.
- Create an evidence/asset register with model, firmware version, serial, and hash.

### H1 — Identify the surface

- For mobile: package ID, signing certificate, permissions, exported components, storage, transport, and platform protections.
- For firmware: vendor, model, version, update format, partition layout, and boot chain.
- For hardware: board markings, debug pads, serial headers, flash chips, and test points.
- For OT: network topology, Purdue level, protocols, and safety impact.
- For RF/Wi-Fi: frequency, modulation, channel, and legal constraints.

### H2 — Acquire

- Mobile: pull the installed package, decrypt if authorized, and record the acquisition method.
- Firmware: obtain the vendor update or dump the flash with a verified read; hash the image.
- Hardware: use a current-limited probe, document pinouts, and never guess voltage.
- OT: prefer mirrored traffic and read-only queries; do not scan fragile controllers.

### H3 — Static analysis

- Mobile: manifest, entitlements, strings, secrets, native libs, and hardcoded endpoints.
- Firmware: `binwalk`/`unblob`, filesystem extraction, init scripts, web server, credentials, and update signature checks.
- Hardware: identify components, debug interface, and secure-boot fuses.
- OT: protocol identification, default credentials, and exposure.
- RF: decode the capture and identify framing/checksum before replay.

### H4 — Dynamic / emulation

- Mobile: instrument with Frida on a test device; verify SSL pinning and root detection as hypotheses.
- Firmware: emulate the extracted rootfs or the full system only in an isolated lab.
- Hardware: use a logic analyzer or debugger; record the exact probe and voltage.
- OT: use a replica or vendor lab; do not experiment on a live process.
- RF: replay only in a shielded enclosure with authorization.

### H5 — Impact and report

- Prove the minimum impact: one canary file, one read-only register, one accepted frame.
- Do not brick, permanently modify, or leave a device in an unrecoverable state.
- Document the recovery/cleanup step and verify it.
- Hand off native code to `red-reverse`, backend to `red-web`, and incident evidence to `red-forensics`.

---

## 8. Evidence contract

| Item | Meaning |
|---|---|
| `E-*` | Evidence: package hash, firmware image, partition dump, logic capture, PCAP, RF IQ capture |
| `F-*` | Finding: interpretation supported by evidence |
| `P-*` | Proof: the minimum sequence that demonstrates impact |
| `R-*` | Recovery: how the device/lab was restored |

Record model, serial, firmware version, tool version, probe/pinout, voltage, and timestamp. Hash every image and capture.

---

## 9. Output contract

```text
# Device / Embedded Security Report
## Authorization and safety constraints
## Asset inventory
## Surface map
## Findings (F-*)
## Proof of impact (P-*)
## Evidence (E-*)
## Recovery and cleanup (R-*)
## Limitations
## Handoff
```

---

## 10. Module boundaries and handoffs

| If the task becomes... | Hand off to |
|---|---|
| Native code decompilation, obfuscation, binary diff | `red-reverse` |
| Mobile backend API testing | `red-web` |
| Enterprise identity/cloud path from a device | `red-offensive` |
| Malware/IR on a compromised device | `red-forensics` |
| CTF challenge with a flag | `red-ctf` |
| Protocol reconstruction of a custom frame | `red-reverse` (Phase 2) or `red-ctf` (`04-reverse-pwn-and-protocol`) |

---

## 11. Reference index

| # | Reference | Covers |
|---|---|---|
| 00 | `00-apk-reverse.md` | APK unpacking, jadx, smali, repackaging, Frida, native pivot |
| 01 | `01-mobile-reverse.md` | iOS/IPA, Objective-C/Swift, Keychain, deeplinks, pinning |
| 02 | `02-firmware-pentest.md` | Firmware extraction, filesystem, emulation, boot chain, OWASP FSTM |
| 03 | `03-hardware-security.md` | UART/JTAG/SWD, debug pads, secure boot, physical triage |
| 04 | `04-ot-ics.md` | Purdue model, PLC/SCADA exposure, industrial protocols, passive-first |
| 05 | `05-radio-sdr.md` | Signal identification, SDR capture, lab-only replay |
| 06 | `06-wifi-wireless.md` | Wi-Fi capture, WPA handshake, rogue AP, lab-only deauth |

Reference headers record the source path, commit, and license. Nested references and scripts are named as code paths and are not included.

---

## 12. Safety and limitations

- RF and OT actions have legal, physical, and safety consequences that a text skill cannot authorize.
- Firmware emulation is best-effort; a successful boot does not prove the device behavior.
- Mobile platform protections vary by OS version and vendor; verify on the target version.
- Tool availability differs: jadx, apktool, Frida, objection, binwalk/unblob, EMBA, Ghidra, QEMU, and SDR tooling are external.
- This module does not replace a hardware lab, a licensed spectrum plan, or an OT safety process.

---

## 13. Adoption notes
**Opt-in / opt-out.** This module is an *optional* skill: it is not active until it is
installed (`snxx skills install official/<category>/<path>`) and it can be switched off again
without uninstalling — add its name to `skills.disabled` in `config.yaml`:

```yaml
skills:
  disabled: [red-hardware]
```

`skills.disabled` matches the declared frontmatter name, and it is applied on every
`skills_list` / `skill_view` call, so a disabled module stays out of the index and out of
the model's reach. `skills.platform_disabled` does the same per platform.


Installed path:

<!-- ascii-guard-ignore -->
```text
optional-skills/security/mobile-hardware/red-hardware/
├── SKILL.md
└── references/
    ├── 00-apk-reverse.md
    ├── ...
    └── 06-wifi-wireless.md
```
<!-- ascii-guard-ignore-end -->

Open items (post-adoption):

1. Bench and RF tooling (adb, Frida, jadx, apktool, binwalk, unblob, rtl-sdr, hackrf) is host-provided; nothing is auto-installed.
2. Firmware extraction and emulation stay in an isolated bench — never mains-connected.
3. Deep firmware, protocol and hardware material from the upstream repo is not included yet.

---

## 14. Review checklist

- [x] `SKILL.md` and 7 references exist.
- [x] Source repo, commit, license, and per-file provenance are recorded.
- [x] Frontmatter matches the SNXX schema (description &lt;= 60 chars, tags, resolvable `related_skills`).
- [x] `## Prerequisites` and `## 6. Tool mapping` name the native Snxx tools.
- [x] The authorization gate is explicit and hard to skip.
- [x] The opt-in/opt-out example names THIS module.
- [x] Contract test: `tests/skills/test_red-hardware_skill.py`.
- [x] No source script was executed; no `external_dirs` is used.
- [x] Remaining: Bench and RF tooling (adb, Frida, jadx, apktool, binwalk, unblob, rtl-sdr, hackrf) is host-provided; nothing is auto-installed.
- [x] Remaining: Firmware extraction and emulation stay in an isolated bench — never mains-connected.
