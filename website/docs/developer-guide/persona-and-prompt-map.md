---
title: Persona and Prompt Map
sidebar_position: 8
---

# Persona and Prompt Map

SNXX has **two different instruction systems**, and they are not interchangeable:

- **`SOUL.md`** — runtime identity and behavior. This is the SNXX persona.
- **`AGENTS.md`** — project instructions loaded as context when SNXX works in a repository
  or directory. This is the OpenCode-style project layer, not the durable persona.

A repository-level `AGENTS.md` can change how the agent works on that repository. It does not
replace `SOUL.md`, and it cannot override system/platform policy.

## 1. Effective order

At a high level:

```text
profile config
  ├─ agent.mode (plan/build/redwolf)
  └─ agent.execution_profile
        ↓
session init (agent/agent_init.py)
        ↓
stable prompt tier (agent/system_prompt.py)
  ├─ ~/.snxx/SOUL.md                         ← runtime identity (primary)
  ├─ agent/snxx_persona.py                   ← seed/fallback identity
  ├─ guidance + mode + execution profile
  ├─ pinned skills
  └─ coding posture
        ↓
context tier
  ├─ project `.snxx.md` / `AGENTS.md` chain  ← project instructions
  ├─ `CLAUDE.md` / `.cursorrules`
  └─ workspace snapshot
        ↓
volatile tier
  ├─ skills index
  ├─ MEMORY.md / USER.md
  ├─ plugin prompt sections
  └─ timestamp / runtime hints
```

The precedence written into the persona is:

1. system/developer instructions, including `SOUL.md` and platform policy;
2. project context (nearest `AGENTS.md` wins over its ancestors);
3. active skill instructions;
4. defaults and model guesses.

The operator's request changes the task, not the identity or safety boundary.

## 2. Runtime persona

| Path | Role |
|---|---|
| `~/.snxx/SOUL.md` | **Active persona.** Read from the profile's own home. This is the file to edit for the behavior you actually get. |
| `agent/snxx_persona.py` | Default SNXX identity: `SNXX_AGENT_ID`, `SNXX_PERSONA_VERSION`, `SNXX_PERSONA`. |
| `snxx_cli/default_soul.py` | Seeds the default persona into a new profile; known auto-seeded templates can be upgraded, but a user-edited `SOUL.md` is never overwritten. |
| `agent/prompt_builder.py` | `DEFAULT_AGENT_IDENTITY = SNXX_PERSONA`; `load_soul_md()` reads the active file. |
| `agent/system_prompt.py` | `_identity_parts()` puts `SOUL.md` in the stable tier, or the fallback identity if absent. |
| `agent/agent_init.py` | Freezes `agent.mode` and `agent.execution_profile` before tools/prompt build. |

A missing `SOUL.md` is not a broken install: the fallback is the built-in
`SNXX_PERSONA`. A profile whose `SOUL.md` exists can deliberately differ from the
checked-in default; that is a valid operator customization.

Current operator profiles normally land at:

```text
~/.snxx/SOUL.md
```

For a named profile, the equivalent is:

```text
~/.snxx/profiles/<name>/SOUL.md
```

## 3. Project instructions (`AGENTS.md`)

SNXX supports the same project-context convention as coding agents:

```text
.snxx.md / SNXX.md          (walk to git root)
  → AGENTS.md chain          (git root → cwd; nearest file wins)
  → CLAUDE.md                (cwd)
  → .cursorrules + .cursor/rules/*.mdc
```

Only the **first project context type found** loads; `SOUL.md` is independent and loaded
unless the session is running with `--ignore-rules`/safe mode.

Details:

- `AGENTS.override.md` wins over `AGENTS.md` in the same directory.
- The nearest `AGENTS.md` wins over its ancestors; the whole chain is labelled with
  provenance.
- The repo root `~/snxx/AGENTS.md` is loaded only when the agent's project context is that
  checkout. Running from a different project loads that project's files instead.
- A subdirectory `AGENTS.md` is surfaced as a hint when the agent reads a file there; it is
  bounded and rejected if it would escape the working tree.
- Project context is **not** a system prompt and is not the global SNXX identity.

