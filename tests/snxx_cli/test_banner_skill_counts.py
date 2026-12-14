"""The startup counts line splits everyday skills from the operator's OFFSEC pack.

A skill counts as OFFSEC when it lives under the security category (any
sub-path — ``security/reverse``, ``security/appsec``) or under one of the
offensive aliases; everything else is a common skill. Without the split, an
operator cannot see at a glance how much of the loaded library is offensive
tooling.
"""
from __future__ import annotations

import pytest

from snxx_cli.banner import _banner_counts_line, _skill_counts


@pytest.mark.parametrize(
    ("categories", "expected"),
    [
        ({"creative": ["a", "b"], "software-development": ["c"]}, (3, 0)),
        ({"security": ["web-pentest"]}, (0, 1)),
        ({"security/appsec": ["red-web"], "security/reverse": ["red-reverse", "re-code"]}, (0, 3)),
        ({"offsec": ["a"], "red-team": ["b"]}, (0, 2)),
        ({"creative": ["a"], "security/appsec": ["b"]}, (1, 1)),
        ({}, (0, 0)),
    ],
)
def test_skill_counts_split_by_category(categories, expected):
    assert _skill_counts(categories) == expected


def test_counts_line_reports_tools_common_and_offsec():
    line = _banner_counts_line(
        19, {"creative": ["a"], "security/appsec": ["b", "c"]}, dim="#6B6B74", text="#E8E8EC")

    assert "19 tools" in line
    assert "1 common skills" in line
    assert "2 OFFSEC skills" in line
