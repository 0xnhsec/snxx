---
title: "Red Offensive — Plan authorized attacks and pwn/exploit development"
sidebar_label: "Red Offensive"
description: "Plan authorized attacks and pwn/exploit development"
---

{/* This page is auto-generated from the skill's SKILL.md by website/scripts/generate-skill-docs.py. Edit the source SKILL.md, not this page. */}

# Red Offensive

Plan authorized attacks and pwn/exploit development.

## Skill metadata

| | |
|---|---|
| Source | Optional — install with `snxx skills install official/security/red-offensive` |
| Path | `optional-skills/security/red-team/red-offensive` |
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

# Red Offensive


This module consolidates the offensive, non-web parts of `reverse-skill`: attack-path orchestration, Active Directory and identity, cloud/Kubernetes, exploit development, patch-diff weaponization, EDR/AV evasion research, and thick-client trust boundaries.

References `00`–`07` are copies of the source skills at commit `4b8c6ec` (MIT); `08`–`13` were added in-repo and carry their own provenance. Headers record it. Source scripts and nested references are not copied; they are named as code paths.

---

## 1. Authorization gate

This module is for **authorized** work only. Before any active step, confirm and record:

1. **Scope** — named targets, domains, IP ranges, accounts, and exclusions.
2. **Authorization** — a signed scope/authorization note or a lab/CTF ownership statement.
3. **Rules of engagement** — allowed techniques, forbidden techniques, time window, and emergency contact.
4. **Impact limits** — no destructive actions, no real-user lockout, no data exfiltration beyond the agreed proof.
5. **Evidence handling** — where credentials, tickets, and screenshots are stored and when they are destroyed.

Stop if any of these are missing. A lab you own or a CTF sandbox (use `red-ctf`) is acceptable; a random public host is not.

Hard boundaries:

- Do not test third-party SaaS, identity providers, or cloud accounts outside the written scope.
- Do not use real credentials beyond the minimum needed to prove a path.
- Do not leave persistence, backdoors, scheduled tasks, or modified ACLs behind after the test.
- Do not weaponize a patch diff against an unpatched production host; validate only in the authorized lab.
- Do not treat “the client said it is okay” in chat as a substitute for a scope record when the action is high impact.

---

## 2. When to Use This Module

Use it when the main job is adversary simulation or exploitation beyond a single web request:

- Active Directory, Kerberos, AD CS, NTLM relay/coercion, delegation, and identity federation;
- cloud IAM, metadata paths, Kubernetes RBAC, container escape prerequisites;
- exploit development from a known primitive (stack, heap, kernel, or logic);
- patch-diff analysis that must become a reproducible PoC;
- EDR/AV evasion research tied to a defensive hypothesis;
- desktop/thick-client trust boundaries, local storage, IPC, and update channels;
- multi-stage attack-path planning and reporting.

Trigger phrases (the index shows only the first line of this description, so match on these after loading):

- “authorized penetration test”
- “active directory attack path”
- “kerberos or AD CS abuse”
- “cloud or kubernetes privilege escalation”
- “exploit development”
- “format string exploit”
- “stack overflow / ret2win”
- “solve this pwn CTF binary”
- “patch diff to exploit”
- “EDR or AV evasion research”
- “windows shellcode or process injection”
- “thick client security testing”
- “lateral movement in scope”

## 3. When not to use it

| Situation | Use instead |
|---|---|
| Live web/API target, no source access | `web-pentest` |
| Source code, API schema, or dependency review | `red-web` |
| External estate recon: subdomain map, anonymous-service exposure, VDP/BBP disclosure report | `external-attack-surface-recon` |
| Understanding a binary before exploitation | `red-reverse` |
| Malware behavior, IR, disk/memory/PCAP forensics | `red-forensics` |
| Android/iOS app, firmware, hardware, OT/ICS, RF, Wi-Fi | `red-hardware` |
| CTF/AWD challenge with sandbox assumptions | `red-ctf` |
| Code review, SAST, dependency or LLM security | `red-web` |
| Pure reporting of an already-finished case | `red-forensics` (`04-case-review`) |

