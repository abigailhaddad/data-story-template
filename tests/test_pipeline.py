"""The whole run, without keys and with canned Claude answers. Nothing here touches the network."""
import datetime as dt
import re

import pytest

import fake_claude
from topic_mail import HELD_EXIT, checks, posts

from story import classify, llm, patterns, render, run

WEEK = dt.date(2026, 11, 16)


@pytest.fixture
def no_keys(monkeypatch, tmp_path):
    for k in ("ANTHROPIC_API_KEY", "BUTTONDOWN_API_KEY", "PREVIEW_TO", "GITHUB_OUTPUT"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("GITHUB_REPOSITORY", "someone/their-topic")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_dry_run_without_keys_writes_an_email(no_keys):
    assert run.main(["--week", str(WEEK), "--out", "out"]) == 0
    email = (no_keys / "out" / f"{WEEK}_water.md").read_text()
    assert email.startswith("Drinking water in the Sample Register\n\n")   # no top item in a no-LLM build: the name alone
    assert render.NO_LLM_BANNER in email
    assert not (no_keys / "posts").exists() and not (no_keys / "lists").exists()


def test_scheduled_run_without_secrets_is_a_quiet_no_op(no_keys, capsys):
    assert run.main(["--week", str(WEEK), "--mode", "send", "--scheduled", "--out", "out"]) == 0
    assert "::notice::" in capsys.readouterr().out
    assert not (no_keys / "out").exists()


def test_send_without_claude_is_held_as_a_labelled_draft(no_keys, monkeypatch, capsys):
    """A held send: the draft is saved, then exit 3 (HELD_EXIT), so the workflow fails and opens an issue."""
    monkeypatch.setenv("BUTTONDOWN_API_KEY", "test-key")
    out = no_keys / "gh_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    calls = []
    monkeypatch.setattr("story.send.send", lambda *a, **k: calls.append(a) or {"action": "created draft", "status": "draft"})
    assert HELD_EXIT == 3
    assert run.main(["--week", str(WEEK), "--mode", "send", "--out", "out"]) == HELD_EXIT
    tag, slug, subject, body, edition, mode, preview = calls[0]
    assert mode == "draft" and subject.startswith("[No-LLM test] ") and edition == str(WEEK)
    assert "HELD: the send was saved as a draft, not sent: built without Claude" in capsys.readouterr().err
    assert not (no_keys / "posts").exists() and not (no_keys / "lists").exists()
    assert not out.exists() or "sent=true" not in out.read_text()


def test_only_a_send_can_be_held(no_keys, monkeypatch):
    """Without Claude, a draft or dry run is what was asked for: exit 0, not held."""
    monkeypatch.setenv("BUTTONDOWN_API_KEY", "test-key")
    monkeypatch.setattr("story.send.send", lambda *a, **k: {"action": "created draft", "status": "draft"})
    assert run.main(["--week", str(WEEK), "--mode", "draft", "--out", "out"]) == 0
    assert run.main(["--week", str(WEEK), "--mode", "dry-run", "--out", "out"]) == 0


def test_example_goes_to_the_preview_address_only(no_keys, monkeypatch):
    calls = []
    monkeypatch.setattr("story.send.send", lambda *a, **k: calls.append(a) or {"action": "created draft", "status": "draft"})
    assert run.main(["--week", str(WEEK), "--example", "--preview-to", "me@example.com", "--out", "out"]) == 0
    _, _, subject, _, edition, mode, preview = calls[0]
    assert mode == "draft" and preview == ["me@example.com"] and edition.endswith("-example")
    assert subject.startswith("[Example] ")
    with pytest.raises(SystemExit):
        run.main(["--week", str(WEEK), "--example", "--out", "out"])   # an example needs a preview address


def test_claude_path_with_canned_answers(no_keys, monkeypatch):
    monkeypatch.setattr(llm, "parse", fake_claude.parse)
    e = run.build(WEEK, use_llm=True)
    b, m = e["body"], e["meta"]
    assert b.split("\n\n")[:2] == ["**Top item**", b.split("\n\n")[1]]
    assert b.split("\n\n")[1].startswith("The Bureau of Water Quality issued [SR-2026-0101]")
    assert b.split("\n\n")[2] == "**What else happened this week**"
    assert e["subject"] == "Drinking water in the Sample Register: Water systems must replace lead service lines"
    assert [d["value"] for d in m["subject"]["turned_down"]] == fake_claude.SUBJECT[:2]   # a date; a number not stated
    assert m["unreviewed"] == [] and "This email shows" not in b                          # nothing cut
    assert m["full_list_only"] == ["SR-2026-0111"]                      # invented "45 days": kept off the email
    assert "SR-2026-0111" not in b and "failed the checks" in e["full_list"]
    assert "SR-2026-0107" not in b                                       # declined by Claude
    assert "SR-2026-0104" not in b and "full list only (passing mention" in e["full_list"]
    assert "[SR-2026-0109]" in b and m["explored_in_email"] == 1         # explored find, in the normal list
    assert b.rstrip().endswith("Written with Claude. [How this is made](https://github.com/someone/their-topic/blob/main/"
                               "methods/water.md) · [Code](https://github.com/someone/their-topic)")
    for p in fake_claude.PICKS.values():
        if p["quote"]:
            assert p["quote"] not in b                                    # quotes stay in the full list
    assert 'Quote: "requires each community water system' in e["full_list"]


def test_real_send_saves_post_and_list_and_says_so(no_keys, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("BUTTONDOWN_API_KEY", "test-key")
    out = no_keys / "gh_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    monkeypatch.setattr(llm, "parse", fake_claude.parse)
    monkeypatch.setattr("story.send.send", lambda *a, **k: {"action": "created draft, then about_to_send",
                                                            "status": "about_to_send"})
    assert run.main(["--week", str(WEEK), "--mode", "send", "--out", "out"]) == 0
    post = (no_keys / "posts" / "water" / f"{WEEK}.md").read_text()
    assert post.startswith("---\ntopic: \"Drinking water in the Sample Register\"\nslug: water\n")
    assert "example: true" not in post
    meta, _ = posts.parse_front_matter(post)
    assert meta["period"] == "Week of Nov 16–Nov 22" and "Nov" not in meta["subject"]   # the week: period, never the subject
    assert (no_keys / "lists" / f"{WEEK}.md").exists()
    assert "sent=true" in out.read_text()
    assert not checks.post_problems(no_keys, {"water": "Drinking water in the Sample Register"})


def test_draft_saves_nothing_to_the_repo(no_keys, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(llm, "parse", fake_claude.parse)
    monkeypatch.setattr("story.send.send", lambda *a, **k: {"action": "created draft", "status": "draft"})
    assert run.main(["--week", str(WEEK), "--mode", "draft", "--out", "out"]) == 0
    assert not (no_keys / "posts").exists() and not (no_keys / "lists").exists()


def test_send_refuses_without_a_footer_link(no_keys, monkeypatch):
    monkeypatch.delenv("GITHUB_REPOSITORY")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(llm, "parse", fake_claude.parse)
    monkeypatch.setattr("story.send.send", lambda *a, **k: pytest.fail("sent without a footer link"))
    assert run.main(["--week", str(WEEK), "--mode", "send", "--out", "out"]) == 1


def test_publish_example(no_keys, monkeypatch):
    monkeypatch.setattr(llm, "parse", fake_claude.parse)
    e = run.build(WEEK, use_llm=True)
    (no_keys / "out").mkdir()
    email = no_keys / "out" / f"{WEEK}_water.md"
    email.write_text("[Example] " + e["subject"] + "\n\n" + e["body"])
    (no_keys / "out" / f"{WEEK}_water.full.md").write_text(e["full_list"])
    assert run.main(["--week", str(WEEK), "--publish-example", str(email)]) == 0
    post = (no_keys / "posts" / "water" / f"{WEEK}.md").read_text()
    assert "example: true" in post and "[Example]" not in post and e["body"].strip() in post
    assert posts.parse_front_matter(post)[0]["period"] == "Week of Nov 16–Nov 22"
    assert (no_keys / "lists" / f"{WEEK}.md").read_text() == e["full_list"]
    assert not checks.post_problems(no_keys, {"water": "Drinking water in the Sample Register"})


def test_publish_example_checks_the_week_by_file_name(no_keys, monkeypatch):
    """Subjects carry no date, so the approved email's file name (<week>_<slug>.md) says which week it is."""
    monkeypatch.setattr(llm, "parse", fake_claude.parse)
    e = run.build(WEEK, use_llm=True)
    other = no_keys / "2026-11-09_water.md"
    other.write_text("[Example] " + e["subject"] + "\n\n" + e["body"])
    with pytest.raises(SystemExit, match="another week"):
        run.publish_example(other, WEEK, root=no_keys)


def test_a_no_llm_build_cannot_be_published(no_keys):
    run.main(["--week", str(WEEK), "--out", "out"])
    with pytest.raises(SystemExit):
        run.publish_example(no_keys / "out" / f"{WEEK}_water.md", WEEK)


def test_quiet_week_sends_nothing(no_keys, monkeypatch):
    monkeypatch.setattr("story.send.send", lambda *a, **k: pytest.fail("sent a quiet week"))
    assert run.main(["--week", "2026-11-09", "--mode", "draft", "--out", "out"]) == 0
    assert not (no_keys / "out" / "2026-11-09_water.md").exists()


def test_a_quiet_week_with_a_stale_source_fails_the_run(no_keys, monkeypatch, capsys):
    """Nothing to send is not the same as a source that went stale: the freshness check decides."""
    monkeypatch.setattr("story.send.send", lambda *a, **k: pytest.fail("sent a quiet week"))
    monkeypatch.setattr("story.data.freshness_problems", lambda start: ["newest item is 40 days old"])
    assert run.main(["--week", "2026-11-09", "--mode", "dry-run", "--out", "out"]) == HELD_EXIT
    assert "newest item is 40 days old" in capsys.readouterr().err


def test_a_rerun_writes_the_post_from_what_was_sent(no_keys, monkeypatch):
    monkeypatch.setattr("story.send.send", lambda *a, **k: {
        "action": "skipped: already sent or scheduled", "status": "sent", "subject": "Sent subject",
        "body": "Sent body\n", "publish_date": "2026-11-23T14:00:00Z"})
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("BUTTONDOWN_API_KEY", "test-key")
    monkeypatch.setattr(llm, "parse", fake_claude.parse)
    assert run.main(["--week", str(WEEK), "--mode", "send", "--out", "out"]) == 0
    meta, body = posts.parse_front_matter((no_keys / "posts" / "water" / f"{WEEK}.md").read_text())
    assert meta["subject"] == "Sent subject" and "Sent body" in body and meta["sent_at"] == "2026-11-23T14:00:00Z"


def test_was_sent():
    assert posts.was_sent({"status": "about_to_send"})
    assert posts.was_sent({"action": "skipped: already sent or scheduled", "status": "sent"})
    assert not posts.was_sent({"status": "draft"})


def test_cap_stops_calls_before_they_happen():
    ledger = llm.Ledger(cap=0.0)
    with pytest.raises(llm.CapReached):
        ledger.check(llm.PICK_MODEL, 1000, 4000)


def test_the_running_tally_stops_the_run_too():
    """A call that cost more than its estimate: the ledger raises once the tally passes the cap."""
    class Usage:
        input_tokens, output_tokens = 1_000_000, 1_000_000
    ledger = llm.Ledger(cap=1.0)
    with pytest.raises(llm.CapReached):
        ledger.add(llm.PICK_MODEL, Usage(), "pick SR-1")


@pytest.mark.parametrize("mode", ["send", "draft", "dry-run"])
def test_a_reached_cap_fails_the_run_with_nothing_drafted_sent_or_saved(no_keys, monkeypatch, capsys, mode):
    """2026-12-01: no partial email. Exit 4 (not the held 3), before any file, draft, send, post or log."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("BUTTONDOWN_API_KEY", "test-key")
    out = no_keys / "gh_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    monkeypatch.setattr(llm, "parse", fake_claude.parse)   # never reached: the up-front check refuses the first call
    monkeypatch.setattr("story.send.send", lambda *a, **k: pytest.fail("drafted or sent after the cap"))
    assert run.CAP_EXIT == 4 != HELD_EXIT
    assert run.main(["--week", str(WEEK), "--mode", mode, "--cap", "0", "--out", "out",
                     "--log-exploration"]) == run.CAP_EXIT
    assert "SPENDING LIMIT REACHED" in capsys.readouterr().err
    for d in ("out", "posts", "lists", "state", "exploration"):
        assert not (no_keys / d).exists(), d
    assert not out.exists()


def test_a_cap_reached_mid_run_also_stops_it(no_keys, monkeypatch):
    """Not only the first call: a cap reached at any item, the subject included, raises out of build."""
    calls = []

    def costly(model, output_cls, system, user, ledger, purpose, max_tokens, effort):
        calls.append(purpose)
        if len(calls) == 5:
            raise llm.CapReached("spent $1.010, over the $1.00 cap")
        return fake_claude.parse(model, output_cls, system, user, ledger, purpose, max_tokens, effort)
    monkeypatch.setattr(llm, "parse", costly)
    with pytest.raises(llm.CapReached):
        run.build(WEEK, use_llm=True)
    monkeypatch.setattr(llm, "parse", lambda *a, **k: (_ for _ in ()).throw(llm.CapReached("x"))
                        if a[5] == "subject" else fake_claude.parse(*a, **k))
    with pytest.raises(llm.CapReached):
        run.build(WEEK, use_llm=True)


def refusing(item_id):
    def parse(model, output_cls, system, user, ledger, purpose, max_tokens, effort):
        if output_cls is classify.Pick and item_id in purpose:
            return None   # a refusal or an answer that didn't parse
        return fake_claude.parse(model, output_cls, system, user, ledger, purpose, max_tokens, effort)
    return parse


def test_an_item_claude_never_reviewed_holds_the_send(no_keys, monkeypatch, capsys):
    """2026-12-01: a run with a model error doesn't send. The draft is saved, the run fails (exit 3), notify fires;
    the email carries no note about it."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("BUTTONDOWN_API_KEY", "test-key")
    monkeypatch.setattr(llm, "parse", refusing("SR-2026-0102"))
    calls = []
    monkeypatch.setattr("story.send.send", lambda *a, **k: calls.append(a) or {"action": "created draft", "status": "draft"})
    assert run.main(["--week", str(WEEK), "--mode", "send", "--out", "out"]) == HELD_EXIT
    assert [c[5] for c in calls] == ["draft"] and not (no_keys / "posts").exists()
    assert "1 items were not reviewed by Claude (a model error): SR-2026-0102" in capsys.readouterr().err
    assert "[SR-2026-0102]" not in calls[0][3]
    assert "not reviewed" not in calls[0][3].lower()
    full = (no_keys / "out" / f"{WEEK}_water.full.md").read_text()
    assert "SR-2026-0102" in full and "not reviewed by Claude" in full


def test_an_explored_item_claude_never_reviewed_holds_the_send_too(no_keys, monkeypatch):
    monkeypatch.setattr(llm, "parse", refusing("SR-2026-0109"))
    e = run.build(WEEK, use_llm=True)
    assert e["meta"]["unreviewed"] == ["SR-2026-0109"]


def test_a_draft_with_an_unreviewed_item_is_saved_as_asked(no_keys, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(llm, "parse", refusing("SR-2026-0102"))
    monkeypatch.setattr("story.send.send", lambda *a, **k: {"action": "created draft", "status": "draft"})
    assert run.main(["--week", str(WEEK), "--mode", "draft", "--out", "out"]) == 0


def test_a_limit_that_cuts_the_list_is_said_with_plain_counts(no_keys, monkeypatch):
    """When EMAIL_MAX_EXPLORED leaves an item out, the email says 'N of M' (real items: each one Claude put in scope
    with a checked sentence). It says nothing about how they were found; the full list names the one left out."""
    monkeypatch.setattr(llm, "parse", fake_claude.parse)
    whole = run.build(WEEK, use_llm=True)
    n = whole["meta"]["in_email"]
    assert "This email shows" not in whole["body"] and whole["meta"]["in_scope"] == n
    monkeypatch.setattr(patterns, "EMAIL_MAX_EXPLORED", 0)
    e = run.build(WEEK, use_llm=True)
    assert e["meta"]["in_email"] == n - 1 and e["meta"]["in_scope"] == n
    note = f"This email shows {n - 1} of the {n} items on this topic this week."
    assert note in e["body"] and "[SR-2026-0109]" not in e["body"]
    words = re.sub(r"\]\([^)]*\)", "]", e["body"]).lower()   # link targets aside
    assert not any(w in words for w in ("explor", "keyword", "search", "sample", "outside", "cap"))
    line = next(x for x in e["full_list"].splitlines() if "SR-2026-0109" in x)
    assert "left out of the email: over the limit" in line


def test_code_only_topic(no_keys, monkeypatch):
    from story import config
    c = dict(config.load(), llm=False)
    monkeypatch.setattr(config, "load", lambda: c)
    e = run.build(WEEK, use_llm=False)
    b = e["body"]
    assert e["meta"]["mode"] == "code-only" and render.NO_LLM_BANNER not in b
    assert "Written with Claude" not in b
    assert b.rstrip().endswith("\n[How this is made](https://github.com/someone/their-topic/blob/main/methods/water.md)"
                               " · [Code](https://github.com/someone/their-topic)")
    assert "It requires community water systems to replace lead service lines within 10 years" in b   # the source's own summary
    calls = []
    monkeypatch.setattr("story.send.send", lambda *a, **k: calls.append(a) or {"status": "draft"})
    monkeypatch.setenv("BUTTONDOWN_API_KEY", "test-key")
    assert run.main(["--week", str(WEEK), "--mode", "draft", "--out", "out"]) == 0
    assert not calls[0][2].startswith("[No-LLM")
