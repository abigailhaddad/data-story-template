"""scripts/check_setup.py against fake Buttondown and Anthropic answers. It must never send or print a key."""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("check_setup", ROOT / "scripts" / "check_setup.py")
check_setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_setup)


class R:
    def __init__(self, status, body=None, text=""):
        self.status_code, self._b, self.text = status, body or {}, text

    def json(self):
        return self._b


@pytest.fixture(autouse=True)
def fixture_root(monkeypatch, tmp_path):
    """The checker looks for methods/<slug>.md under the repo root; point it at one made for the fixture config."""
    (tmp_path / "methods").mkdir()
    (tmp_path / "methods" / f"{check_setup.config.load()['slug']}.md").write_text("x")
    monkeypatch.setattr(check_setup.config, "ROOT", tmp_path)


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("BUTTONDOWN_API_KEY", "bd-secret")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "an-secret")
    monkeypatch.setenv("PREVIEW_TO", "me@example.com")
    monkeypatch.setenv("GITHUB_REPOSITORY", "someone/their-topic")
    monkeypatch.setattr(check_setup.requests, "get", lambda *a, **k: R(200))
    calls = []

    def bd(method, url, headers=None, timeout=None, json=None, **kw):
        calls.append((method, url, json))
        if url.endswith("/ping"):
            return R(200)
        if url.endswith("/newsletters"):
            return R(200, {"results": [{"name": "Their Newsletter"}]})
        if url.endswith("/tags") and method == "GET":
            return R(200, {"results": [{"name": "Other topic"}], "next": None})
        if url.endswith("/tags") and method == "POST":
            return R(400, text='{"code": "feature_disabled"}')
        raise AssertionError(f"unexpected {method} {url}")
    monkeypatch.setattr(check_setup.requests, "request", bd)
    return calls


def test_ready_with_no_tag(env, capsys):
    assert check_setup.main([]) == 0
    out = capsys.readouterr().out
    assert "whole list" in out and "Ready." in out
    assert "bd-secret" not in out and "an-secret" not in out and "me@example.com" not in out
    assert all(m == "GET" for m, _, _ in env)


def test_missing_tag_is_reported_and_only_created_on_request(env, capsys, monkeypatch):
    monkeypatch.setattr(check_setup.config, "tag", lambda c=None: "My topic")
    assert check_setup.main([]) == 1
    assert "doesn't exist" in capsys.readouterr().out and not any(m == "POST" for m, _, _ in env)
    assert check_setup.main(["--create-tag"]) == 1
    assert "Tags add-on" in capsys.readouterr().out
    assert [u for m, u, _ in env if m == "POST"] == [check_setup.API + "/tags"]


def test_missing_secrets_are_listed(monkeypatch, capsys):
    for k in ("BUTTONDOWN_API_KEY", "ANTHROPIC_API_KEY", "PREVIEW_TO"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("GITHUB_REPOSITORY", "someone/their-topic")
    assert check_setup.main([]) == 1
    out = capsys.readouterr().out
    assert out.count("TODO") == 3 and "gh secret set BUTTONDOWN_API_KEY" in out


def test_key_for_another_newsletter_is_caught(env, capsys, monkeypatch):
    c = dict(check_setup.config.load(), newsletter="Some Other Newsletter")
    monkeypatch.setattr(check_setup.config, "load", lambda: c)
    assert check_setup.main([]) == 1
    out = capsys.readouterr().out
    assert "isn't for the newsletter" in out and "Their Newsletter" not in out
