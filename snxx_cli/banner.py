"""Welcome banner, ASCII art, and skills summary for the CLI."""
import json
import logging
import os
import re
import shutil
import sys
import threading
from pathlib import Path
# Historical updater import (tests/compat/old_updater_surface.json). In-tree callers use the owner.
from snxx_cli.source_check import _github_compare_behind
from snxx_constants import get_snxx_home
from typing import TYPE_CHECKING, Any, Dict, List, Optional

# rich and prompt_toolkit are imported lazily: this module sits on the TUI gateway's critical
# startup path purely for the lightweight update-check helpers, and eager rich/prompt_toolkit
# imports cost ~50ms before ``gateway.ready`` could fire.
if TYPE_CHECKING:
    from rich.console import Console

logger = logging.getLogger(__name__)

# ANSI building blocks for conversation display (``_DIM``/``_RST`` are imported by callbacks.py).
_DIM = "\033[2m"
_RST = "\033[0m"


def _check_via_pypi() -> Optional[int]:
    # Shim to stop the old updater doing work until relaunch. no registry query.
    return None


def check_via_pypi() -> Optional[int]:
    # Shim to stop the old updater doing work until relaunch. status is unknown.
    return None


def _quiet(fn, default=None):
    """``fn()``, or ``default`` on any exception — for best-effort display inputs."""
    try:
        return fn()
    except Exception:
        return default


def cprint(text: str):
    """Print ANSI-colored text through prompt_toolkit's renderer."""
    from prompt_toolkit import print_formatted_text as _pt_print
    from prompt_toolkit.formatted_text import ANSI as _PT_ANSI
    # prompt_toolkit needs a real console: on Windows a redirected/absent stdout raises
    # NoConsoleScreenBufferError, and display helpers must never crash the caller over that.
    if _quiet(lambda: _pt_print(_PT_ANSI(text)) or True) is None:
        print(text)


def _active_skin():
    """The active skin object (raises when the skin engine is unavailable)."""
    from snxx_cli.skin_engine import get_active_skin
    return get_active_skin()


def _skin_color(key: str, fallback: str) -> str:
    """Get a color from the active skin, or return fallback."""
    return _quiet(lambda: _active_skin().get_color(key, fallback), fallback)


# === ASCII Art & Branding ===

from snxx_cli import __release_date__ as RELEASE_DATE
from snxx_cli.version_info import get_version_info

SNXX_AGENT_LOGO_ART = """██████  ███▄    █ ▒██   ██▒▒██   ██▒
▒██    ▒  ██ ▀█   █ ▒▒ █ █ ▒░▒▒ █ █ ▒░
░ ▓██▄   ▓██  ▀█ ██▒░░  █   ░░░  █   ░
  ▒   ██▒▓██▒  ▐▌██▒ ░ █ █ ▒  ░ █ █ ▒
▒██████▒▒▒██░   ▓██░▒██▒ ▒██▒▒██▒ ▒██▒
▒ ▒▓▒ ▒ ░░ ▒░   ▒ ▒ ▒▒ ░ ░▓ ░▒▒ ░ ░▓ ░
░ ░▒  ░ ░░ ░░   ░ ▒░░░   ░▒ ░░░   ░▒ ░
░  ░  ░     ░   ░ ░  ░    ░   ░    ░
      ░           ░  ░    ░   ░    ░"""


def default_banner_logo(color: str = "#FF3B30") -> str:
    """The compact SNXX wordmark as rich markup in a single color.

    One word, one color: the operator console reads the brand at a glance. A skin can
    recolor it (``banner_logo_color``) or replace the art outright (``banner_logo``)."""
    return "\n".join(f"[bold {color}]{line}[/]" for line in SNXX_AGENT_LOGO_ART.splitlines())


# === Skills scanning ===

# Per-process caches: ``None`` until computed, then a 1-tuple ``(value,)`` so a computed ``None``
# is distinguishable from "not yet computed". Reset by assigning ``None`` (tests, ``snxx skills``).
_available_skills_cache: Optional[tuple] = None
_git_banner_state_cache: Optional[tuple] = None
_latest_release_cache: Optional[tuple] = None

_UNCACHED = object()  # compute() result that must not be memoized


