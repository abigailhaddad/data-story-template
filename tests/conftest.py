"""Two kinds of tests live here.

- Template tests (everything not marked `topic`) check the machinery: screen, checks, rendering, sending, the
  workflows. They run against fixtures (tests/fixtures/topic.yaml, sample_week.json, fixture_story.py), never
  against your config/topic.yaml, patterns.py, actions.py or data.py, so customizing those can't break them.
  The weekly workflow runs only these before it builds anything.
- Topic tests (marked `topic`: test_methods.py, test_recall.py, test_house_rules.py) check YOUR files: the methods
  page matches your config, your screen passes your recall set and fails your named negatives, and the README and
  posts/ follow the house rules. The Tests workflow runs them on every push.
"""
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
os.environ["STORY_CONFIG"] = str(HERE / "fixtures" / "topic.yaml")   # before any story module reads the config
sys.path.insert(0, str(HERE))

import pytest  # noqa: E402

import fixture_story  # noqa: E402

SAMPLE = json.loads((HERE / "fixtures" / "sample_week.json").read_text())


def fixture_week(start):
    return SAMPLE["items"] if str(start) == SAMPLE["week"] else []


@pytest.fixture(autouse=True)
def template_fixtures(request, monkeypatch):
    if request.node.get_closest_marker("topic"):
        return
    from story import actions, data, explore, patterns, screen
    for k in ("EXPLORE_SAMPLE", "CONTROL_SAMPLE", "EMAIL_MAX_EXPLORED", "PROMOTE_MIN_HITS", "PROMOTE_MIN_RATE",
              "PROMOTE_WEEKS"):
        monkeypatch.setattr(patterns, k, getattr(fixture_story, k))
    monkeypatch.setattr(patterns, "GROUPS", fixture_story.GROUPS)
    monkeypatch.setattr(patterns, "EXPLORE", fixture_story.EXPLORE)
    monkeypatch.setattr(screen, "COMPILED", {g: [re.compile(p, re.I) for p in ps] for g, ps in fixture_story.GROUPS.items()})
    monkeypatch.setattr(explore, "EXPLORE_RX", {k: re.compile(v, re.I) for k, v in fixture_story.EXPLORE.items()})
    monkeypatch.setattr(actions, "_COMPILED", [(re.compile(p, re.I), w, r, proc) for p, w, r, proc in fixture_story.RULES])
    monkeypatch.setattr(data, "week", fixture_week)
