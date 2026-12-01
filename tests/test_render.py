"""HOUSE_STYLE.md, one test per rule, on the renderer."""
import datetime as dt
import re

from topic_mail import checks as house

from story import actions, checks, names, render

URL = "https://example.org/methods#how"


def item(i="SR-2026-0001", title="Short Plain Title", agency="Water Quality Bureau", acts=None, **kw):
    d = {"id": i, "title": title, "agency": agency, "date": "2026-11-18", "url": f"https://example.org/{i}",
         "summary": "", "text": "", "actions": acts if acts is not None else [{"date": "2026-11-18",
                                                                              "text": "Final rule published."}]}
    d.update(kw)
    return d


def entry(it=None, why="Requires water systems to test for lead every year.", quote="each system shall test for lead",
          central="main", cons=2, label="Lead and pipes", source="claude", tier="main"):
    return {"item": it or item(), "tier": tier, "pick": {"why": why, "quote": quote, "centrality": central,
                                                         "consequence": cons, "label": label, "source": source}}


CODE = "https://github.com/someone/their-topic"


def body(entries, **kw):
    kw = {"any_claude": True, "methods_url": URL, "slug": "water", "code_url": CODE, **kw}
    return render.body(entries, **kw)


def week():
    return [entry(item("SR-1", acts=[{"date": "2026-11-18", "text": "Final rule published."}]), cons=3),
            entry(item("SR-2", title="A bill to require testing of drinking water in schools and for other purposes")),
            entry(item("SR-3", acts=[{"date": "2026-11-18", "text": "Placed on calendar."}]), cons=3),
            entry(item("SR-4"), central="passing", why="Mentions lead pipes in a list of eligible projects.")]


# Links: a short ID, never a whole title
def test_link_text_is_only_a_short_id():
    texts = re.findall(r"\[([^\]]+)\]\(", body(week()))
    assert texts and all(re.fullmatch(r"SR-\d+|How this is made|Code", t) for t in texts), texts


def test_short_titles_are_plain_text_and_capped():
    b = body(week())
    assert "· Short Plain Title" in b and "[Short Plain Title]" not in b
    assert render.display_title("x" * render.TITLE_MAX) == "x" * render.TITLE_MAX


def test_no_short_title_means_no_title_not_a_truncated_one():
    for t in ("A bill to require testing of drinking water in schools", "To amend the Safe Water Act",
              "National Primary Drinking Water Regulations; Lead and Copper Improvements; Final Rule on Replacement "
              "of Lead Service Lines in Community Water Systems"):
        assert render.display_title(t) is None, t
    b = body(week())
    assert "A bill to" not in b and "…" not in b
    line = next(x for x in b.splitlines() if x.startswith("[SR-2]"))
    assert line.strip() == "[SR-2](https://example.org/SR-2)"   # ID line; source and date come next
    assert render.display_title("Agency Information Collection Activities; Submission for Review; Monitoring "
                                "Reports") == "Monitoring Reports"


# The lead
def test_lead_is_short_plain_and_the_most_significant_item():
    top, lead = body(week()).split("\n\n")[:2]
    assert top == "**Top item**"     # a heading over the lead, so it's clear why it comes first
    assert lead.startswith("The Bureau of Water Quality issued [SR-1]")
    assert len(re.findall(r"[.!?](?:\s|$)", lead)) <= 2


def test_procedural_actions_cannot_lead():
    e = entry(item("SR-9", acts=[{"date": "2026-11-18", "text": "Received in the Office."},
                                 {"date": "2026-11-19", "text": "Placed on calendar."}]), cons=3)
    assert not render.can_lead(e)
    assert not body([e]).startswith(("The ", "**Top item**"))


def test_explored_items_never_lead():
    assert not render.can_lead(entry(tier="explore", cons=3))


# Each entry: ID, facts, one sentence
def test_entry_is_id_facts_then_one_sentence():
    lines = render.entry_md(entry(), with_label=False).split("  \n")
    assert lines == ["[SR-2026-0001](https://example.org/SR-2026-0001) · Short Plain Title",
                     "Bureau of Water Quality · Nov 18 · Final rule",
                     "Requires water systems to test for lead every year."]


def test_what_it_does_sentence_is_at_most_25_words():
    it = item(text="Requires water systems to test")
    assert any("words" in p for p in checks.check_sentence(" ".join(["Requires"] + ["water"] * 25), it))
    assert not any("words" in p for p in checks.check_sentence(" ".join(["Requires"] + ["water"] * 24), it))


# Plain-English actions
def test_actions_are_plain_with_duplicates_and_procedural_lines_collapsed():
    acts = [{"date": "2026-11-16", "text": "Received in the Office of the Register."},
            {"date": "2026-11-17", "text": "Final rule published. Effective 2027-01-18."},
            {"date": "2026-11-18", "text": "Final rule published. Effective 2027-01-18."}]
    assert [a["text"] for a in actions.shown(acts)] == ["Final rule; takes effect Jan 18, 2027"]
    assert [a["text"] for a in actions.shown([{"text": "Placed on calendar."}])] == ["Placed on the calendar"]
    assert actions.plain({"text": "Something new (CR S1234)."})["text"] == "Something new"
    many = [{"text": "Proposed rule published; comments due 2027-01-20."}, {"text": "Meeting notice published."},
            {"text": "Notice of funding availability published."}]
    assert len(actions.shown(many)) == actions.MAX_SHOWN


# No quotes in the email
def test_no_quotes_in_the_email():
    b = body(week())
    assert "each system shall test for lead" not in b
    assert not re.search(r"^>", b, re.M)
    assert '"' not in b and "“" not in b


