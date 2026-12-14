"""The curator's prompt must state the same description window the index enforces.

The curator prompt tells the model how long a description may be ("keep the
trigger class in that window"). If the enforced limit moves and the prompt does
not, the curator starts advising against a rule the loader no longer applies.
"""
from __future__ import annotations

from agent.curator import CURATOR_REVIEW_PROMPT
from agent.skill_utils import SKILL_PROMPT_DESC_LIMIT


def test_curator_prompt_states_the_enforced_description_window():
    assert str(SKILL_PROMPT_DESC_LIMIT) in CURATOR_REVIEW_PROMPT, (
        f"the curator prompt must mention the {SKILL_PROMPT_DESC_LIMIT}-char description window"
    )


def test_description_window_is_the_one_the_index_applies():
    """The index shows ``desc[:LIMIT-3] + "..."`` — the visible window is the limit."""
    assert SKILL_PROMPT_DESC_LIMIT == 60