def _memo(cache_name: str, compute):
    """Return the cached value under module global ``cache_name``, computing (and storing) it once.

    Not consulted under a routed profile (SNXX_HOME override): every memo here is derived from the
    launch home (its skills tree, its checkout), and the TUI gateway calls these per profile."""
    from snxx_constants import get_snxx_home_override
    if get_snxx_home_override() is not None:
        return compute()
    cached = globals()[cache_name]
    if cached is not None:
        return cached[0]
    value = compute()
    if value is not _UNCACHED:
        globals()[cache_name] = (value,)
    return value


def get_available_skills() -> dict[str, list[str]]:
    """Return skills grouped by category, filtered by platform and disabled state.

    Cached per-process (the skills-tree walk costs ~100ms and feeds only the startup banner);
    ``prefetch_banner_data()`` pays it off-thread. A failed scan yields ``{}`` and is not cached.
    """
    def _scan():
        from tools.skills_tool import find_all_skills
        return find_all_skills()  # already filtered

    def _compute():
        all_skills = _quiet(_scan)
        if all_skills is None:
            return _UNCACHED
        skills_by_category: dict[str, list[str]] = {}
        for skill in all_skills:
            skills_by_category.setdefault(skill.get("category") or "general", []).append(skill["name"])
        return skills_by_category
    result = _memo("_available_skills_cache", _compute)
    return {} if result is _UNCACHED else result
def format_banner_version_label() -> str:
    """Return the version label shown in the startup banner title."""
    from snxx_cli.config import get_project_root
    from snxx_cli.steward import read_install_stamp
    from snxx_cli.update_channel import is_canary_tag

    stamp = read_install_stamp(get_project_root())
    if stamp.get("distribution") == "desktop-app":
        label = f"Snxx Agent v{get_version_info().derived_version}"
        if stamp.get("source") == "commit-build":
            return f"{label} · commit-build · {str(stamp.get('commit') or '')[:12]}"
        if stamp.get("tag"):
            channel = "canary" if is_canary_tag(stamp["tag"]) else "stable"
            return f"{label} · {channel}"
        if stamp.get("payload") == "bootstrap":
            # The old installer shell's CLI backend: the shell never updates
            # itself (`self`), the managed checkout under it does. Name the
            # shell so it doesn't read as a plain packaged build.
            return f"{label} · installer"
        return label

    base = f"Snxx Agent v{get_version_info().derived_version} ({RELEASE_DATE})"
    from snxx_cli import source_check
    from snxx_cli.config import load_config
    from snxx_cli.update_channel import resolve_update_channel

    # Standalone: name the install channel when it is not the source branch
    # (a local config read plus a local rev-parse; never the network). The
    # upstream "carried N commits" git state was part of the update banner and
    # is gone.
    channel = resolve_update_channel(_quiet(load_config), get_project_root())
    if channel != "main":
        head = source_check._git_stdout(["rev-parse", "HEAD"], cwd=get_project_root())
        return f"{base} · {channel}" + (f" · local {head[:12]}" if head else "")
    return base


# === Non-blocking background prefetch ===


def _daemon(name: Optional[str], target) -> None:
    """Start a daemon thread running ``target`` with any exception swallowed."""
    threading.Thread(target=lambda: _quiet(target), name=name, daemon=True).start()


def _skip_background_prefetch() -> bool:
    """True when the banner's background prefetch threads must not start.

    Under pytest the prefetch daemon would warm process-wide caches at an
    arbitrary point after import, which some tests observe as surprise state
    (an empty skills index cached before their fixture seeds one). Nothing
    under pytest needs the warm-up; tests that exercise the prefetch itself
    monkeypatch this predicate to False.

    ``PYTEST_CURRENT_TEST`` is only set while a test runs, not during
    collection-time imports, hence the ``sys.modules`` check as well.
    """
    return "PYTEST_CURRENT_TEST" in os.environ or "pytest" in sys.modules


_banner_data_prefetch_started = False


def prefetch_banner_data():
    """Warm the banner's I/O-heavy inputs in a daemon thread.

    The skills index (~110ms) is cached per-process by its own module, so warming it while the
    main thread pays the CPU-bound imports overlaps I/O with import work. Idempotent; failures
    don't matter because the banner recomputes anything missing.
    """
    global _banner_data_prefetch_started
    if _banner_data_prefetch_started:
        return
    _banner_data_prefetch_started = True
    if _skip_background_prefetch():
        return
    _daemon("banner-data-prefetch", get_available_skills)


