"""The subject (2026-12-01): the topic's name and a short, checked version of the top item. Never a date, never a
count the top item doesn't state; the name alone when nothing leads."""
import datetime as dt
import re

import fake_claude
import pytest

from story import config, llm, run, subject

TOPIC = "Drinking water in the Sample Register"
WEEK = dt.date(2026, 11, 16)
TOP = ("ID: SR-2026-0102\nAgency: Office of Drinking Water\nTitle: Proposed Maximum Contaminant Levels for Four "
       "Additional PFAS Compounds\nWhat it does: Proposes enforceable limits for four more PFAS compounds in public "
       "water systems.")


@pytest.mark.parametrize("text,problem", [
    ("PFAS limits proposed, week of Nov 16", "has a date"),
    ("PFAS limits proposed for 2027", "has a date"),
    ("Proposes limits for 6 more PFAS compounds", "numbers not in the top item"),
    ("EPA proposes limits for more PFAS compounds", "names not in the top item"),
    ("Proposes limits on PFAS from Chemours plants", "names not in the top item"),
    ("Final limits for four more PFAS compounds", "which the top item does not"),
    ("PFAS limits will cover public water systems", "which the top item does not"),
    ("Landmark limits for four PFAS compounds", "banned wording"),
    ("New PFAS limits?", "banned wording"),
    ('"Enforceable" PFAS limits proposed', "quotation marks"),
    ("Public water systems must monitor PFAS quarterly", None),
    ("Proposes enforceable limits for four more PFAS compounds in public water systems", "longer than 60"),
])
def test_each_check_catches_its_problem(text, problem):
    if problem is None:
        assert subject.check(text, TOP) == [], subject.check(text, TOP)
        return
    assert any(problem in p for p in subject.check(text, TOP)), subject.check(text, TOP)


def test_would_stays_would():
    top = "What it does: Would require public water systems to test for PFAS every quarter."
    assert any("where the top item says" in p for p in subject.check("Public water systems required to test for PFAS", top))
    assert any("where the top item says" in p for p in subject.check("Requires PFAS tests every quarter", top))
    assert subject.check("Would require PFAS tests every quarter", top) == []


def test_a_subject_that_only_uses_the_top_item_passes():
    assert subject.check("Office of Drinking Water proposes limits on four PFAS", TOP) == []
    assert subject.check("Proposes limits for four more PFAS compounds", TOP) == []


def test_the_first_option_that_passes_is_used_and_the_others_are_logged():
    opts = ["Proposes limits for four more PFAS compounds, comments due Jan 20", "Proposes PFAS limits for 2,000 systems",
            "Proposes limits for four more PFAS compounds", "PFAS limits"]
    chosen, turned_down = subject.choose(opts, TOP)
    assert chosen == "Proposes limits for four more PFAS compounds"
    assert [d["value"] for d in turned_down] == opts[:2]


def test_fallback_is_the_sentence_cut_at_a_word_with_no_date_or_ellipsis():
    s = "Proposes limits for four PFAS compounds in public water systems; comments due by Jan 20, 2027."
    out = subject.cut(s, 60)
    assert out == "Proposes limits for four PFAS compounds in public water"
    assert "…" not in out and not subject.DATE.search(out) and len(out) <= 60
    assert subject.cut("Requires community water systems to replace lead service lines within 10 years.", 31) \
        == "Requires community water"     # never ends on a small word ("... water systems to")
    assert subject.cut("Short sentence.", 60) == "Short sentence"


def test_no_top_item_is_the_name_alone_and_makes_no_call():
    s, rec = subject.write(TOPIC, None, None, llm.Ledger(1.0))
    assert s == TOPIC and rec["how"].startswith("no top item")


def test_code_only_or_no_model_uses_the_top_items_own_sentence(monkeypatch):
    monkeypatch.setattr(llm, "parse", lambda *a, **k: pytest.fail("no call without a ledger"))
    s, rec = subject.write(TOPIC, TOP, "Proposes enforceable limits for four more PFAS compounds.", None)
    assert s == f"{TOPIC}: Proposes enforceable limits for four more PFAS compounds"
    assert rec["how"].startswith("fallback")


def test_a_failed_call_falls_back_but_a_reached_cap_stops_the_run(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("API error")
    monkeypatch.setattr(llm, "parse", boom)
    s, rec = subject.write(TOPIC, TOP, "Proposes limits for four more PFAS compounds.", llm.Ledger(1.0))
    assert s.endswith(": Proposes limits for four more PFAS compounds") and "RuntimeError" in rec["error"]

    def cap(*a, **k):
        raise llm.CapReached("spent $1.010, over the $1.00 cap")
    monkeypatch.setattr(llm, "parse", cap)
    with pytest.raises(llm.CapReached):
        subject.write(TOPIC, TOP, "Proposes limits.", llm.Ledger(1.0))


def test_no_built_subject_has_a_date_or_a_week(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(llm, "parse", fake_claude.parse)
    for use_llm in (True, False):
        e = run.build(WEEK, use_llm=use_llm)
        s = e["subject"]
        assert s.startswith(TOPIC) and not re.search(r"week of|\b(?:Nov|November) \d|\b2026\b", s, re.I), s
        assert len(s) <= len(subject.prefix(TOPIC)) + subject.max_chars()


def test_the_subject_is_written_from_the_lead_the_email_shows(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    seen = []

    def spy(model, output_cls, system, user, ledger, purpose, max_tokens, effort):
        if output_cls is subject.Options:
            seen.append((model, system, user))
        return fake_claude.parse(model, output_cls, system, user, ledger, purpose, max_tokens, effort)
    monkeypatch.setattr(llm, "parse", spy)
    e = run.build(WEEK, use_llm=True)
    (model, system, user), = seen
    assert model == config.load()["models"]["subject"]
    assert f'"{TOPIC}: "' in system and "<<" not in system
    assert "SR-2026-0101" in user and "replace lead service lines within 10 years" in user
    assert "SR-2026-0101" in e["body"].split("\n\n")[1]   # the lead under Top item
