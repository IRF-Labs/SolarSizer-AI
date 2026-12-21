"""Test fixture: the inverter catalog before the Pakistan datasheet models (data/inverters_pk.json) were added.

Tests that exercise a behaviour which only appears with a small catalog (an 800 V string fallback, a single-phase
fallback to 3-phase, an array larger than every single-phase inverter) pass this list explicitly, so the behaviour
stays covered however the real catalog grows.
"""
from app import INVERTER_CATALOG
from equipment_catalog import PK_INVERTERS

_PK_MODELS = {i["model"] for i in PK_INVERTERS}
LEGACY_INVERTER_CATALOG = [i for i in INVERTER_CATALOG if i["model"] not in _PK_MODELS]
assert len(LEGACY_INVERTER_CATALOG) == 7, "the legacy fixture must stay the 7 models the old tests were written for"