# === Welcome banner ===

def _format_context_length(tokens: int) -> str:
    """Format a token count for display (e.g. 128000 → '128K', 1048576 → '1M')."""
    for unit, div in (("M", 1_000_000), ("K", 1_000)):
        if tokens >= div:
            val = tokens / div
            rounded = round(val)
            return f"{rounded}{unit}" if abs(val - rounded) < 0.05 else f"{val:.1f}{unit}"
    return str(tokens)


def _display_toolset_name(toolset_name: str) -> str:
    """Normalize internal/legacy toolset identifiers for banner display."""
    return toolset_name.removesuffix("_tools") if toolset_name else "unknown"


def _short_label(name: str) -> str:
    """Truncate a model/preset slug to fit the banner's left column."""
    return name[:25] + "..." if len(name) > 28 else name


# === Banner snapshot — warm-launch fast path ===
# The tool panel needs the full tool registry (~0.5-0.9s cold, the largest chunk of time-to-
# banner). The list is a pure function of (config.yaml, .env, code checkout, enabled toolsets),
# so the rendered inputs are snapshotted to disk and replayed when the fingerprint matches. The
# agent's REAL tool list is still computed fresh at first message; the snapshot only feeds the
# cosmetic panel, and a background refresh (cli.show_banner) re-verifies it right after render.

_BANNER_SNAPSHOT_VERSION = 1


def _banner_snapshot_path() -> Path:
    return get_snxx_home() / "cache" / "banner_snapshot.json"


def banner_snapshot_fingerprint() -> Optional[str]:
    """Fingerprint the inputs the banner tool panel depends on."""
    import hashlib
    def _inputs():
        from snxx_cli.config import get_config_path
        return (get_config_path(), get_snxx_home() / ".env")
    paths = _quiet(_inputs)
    if paths is None:
        return None
    parts = [f"v{_BANNER_SNAPSHOT_VERSION}"]
    for p in paths:
        st = _quiet(p.stat)
        parts.append(f"{p.name}:{st.st_mtime_ns}:{st.st_size}" if st else f"{p.name}:absent")
    # Code checkout: commit when known, otherwise its derived version.
    version_info = get_version_info()
    parts.append(version_info.commit or version_info.derived_version)
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def load_banner_snapshot(enabled_toolsets: list[str] | None = None) -> Optional[dict[str, Any]]:
    """Return the stored banner snapshot when its fingerprint is current."""
    blob = _quiet(lambda: json.loads(_banner_snapshot_path().read_text(encoding="utf-8-sig")))
    if not isinstance(blob, dict):
        return None
    fp = banner_snapshot_fingerprint()
    if (not fp or blob.get("fingerprint") != fp
            or blob.get("enabled_toolsets") != sorted(enabled_toolsets or [])
            or not isinstance(blob.get("tools"), list)
            or not all(isinstance(blob.get(k), dict)
                       for k in ("toolset_map", "availability", "skills_by_category"))):
        return None
    return blob


def save_banner_snapshot(tools: list[dict], enabled_toolsets: list[str], availability: dict[str, Any],
                         toolset_map: dict[str, str]) -> None:
    """Persist the banner tool panel inputs for next launch (best-effort)."""
    fp = banner_snapshot_fingerprint()
    if not fp:
        return
    payload = {
        "fingerprint": fp,
        "enabled_toolsets": sorted(enabled_toolsets or []),
        "tools": [{"function": {"name": t["function"]["name"]}}
                  for t in tools if isinstance(t, dict) and t.get("function", {}).get("name")],
        "toolset_map": toolset_map,
        "availability": {
            "unavailable_toolsets": availability.get("unavailable_toolsets", []),
            **{k: list(availability.get(k, [])) for k in ("lazy_tools", "disabled_tools")}},
        "skills_by_category": get_available_skills(),
    }

    def _write():
        from utils import atomic_json_write
        atomic_json_write(_banner_snapshot_path(), payload, indent=None, mode=0o600)
    _quiet(_write)


