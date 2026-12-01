"""The price table in config/topic.yaml is Anthropic's list price per million tokens (claude-api pricing table, cached
2026-11-03), checked 2026-12-01. A topic made from this template that adds a model adds its list price here too
(for Claude Opus 5.5, $4 / $20). The cap (weekly_cap_usd) is counted at these prices, so a wrong price is a wrong cap.
Claude Haiku 5.5's price is for prompts up to 100K tokens ($0.50 / $2.50 above); the screen sends far less."""
from story import config, llm

LIST = {"claude-opus-5-5": {"input": 4.0, "output": 20.0},
        "claude-sonnet-5-5": {"input": 2.0, "output": 10.0},
        "claude-haiku-5-5": {"input": 0.1, "output": 0.5}}


def test_prices_are_the_list_prices():
    prices = config.load()["prices_per_million_tokens"]
    for m, p in prices.items():
        assert m in LIST, f"{m}: add its list price to LIST (claude-api pricing table) and to config/topic.yaml"
        assert p == LIST[m], m


def test_every_model_has_a_price():
    assert {llm.SCREEN_MODEL, llm.PICK_MODEL, llm.SUBJECT_MODEL} <= set(llm.PRICES)