Boundary rule: **red-offensive proves access and privilege**; **red-web proves a web/API defect**; **red-reverse explains code**; **red-forensics explains behavior and evidence**.

---

## 4. Quick routing

Read only the reference needed for the current stage.

| Signal | Read first | Why |
|---|---|---|
| Multi-stage engagement, unclear entry, need a path plan | `00-attack-chain.md` | Chain planning, stage gates, evidence |
| AD, Kerberos, AD CS, delegation, relay, coercion | `01-windows-ad.md` and/or `02-identity-federation.md` | Identity attack surface |
| Cloud IAM, metadata service, Kubernetes RBAC, container escape | `03-cloud-k8s.md` | Cloud control-plane paths |
| Known memory-corruption primitive, need a working exploit | `04-pwn-chain.md` | Exploit engineering workflow |
| Format string, stack overflow, ret2win, or a CTF pwn binary | `04-pwn-chain.md` | Primitive-to-flag workflow and payload pitfalls |
| N-day, missing symbols, patch Tuesday, 1-day weaponization | `05-patch-diff-exploit.md` | Patch diff to PoC |
| Defensive product blocks the payload; need evasion research | `06-edr-bypass-re.md` | Hook/ETW/AMSI/syscall analysis |
| Desktop app, local storage, IPC, updater, or client-side trust | `07-thick-client.md` | Thick-client review |
| "Can someone take over my keyboard?" / local input-device access | `10-linux-input-takeover.md` | evdev/uinput/hidraw boundary, canary keylog, injection primitive |
| Shell on a jump host, internal segment unreachable, need exfil/pivot through an app RCE | `08-host-pivot-and-app-rce.md` | Operator↔pivot topology, stage-script pattern, headless RDP |
| Published PoC must run against a containerised lab, or a 0-day hunt on a patched build | `09-lab-rce-poc-benchmarks.md` | Profile/offset calibration, preflight, out-of-band proof, short-command takeover, negative control, source diff |
| Protocol/node implementation in a JVM chain node — prove or kill a precompile/VM logic bug | `11-java-tron-tvm-harness.md` | JDK-pinned build, fork-gate activation in tests, ABI calldata layout, deterministic JUnit evidence |
| Windows shellcode, PE loading, injection, EDR evasion from the local corpus | `13-windows-exploitation-corpus.md` | Verified source paths, surveyed-vs-read coverage table, per-build offset pitfalls, excluded material, gaps |
| Actually building/running a Windows technique (loader, injection, syscall, privesc, persistence) | `windows-exploitation` skill | Operational cards, preflight, verdict codes, detection mapping; this module keeps only the corpus map |

If two references are plausible, read the one that matches the **current blocker**, not the final objective.

---

## 5. Prerequisites

- `terminal` — always available; the primary surface for every tool below.
- Identity/AD: `impacket-psexec`/`ntlm-auth`-capable tooling, `bloodhound`/`ldap3` for graph work.
- Cloud/K8s: `kubectl`, `helm`, `aws`/`az`/`gcloud` CLIs — scoped to an authorized account.
- Exploit development: a compiler toolchain (`msbuild`, `mingw`, `gcc`), `gdb`, `pwntools`.
- EDR-evasion research: a **lab** Windows VM with the target EDR installed; never on a production endpoint.
- Thick-client work: the target binary plus the relevant `dnSpy`/`ILSpy`/Ghidra tooling.
- `web_extract` for public advisories and vendor documentation.

The authorization gate in section 1 is a hard stop: no scope, no work.

---

## 6. Tool mapping

Which Snxx tool carries each step. Prefer the native tools over raw shell utilities; run third-party CLIs inside `terminal`.

| Step | Snxx tool |
|---|---|
| Run the tool for a path step (AD query, k8s enumeration, exploit build) | `terminal` |
| Read configs, scripts, and logs that shape the path | `read_file` · `search_files` for the pivot |
| Public advisory or CVE detail for the technique | `web_extract` |
| Build the proof-of-concept payload | `write_file` / `patch` into a scratch dir, then `terminal` to test it |
| Record the attack path, evidence, and detection opportunities | `write_file` / `patch` into the case dir |
| Enumerate independent paths in parallel | `delegate_task` |

---

