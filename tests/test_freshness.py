"""A quiet week must pass the topic's own freshness check before it counts as quiet (data.freshness_problems)."""
import pytest

from story import config, data


@pytest.mark.topic
def test_the_freshness_check_is_written():
    """Fails in a topic's repo until freshness_problems checks its real source and FRESHNESS_PLACEHOLDER is False.
    The template's own toy topic (slug water) is exempt."""
    if config.load()["slug"] == "water":
        pytest.skip("the template's toy topic")
    assert not getattr(data, "FRESHNESS_PLACEHOLDER", False), (
        "src/story/data.py still has the placeholder freshness_problems: write the real check, then set "
        "FRESHNESS_PLACEHOLDER = False")
