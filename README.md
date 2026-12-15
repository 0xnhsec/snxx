<p align="center">
  <img src="snxx-project.png" alt="SNXX Agent" width="100%">
</p>

<h1 align="center">SNXX</h1>

<p align="center">
  <b>A standalone offensive-security agent with a real terminal, browser, memory, skills, and gateway.</b><br>
  Built by <a href="https://github.com/0xnhsec">0xnhsec</a> for authorized red-team work and agentic coding.<br>
  <b>Red Teamer Agent for offensive security.</b>
</p>

<p align="center">
  <img alt="Status" src="https://img.shields.io/badge/status-active-critical">
  <img alt="License" src="https://img.shields.io/badge/license-GPL--3.0-blue">
  <img alt="Python" src="https://img.shields.io/badge/python-3.14-blue">
  <img alt="Docker" src="https://img.shields.io/badge/docker-ready-2496ED">
</p>

---

SNXX is not a chat wrapper and not a vendor-locked assistant. It is a complete agent
runtime: a terminal-first TUI, a classic CLI, a messaging gateway, persistent memory,
self-improving skills, subagents, scheduled jobs, a real browser, and a Docker image.
It is designed to sit on a laptop, a VPS, a lab box, or a container host and work
against targets you are explicitly authorized to test.

SNXX is an independent agent runtime. Its identity, security boundary, modes, and
operating contract below are authoritative; upstream MIT components and their
copyright notices are recorded in `NOTICE` (this repository is GPL-3.0 — see `LICENSE`).

