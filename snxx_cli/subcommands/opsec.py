"""``snxx opsec`` subcommand parser."""

from __future__ import annotations

from typing import Callable


def build_opsec_parser(subparsers, *, cmd_opsec: Callable) -> None:
    """Attach the ``opsec`` subcommand to *subparsers*."""
    parser = subparsers.add_parser(
        "opsec",
        help="Show or edit the execution profile (scope, authorization, egress, cleanup)",
        description="Inspect or edit agent.execution_profile. Changes apply to the next session.",
    )
    nested = parser.add_subparsers(dest="opsec_action")
    nested.add_parser("show", help="Show the active profile (default)")
    nested.add_parser("json", help="Print the active profile as JSON")
    nested.add_parser("validate", help="Fail if the profile contradicts itself")
    nested.add_parser("reset", help="Reset the profile to defaults")
    setter = nested.add_parser("set", help="Set one profile field")
    setter.add_argument("key", help="name | authorization | scope | out_of_scope | allowed_hosts | egress | redaction | cleanup | dry_run | require_authorization | deny_tools | notes")
    setter.add_argument("value", nargs="+", help="Value (comma-separated for list fields)")
    parser.set_defaults(func=cmd_opsec)
