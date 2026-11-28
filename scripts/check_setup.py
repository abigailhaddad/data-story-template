"""Check that this repo is ready to send, and say what's missing. Sends nothing.

    python scripts/check_setup.py                # reads keys from the environment
    python scripts/check_setup.py --create-tag   # also creates the Buttondown tag if it's missing

Checks: the config loads and has a methods page; BUTTONDOWN_API_KEY works; the tag in config/topic.yaml exists
(or there is no tag, so sends go to the whole list); PREVIEW_TO is set; ANTHROPIC_API_KEY works and knows the
configured models (Claude topics only); the footer has a link. Prints no key, address or account ID.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from story import config  # noqa: E402

API = "https://api.buttondown.com/v1"
HEADERS = {"X-API-Version": "2026-04-01", "User-Agent": "data-story-template setup check"}
KEYS_PAGE = "https://buttondown.com/keys"   # Buttondown: API -> Keys


def bd(method: str, path: str, key: str, **kw):
    return requests.request(method, API + path, headers={**HEADERS, "Authorization": f"Token {key}"}, timeout=30, **kw)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--create-tag", action="store_true", help="create the configured tag if it doesn't exist")
    a = ap.parse_args(argv)
    ok, todo = [], []

    c = config.load()
    methods = config.ROOT / "methods" / f"{c['slug']}.md"
    (ok if methods.exists() else todo).append(
        f"methods page {methods.relative_to(config.ROOT)}" + ("" if methods.exists() else " is missing: rename or write it"))

    key = os.environ.get("BUTTONDOWN_API_KEY", "").strip()
    tag = config.tag(c)
    if not key:
        todo.append(f"BUTTONDOWN_API_KEY is not set. Copy it from Buttondown (API -> Keys, {KEYS_PAGE}), then "
                    "`gh secret set BUTTONDOWN_API_KEY`")
    else:
        r = bd("GET", "/ping", key)
        if r.status_code != 200:
            todo.append(f"BUTTONDOWN_API_KEY was refused (HTTP {r.status_code}); copy it again from Buttondown")
        else:
            ok.append("BUTTONDOWN_API_KEY works")
            want = (c.get("newsletter") or "").strip()
            r = bd("GET", "/newsletters", key)
            names = [n.get("name") for n in (r.json().get("results") or [])] if r.status_code == 200 else []
            if want and names and want not in names:
                todo.append(f"the key isn't for the newsletter '{want}' named in config/topic.yaml; check the key "
                            "or the name")
            elif want and want in names:
                ok.append(f"the key belongs to '{want}'")
            elif not want:
                ok.append("newsletter in config/topic.yaml is blank, so the key's newsletter wasn't checked")
            if not tag:
                ok.append("no tag in config/topic.yaml: editions go to the whole list")
            else:
                names, url = [], "/tags"
                while url:
                    r = bd("GET", url.replace(API, ""), key)
                    if r.status_code != 200:
                        todo.append(f"couldn't list tags (HTTP {r.status_code})")
                        break
                    j = r.json()
                    names += [t.get("name") for t in j.get("results") or []]
                    url = j.get("next")
                n = names.count(tag)
                if n == 1:
                    ok.append(f"tag '{tag}' exists")
                elif n > 1:
                    todo.append(f"{n} tags are named '{tag}'; rename or delete the extras in Buttondown")
                elif a.create_tag:
                    r = bd("POST", "/tags", key, json={"name": tag, "color": "#2f6f73", "subscriber_editable": True,
                                                       "public_description": c["buttondown"].get("tag_public_description") or ""})
                    if r.status_code in (200, 201):
                        ok.append(f"created tag '{tag}' (subscribers can turn it on and off)")
                    elif "feature_disabled" in r.text:
                        todo.append("Buttondown refused to create the tag: tags need the paid Tags add-on. Turn it "
                                    "on, or set buttondown.tag to null to send to the whole list")
                    else:
                        todo.append(f"couldn't create tag '{tag}' (HTTP {r.status_code})")
                else:
                    todo.append(f"tag '{tag}' doesn't exist in Buttondown. Rerun with --create-tag (the Check setup "
                                "workflow has a box for it), or set buttondown.tag to null to send to the whole list")

    (ok if os.environ.get("PREVIEW_TO", "").strip() else todo).append(
        "PREVIEW_TO is set" if os.environ.get("PREVIEW_TO", "").strip()
        else "PREVIEW_TO is not set: the address that gets example copies. `gh secret set PREVIEW_TO`")

    if c["llm"]:
        akey = os.environ.get("ANTHROPIC_API_KEY", "").strip()
        if not akey:
            todo.append("ANTHROPIC_API_KEY is not set (Claude Console -> API keys), then "
                        "`gh secret set ANTHROPIC_API_KEY`. Or set llm: false for a code-only topic")
        else:
            bad = []
            for m in sorted(set(c["models"].values())):
                r = requests.get(f"https://api.anthropic.com/v1/models/{m}", timeout=30,
                                 headers={"x-api-key": akey, "anthropic-version": "2023-06-01"})
                if r.status_code == 401:
                    bad = ["key"]
                    break
                if r.status_code != 200:
                    bad.append(m)
            if bad == ["key"]:
                todo.append("ANTHROPIC_API_KEY was refused; make a new one")
            elif bad:
                todo.append(f"models not available to this key: {bad}; fix models in config/topic.yaml")
            else:
                ok.append("ANTHROPIC_API_KEY works and the configured models exist")
            missing = [m for m in c["models"].values() if m not in c.get("prices_per_million_tokens", {})]
            if missing:
                todo.append(f"no prices for {missing} in config/topic.yaml; the cost cap needs them")
    else:
        ok.append("code-only topic (llm: false): no Anthropic key needed")

    link = config.methods_url(c)
    (ok if link else todo).append(f"footer links to {link}" if link else
                                  "the footer has no link: set site_url or github_repo in config/topic.yaml")

    send_on = os.environ.get("SEND_ENABLED", "").strip()
    if send_on:
        ok.append("SEND_ENABLED is true: scheduled runs send" if send_on == "true"
                  else f"SEND_ENABLED is '{send_on}': scheduled runs save drafts")

    for line in ok:
        print(f"  ok    {line}")
    for line in todo:
        print(f"  TODO  {line}")
    print("Ready." if not todo else f"{len(todo)} thing(s) to fix. Nothing was sent.")
    return 0 if not todo else 1


if __name__ == "__main__":
    sys.exit(main())
