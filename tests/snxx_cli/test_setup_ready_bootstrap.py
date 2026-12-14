"""The boot record: who carries inference, and the ``setup.ready`` announcement.

This build has no vendor free tier — the record answers "is a provider
configured, and which one carries inference" and nothing else. It exists so a
client learns that the setup state settled (the ``setup.ready`` broadcast)
instead of polling for it, and so a provider configured AFTER boot still counts.
"""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _clean_record():
    from snxx_cli import free_tier_bootstrap as fb

    fb.reset_for_tests()
    yield
    fb.reset_for_tests()


def test_the_record_answers_the_provider_state(monkeypatch):
    from snxx_cli import free_tier_bootstrap as fb

    monkeypatch.setattr(fb, "_inventory_other_providers", lambda: True)
    monkeypatch.setattr(fb, "_resolve_inference", lambda: "deepseek")

    record = fb.run_bootstrap(announce=False)

    assert record.provider_configured is True
    assert record.inference_provider == "deepseek"
    assert fb.current_record() is record


def test_the_payload_matches_the_declared_wire_shape(monkeypatch):
    """The ``setup.ready`` payload is validated against the contract's model."""
    from tui_gateway.contracts.events import SetupReadyPayload

    from snxx_cli import free_tier_bootstrap as fb

    monkeypatch.setattr(fb, "_inventory_other_providers", lambda: True)
    monkeypatch.setattr(fb, "_resolve_inference", lambda: "deepseek")

    record = fb.run_bootstrap(announce=False)
    payload = SetupReadyPayload.model_validate(record.as_payload())

    assert payload.provider_configured is True
    assert payload.inference_provider == "deepseek"
    # This build has no vendor free tier and no hosted identity.
    assert payload.free_tier_account is False
    assert payload.free_tier_route is False
    assert payload.has_identity is False


def test_a_provider_configured_after_boot_counts(monkeypatch):
    """A record that said "nothing configured" moves to true once the files moved."""
    from snxx_cli import free_tier_bootstrap as fb

    monkeypatch.setattr(fb, "_inventory_other_providers", lambda: False)
    monkeypatch.setattr(fb, "_resolve_inference", lambda: "")
    fb.run_bootstrap(announce=False)
    assert fb.current_record().provider_configured is False

    # The config files moved and something now carries inference.
    monkeypatch.setattr(fb, "_config_stamp", lambda: ("moved",))
    monkeypatch.setattr(fb, "_inventory_other_providers", lambda: True)
    monkeypatch.setattr(fb, "_resolve_inference", lambda: "openrouter")

    refreshed = fb.reconcile_record()

    assert refreshed is not None
    assert refreshed.provider_configured is True
    assert refreshed.inference_provider == "openrouter"


def test_a_configured_record_is_never_re_probed(monkeypatch):
    from snxx_cli import free_tier_bootstrap as fb

    monkeypatch.setattr(fb, "_inventory_other_providers", lambda: True)
    monkeypatch.setattr(fb, "_resolve_inference", lambda: "deepseek")
    fb.run_bootstrap(announce=False)

    monkeypatch.setattr(fb, "_inventory_other_providers", lambda: False)
    monkeypatch.setattr(fb, "_config_stamp", lambda: ("moved",))

    assert fb.reconcile_record().provider_configured is True


def test_the_bootstrap_announces_setup_ready(monkeypatch):
    """The broadcast carries the event name the contract declares."""
    from snxx_cli import free_tier_bootstrap as fb

    sent: list[tuple[str, dict]] = []

    class _Server:
        @staticmethod
        def _broadcast_global_event(name, payload):
            sent.append((name, payload))

    import tui_gateway.server as server_mod

    monkeypatch.setattr(server_mod, "_broadcast_global_event",
                        lambda name, payload: sent.append((name, payload)))
    monkeypatch.setattr(fb, "_inventory_other_providers", lambda: True)
    monkeypatch.setattr(fb, "_resolve_inference", lambda: "deepseek")

    fb.run_bootstrap()

    assert sent and sent[0][0] == "setup.ready"
    assert sent[0][1]["provider_configured"] is True