# Labels
def test_no_labels_unless_every_item_has_one():
    mixed = week()
    mixed[1]["pick"]["label"] = None
    assert "*Lead and pipes*" not in body(mixed, show_labels=True)
    assert "*Lead and pipes*" in body(week(), show_labels=True)
    assert "*Lead and pipes*" not in body(week(), show_labels=False)


# No reader-facing marker for explored items
def test_explored_items_are_not_marked():
    b = body(week() + [entry(item("SR-7"), tier="explore")])
    assert "[SR-7]" in b
    for marker in ("explore", "outside the usual", "found outside", "sample"):
        assert marker not in b.lower()


# Agency names
def test_agency_names_read_normally():
    assert names.readable("Water Quality Bureau") == "Bureau of Water Quality"
    assert names.readable("Commerce Department") == "Department of Commerce"
    assert names.readable("Drinking Water Office") == "Office of Drinking Water"
    assert names.readable("Rural Utilities Service") == "Rural Utilities Service"
    assert names.readable("Office of the Secretary") == "Office of the Secretary"


# Footer
def test_footer_is_one_line():
    tail = body(week()).rstrip("\n").split("---\n")[-1]
    assert tail == f"Written with Claude. [How this is made]({URL}) · [Code]({CODE})"
    tail = body(week(), any_claude=False).rstrip("\n").split("---\n")[-1]
    assert tail == f"[How this is made]({URL}) · [Code]({CODE})"
    assert "\n" not in tail and body(week()).count("---") == 1
    tail = body(week(), code_url="").rstrip("\n").split("---\n")[-1]
    assert tail == f"Written with Claude. [How this is made]({URL})"   # repo unknown (local run): no Code link
    tail = body(week(), methods_url="", code_url="").rstrip("\n").split("---\n")[-1]
    assert tail == "Written with Claude. How this is made: methods/water.md"   # local run, no repo: where the file is


def test_footer_is_topic_mails_line_after_a_rule():
    """topic-mail's footer line is the last line, after this template's own --- line; Claude is named nowhere else."""
    for claude in (True, False):
        b = body(week(), any_claude=claude)
        assert not house.footer_problems(b, URL, CODE, claude=claude)
        assert b.rstrip("\n").split("\n")[-2] == "---"


# Standing facts only when they change
def test_standing_facts_only_when_they_change():
    now = {"coverage": "Covers all agencies except one."}
    assert render.standing_lines(now, {}) == ["Covers all agencies except one."]
    assert render.standing_lines(now, dict(now)) == []


def test_no_llm_build_is_labelled_and_never_has_a_lead():
    b = body([entry(source="code", central="passing", cons=3)], no_llm=True, any_claude=False)
    assert b.startswith(render.NO_LLM_BANNER) and "[SR-2026-0001]" in b and "issued" not in b


def test_no_also_mentioned_section():
    b = body(week() + [entry(item("SR-8"), why="", central="substantial")])
    assert "[SR-4]" not in b and "Mentions lead pipes" not in b      # passing: full list only
    assert "[SR-8]" not in b                                          # no checked sentence: full list only
    assert not re.search(r"also (?:this week|mentioned|in)", b, re.I)
    assert re.findall(r"^\*\*(.+)\*\*$", b, re.M) == ["Top item", "What else happened this week"]


def test_lead_item_is_not_repeated_below_and_empty_sections_lose_their_heading():
    b = body(week())
    assert b.count("[SR-1]") == 1
    only = body([entry(item("SR-1"), cons=3)])
    assert only.count("[SR-1]") == 1 and "What else" not in only
    assert only.split("\n\n")[2].startswith("---")   # heading, lead, then straight to the footer


def test_after_a_lead_any_generic_heading_says_what_else():
    b = body(week())
    assert b.split("\n\n")[1].startswith("The ")   # there is a lead
    assert not re.search(r"what happened this week", b, re.I)
    for heading in re.findall(r"^(?:#+ |\*\*)(.+?)\**$", b, re.M):
        if "happened" in heading.lower():
            assert "what else happened this week" in heading.lower(), heading


# A limit that cuts a list says so, with plain counts
def test_a_cut_list_says_how_many_of_how_many_and_a_whole_one_says_nothing():
    note = render.text("cut_note")
    assert "This email shows 3 of the 5 items" in body(week(), cut=(3, 5))
    for cut in (None, (3, 3)):
        b = body(week(), cut=cut)
        assert note.split("{")[0] not in b
    assert body(week(), cut=(3, 5)).split("\n\n---")[0].endswith("this week.")   # last, before the footer


def test_actions_cut_by_the_limit_are_counted_on_the_entry():
    many = [{"date": "2026-11-18", "text": "Proposed rule published; comments due 2027-01-20."},
            {"date": "2026-11-18", "text": "Meeting notice published."},
            {"date": "2026-11-18", "text": "Notice of funding availability published."},
            {"date": "2026-11-19", "text": "Comment period extended to 2027-02-20."},
            {"date": "2026-11-19", "text": "Received in the Office."}]          # procedural: dropped, not counted
    assert actions.cut(many) == 2 and actions.cut(many[:2]) == 0
    facts = render.entry_md(entry(item(acts=many)), with_label=False).split("  \n")[1]
    assert facts.endswith(" · 2 more actions not listed")
    facts = render.entry_md(entry(item(acts=many[:3])), with_label=False).split("  \n")[1]
    assert facts.endswith(" · 1 more action not listed")
    dup = [many[0], many[0], many[1]]                                            # a duplicate is the same step
    assert actions.cut(dup) == 0 and "not listed" not in render.entry_md(entry(item(acts=dup)), with_label=False)


def test_period_is_the_week_and_never_the_subject():
    assert render.period(dt.date(2026, 11, 16)) == "Week of Nov 16–Nov 22"
    assert render.period(dt.date(2026, 11, 30)) == "Week of Nov 30–Dec 6"
