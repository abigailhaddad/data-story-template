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


# Retries: one with the problems; one more only when that answer fails on length alone
def _picker(answers, calls):
    from story import classify

    def parse(model, output_cls, system, user, ledger, purpose, max_tokens, effort):
        calls.append(user)
        return classify.Pick(include=True, label="Other", centrality="main", consequence=2,
                             what_it_does=answers[len(calls) - 1], quote="each system shall test for lead every year")
    return parse


RETRY_ITEM = {"id": "SR-1", "title": "Lead Testing", "agency": "Water Quality Bureau", "date": "2026-11-18", "actions": [],
        "text": "Each system shall test for lead every year at every school and child care center it serves."}
LONG = "Requires " + " ".join(["water"] * 26) + "."           # 27 words
LONGER = "Requires " + " ".join(["water"] * 28) + "."


def test_a_sentence_that_fails_only_on_length_twice_gets_one_more_try(monkeypatch):
    from story import classify, llm
    calls = []
    monkeypatch.setattr(llm, "parse", _picker([LONGER, LONG, "Requires lead tests every year at schools."], calls))
    p = classify.pick_item(RETRY_ITEM, [], llm.Ledger(1.0))
    assert len(calls) == 3 and p["source"] == "claude" and p["why"] == "Requires lead tests every year at schools."
    assert f"at most {checks.SHORTER} words" in calls[2]


def test_otherwise_one_retry_then_full_list_only(monkeypatch):
    from story import classify, llm
    calls = []
    monkeypatch.setattr(llm, "parse", _picker(["Requires 12 tests.", LONG, "Requires 15 tests."], calls))   # a number, then length
    p = classify.pick_item(RETRY_ITEM, [], llm.Ledger(1.0))
    assert len(calls) == 3 and p["full_list_only"]                    # the second failed only on length: one more
    calls.clear()
    monkeypatch.setattr(llm, "parse", _picker(["Requires 12 tests.", "Requires 14 tests.", "never asked"], calls))
    p = classify.pick_item(RETRY_ITEM, [], llm.Ledger(1.0))
    assert len(calls) == 2 and p["full_list_only"] and p["rejected"] == "Requires 14 tests."
