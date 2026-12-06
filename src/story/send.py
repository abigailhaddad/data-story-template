"""Stage 6: send through Buttondown.

With a tag in config/topic.yaml, this calls topic-mail (github.com/abigailhaddad/topic-mail, pinned by commit in
pyproject.toml), which sends only to subscribers with that tag. topic-mail refuses to send without a tag on
purpose, so a newsletter with one topic and no Tags add-on uses whole_list() below: the same steps (draft first,
read back, never the same edition twice, test copy on request) with Buttondown's empty filter, which means every
subscriber. The key comes from BUTTONDOWN_API_KEY and is never printed.
"""
from __future__ import annotations

import os

import requests
from topic_mail.core import DONE   # topic-mail's one list of "sent or sending" statuses

API = "https://api.buttondown.com/v1"
API_VERSION = "2026-04-01"
EVERYONE = {"filters": [], "groups": [], "predicate": "and"}


class SendError(RuntimeError):
    pass


def send(tag: str | None, slug: str, subject: str, body: str, edition: str, mode: str,
         preview_to: list[str] | None = None) -> dict:
    if tag:
        from topic_mail import send as topic_send
        return topic_send(tag, subject, body, edition=edition, mode=mode, preview_to=preview_to)
    return whole_list(slug, subject, body, edition, mode, preview_to)


def _headers(key: str, live: bool = False) -> dict:
    h = {"Authorization": f"Token {key}", "X-API-Version": API_VERSION, "Content-Type": "application/json",
         "User-Agent": "data-story-template"}
    if live:
        h["X-Buttondown-Live-Dangerously"] = "true"
    return h


def _call(key: str, method: str, path: str, payload: dict | None = None, live: bool = False, ok=(200, 201)) -> dict:
    """One request, no retries: a write that failed in transit may have gone through, and the edition check on
    the next run finds it."""
    try:
        r = requests.request(method, f"{API}{path}" if path.startswith("/") else path, json=payload,
                             headers=_headers(key, live), timeout=60)
    except requests.RequestException as exc:
        raise SendError(f"Buttondown {method} {path} failed ({type(exc).__name__}); check the dashboard, then "
                        "rerun (reruns are safe)") from None
    if r.status_code not in ok:
        raise SendError(f"Buttondown {method} {path}: HTTP {r.status_code} {r.text[:300]}")
    return r.json() if r.content else {}


def find_edition(key: str, slug: str, edition: str) -> list[dict]:
    out, url = [], "/emails?ordering=-creation_date"
    for _ in range(10):   # the 10 most recent pages are plenty for a weekly edition
        j = _call(key, "GET", url, ok=(200,))
        out += [e for e in j.get("results") or [] if (e.get("metadata") or {}).get("topic") == slug
                and (e.get("metadata") or {}).get("edition") == edition and e.get("status") != "deleted"]
        url = j.get("next")
        if not url:
            break
    return out


def whole_list(slug: str, subject: str, body: str, edition: str, mode: str,
               preview_to: list[str] | None = None, api_key: str | None = None) -> dict:
    if mode not in ("dry-run", "draft", "send"):
        raise SendError(f"mode must be dry-run, draft or send, not {mode!r}")
    if body.lstrip().startswith("---"):
        raise SendError("body starts with '---', which Buttondown reads as front matter")
    from topic_mail import checks   # the same check topic-mail's send() makes, for the no-tag path too
    problems = checks.list_problems(body)
    if problems:
        raise SendError("body has a list Buttondown would fold into the paragraph above it (add a blank line "
                        "before the list):\n" + "\n".join(problems))
    key = api_key or os.environ.get("BUTTONDOWN_API_KEY")
    if not key:
        raise SendError("BUTTONDOWN_API_KEY is not set")
    existing = find_edition(key, slug, edition)
    done = [e for e in existing if e.get("status") in DONE]
    if done:
        e = done[0]   # subject, body and publish_date let posts.sent_copy save what readers got
        return {"action": "skipped: already sent or scheduled", "id": e.get("id"), "status": e.get("status"),
                "subject": e.get("subject"), "body": e.get("body"), "publish_date": e.get("publish_date")}
    odd = [e for e in existing if e.get("status") != "draft"]
    if odd:   # errored or a status Buttondown adds later: it may have reached subscribers, so neither send nor skip
        raise SendError(f"{slug} {edition}: Buttondown has email {odd[0].get('id')} with status "
                        f"{odd[0].get('status')!r}, which is neither sent nor a draft. It may have reached some "
                        "subscribers, so nothing was sent. Look at it in Buttondown; delete it (or mark it sent) "
                        "before rerunning.")
    drafts = [e for e in existing if e.get("status") == "draft"]
    payload = {"subject": subject, "body": body, "status": "draft", "filters": EVERYONE,
               "metadata": {"topic": slug, "edition": edition, "sent_by": "data-story-template"}}
    if mode == "dry-run":
        return {"action": "dry-run: nothing written", "id": drafts[0]["id"] if drafts else None, "status": None}
    if drafts:
        email, action = _call(key, "PATCH", f"/emails/{drafts[0]['id']}", payload), "updated existing draft"
    else:
        email, action = _call(key, "POST", "/emails", payload, ok=(201,)), "created draft"
    email = _call(key, "GET", f"/emails/{email['id']}", ok=(200,))
    f, md = email.get("filters") or EVERYONE, email.get("metadata") or {}
    if f.get("filters") or f.get("groups") or md.get("topic") != slug or md.get("edition") != edition:
        raise SendError(f"draft {email.get('id')} came back with filters {f!r} / metadata {md!r}; nothing was sent")
    if preview_to:
        _call(key, "POST", f"/emails/{email['id']}/send-draft", {"recipients": list(preview_to)})
        action += f", test copy sent to {len(preview_to)} address(es)"
    if mode == "draft":
        return {"action": action, "id": email["id"], "status": email.get("status")}
    sent = _call(key, "PATCH", f"/emails/{email['id']}", {"status": "about_to_send"}, live=True)
    return {"action": action + ", then about_to_send", "id": email["id"], "status": sent.get("status")}
