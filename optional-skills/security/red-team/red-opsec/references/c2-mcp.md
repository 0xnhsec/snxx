# C2 as an External Adapter

Snxx keeps the agent core focused on reasoning and tool orchestration. A command-and-control
framework is an external system with its own authorization, traffic, and cleanup requirements, so
it belongs in a plugin or MCP server — never in the core prompt or a hidden beacon.

## Choose the adapter

- **MCP server** when the framework already exposes an API and the operator can run a local bridge.
- **Plugin** when the adapter needs to register native Snxx tools, read the execution profile, or
  ship a provider/config surface.
- **Standalone CLI** when the framework should stay out of the model context and the operator will
  call it through `terminal`.

## Contract the adapter must expose

At minimum, every adapter should provide:

1. `profile` — read the active `agent.execution_profile` and refuse when `require_authorization` is
   true and `authorization` is empty.
2. `scope_check` — reject a target that is not in `scope` or that appears in `out_of_scope`.
3. `start` / `stop` — explicit lifecycle, no auto-start at import time.
4. `status` — sessions, listeners, and last activity, without dumping credentials into chat.
5. `cleanup` — remove payloads, listeners, scheduled tasks, and accounts created by the engagement.

## MCP configuration sketch

```yaml
mcp:
  servers:
    c2-lab:
      command: "python"
      args: ["/opt/red/c2_mcp.py"]
      env:
        C2_PROFILE: "acme-q3"
      # Keep the server local; do not expose its control port publicly.
```

Load the server only for the engagement profile, keep its logs out of the repository, and run it
inside the same authorization boundary as the targets. If the server cannot enforce scope, treat
its tools as advisory and gate them with the execution profile plus an approval prompt.

## What not to do

- Do not embed a beacon, implant builder, or covert channel in `agent/` or `tools/`.
- Do not ship a default listener that starts with the gateway.
- Do not store operator credentials in `SKILL.md`, a plugin manifest, or a committed config file.
- Do not claim the agent enforces network isolation when it only carries a prompt instruction.
