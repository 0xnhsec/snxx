"""Compaction presets raise the trigger on large windows without hardcoding model labels."""

from agent.context_compressor import (
    ContextCompressor,
    resolve_compaction_preset,
)


def _compressor(context_length, *, preset="auto", threshold=0.50, model="m", overrides=None):
    comp = ContextCompressor(
        model=model,
        threshold_percent=threshold,
        compaction_preset=preset,
        config_context_length=context_length,
        model_thresholds=overrides,
        quiet_mode=True,
    )
    assert comp.context_length == context_length
    return comp


def test_auto_keeps_large_window_from_compacting_at_half():
    comp = _compressor(1_000_000)

    assert comp.threshold_percent == 0.72
    assert comp.threshold_tokens == 720_000


def test_auto_leaves_small_windows_on_the_raise_only_floor():
    comp = _compressor(128_000)

    assert comp.threshold_percent == 0.75


def test_manual_preserves_the_configured_threshold():
    comp = _compressor(1_000_000, preset="manual")

    assert comp.threshold_percent == 0.50


def test_explicit_model_override_beats_the_preset():
    comp = _compressor(1_000_000, overrides={"m": 0.60})

    assert comp.threshold_percent == 0.60


def test_unknown_preset_is_manual():
    assert resolve_compaction_preset("nonsense", 1_000_000, 0.50) == 0.50
    assert resolve_compaction_preset("auto", 200_000, 0.50) == 0.50
    assert resolve_compaction_preset("auto", 600_000, 0.50) == 0.72
