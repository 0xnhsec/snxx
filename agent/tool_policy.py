"""Positive read-only allowlist for plan mode and execution-profile dry runs.

Security decisions must not depend on a denylist of "known mutating" tools:
every new tool would silently become available in a read-only session. This
module is the opposite: a session in read-only mode gets exactly the tools
listed here, and everything else is removed from the tool surface.

Only add a name after checking that every action it exposes is observational.
Tools that write files, mutate browser state, send messages, spawn agents,
execute code, manage processes, or change configuration do not belong here.
"""

from __future__ import annotations

from typing import Any

# Read-only registry names. Keep this list small and review every addition.
READ_ONLY_TOOLS = frozenset({
    # Core inspection.
    "read_file",
    "search_files",
    "read_terminal",
    "read_window_below",
    "session_search",
    "skills_list",
    "skill_view",
    "clarify",
    # Tools that discover/describe other tools without invoking them. The
    # bridge's ``tool_call`` is deliberately absent: it would bypass the list.
    "tool_search",
    "tool_describe",
    # Web and media inspection.
    "web_search",
    "web_extract",
    "x_search",
    "vision_analyze",
    "video_analyze",
    # Browser inspection. Interactive actions (click/type/press/dialog/exec/cdp)
    # and credential-vault access are intentionally excluded.
    "browser_navigate",
    "browser_back",
    "browser_scroll",
    "browser_snapshot",
    "browser_get_images",
    "browser_vision",
    # Integration reads.
    "a2a_discover",
    "a2a_list",
    "a2a_history",
    "feishu_doc_read",
    "feishu_drive_list_comments",
    "feishu_drive_list_comment_replies",
    "kanban_list",
    "kanban_show",
    "kanban_attachments",
    "yb_query_group_info",
    "yb_query_group_members",
})


def is_read_only_tool(name: Any) -> bool:
    """True only for a reviewed, purely observational tool name."""
    return isinstance(name, str) and name in READ_ONLY_TOOLS


def filter_read_only_tools(tools: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Return only schemas whose function name is on the read-only allowlist."""
    kept: list[dict[str, Any]] = []
    for tool in tools or []:
        function = tool.get("function") if isinstance(tool, dict) else None
        name = function.get("name") if isinstance(function, dict) else None
        if is_read_only_tool(name):
            kept.append(tool)
    return kept


__all__ = ["READ_ONLY_TOOLS", "filter_read_only_tools", "is_read_only_tool"]
