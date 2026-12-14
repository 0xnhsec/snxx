"""Single-owner /model argument parsing (snxx_cli.model_switch.parse_model_switch_args)."""


from snxx_cli.model_switch import (
    MODEL_SWITCH_ERR_FLAG_NEEDS_VALUE,
    MODEL_SWITCH_ERR_ONCE_WITH_GLOBAL,
    MODEL_SWITCH_ERROR_TEXT,
    parse_model_switch_args,
)


# ---------------------------------------------------------------------------
# parse_model_switch_args — the ONE parser
# ---------------------------------------------------------------------------


def test_provider_flag_and_scopes():
    req = parse_model_switch_args("sonnet --provider anthropic --global")
    assert req.target == "sonnet"
    assert req.explicit_provider == "anthropic"
    assert req.is_global is True
    assert req.scope == "global"
    assert req.errors == ()

    assert parse_model_switch_args("sonnet").scope == "default"
    assert parse_model_switch_args("sonnet --session").scope == "session"
    assert parse_model_switch_args("sonnet \u2013session").scope == "session"  # iOS/Telegram en-dash
    assert parse_model_switch_args("sonnet --once").scope == "once"
    assert parse_model_switch_args("--refresh").force_refresh is True


def test_once_with_global_conflict():
    req = parse_model_switch_args("sonnet --once --global")
    assert MODEL_SWITCH_ERR_ONCE_WITH_GLOBAL in req.errors
    assert MODEL_SWITCH_ERROR_TEXT[MODEL_SWITCH_ERR_ONCE_WITH_GLOBAL] in req.error_messages()


def test_value_flag_without_its_value_is_reported():
    """``/model --provider`` (no value) is a typo, not a model named "--provider".

    The old parse folded the flag into the model text, so the switch answered
    "Model `--provider` was not found in this provider's model listing" — a
    model error for what is really a missing flag value.
    """
    req = parse_model_switch_args("--provider")

    assert MODEL_SWITCH_ERR_FLAG_NEEDS_VALUE in req.errors
    assert req.target == ""
    assert req.explicit_provider == ""
    assert MODEL_SWITCH_ERROR_TEXT[MODEL_SWITCH_ERR_FLAG_NEEDS_VALUE] in req.error_messages()


def test_value_flag_with_its_value_still_parses():
    req = parse_model_switch_args("sonnet --provider anthropic")

    assert req.errors == ()
    assert req.target == "sonnet"
    assert req.explicit_provider == "anthropic"