def compute_toolset_availability(enabled_toolsets: list[str] | None = None) -> dict[str, Any]:
    """Compute ``{"unavailable_toolsets", "lazy_tools", "disabled_tools"}`` for the banner.

    Split out so the result can be snapshotted and replayed without importing ``model_tools``.
    """
    from model_tools import check_tool_availability, TOOLSET_REQUIREMENTS
    enabled_toolsets = enabled_toolsets or []
    _, unavailable_toolsets = check_tool_availability(quiet=True)
    # The availability check walks the GLOBAL registry, so it includes toolsets outside this
    # agent's platform set (e.g. `discord` on a CLI session) which must never surface in
    # "Available Tools". Restrict to enabled toolsets; an enabled toolset with unmet deps
    # legitimately shows as disabled/lazy below.
    _enabled_ts = {str(t) for t in enabled_toolsets}
    if _enabled_ts:
        unavailable_toolsets = [
            item for item in unavailable_toolsets if str(item.get("id", item.get("name", ""))) in _enabled_ts]
    # Toolsets with a check_fn are lazy-initialized (e.g. honcho): unavailable at banner time
    # because the check hasn't run yet, but not misconfigured.
    lazy_tools, disabled_tools = set(), set()
    for item in unavailable_toolsets:
        is_lazy = TOOLSET_REQUIREMENTS.get(item.get("name", ""), {}).get("check_fn")
        (lazy_tools if is_lazy else disabled_tools).update(item.get("tools", []))
    return {"unavailable_toolsets": unavailable_toolsets, "lazy_tools": sorted(lazy_tools),
            "disabled_tools": sorted(disabled_tools)}
def _mcp_failed_line(name: str, transport: str, error: Optional[str]) -> str:
    """Failed MCP connect: the short reason (already humanised by ``_format_connect_error``) and the
    exact next command, so 'failed' is never the whole story."""
    from rich.markup import escape
    reason = escape(" ".join(str(error or "").split())[:120]) or "no details recorded"
    next_cmd = (f"snxx mcp login {name}" if re.search(r"\b401\b|unauthori[sz]ed", reason, re.IGNORECASE)
                else f"snxx mcp test {name}")
    return (f"[red]{name}[/] [dim]({transport})[/] [red]— could not connect:[/] {reason} "
            f"[dim]— run `{next_cmd}`[/]")


def _truncate_tool_names(tool_names: list[str]) -> list[Optional[str]]:
    """Cut a toolset's tool list to ~42 columns; ``None`` marks the elided tail."""
    if len(", ".join(tool_names)) <= 45:
        return list(tool_names)
    short_names: list[Optional[str]] = []
    length = 0
    for name in tool_names:
        if length + len(name) + 2 > 42:
            short_names.append(None)
            break
        short_names.append(name)
        length += len(name) + 2
    return short_names


def _moa_aggregator_label(preset_name: str) -> str:
    """Short aggregator-model label for a MoA preset ("" when the preset has none)."""
    from snxx_cli.config import load_config
    from snxx_cli.moa_config import normalize_moa_config
    preset = normalize_moa_config(load_config().get("moa") or {}).get("presets", {}).get(preset_name)
    model = str(((preset or {}).get("aggregator") or {}).get("model") or "")
    return model.split("/")[-1]


def _mcp_configured() -> bool:
    """Cheap probe: does config.yaml or the persisted plugin key cache name any MCP server?

    The full ``get_mcp_status()`` path resolves portable plugin MCP servers, which JOINS the in-flight
    background plugin discovery (~100ms on the startup path), so skip it when nothing is configured.
    When either probe can't tell, take the full path.
    """
    def _native():
        from snxx_cli.config import load_config
        return bool((load_config() or {}).get("mcp_servers"))

    def _portable():
        from snxx_cli.plugins import get_portable_mcp_server_names_nowait
        return bool(get_portable_mcp_server_names_nowait())
    return _quiet(_native, True) or _quiet(_portable, True)


def _probe_mcp_status() -> list:
    from tools.mcp_tool_discovery import get_mcp_status
    return get_mcp_status()


def _codex_runtime_active() -> bool:
    """True when the codex_app_server runtime is active (tool counts then live inside codex)."""
    from snxx_cli.codex_runtime_switch import get_current_runtime
    from snxx_cli.config import load_config
    return get_current_runtime(load_config()) == "codex_app_server"


def _active_profile_name() -> Optional[str]:
    from snxx_cli.profiles import get_active_profile_name
    return get_active_profile_name()


