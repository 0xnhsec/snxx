"""The single managed image row: model id → gateway, and a de-duplicated union catalog."""

from unittest.mock import patch

import tools.image_generation_managed as managed
from plugins.image_gen.krea import KREA_MODEL_IDS
from tools.image_generation_catalog import DEFAULT_MODEL, FAL_MODELS


def test_every_fal_and_krea_model_resolves_to_its_own_gateway_and_the_rest_to_portal():
    assert managed.managed_backend_for_model(None) == managed.FAL
    assert {managed.managed_backend_for_model(m) for m in FAL_MODELS} == {managed.FAL}
    assert {managed.managed_backend_for_model(m) for m in KREA_MODEL_IDS} == {managed.KREA}
    assert managed.managed_backend_for_model("vendor/some-portal-only-model") == managed.PORTAL


