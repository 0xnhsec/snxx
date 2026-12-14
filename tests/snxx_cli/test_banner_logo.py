"""The CLI banner is one word (SNXX) in one brand color.

The old art spelled "SNXX AGENT" across 80 columns, which fought the narrow-terminal
layout tiers; the wordmark is now 38 columns of block glyphs and takes a single color,
overridable per skin with ``banner_logo_color``.
"""


def test_banner_art_is_the_compact_snxx_wordmark():
    from snxx_cli.banner import SNXX_AGENT_LOGO_ART

    lines = SNXX_AGENT_LOGO_ART.splitlines()

    assert len(lines) == 9
    assert all(len(line) <= 40 for line in lines)
    assert lines[0].startswith("██████  ███▄    █ ▒██   ██▒▒██   ██▒")


def test_banner_logo_is_one_color_per_line():
    from snxx_cli.banner import default_banner_logo

    markup = default_banner_logo("#FF3B30")

    assert markup.count("[/]") == 9
    assert markup.count("[bold #FF3B30]") == 9


def test_banner_logo_defaults_to_the_red_brand_color():
    from snxx_cli.banner import default_banner_logo

    assert "[bold #FF3B30]" in default_banner_logo()
