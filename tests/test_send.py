"""The whole-list sender, against a fake Buttondown. topic-mail (the tag path) has its own tests in its repo."""
import pytest

from story import send


class Fake:
    """Records requests; answers like Buttondown. `stored_filters` is what a read-back returns."""
    def __init__(self, existing=(), stored_filters=None):
        self.calls, self.existing = [], list(existing)
        self.stored_filters = stored_filters

    def __call__(self, method, url, json=None, headers=None, timeout=None):
        self.calls.append((method, url, json, dict(headers or {})))
        path = url.split("/v1", 1)[-1]
        if method == "GET" and path.startswith("/emails?"):
            return Resp(200, {"results": self.existing, "next": None})
        if method == "POST" and path == "/emails":
            self.email = {"id": "em_1", **json}
            return Resp(201, self.email)
        if method == "GET" and path == "/emails/em_1":
            e = dict(self.email)
            if self.stored_filters is not None:
                e["filters"] = self.stored_filters
            return Resp(200, e)
        if method == "POST" and path.endswith("/send-draft"):
            return Resp(200, {})
        if method == "PATCH":
            return Resp(200, {"id": "em_1", "status": json.get("status", "draft")})
        raise AssertionError(f"unexpected {method} {url}")


class Resp:
    def __init__(self, status, body):
        self.status_code, self._body, self.text, self.content = status, body, str(body), b"x"

    def json(self):
        return self._body


@pytest.fixture
def fake(monkeypatch):
    f = Fake()
    monkeypatch.setattr(send.requests, "request", f)
    monkeypatch.setenv("BUTTONDOWN_API_KEY", "test-key")
    return f


def test_draft_goes_to_everyone_and_never_live(fake):
    r = send.whole_list("water", "Subject", "Body", "2026-11-16", "draft", preview_to=["me@example.com"])
    assert r["status"] == "draft" and "test copy" in r["action"]
    post = next(c for c in fake.calls if c[0] == "POST" and c[1].endswith("/emails"))
    assert post[2]["filters"] == send.EVERYONE and post[2]["metadata"]["edition"] == "2026-11-16"
    assert not any("X-Buttondown-Live-Dangerously" in c[3] for c in fake.calls)
    assert not any(c[0] == "PATCH" for c in fake.calls)


def test_send_switches_the_checked_draft_live(fake):
    r = send.whole_list("water", "Subject", "Body", "2026-11-16", "send")
    live = [c for c in fake.calls if "X-Buttondown-Live-Dangerously" in c[3]]
    assert len(live) == 1 and live[0][2] == {"status": "about_to_send"} and r["status"] == "about_to_send"


def test_an_edition_is_sent_once(fake):
    fake.existing = [{"id": "em_0", "status": "sent", "metadata": {"topic": "water", "edition": "2026-11-16"}}]
    r = send.whole_list("water", "Subject", "Body", "2026-11-16", "send")
    assert r["action"].startswith("skipped") and not any(c[0] in ("POST", "PATCH") for c in fake.calls)


def test_refuses_when_the_draft_comes_back_filtered(fake):
    fake.stored_filters = {"filters": [{"field": "subscriber.tags"}], "groups": [], "predicate": "and"}
    with pytest.raises(send.SendError):
        send.whole_list("water", "Subject", "Body", "2026-11-16", "send")
    assert not any("X-Buttondown-Live-Dangerously" in c[3] for c in fake.calls)


def test_key_is_never_in_an_error(fake, monkeypatch):
    monkeypatch.setattr(send.requests, "request", lambda *a, **k: Resp(401, {"detail": "bad"}))
    with pytest.raises(send.SendError) as e:
        send.whole_list("water", "Subject", "Body", "2026-11-16", "draft")
    assert "test-key" not in str(e.value)


def test_a_tag_routes_through_topic_mail(monkeypatch):
    seen = {}
    import topic_mail
    monkeypatch.setattr(topic_mail, "send", lambda *a, **k: seen.update(a=a, k=k) or {"status": "draft"})
    send.send("My topic", "water", "Subject", "Body", "2026-11-16", "draft")
    assert seen["a"][0] == "My topic" and seen["k"]["edition"] == "2026-11-16"


@pytest.mark.parametrize("mode", ["dry-run", "draft", "send"])
def test_refuses_a_list_with_no_blank_line_above_it(fake, mode):
    body = "## Heading\n\n*Decisions*\n- A v. B\n- C v. D\n"   # Buttondown folds this into one paragraph
    with pytest.raises(send.SendError, match="blank line"):
        send.whole_list("water", "Subject", body, "2026-11-16", mode)
    assert fake.calls == []   # nothing reached Buttondown


def test_a_list_after_a_blank_line_goes_through(fake):
    r = send.whole_list("water", "Subject", "*Decisions*\n\n- A v. B\n- C v. D\n", "2026-11-16", "draft")
    assert r["status"] == "draft"


def test_an_errored_edition_stops_the_run(fake):
    """An errored email may have reached some subscribers: no new draft, no send."""
    fake.existing = [{"id": "em_0", "status": "errored", "metadata": {"topic": "water", "edition": "2026-11-16"}}]
    with pytest.raises(send.SendError, match="errored"):
        send.whole_list("water", "Subject", "Body", "2026-11-16", "send")
    assert not any(c[0] in ("POST", "PATCH") for c in fake.calls)


def test_a_skipped_edition_returns_what_was_sent(fake):
    fake.existing = [{"id": "em_0", "status": "sent", "subject": "S0", "body": "B0", "publish_date": "2026-11-23T14:00:00Z",
                      "metadata": {"topic": "water", "edition": "2026-11-16"}}]
    r = send.whole_list("water", "Subject", "Body", "2026-11-16", "send")
    from topic_mail import posts
    assert posts.sent_copy(r, "Subject", "Body") == ("S0", "B0", "2026-11-23T14:00:00Z")