## 7. Core workflow

### O0 — Scope and baseline

- Write the scope record before touching a target: targets, exclusions, accounts, techniques, window, contact.
- Record the starting state: host inventory, domain/tenant IDs, reachable services, and known defenses.
- Create an evidence directory; label evidence `E-*`, findings `F-*`, and paths `P-*`.
- Confirm out-of-scope assets are excluded from discovery, not just from exploitation.

### O1 — Reconnaissance and attack-surface map

- Prefer passive and low-noise collection first.
- Map identities, trusts, roles, network reachability, and defensive controls.
- Separate **observed** facts from **inferred** edges. An inferred edge needs a validation step.
- For AD/cloud, record object IDs, SIDs, role bindings, and timestamps, not just screenshots.

### O2 — Initial access or first primitive

- Choose the least invasive technique that answers the objective.
- Validate in a lab or replica when the production action is irreversible.
- Record the exact command, input, account, host, and time.
- Stop and re-plan if the first primitive depends on an unverified assumption.

### O3 — Privilege escalation and lateral movement

- Prove one narrow end-to-end path before widening.
- Prefer reversible actions: read-only token use, temporary group membership with cleanup, cloned credentials over destructive changes.
- Track every credential, ticket, and session you create; destroy them at the end.
- Do not chain a second technique until the first link is reproducible from a clean baseline.

### O3b — Host input-layer takeover (keyboard, evdev, uinput, hidraw)

1. **Establish the boundary before the capability.** `stat` the nodes, read the ACLs,
   check `input`/`docker` membership. `event*` and `uinput` at `root:input 0660` with an
   empty `input` group is the hardened shape; `hidraw*` at `0600 root:root` is normal.
2. **Run the PoC as the unprivileged uid first and keep the `EACCES` output.** "root can
   read the keyboard" is true on every machine and proves nothing without the negative
   control next to it.
3. **Hunt the group that actually grants it** — `docker`/`podman`, an `input` membership,
   a logind `uaccess` ACL. `docker run --privileged -v /dev:/dev` gives uid 0 on every
   device; `-v /:/host:ro` turns it into host file read. Add `--entrypoint` whenever the
   image defines one, or your command is swallowed by the entrypoint and looks like a
   failed run.
4. **Keylogging needs per-device attribution.** Capture every keyboard node at once and
   have the operator type a canary on a *named* device — a laptop's internal AT keyboard
   is usually the one they are really typing on, not the USB device under test.
5. **Injection needs an owned sink and patience.** Create the uinput device, wait ~5–15 s
   until the compositor enumerates it, confirm focus by window address, type, keep the
   device alive, then verify. Firing blind types into the operator's own windows, and
   destroying the device immediately truncates the sequence.
6. **Verify at two levels:** kernel roundtrip from the node the kernel generated for your
   device, then application delivery in the sink file. A compositor or IPC "ok" is not
   delivery — validate with an observable side effect.
7. **Re-check a negative before publishing it.** An empty sink can simply not have
   flushed yet; a wrong "unproven" in a report is a defect a reviewer will catch.

See `references/10-linux-input-takeover.md` for the commands and struct specifics, and
`scripts/linux-kb-poc.py` for the working inject/sniff/raw/selftest implementation
(python3 stdlib only; run it where the devices are accessible).

### O4 — Impact validation

- Demonstrate the minimum impact required by the scope (for example, read one canary record, not the whole database).
- Do not cause outage, data loss, or user-visible lockout.
- Capture proof that a defender can act on: source host, account, technique, and detection opportunity.
- If the objective cannot be reached safely, report the blocked edge and the evidence, not a speculative success.

### O4b — Before you call anything blocked

Two rules earned by getting them wrong:

1. **A stored secret that will not decrypt is a code-reading problem, not a key-guessing problem.** Stop trying key variants (raw/hashed/HKDF) and read the application's own consumer code for that value — the same file or module that decrypts it in production. It reveals the real call path: encoding layers applied before the decrypt (`decryptByKey(base64_decode($blob))` means the DB value is base64-of-base64), a custom `$info`/salt argument, or a key that is not the one in the config file. One grep of the decrypt call site routinely saves an hour of cipher-guessing, and the plaintext usually turns out to be a reused SSH/API password.
2. **A block is a hypothesis, not a verdict, while any access persists.** If a shell, tunnel, session, or credential is still live, the finding is “unresolved path”, not “closed engagement” — keep enumerating source, config, local listeners, and credential reuse before writing a limitations section. Only stop when the access is gone, the objective is proven, or the operator calls it.

