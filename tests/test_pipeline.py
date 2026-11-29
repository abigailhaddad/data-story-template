"""The whole run, without keys and with canned Claude answers. Nothing here touches the network."""
import datetime as dt

import pytest

import fake_claude
from topic_mail import HELD_EXIT, checks, posts

from story import llm, render, run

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
    assert email.startswith("Drinking water in the Sample Register: week of Nov 16")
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
    assert b.split("\n\n")[0].startswith("The Bureau of Water Quality issued [SR-2026-0101]")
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
    assert (no_keys / "lists" / f"{WEEK}.md").read_text() == e["full_list"]
    assert not checks.post_problems(no_keys, {"water": "Drinking water in the Sample Register"})


def test_a_no_llm_build_cannot_be_published(no_keys):
    run.main(["--week", str(WEEK), "--out", "out"])
    with pytest.raises(SystemExit):
        run.publish_example(no_keys / "out" / f"{WEEK}_water.md", WEEK)


def test_quiet_week_sends_nothing(no_keys, monkeypatch):
    monkeypatch.setattr("story.send.send", lambda *a, **k: pytest.fail("sent a quiet week"))
    assert run.main(["--week", "2026-11-09", "--mode", "draft", "--out", "out"]) == 0
    assert not (no_keys / "out" / "2026-11-09_water.md").exists()


def test_was_sent():
    assert posts.was_sent({"status": "about_to_send"})
    assert posts.was_sent({"action": "skipped: already sent or scheduled", "status": "sent"})
    assert not posts.was_sent({"status": "draft"})


def test_cap_stops_calls_before_they_happen():
    ledger = llm.Ledger(cap=0.0)
    with pytest.raises(llm.CapReached):
        ledger.check(llm.PICK_MODEL, 1000, 4000)


def test_reached_cap_keeps_everything_off_the_email_but_in_the_full_list(no_keys):
    e = run.build(WEEK, use_llm=True, cap=0.0)   # the cap check runs before any API call
    assert e["meta"]["quiet"] and e["body"] is None
    assert e["full_list"].count("not in the email (cap)") == e["meta"]["screen_passed"]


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