def _banner_left_lines(model: str, cwd: str, session_id, context_length, provider, *, accent: str, dim: str,
                       context_pinned: bool = False) -> list:
    """Model / cwd / session lines under the hero art. ``context_pinned`` marks a
    ``model.context_length`` pin so the user can tell it apart from provider metadata (#66168)."""
    def _dim_sep(label: str) -> str:
        return f" [dim {dim}]·[/] [dim {dim}]{label}[/]"
    lines = []
    pin = " (pinned)" if context_pinned else ""
    ctx_str = _dim_sep(f"{_format_context_length(context_length)} context{pin}") if context_length else ""
    provider_str = _dim_sep((provider or "").strip()) if (provider or "").strip() else ""
    if (provider or "").strip().lower() == "moa":
        # MoA virtual provider: ``model`` is a preset name; show it with its aggregator.
        agg_label = _quiet(lambda: _moa_aggregator_label(model), "")
        agg_str = _dim_sep(f"agg {agg_label}") if agg_label else ""
        lines.append(f"[{accent}]MoA: {_short_label(model)}[/]{agg_str}{ctx_str}")
    elif not (model or "").strip() or (model or "").strip().lower() == "unknown":
        # Unconfigured install: the clearest place to say what is wrong and how to fix it.
        lines.append(f"[bold red]no model configured[/] [dim {dim}]— run /model or snxx setup[/]")
    else:
        model_short = model.split("/")[-1].removesuffix(".gguf")
        lines.append(f"[{accent}]{_short_label(model_short)}[/]{ctx_str}{provider_str}")
    if os.getenv("SNXX_YOLO_MODE"):
        lines.append(f"[bold red]⚠ YOLO mode[/] [dim {dim}]— all approval prompts bypassed[/]")
    lines.append(f"[dim {dim}]{cwd}[/]")
    if session_id:
        lines.append(f"[dim {_skin_color('session_border', '#616161')}]Session: {session_id}[/]")
    return lines


# The operator's offensive-security skill pack lives under its own category; the
# panel counts it apart from the common skills.
# A skill counts as OFFSEC when it lives under the security category (any
# sub-path: ``security/reverse``, ``security/appsec``, …) or under one of the
# offensive aliases. Everything else is a common skill.
_OFFSEC_CATEGORY_ROOTS = frozenset({"security"})
_OFFSEC_SKILL_CATEGORIES = frozenset(
    {"offsec", "offense", "offensive-security", "redteam", "red-team", "pentest"})


def _is_offsec_category(category: str) -> bool:
    """True when a skill category path names the security/offensive domain."""
    path = str(category or "").strip().lower().replace("\\", "/")
    if not path:
        return False
    if path in _OFFSEC_SKILL_CATEGORIES:
        return True
    root = path.split("/", 1)[0]
    return root in _OFFSEC_CATEGORY_ROOTS


def _skill_counts(skills_by_category: dict[str, list[str]]) -> tuple[int, int]:
    """``(common, offsec)`` skill counts: the operator's security/offensive
    pack is counted apart from the everyday ones."""
    common = offsec = 0
    for category, names in (skills_by_category or {}).items():
        if _is_offsec_category(category):
            offsec += len(names)
        else:
            common += len(names)
    return common, offsec


def _banner_counts_line(tools_count: int, skills_by_category: dict[str, list[str]], *, dim: str, text: str) -> str:
    """One line: how many tools, how many common skills, how many OFFSEC skills."""
    common, offsec = _skill_counts(skills_by_category)
    parts = [f"{tools_count} tools", f"{common} common skills", f"{offsec} OFFSEC skills"]
    return f"[{text}]{' · '.join(parts)}[/]"