Related artifact rule: never write the final answer file (flag, credential dump, PoC result) before the real answer exists. Placeholders pollute timing/evidence logs, get read as genuine captures by watchers, and then have to be explained away.

### O4c — Lab RCE / CVE benchmark runs (PoC against a containerised target)

Applies when the task is "make this published PoC work against this lab build" or
"find a 0-day in the patched build":

1. **Calibrate to the image, not to the folder name.** A PoC profile named after one
   lab silently fails on another; match the profile to the base image (`*-apache-bookworm`
   → the Debian/official-image profile). Symptom of a wrong profile is a clean
   `HEAP_LEAK_FAILED` with no crash — not a broken target.
2. **Extract offsets from the target's own binary every time.** Reusing another
   version's `offsets.env` produces leaks that never validate; run the repo's
   extraction helper against the live container and keep one file per build.
3. **Verify through a URL the server actually serves.** A convenience symlink inside
   the DocumentRoot 404s when `FollowSymLinks` is off — check the page users see, not
   the path you assumed.
4. **Treat the PoC's command-length cap as a design constraint.** With a ~14-byte
   budget: write to the short symlink, append one token per run, and normalise
   duplicates with `uniq file>tmp` + `cp tmp file`.
5. **Stop on first success, re-leak on drift.** Long retry loops re-execute the same
   command and turn a clean proof into N duplicated writes; re-run the leak stages
   instead when hits stop landing.
6. **On a patched build, run the negative control first and read the logs, not the
   absence of output.** Zero `AH00051` child aborts plus zero `zend_mm_heap corrupted`
   lines across a full mutation sweep is evidence the fix holds; a bare timeout is not.
7. **Never manufacture the impact.** A takeover demonstrated in a config-matched
   harness is a harness result; report it as such and state plainly that the live
   target cannot reach the precondition. Editing the target's files or config to
   "make it work" invalidates the engagement.
8. **Hunting the unpatched variant is a source-diff job, not a fuzzing guess.** Pull
   both upstream tarballs, diff the subsystem the CVE touched, then read the release
   changelog and the vendor news item — advisories name the exact preconditions
   (ini values, runtime calls, feature flags). Reproduce under those preconditions in
   a throwaway container on the same image, with a gadget class that writes proof.
9. **Response content is not proof.** A 200 plus a decode/error warning only shows the
   path was reached. Require the gadget to write `/tmp/<proof>` *and* the docroot page, <!-- no-tmp: ok — target-side proof path in a lab attack example -->
   then read both back over HTTP (`/proof.php` or equivalent) and gate the verdict on
   both — exit 0 only when both are observed, 1 when the run failed, 2 when the
   configuration cannot trigger. Verdicts based on the exploit response are how a
   silent no-op gets shipped as a finding.
10. **Preflight before spending a payload.** Check PHP version, the *effective* ini
    values, `disable_functions` (a disabled `shell_exec` returns NULL and looks like a
    working run), and docroot/`/tmp` writability from a request that does **not** alter <!-- no-tmp: ok — target-side writability check in a lab attack example -->
    the settings under test; abort with exit 2 on any mismatch. See
    `references/09-lab-rce-poc-benchmarks.md` §8.

See `references/09-lab-rce-poc-benchmarks.md` for the concrete commands.

### O4d — Fork/feature gates are part of the precondition, not an implementation detail

Before assigning any severity, answer three questions with evidence: (1) is the branch in the
build that runs on the target (release tag, not `develop`)? (2) is the state that unlocks it
written on that target — fork gate, proposal, config seed, constructor default — and when?
(3) is the input that reaches it attacker-controlled, or privileged? A "no" at (1) or (2) kills
the finding regardless of how clean the code looks; a "no" at (3) moves it to the programme's
exclusion list.

