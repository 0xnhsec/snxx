"""The CLI and the TUI must ship the SAME wordmark.

They are two runtimes (Python for the classic console, TypeScript for the TUI),
so the art is written twice — and it drifted: the TUI copy drifted a column
away from the console copy, so the two surfaces showed different logos. The
console copy is the reference (it is the one the operator pasted).
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]


def _cli_art() -> list[str]:
    from snxx_cli.banner import SNXX_AGENT_LOGO_ART

    return SNXX_AGENT_LOGO_ART.splitlines()


def _tui_art() -> list[str]:
    source = (REPO / "ui-tui" / "src" / "banner.ts").read_text(encoding="utf-8")
    block = re.search(r"const LOGO_ART = \[(.*?)\n\]", source, re.DOTALL)
    assert block, "ui-tui/src/banner.ts: LOGO_ART not found"
    return re.findall(r"^\s*'(.*)',?$", block.group(1), re.MULTILINE)


def test_wordmark_is_identical_in_both_runtimes():
    assert _tui_art() == _cli_art(), (
        "the TUI wordmark drifted from the console one — copy the CLI art verbatim into "
        "ui-tui/src/banner.ts"
    )


def test_wordmark_shape():
    art = _cli_art()

    assert len(art) == 9, "the SNXX wordmark is 9 rows"
    assert max(len(line) for line in art) <= 40, "the wordmark must stay narrow (layout tiers)"
    assert art[0].startswith("██████  ███▄"), "the wordmark starts with the SNXX block"


@pytest.mark.parametrize("side", ["cli", "tui"])
def test_no_product_suffix_in_the_wordmark(side):
    art = _cli_art() if side == "cli" else _tui_art()

    assert not any("AGENT" in line.upper() for line in art)
