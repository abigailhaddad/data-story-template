"""The house rules every Federal Data Stories topic follows, on YOUR files (topic tests), with topic_mail.checks:
the README states nothing that drifts and links the pages it must; posts/ meets the hub's contract."""
from pathlib import Path

import pytest
from topic_mail import checks, how_url
from topic_mail.footer import HUB_URL

from story import config

pytestmark = pytest.mark.topic
ROOT = Path(__file__).resolve().parents[1]
C = config.load_file(config.REAL)
SITE = (C.get("site_url") or "").strip().rstrip("/")


def must_link() -> list[str]:
    """The dataset (dataset_url), the topic's page (site_url: the hub page, or your Pages site) and its methods
    section (site_url + /#how). Each one only once it is set in config/topic.yaml."""
    return [u for u in (C.get("dataset_url") or "", SITE, config.methods_url(C) if SITE else "") if u]


def test_readme_states_nothing_that_drifts_and_links_what_it_must():
    """No model id, dollar amount or number in the README's own words: point at the file that holds the fact."""
    assert not checks.readme_problems(ROOT / "README.md", must_link=must_link())


def test_a_hub_topic_links_its_hub_methods_page():
    if SITE.startswith(HUB_URL):
        assert config.methods_url(C) == how_url(C["slug"]), "site_url must be the hub page for this slug"


def test_posts_meet_the_hubs_contract():
    """topic is the Buttondown tag (or, with no tag, the topic name), week a Monday, and the rest."""
    assert not checks.post_problems(ROOT, {C["slug"]: config.tag(C) or C["topic"]})
