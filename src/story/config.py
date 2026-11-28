"""Loads config/topic.yaml and works out the account-specific values (footer link, send target)."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
REAL = ROOT / "config" / "topic.yaml"
# STORY_CONFIG points the code at another config file; the template's own tests use tests/fixtures/topic.yaml, so
# editing config/topic.yaml never breaks them.
PATH = Path(os.environ.get("STORY_CONFIG") or REAL)


@lru_cache(maxsize=1)
def load() -> dict:
    return load_file(PATH)


def load_file(path: Path) -> dict:
    c = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    for k in ("scope", "negatives", "screen_system", "pick_system"):
        c[k] = (c.get(k) or "").strip()
    c["screen_system"] = c["screen_system"].replace("{scope}", c["scope"])
    c["pick_system"] = c["pick_system"].replace("{scope}", c["scope"]).replace("{negatives}", c["negatives"])
    c.setdefault("buttondown", {})
    return c


def repo(c: dict | None = None) -> str:
    """owner/name of this repository: Actions' GITHUB_REPOSITORY, else github_repo in the config, else ""."""
    c = c or load()
    return os.environ.get("GITHUB_REPOSITORY", "").strip() or (c.get("github_repo") or "").strip()


def methods_url(c: dict | None = None) -> str:
    """Where the footer's "How this is made" points: site_url + #how, else the methods file on GitHub, else ""."""
    c = c or load()
    site = (c.get("site_url") or "").strip().rstrip("/")
    if site:
        return f"{site}/#how"
    r = repo(c)
    return f"https://github.com/{r}/blob/main/methods/{c['slug']}.md" if r else ""


def code_url(c: dict | None = None) -> str:
    """The footer's Code link: this repository on GitHub, or "" when the repo isn't known."""
    r = repo(c)
    return f"https://github.com/{r}" if r else ""


def tag(c: dict | None = None) -> str | None:
    """The Buttondown tag to send to, or None for the whole list."""
    c = c or load()
    t = (c.get("buttondown") or {}).get("tag")
    return t.strip() if isinstance(t, str) and t.strip() else None