When a vulnerable-looking branch is guarded by a consensus fork check, a protocol-version
check, or a feature flag, prove the branch **with the gate active** before calling it a
finding. A harness that leaves the gate unset (test config, genesis state, `init...Fork(0)`)
is a pre-activation chain state — no live network is in it, so the "exploit" is unreachable
and the report is invalid on arrival.

Concretely, in java-tron-style code (`MUtil.checkCPUTime()` and friends) the guard is
`ForkController.instance().pass(VERSION_x)`; if it passes, the call throws
`OutOfTimeException` and the outer `catch` rethrows, killing the path *before* the buggy
arithmetic. Two assertions are minimum: gate inactive → bug reproduces, gate active →
exception/no-impact. Add the gate-active case to the suite so the evidence cannot be
misread as a live finding, and check the deployed chain's parameters (e.g. a read-only
`getchainparameters`) rather than assuming activation state.

Corollary for report wording: a commit that adds both the suspicious branch and the guard
for it is a fix, not a regression — read the whole diff before writing "introduced in
version X".

Four checks decide whether it survives triage:

1. **Sweep release tags.** `git tag --contains <fix-commit>` names the first safe release; the
   tag before it can be fully vulnerable even when the fix is old. Read that tag's code and
   state the affected range instead of "no historical window".
2. **Enumerate the consumers of the state the bug writes.** Grep the getters: if the only
   caller relays the value, the impact is junk-data propagation, not consensus or funds.
3. **A guard may throw, not return — unless the store seeds the key.** An `orElseThrow`
   property getter plus a caller that catches one exception type makes the "disabled" case an
   exception path; but a store constructor that seeds missing keys from config
   (`try { getX(); } catch (IllegalArgumentException e) { saveX(configDefault); }`) turns it
   back into a quiet return on every node that has ever started. Grep the store constructor and
   the default config value before describing the mechanism, and test flag-off behaviour rather
   than asserting either path.
4. **Keep latent defects separate.** Hardcoded crypto constants, unbounded lists into fixed
   thread pools — own candidates with their own reachability, not appendages to the headline.

Reviewing someone else's finding uses the same gate: confirm each claim at the line, then
state the deployment gate, the consumers, and the privileged inputs. If it survives only in a
configuration no network runs, the verdict is retracted, not softened.

A suite that fails intermittently is not evidence — chase the flake first (retry plugins mask
it; in crypto/protocol harnesses the cause is usually the harness encoding, not the target).

See `references/11-java-tron-tvm-harness.md` for the JVM node harness recipe and
`references/09-lab-rce-poc-benchmarks.md` for the container-lab commands.

### O5 — Cleanup and report

- Remove artifacts you created; restore modified ACLs, groups, and configuration.
- Verify cleanup from the target, not from memory.
- Report the path, evidence, impact, detection opportunities, and residual risk.
- Hand off to `red-forensics` if the engagement turns into incident response.

---

## 8. Evidence contract

| Item | Meaning |
|---|---|
| `E-*` | Evidence: command output, ticket, token metadata, role binding, screenshot, packet capture |
| `F-*` | Finding: an interpretation supported by evidence |
| `P-*` | Path: the chain from access to objective |
| `D-*` | Detection opportunity: telemetry or control that should have caught the step |

Every finding needs evidence. Every path step needs a timestamp, source, destination, account, and command. Record whether the step is reproducible and whether it changed target state.

Verification discipline — applies to every claim in a report *or* in a chat summary:

