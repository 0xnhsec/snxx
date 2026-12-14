"""Tests for `snxx fallback` — chain reading, add/remove/clear, legacy migration."""
from __future__ import annotations

import types
from pathlib import Path
from unittest.mock import patch

import pytest
import snxx_yaml as yaml

# ---------------------------------------------------------------------------
# Shared fixture — isolate SNXX_HOME so save_config writes to tmp_path
# ---------------------------------------------------------------------------

@pytest.fixture()
def isolated_home(tmp_path, monkeypatch):
    home = tmp_path / ".snxx"
    home.mkdir(exist_ok=True)
    monkeypatch.setenv("SNXX_HOME", str(home))
    return tmp_path

def _write_config(home: Path, data: dict) -> None:
    config_path = home / ".snxx" / "config.yaml"
    config_path.write_text(yaml.safe_dump(data), encoding="utf-8")

def _read_config(home: Path) -> dict:
    config_path = home / ".snxx" / "config.yaml"
    return yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}

# ---------------------------------------------------------------------------
# _read_chain / _write_chain
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# _extract_fallback_from_model_cfg
# ---------------------------------------------------------------------------

class TestExtractFallback:
    def test_extracts_from_default_field(self):
        from snxx_cli.fallback_cmd import _extract_fallback_from_model_cfg
        model_cfg = {"provider": "openrouter", "default": "anthropic/claude-sonnet-4.6"}
        assert _extract_fallback_from_model_cfg(model_cfg) == {
            "provider": "openrouter",
            "model": "anthropic/claude-sonnet-4.6",
        }

    def test_returns_none_without_model(self):
        from snxx_cli.fallback_cmd import _extract_fallback_from_model_cfg
        assert _extract_fallback_from_model_cfg({"provider": "openrouter"}) is None

# ---------------------------------------------------------------------------
# cmd_fallback_list
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# cmd_fallback_add — mock select_provider_and_model
# ---------------------------------------------------------------------------

