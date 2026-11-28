"""The code checks on Claude's (or the source's) sentence and quote."""
from story import checks

ITEM = {"id": "SR-1", "agency": "Water Quality Bureau",
        "title": "Lead Service Line Replacement",
        "summary": "",
        "text": "SUMMARY: This rule requires each community water\nsystem to replace lead lines within 10 years. "
                "The “deferred” schedule applies to sys-\ntems serving 10,000 or fewer people."}


def test_quote_word_for_word_with_messy_text():
    assert checks.quote_in("requires each community water system to replace lead lines", ITEM["text"])
    assert checks.quote_in('The "deferred" schedule applies to systems serving', ITEM["text"])   # curly quotes, line-break hyphen
    assert not checks.quote_in("requires every community water system to replace lead lines", ITEM["text"])
    assert not checks.quote_in("replace lead lines", ITEM["text"])   # too short to prove anything


def test_numbers_must_be_in_the_source():
    assert checks.check_sentence("Requires replacing lead lines within 10 years.", ITEM) == []
    assert "numbers not in the source: ['15']" in checks.check_sentence("Requires replacing lead lines within 15 years.", ITEM)
    assert checks.check_sentence("Gives systems serving 10,000 people more time to replace lead lines.", ITEM) == []


def test_names_must_be_in_the_source():
    p = checks.check_sentence("Requires replacing lead lines under the Safe Water Act within 10 years.", ITEM)
    assert any("names not in the source" in x and "Safe" in x for x in p)


def test_sentence_must_not_restate_the_title():
    assert any("restates the title" in p for p in checks.check_sentence("Lead service line replacement.", ITEM))


def test_sentence_must_not_open_with_the_agency():
    p = checks.check_sentence("The Bureau of Water Quality requires replacing lead lines.", ITEM)
    assert any("issuing agency" in x for x in p)
    assert checks.check_sentence("Requires community water systems to replace lead lines.", ITEM) == []


def test_no_hype_or_advice():
    assert any("banned" in p for p in checks.check_sentence("Sets a landmark lead line rule for systems.", ITEM))
    assert any("banned" in p for p in checks.check_sentence("Requires lead lines out; you should comment.", ITEM))