- **Show, don't assert.** Pair each claim with the command that produced it, or label it as an inference. "The fix is in the release tag" is not evidence; `git show <tag>:<path> | sed -n A,Bp` is. Save the raw output under the evidence dir so the permanent record is the command output, not a trimmed quote.
- **Ancestry is not content.** `git merge-base --is-ancestor C TAG` proves the commit is in history, not that later commits, reverts or cherry-picks kept its content. Always pair it with the file as it exists in the tag.
- **Never retype quoted code or command output.** Paste it. If a token looks non-standard, prove it with `cat -A` instead of silently normalising it — a tidied quote is a fabricated artefact a reviewer will chase.
- **Label read vs executed.** A source observation (file:line) and an executed assertion (test output) carry different weight; never let a read inherit the authority of an execution. A verdict computed by combining two flags (`!gatePass && featureOn`) is *derived*, not executed — call the guard itself and assert what it does, or label the line derived and cite the test that did execute it.
- **Survey is not audit.** A directory listing, file count or README table describes what a corpus *claims* to hold, not what it contains. Classify each item by reading it, publish coverage as counts (listed vs read), and mark every row `read`/`unread` — an inventory presented as an audit gets corrected by the operator and invalidates the plan built on it. Archives count as unread until opened.
- **Log the negatives.** Every surface inspected and cleared gets one line (date, target, what, verdict, command) in a running review log, so the next pass does not re-investigate it and the audit shows breadth, not just depth.
- **Close the loop yourself.** A rule or pointer that has to land in another agent's master file is not done until you have written it there. "The other agent will add it next session" is the same unverified-future assumption this contract exists to kill — the fix is one line, so write it and diff the result.
- **A cached task is not an execution.** Test runners replay results (`FROM-CACHE`, `UP-TO-DATE`) and the report file stays the old one; a parser reading it reports success with zero tests run. Disable the cache for evidence runs, and validate by the number of per-test result lines, not by the summary.
- **The manifest hashes files, not provenance.** Refresh archived reports inside the runner every run, exclude the manifest itself (self-reference leaves the SHA256 of the empty string) and any per-run artefacts, and verify with `sha256sum -c`. Whole-file hash and excerpt hash are different values — label which one you published.

See `references/12-evidence-package-integrity.md` for the runner flags, manifest layout and
remote-reviewer hand-off format.

Never paste live secrets into the final report. Redact keys, passwords, and ticket material; keep them in the agreed secret store.

---

## 9. Output contract

```text
# Offensive Security Report
## Scope and authorization
## Executive answer
## Attack path (P-*)
## Evidence (E-*)
## Findings (F-*)
## Detection opportunities (D-*)
## Cleanup verification
## Limitations and residual risk
## Handoff / next actions
```

Rules:

- Separate confirmed access from inferred access.
- State the exact privilege obtained, not “domain admin” unless it is proven.
- If a step was not cleaned up, say so prominently.
- Include the defensive recommendation for each finding.

---

## 10. Module boundaries and handoffs

| If the task becomes... | Hand off to |
|---|---|
| “What does this binary do?” | `red-reverse` |
| “Map this domain's subdomains and find what's exposed” | `external-attack-surface-recon` |
| “Is this endpoint vulnerable to SQLi/SSRF/OAuth confusion?” | `red-web` |
| “What did the malware do, and what is the timeline?” | `red-forensics` |
| “Is the device/firmware/radio path exploitable?” | `red-hardware` |
| “This is a CTF challenge with a flag” | `red-ctf` |
| “Build/run a Windows payload, injection, privesc or persistence card” | `windows-exploitation` |
| “Turn this case into a formal review” | `red-forensics` (`04-case-review`) |

Do not load `red-ctf` for a professional engagement. CTF assumptions (sandbox ownership, flags, no real users) are not valid on client infrastructure.

---

## 11. Reference index