class TestAddCommand:
    def test_add_appends_new_entry(self, isolated_home):
        _write_config(isolated_home, {
            "model": {"provider": "anthropic", "default": "claude-sonnet-4-6"},
        })

        def fake_picker(args=None):
            # Simulate what the real picker does: writes the selection to config["model"]
            from snxx_cli.config import load_config, save_config
            cfg = load_config()
            cfg["model"] = {
                "provider": "openrouter",
                "default": "anthropic/claude-sonnet-4.6",
                "base_url": "https://openrouter.ai/api/v1",
                "api_mode": "chat_completions",
            }
            save_config(cfg)

        with patch("snxx_cli.main.select_provider_and_model", side_effect=fake_picker), \
                patch("snxx_cli.main._require_tty"):
            from snxx_cli.fallback_cmd import cmd_fallback_add
            cmd_fallback_add(types.SimpleNamespace())

        cfg = _read_config(isolated_home)
        # Primary is preserved
        assert cfg["model"]["provider"] == "anthropic"
        assert cfg["model"]["default"] == "claude-sonnet-4-6"
        # Fallback was appended
        assert cfg["fallback_providers"] == [
            {
                "provider": "openrouter",
                "model": "anthropic/claude-sonnet-4.6",
                "base_url": "https://openrouter.ai/api/v1",
                "api_mode": "chat_completions",
            }
        ]

    def test_add_rejects_same_as_primary(self, isolated_home):
        _write_config(isolated_home, {
            "model": {"provider": "openrouter", "default": "gpt-5.4"},
        })

        def fake_picker(args=None):
            # User picks the same thing that's already the primary
            from snxx_cli.config import load_config, save_config
            cfg = load_config()
            cfg["model"] = {"provider": "openrouter", "default": "gpt-5.4"}
            save_config(cfg)

        with patch("snxx_cli.main.select_provider_and_model", side_effect=fake_picker), \
                patch("snxx_cli.main._require_tty"):
            from snxx_cli.fallback_cmd import cmd_fallback_add
            cmd_fallback_add(types.SimpleNamespace())

        cfg = _read_config(isolated_home)
        assert "fallback_providers" not in cfg or cfg["fallback_providers"] == []

    def test_add_preserves_primary_when_picker_changes_it(self, isolated_home):
        """The picker mutates config["model"]; fallback_add must restore the primary."""
        _write_config(isolated_home, {
            "model": {
                "provider": "anthropic",
                "default": "claude-sonnet-4-6",
                "base_url": "https://api.anthropic.com",
                "api_mode": "anthropic_messages",
            },
        })

        def fake_picker(args=None):
            from snxx_cli.config import load_config, save_config
            cfg = load_config()
            cfg["model"] = {
                "provider": "openrouter",
                "default": "anthropic/claude-sonnet-4.6",
                "base_url": "https://openrouter.ai/api/v1",
                "api_mode": "chat_completions",
            }
            cfg["custom_providers"] = [
                {
                    "name": "Picker-created endpoint",
                    "base_url": "https://picker.example/v1",
                    "model": "picker-model",
                }
            ]
            save_config(cfg)

        with patch("snxx_cli.main.select_provider_and_model", side_effect=fake_picker), \
                patch("snxx_cli.main._require_tty"):
            from snxx_cli.fallback_cmd import cmd_fallback_add
            cmd_fallback_add(types.SimpleNamespace())

        cfg = _read_config(isolated_home)
        # Primary exactly as it was
        assert cfg["model"]["provider"] == "anthropic"
        assert cfg["model"]["default"] == "claude-sonnet-4-6"
        assert cfg["model"]["base_url"] == "https://api.anthropic.com"
        assert cfg["model"]["api_mode"] == "anthropic_messages"
        # Fallback added
        assert len(cfg["fallback_providers"]) == 1
        assert cfg["fallback_providers"][0]["provider"] == "openrouter"
        assert cfg["custom_providers"] == [
            {
                "name": "Picker-created endpoint",
                "base_url": "https://picker.example/v1",
                "model": "picker-model",
            }
        ]

    def test_restore_preserves_absent_active_provider(self):
        from contextlib import nullcontext

        from snxx_cli import auth, fallback_cmd

        store = {"version": 1, "providers": {}}

        def save_auth(value):
            store.clear()
            store.update(value)

        with patch.object(auth, "_load_auth_store", lambda: dict(store)), patch.object(
            auth, "_save_auth_store", save_auth
        ), patch.object(auth, "_auth_store_lock", nullcontext):
            before = fallback_cmd._snapshot_auth_active_provider()
            fallback_cmd._restore_auth_active_provider(before)

        assert "active_provider" not in store

    @pytest.mark.parametrize("picker_error", [LookupError("picker failed"), KeyboardInterrupt()],
                             ids=["exception", "ctrl-c"])
    def test_picker_failure_restores_persisted_primary_without_masking_error(
        self, isolated_home, picker_error
    ):
        """An ordinary picker exception or a Ctrl+C mid-picker must leave config.yaml's
        ``model`` exactly as it was before ``fallback add`` started (base only handled SystemExit)."""
        from snxx_cli import fallback_cmd

        primary_model = {
            "provider": "anthropic",
            "default": "claude-sonnet-4-6",
            "base_url": "https://api.anthropic.com",
            "api_mode": "anthropic_messages",
        }
        _write_config(isolated_home, {"model": primary_model, "theme": "midnight"})

        def failing_picker(args=None):
            from snxx_cli.config import load_config, save_config

            cfg = load_config()
            cfg["model"] = {
                "provider": "openrouter",
                "default": "anthropic/claude-sonnet-4.6",
                "base_url": "https://openrouter.ai/api/v1",
                "api_mode": "chat_completions",
            }
            save_config(cfg)
            raise picker_error

        with patch(
            "snxx_cli.main.select_provider_and_model",
            side_effect=failing_picker,
        ), patch("snxx_cli.main._require_tty"):
            with pytest.raises(type(picker_error)) as exc_info:
                fallback_cmd.cmd_fallback_add(types.SimpleNamespace())

        assert exc_info.value is picker_error
        persisted = _read_config(isolated_home)
        assert persisted["model"] == primary_model
        assert persisted["theme"] == "midnight"

# ---------------------------------------------------------------------------
# cmd_fallback_remove
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# cmd_fallback_clear
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# cmd_fallback dispatcher
# ---------------------------------------------------------------------------

class TestDispatcher:

    def test_unknown_subcommand_exits(self, isolated_home):
        _write_config(isolated_home, {})
        from snxx_cli.fallback_cmd import cmd_fallback
        with pytest.raises(SystemExit):
            cmd_fallback(types.SimpleNamespace(fallback_command="nope"))

# ---------------------------------------------------------------------------
# argparse wiring — verify the subparser is registered
# ---------------------------------------------------------------------------