def build_welcome_banner(
    console: "Console", model: str, cwd: str, tools: list[dict] | None = None, enabled_toolsets: list[str] | None = None,
    session_id: str | None = None, get_toolset_for_tool=None, context_length: int | None = None, provider: str | None = None,
    availability: dict[str, Any] | None = None, skills_by_category: dict[str, list[str]] | None = None,
    context_pinned: bool = False,
):
    """Build and print a welcome banner with hero art on left and info on right.

    When ``provider == "moa"``, ``model`` is a MoA preset name and the aggregator is rendered.
    Passing a precomputed ``availability`` together with ``get_toolset_for_tool`` avoids any
    ``model_tools`` import (banner snapshot replay).
    """
    from rich.panel import Panel
    from rich.table import Table
    if get_toolset_for_tool is None:
        from model_tools import get_toolset_for_tool
    tools = tools or []
    enabled_toolsets = enabled_toolsets or []
    if availability is None:
        availability = compute_toolset_availability(enabled_toolsets)
    _enabled_ts = {str(t) for t in enabled_toolsets}
    # Resolve skin colors once for the entire banner
    accent = _skin_color("banner_accent", "#FF6B5A")
    dim = _skin_color("banner_dim", "#6B6B74")
    text = _skin_color("banner_text", "#E8E8EC")
    _bskin = _quiet(_active_skin)
    # Left: the identity (model, working directory, session). Right: the build
    # line, then the inventory. No hero art — the panel reads as a status card.
    # A skin that ships its own hero art keeps it above the identity lines; the
    # default console shows none (the panel is a status card, not a poster).
    _hero = getattr(_bskin, "banner_hero", None)
    left_lines = ([_hero, ""] if _hero else []) + _banner_left_lines(
        model, cwd, session_id, context_length, provider, accent=accent, dim=dim,
        context_pinned=context_pinned)
    # The build line: version id + the release it came from + the channel/commit the
    # last update left behind.
    right_lines = [f"[bold {_skin_color('banner_title', '#FF3B30')}]{format_banner_version_label()}[/]"]
    # MCP Servers (only if configured) — see ``_mcp_configured`` for why the cheap probe.
    mcp_status = _quiet(_probe_mcp_status, []) if _mcp_configured() else []
    mcp_connected = sum(1 for s in mcp_status if s["connected"])
    # The skills catalog is only reachable when the `skills` toolset is enabled (skill_view /
    # skill_manage). When disabled (Blank Slate) the agent cannot load any skill, so advertising
    # the on-disk catalog would be misleading — reflect the real state.
    _skills_enabled = (not _enabled_ts) or ("skills" in _enabled_ts)
    if not _skills_enabled:
        skills_by_category = {}
    elif skills_by_category is None:
        skills_by_category = get_available_skills()
    # Counts only: the toolset-by-toolset and category-by-category listings live in
    # `snxx tools` / `snxx skills`; the start panel is a status card.
    right_lines.append(_banner_counts_line(len(tools), skills_by_category, dim=dim, text=text))
    if mcp_connected:
        right_lines.append(f"[dim {dim}]{mcp_connected} MCP servers connected[/]")
    # Flag the codex_app_server runtime so users understand why tool counts may not match what's
    # reachable (codex builds its own tool list inside the spawned subprocess).
    if _quiet(_codex_runtime_active, False):
        right_lines.append(f"[bold {accent}]Runtime:[/] [{text}]codex app-server[/] "
                           f"[dim {dim}](terminal/file ops/MCP run inside codex)[/]")
    # Show active profile name when not 'default'. Never break the banner over a profiles.py bug.
    _profile_name = _quiet(_active_profile_name)
    if _profile_name and _profile_name != "default":
        right_lines.append(f"[bold {accent}]Profile:[/] [{text}]{_profile_name}[/]")
    right_lines.append(f"[dim {dim}]/help for commands[/]")
    # Wide terminals get the two-column card (identity | inventory); narrow ones
    # stack the identity above the inventory, so neither column wraps. The
    # console's own width is the truth (a piped banner renders narrower than
    # the terminal it was launched from).
    panel_width = getattr(console, "width", None) or shutil.get_terminal_size().columns
    if panel_width < 76:
        panel_body = "\n".join(left_lines + [""] + right_lines)
    else:
        layout_table = Table.grid(padding=(0, 2))
        layout_table.add_column("left", justify="left")
        layout_table.add_column("right", justify="left")
        layout_table.add_row("\n".join(left_lines), "\n".join(right_lines))
        panel_body = layout_table
    outer_panel = Panel(
        panel_body,
        border_style=_skin_color("banner_border", "#63636C"), padding=(0, 2))
    console.print()
    # The wordmark is 38 columns wide: show it whenever the terminal can hold it
    # (plus a margin), not only on wide terminals.
    if panel_width >= len(max(SNXX_AGENT_LOGO_ART.splitlines(), key=len)) + 4:
        console.print(getattr(_bskin, "banner_logo", None)
                      or default_banner_logo(_bskin.get_color("banner_logo_color", "#FF3B30")))
        console.print()
    console.print(outer_panel)