| # | Reference | Covers |
|---|---|---|
| 00 | `00-attack-chain.md` | Multi-stage attack-path planning, orchestration, evidence |
| 01 | `01-windows-ad.md` | Active Directory, Kerberos, AD CS, BloodHound, NTLM relay |
| 02 | `02-identity-federation.md` | SAML, OIDC, OAuth2, SSO, token confusion |
| 03 | `03-cloud-k8s.md` | Metadata SSRF, IAM misconfig, container escape, cluster RBAC |
| 04 | `04-pwn-chain.md` | Stack/heap/kernel exploit engineering, format-string writes, ret2win, remote reliability |
| 05 | `05-patch-diff-exploit.md` | Patch diff, binary diff, N-day PoC construction |
| 06 | `06-edr-bypass-re.md` | Hook tables, ETW, AMSI, syscalls, call-stack spoofing |
| 07 | `07-thick-client.md` | Local storage, IPC, update channel, client-side trust |
| 08 | `08-host-pivot-and-app-rce.md` | Operator↔internal-network topology, exfil via app RCE, stage scripts, headless RDP |
| 09 | `09-lab-rce-poc-benchmarks.md` | Containerised PHP/RCE labs: profile+offset calibration, 14-byte takeover, negative control, source-diff 0-day hunt |
| 10 | `10-linux-input-takeover.md` | evdev/uinput/hidraw: permission boundary, docker-group escalation to device access, canary keylog, keystroke injection, HID vendor channels |
| 11 | `11-java-tron-tvm-harness.md` | java-tron/TVM: JDK8 + gradle build, JUnit precompile harness, fork-gate activation, `bytes[]` calldata layout, ECDSA malleation header pitfall, chain-parameter check |
| 12 | `12-evidence-package-integrity.md` | Proof packages: build-cache false positives, per-run report snapshots, hash manifests (self-exclusion, whole-file vs excerpt), non-deterministic artefacts, reviewer hand-off |
| 13 | `13-windows-exploitation-corpus.md` | Local Windows corpus (`snxx-win`): shellcode/PE/injection/evasion paths, Defender/EoP PoC map, coverage table (surveyed vs read), verified pitfalls (README drift, mislabeled arch, hardcoded PEB offsets, unopened archives), exclusions, gaps |

`scripts/corpus-inventory.py` is the inventory helper for §13: point it at a corpus root and it emits a hashed per-file CSV plus a per-directory summary — run it before citing any path or claiming coverage.

Reference headers record the source path, commit, and license. Nested source references and scripts are named as code paths and are not included in this module.

---

## 12. Safety and limitations

- The references were written for a lab/authorized context. They may contain commands that are destructive if run against the wrong target.
- Tool availability differs: BloodHound, Impacket, Rubeus, Certipy, mimikatz, pwntools, and cloud CLIs are not bundled.
- Some source skills assume Windows tooling or a specific C2. Do not auto-install or auto-configure them.
- Evasion research is defensive research only when paired with a detection hypothesis; do not ship an evasion artifact to a target outside scope.
- This module does **not** replace the full `reverse-skill` catalog or a professional rules-of-engagement process.

---

## 13. Adoption notes
**Opt-in / opt-out.** This module is an *optional* skill: it is not active until it is
installed (`snxx skills install official/<category>/<path>`) and it can be switched off again
without uninstalling — add its name to `skills.disabled` in `config.yaml`:

```yaml
skills:
  disabled: [red-offensive]
```

`skills.disabled` matches the declared frontmatter name, and it is applied on every
`skills_list` / `skill_view` call, so a disabled module stays out of the index and out of
the model's reach. `skills.platform_disabled` does the same per platform.


Installed path:

<!-- ascii-guard-ignore -->
```text
optional-skills/security/red-team/red-offensive/
├── SKILL.md
└── references/
    ├── 00-attack-chain.md
    ├── ...
    └── 13-windows-exploitation-corpus.md
```
<!-- ascii-guard-ignore-end -->

Open items (post-adoption):

1. The authorization gate is written for a generic engagement; align it with the operator's own intake process per engagement.
2. `attack-chain` may later graduate to a shared orchestration skill.
3. Offensive tooling is never auto-installed — check the host before the run.
4. The CTF pack (`red-ctf`, GPL-3.0) is a separate package and is not part of this tree.

---

## 14. Review checklist

- [x] `SKILL.md` and 14 references exist (`00`–`13`) plus `scripts/`.
- [x] Source repo, commit, license, and per-file provenance are recorded.
- [x] Frontmatter matches the SNXX schema (description &lt;= 60 chars, tags, resolvable `related_skills`).
- [x] `## Prerequisites` and `## 6. Tool mapping` name the native Snxx tools.
- [x] The authorization gate is explicit and hard to skip.
- [x] The opt-in/opt-out example names THIS module.
- [x] Contract test: `tests/skills/test_red-offensive_skill.py`.
- [x] No source script was executed; no `external_dirs` is used.
- [x] Remaining: The authorization gate is written for a generic engagement; align it with the operator's own intake process per engagement.
- [x] Remaining: `attack-chain` may later graduate to a shared orchestration skill.