For prompt-injection handling, `agent/prompt_builder.py` scans context files. Repository
`AGENTS.md`/`.cursorrules` content is blocked on a hit; a user-authored `SOUL.md` is warned
but still loaded because it is the operator's own file. A profile-distributed `SOUL.md`
fails closed. `--safe-mode` disables customizations; `--ignore-rules` skips context and
memory injection for diagnosis.

## 4. Mode and execution profile

These are stable blocks next to the identity, not project context:

| Source | Effect |
|---|---|
| `agent.mode` / `/switch` | `plan`, `build`, `redwolf` prompt block and hard tool drops. |
| `agent.execution_profile` / `snxx opsec` | Authorization, scope, egress, redaction, cleanup, dry-run, extra tool drops. |
| `agent/modes.py` | Mode prompt text. |
| `agent/execution_profile.py` | Profile parser, validation, prompt block, tool drops. |
| `toolsets.py::agent_tool_drops` | Merges mode/profile drops into the session tool surface. |

Mode and profile are frozen at init. `/switch` and `snxx opsec` apply to the next session;
`/new` activates them.

## 5. Personality overlay

There is a second, smaller overlay system:

- `display.personality` — selected built-in/custom personality name.
- `agent.personalities` / top-level `personalities` — custom definitions.
- `agent.system_prompt` — operator-owned manual overlay.
- `SNXX_EPHEMERAL_SYSTEM_PROMPT` — environment override.

`snxx_cli/personality.py::resolve_ephemeral_system_prompt()` resolves the overlay. It is
injected at API-call time (see `chat_completion_helpers.py` / `turn_context.py`) and is not
the same as rewriting `SOUL.md`. Use it for a session/tone overlay, not for the durable SNXX
identity.

## 6. Memory and skills

- `~/.snxx/memories/MEMORY.md` — durable facts/lessons.
- `~/.snxx/memories/USER.md` — operator profile/preferences.
- `~/.snxx/skills/**/SKILL.md` — active skill instructions; the system prompt carries only
  the compact index, and `skill_view` loads the full body on demand.
- `optional-skills/**` — installed but not active until installed/selected.

Memory and skills are context/volatile, not replacements for `SOUL.md`.

## 7. What to edit

| Goal | Edit |
|---|---|
| Change the persona you get now | `~/.snxx/SOUL.md` (or the profile's `SOUL.md`) |
| Change default persona for new profiles | `agent/snxx_persona.py` |
| Add project-specific rules | `<project>/AGENTS.md` (nearest wins) |
| Change mode | `/switch` then `/new`; or `agent.mode` |
| Change scope/authorization | `snxx opsec` / `agent.execution_profile` |
| Temporary tone/behavior overlay | `/personality`, `agent.system_prompt`, or `SNXX_EPHEMERAL_SYSTEM_PROMPT` |
| Add capability | skill / plugin / MCP, not core prompt text |

## 8. Cache and reload behavior

The system prompt is built once per session and cached (`_cached_system_prompt`). It is
rebuilt on a new session or a compression boundary. Therefore:

- editing `SOUL.md` or `AGENTS.md` does not rewrite the current cached prefix;
- `/new` (or restarting the TUI/gateway session) applies identity/context changes;
- `/switch` and `snxx opsec` are explicitly next-session;
- personality overlays are injected at API time where the surface reloads them, but they do
  not mutate `SOUL.md`.

The `SOUL.md` scaffold comment that says “loaded fresh each message” is historical; the
runtime cache is authoritative.

## 9. Verification

```bash
# active identity
sed -n '1,40p' ~/.snxx/SOUL.md

# default seed
sed -n '1,40p' agent/snxx_persona.py

# active config
grep -nE '^  mode:|execution_profile|personality|system_prompt' ~/.snxx/config.yaml

# model/agent status
snxx status
```

If a profile appears to use the wrong persona, check in this order:

1. `SNXX_HOME` / named profile;
2. `~/.snxx/SOUL.md` exists and is readable;
3. `--ignore-rules` / `--safe-mode` was not used;
4. the session was started after the edit (`/new`);
5. `display.personality` or `agent.system_prompt` is not overlaying the expected behavior.
