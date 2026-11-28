"""The keyword screen against named test sets (toy items; replace them with real ones from your source).

tests/fixtures/recall.json: known positives. Every one must pass the screen, including ones that never use the
obvious words. tests/fixtures/negatives.json: "screen" items must NOT pass; "model" items pass the screen and are
for Claude to reject (checked by story-eval, which needs a key, not by pytest).

To add a miss someone found: put the item in recall.json with a note in "why", then widen patterns.py until
this passes.
"""
import json
from pathlib import Path

import pytest

from story.screen import passes

pytestmark = pytest.mark.topic   # your screen against your fixtures

FIX = Path(__file__).parent / "fixtures"
RECALL = json.loads((FIX / "recall.json").read_text())
NEG = json.loads((FIX / "negatives.json").read_text())


def test_every_item_has_a_reason():
    assert {i["id"] for i in RECALL["items"]} == set(RECALL["why"])
    assert {i["id"] for i in NEG["screen"] + NEG["model"]} == set(NEG["why"])


def test_every_known_positive_passes():
    missed = [i["id"] for i in RECALL["items"] if not passes(i)]
    assert not missed, f"screen missed known positives: {missed}"


def test_named_negatives_fail_the_screen():
    caught = [i["id"] for i in NEG["screen"] if passes(i)]
    assert not caught, f"screen passed named negatives: {caught}"


def test_model_negatives_reach_claude():
    assert all(passes(i) for i in NEG["model"])   # otherwise the eval isn't testing Claude