> **Lineage & credits.** SNXX's runtime is a modified fork of **hermes-agent**
> (Nous Research, MIT — see `NOTICE`). Its terminal-first interaction model
> follows the **OpenCode-style** project/persona layer and per-model provider
> dispatch documented in `website/docs/developer-guide/` (`persona-and-prompt-map`,
> `model-provider-plugin`). Red-team skill adoption is documented in
> **[RTA-SNXX-20261020](https://github.com/0xnhsec/RTA-SNXX-20261020)**. Credit
> is not affiliation: SNXX has no upstream remote or update feed, and the
> identity and security boundary above remain authoritative.

> **SNXX is not a fine-tune.** The model's weights are unchanged. SNXX is the
> system prompt, modes, execution profile, tool surface, skills, memory, and runtime
> around the model. That is why it can switch providers without losing its identity.

## Why SNXX

| | |
|---|---|
| **Offensive by design** | `redwolf` mode adds rules of engagement, adversary methodology, ATT&CK mapping, OPSEC, cleanup, and reporting. |
| **Scope is explicit and checked** | Execution profiles record authorization, in-scope and out-of-scope targets, egress, redaction, and cleanup. Overlapping CIDRs and domains are rejected, and dry-run or missing authorization removes mutating tools. Network-level enforcement still belongs to the host/sandbox. |
| **A real operator surface** | TUI, CLI, gateway, desktop shell, and ACP all drive the same agent core. |
| **A real toolchain** | Terminal, browser, file editing, code execution, web extraction, delegation, cron, kanban, memory, and skills. |
| **No vendor account required** | Use DeepSeek, MiniMax, OpenRouter, OpenAI, Anthropic, a local endpoint, or any OpenAI-compatible provider. |
| **Docker first-class** | A reproducible s6-supervised image with persistent `/opt/data`, TUI, gateway, dashboard, and Chromium. |
| **Skills at the edge** | Red-team, reverse-engineering, web, forensics, hardware, and OpSec modules load only when needed. |
| **No hidden C2** | The core is an agent, not a beacon. C2 belongs in an explicit plugin or MCP adapter. |

## Quick Start

### Requirements

- Linux, macOS, or WSL2 on Windows
- Git
- A model provider or a local OpenAI-compatible endpoint

The installer provisions the pinned Python, Node, uv, Chromium, FFmpeg, ripgrep, and
Python dependencies into the SNXX home. It is user-level and does not replace your
system Python.

### Install from this checkout

This standalone build has no public clone URL. Install from the checkout you
received:

```bash
cd snxx
./install-snxx.sh
source ~/.bashrc    # or ~/.zshrc
```

Then start the default TUI:

```bash
snxx
```

Use the classic CLI when you do not want the TUI:

```bash
snxx --cli
```

Or start a fresh session:

```bash
snxx --new
```

### First run

```bash
snxx setup
snxx model
snxx status
snxx doctor
```

Configuration lives in `~/.snxx/config.yaml`; secrets live in `~/.snxx/.env`.
Neither file is committed by the installer.

**Keep real API keys out of the checkout (local symlink setup).** The
installer does this for you: `install-snxx.sh` seeds `~/.snxx/.env` as a
symlink to a local-only file at OS/user level
(`~/.local/share/snxx/local.env`, mode 0600, override with `SNXX_LOCAL_ENV=`),
so copying or pushing this repo can never carry your keys with it. It refuses
a target inside the checkout and never clobbers an existing regular `.env`.

### Docker

Build the image from this checkout:

```bash
docker build -t snxx-agent:local .
mkdir -p ~/.snxx
docker run -it --rm \
  -v ~/.snxx:/opt/data \
  snxx-agent:local setup
```

For a long-lived gateway and dashboard:

```bash
SNXX_UID=$(id -u) SNXX_GID=$(id -g) docker compose up -d --build
```

The container stores all mutable state under `/opt/data`, runs as the non-root
`snxx` user, and supervises the gateway/dashboard with s6-overlay. See
[Docker Setup](website/docs/user-guide/docker.md) for auth, egress, data ownership,
multi-profile, and troubleshooting details.

> Do not run the Docker gateway and a host gateway against the same `~/.snxx`
> simultaneously. Stop one first, or use a separate profile/home.

## Modes and Authorization

SNXX has three agent modes. A mode is frozen into the session's stable prompt and
tool surface, so changes apply to the **next** session.

| Mode | Use |
|---|---|
| `build` | Default: full tool surface and execution. |
| `plan` | Read-only investigation and a decision-complete plan; the session uses the reviewed read-only tool allowlist. |
| `redwolf` | Authorized adversary emulation: scope, ATT&CK, OPSEC, evidence, cleanup, reporting. |

```text
/switch redwolf
/new
```

### Execution profile

The execution profile is the written envelope for an engagement:

```bash
snxx opsec set authorization "SOW-2026-042, signed 2026-10-20"
snxx opsec set scope "app.example.test,10.20.0.0/24"
snxx opsec set out_of_scope "billing.example.test,prod-db"
snxx opsec set egress allowlist
snxx opsec set allowed_hosts "proxy.example.test"
snxx opsec set cleanup artifacts
snxx opsec set require_authorization true
snxx opsec validate
```

`dry_run` removes mutating tools. `require_authorization` without a recorded
authorization does the same. Egress, redaction, and cleanup are explicit operator
instructions unless your host provides a real network/sandbox enforcement layer.
Do not claim isolation you do not have.

## Operating Surfaces

| Surface | Entry point |
|---|---|
| **TUI** | `snxx` (interactive TTY default); `snxx --tui` |
| **Classic CLI** | `snxx --cli` |
| **One-shot** | `snxx -z "..."` / `snxx chat -q "..."` |
| **Messaging gateway** | `snxx gateway run` — Telegram, Discord, Slack, WhatsApp, Signal, and more |
| **Dashboard** | `snxx dashboard` |
| **Desktop shell** | `apps/desktop/` — Electron source build via `snxx desktop` (no prebuilt artifact in this checkout) |
| **ACP / IDE clients** | `snxx acp` / the ACP entry point |
| **Docker** | `snxx-agent:local` from the repo Dockerfile |

The TUI supports multiline editing, slash-command autocomplete, live tool output,
interrupt-and-redirect (`Esc`; `Ctrl+C` fallback), a browser-style session tab bar,
and running/idle status.

## Tools and Capabilities

SNXX exposes tools through curated toolsets rather than one giant flat surface:

- **Terminal and code** — local, Docker, SSH, Singularity, Modal, Daytona, and
  Vercel Sandbox backends; persistent shell; background process management.
- **Browser** — real Chromium sessions, headed or headless, with CDP and browser
  providers.
- **Files and editing** — read, search, patch, write, and workspace inspection.
- **Delegation** — isolated subagents for parallel workstreams.
- **Memory and recall** — durable memory, user profile, session search, and
  cross-session continuity.
- **Skills** — progressive disclosure from a compact index to full skill content.
- **Automation** — cron jobs, heartbeat prompts, loops, kanban, and messaging
  delivery.
- **Model tooling** — `/model`, provider fallback, reasoning controls, and
  prompt-cache-aware session management.

Core invariant: **per-conversation prompt caching is sacred.** SNXX does not rewrite
a live system prompt just to apply a mode or persona change. The next session picks
it up.

## Skills

Bundled skills live in `skills/` and are active by default. Heavier or niche skills
live in `optional-skills/` and install explicitly:

```bash
snxx skills list
snxx skills install official/security/red-team/red-offensive
snxx skills install official/security/reverse/red-reverse
snxx skills install official/security/web-pentest
```

Security skills included in this tree cover:

- `red-offensive` — attack paths, identity, cloud, Kubernetes, exploitation,
  EDR/AV research, thick clients.
- `red-opsec` — rules of engagement, execution profiles, C2 adapter contract,
  cleanup and reporting.
- `red-web` — evidence-led web application assessment.
- `red-reverse` / `re-code` — reverse engineering and code recovery.
- `red-forensics` — host and artifact investigation.
- `red-hardware` — hardware and embedded interface research.
- `bbp-source-review` — Git-first evidence, release/version proof, and report gate for
  source-code bug-bounty findings.
- `bbp-ops-flow` — stateful engagement ledger (scope → assets → intents → facts →
  findings → evidence → report) with a planner/worker flow.

Inspect assurance metadata without turning it into an AV gate:

```bash
snxx skills assurance
snxx skills assurance --all --json
snxx skills assurance --strict   # opt-in failure on unreviewed risk skills
```

### Lab Script Index (Windows Exploitation)

These are the executable helpers shipped with the Windows lab skill. **Untested does not
mean failed**: a script that cannot run on this Linux host is listed as `UNTESTED` until it
is executed on the named Windows VM. Do not cite it as evidence of success or failure.

| Script | Purpose | Status |
|---|---|---|
| [`check_lab_target.ps1`](optional-skills/security/red-team/windows-exploitation/scripts/check_lab_target.ps1) | Windows VM preflight: build/UBR, AV/EDR, integrity, privileges, canary path | `UNTESTED` — PowerShell not executed on this host |
| [`verify_offsets.ps1`](optional-skills/security/red-team/windows-exploitation/scripts/verify_offsets.ps1) | Dump per-build PEB/Ldr offsets and ntdll SSNs; never reuse another build's numbers | `UNTESTED` — requires Windows/PowerShell |
| [`encode_shellcode.py`](optional-skills/security/red-team/windows-exploitation/scripts/encode_shellcode.py) | CALL/POP XOR encoder + reversible self-test | `TESTED` — `--selftest` only; no payload was built or run |
| [`corpus-inventory.py`](optional-skills/security/red-team/red-offensive/scripts/corpus-inventory.py) | Inventory the operator-local Windows corpus; never executes it | `READ-ONLY` — not an exploit |
| [`linux-kb-poc.py`](optional-skills/security/red-team/red-offensive/scripts/linux-kb-poc.py) | Local input-layer PoC for an authorized Linux lab | `UNTESTED` — lab-only, never run on the host |

The authoritative status and limitations live in
[`windows-exploitation/SKILL.md`](optional-skills/security/red-team/windows-exploitation/SKILL.md)
and [`references/12-corpus-map.md`](optional-skills/security/red-team/windows-exploitation/references/12-corpus-map.md).

## Architecture

```text
snxx/
├── run_agent.py          # AIAgent facade; turn loop lives in agent/turn_*.py
├── agent/                # identity, modes, execution profiles, providers, memory,
│                         # compression, prompt assembly, turn phases
├── tools/                # terminal, browser, files, web, memory, skills, delegation
├── toolsets.py           # toolset composition and hard tool drops
├── snxx_cli/             # CLI, setup, config, updater, slash commands, web routers
├── gateway/              # messaging platforms, sessions, delivery, API server
├── tui_gateway/          # JSON-RPC backend for the Ink TUI and Desktop
├── ui-tui/               # Ink terminal UI
├── apps/desktop/         # Electron desktop shell
├── cron/                 # scheduler and jobs
├── skills/               # bundled skills
├── optional-skills/      # opt-in security/reverse/ops skills
├── plugins/              # memory, context engines, providers, platforms
├── docker/               # s6 services, entrypoints, stage2 bootstrap
├── website/docs/         # documentation
└── tests/                # pytest suite, mirrors the source tree
```

The core is a narrow waist. New capability should normally arrive as a skill, a CLI
command, a service-gated tool, a plugin, or an MCP server—not as new core surface.

## Persona and Behavior

The model's identity is assembled at session start:

1. `~/.snxx/SOUL.md` — active persona for the current profile. **This is the file to
   edit for the behavior you actually get.**
2. `agent/snxx_persona.py` — default SNXX identity, agent ID, and persona version.
3. `snxx_cli/default_soul.py` — seeds the default `SOUL.md` for a new profile.
4. `agent/prompt_builder.py` — loads `SOUL.md`; `DEFAULT_AGENT_IDENTITY` is the
   fallback if no `SOUL.md` exists.
5. `agent/modes.py` — stable `plan`, `build`, and `redwolf` prompt blocks.
6. `agent/execution_profile.py` — authorization, scope, egress, redaction, cleanup,
   dry-run, and extra tool drops.
7. `agent/system_prompt.py` — assembles the stable/context/volatile prompt tiers.

Changing `SOUL.md` or a mode does not hot-rewrite a live conversation. Start a new
session (`/new`) or restart the TUI.

See [Persona and Prompt Map](website/docs/developer-guide/persona-and-prompt-map.md) for the
full source order, including where project `AGENTS.md` files fit.

## Models and Providers

SNXX is model-agnostic. Any OpenAI-compatible endpoint works, including DeepSeek,
MiniMax, OpenRouter, OpenAI, Anthropic-compatible gateways, and local servers.

```bash
snxx model                         # interactive provider/model picker
snxx model <model> --provider <name>
snxx model <model> --global        # persist to config.yaml
```

Provider credentials stay in `~/.snxx/.env` or the configured auth store. They are
never committed as part of this repository.

## Security and Authorization

SNXX is built for **authorized** security work only.

- Use it on systems you own or have written permission to test.
- Record the authorization, scope, exclusions, time window, and emergency contact.
- Do not use it to access third-party systems, real user data, or production
  infrastructure outside an approved engagement.
- The agent must stop when scope or authorization is ambiguous.
- Approval gates, sandboxes, and execution profiles are part of the product; do not
  bypass them.
- C2 and beacon frameworks belong in an explicit plugin or MCP server, not in the
  agent core.

The base model may still apply its own provider safety policy. SNXX shapes behavior
through context and tools; it does not remove the provider's safeguards.

Authorization has two separate owners. The **runtime envelope** is
`agent/execution_profile.py`, written through `snxx opsec` and applied in
`agent/agent_init.py`/`agent/tool_policy.py`; the **engagement record** is the
`bbp-ops-flow` ledger plus that engagement's `AGENTS.md`. Authorization **testing** as a
vulnerability class is skill content: `web-pentest/references/api-auth.md` for live APIs,
`red-web/references/00-api-security.md` for source/API review.

See [`SECURITY.md`](SECURITY.md) for the vulnerability-reporting policy.

## Development

```bash
source ./activate
python scripts/check              # blocking lint + code-health checks
bash scripts/run_tests.sh tests/  # full test suite
bash scripts/run_tests.sh tests/docker -q
```

TUI checks:

```bash
cd ui-tui
npm run typecheck
npm run test
npm run build
```

Read [`AGENTS.md`](AGENTS.md) before changing the core. The rules that matter most:
prompt caching is sacred, capability belongs at the edges, and tests are behaviour
contracts—not change detectors.

## Documentation

- [Quickstart](website/docs/getting-started/quickstart.md)
- [Docker Setup](website/docs/user-guide/docker.md)
- [Configuration](website/docs/user-guide/configuration.md)
- [TUI](website/docs/user-guide/tui.md)
- [Skills](website/docs/user-guide/features/skills.md)
- [Execution Profiles](website/docs/user-guide/features/execution-profiles.md)
- [Security](website/docs/user-guide/security.md)
- [Architecture](website/docs/developer-guide/architecture.md)
- [`snxx-261020.md`](snxx-261020.md) — architecture, roadmap, and change history

## Independence and License

SNXX is an independent project maintained by 0xnhsec. It is not affiliated with or
endorsed by any other agent project. Third-party MIT notices and licenses are
retained where required.

GPL-3.0 — see [`LICENSE`](LICENSE). Upstream hermes-agent MIT terms retained in `NOTICE`.
