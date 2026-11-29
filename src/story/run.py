"""Build (and optionally send) one week.

    story --week 2026-11-16 --mode dry-run          # no keys needed; writes out/2026-11-16_<slug>.md

--week is the Monday the week starts (default: the last full Monday-Sunday week).
--mode dry-run writes files only; draft saves a Buttondown draft; send emails subscribers.
--example saves a draft labelled [Example] and emails a test copy to --preview-to only.
--publish-example takes an approved example's email file and writes it to posts/ (example: true). Emails no one.

Without ANTHROPIC_API_KEY a Claude topic runs in no-LLM test mode: keyword matches with code-written reasons, a
banner saying so, and never sent (a send becomes a draft). A code-only topic (llm: false) needs no key at all.
--scheduled makes missing secrets a clean no-op instead of an error, for the weekly cron.

A send held by a safety check (today: built without Claude) saves a draft instead and exits 3 (topic_mail.HELD_EXIT),
so the workflow fails after the draft is saved and opens an issue. Exit 2 is argparse's usage error.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path

from topic_mail import HELD_EXIT, posts

from . import classify, config, data, explore, patterns, render, screen

STATE = Path("state/standing.json")


def today() -> dt.date:
    return (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=5)).date()   # US Eastern, near enough


def last_full_week(day: dt.date) -> dt.date:
    """The Monday of the last Monday-Sunday week that has ended."""
    return day - dt.timedelta(days=day.weekday() + 7)


def output(**kw) -> None:
    """Tell the workflow what happened (GITHUB_OUTPUT), so it commits only what it should."""
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            for k, v in kw.items():
                f.write(f"{k}={str(v).lower()}\n")


def judge(item: dict, hits: list[dict], tier: str, c: dict, use_llm: bool, ledger) -> dict:
    rec = {"id": item["id"], "title": item.get("title"), "url": item.get("url"), "tier": tier,
           "groups": sorted({h["group"] for h in hits})}
    if not c["llm"]:
        rec["pick"] = classify.code_only(item)
    elif use_llm:
        sc = classify.screen_item(item, ledger)
        rec["screen"] = sc
        if sc["relevant"]:
            rec["pick"] = classify.pick_item(item, hits, ledger)
    elif tier == "main":
        rec["pick"] = classify.fallback(item, hits, "no-llm", [])
    return rec


def full_list(decisions: list[dict], start: dt.date) -> str:
    """Every item considered, what happened to it, and (for kept items) the checked quote."""
    lines = [f"# Full list, week of {start}", ""]
    for r in decisions:
        p, sc = r.get("pick") or {}, r.get("screen") or {}
        if p.get("full_list_only"):
            status = (f"not in the email ({p.get('status')}): "
                      + (f"Claude's sentence \"{p['rejected']}\" failed the checks: " if p.get("rejected") else "")
                      + "; ".join(p.get("problems") or []))
        elif p.get("include") and p.get("centrality") == "passing":
            status = f"full list only (passing mention, written by {p.get('source')})"
        elif p.get("include") and not p.get("why"):
            status = f"full list only (no sentence passed the checks: {'; '.join(p.get('problems') or [])})"
        elif p.get("include"):
            status = f"in the email ({p.get('centrality')}, written by {p.get('source')})"
        elif p:
            status = "declined by Claude"
        elif sc:
            status = f"dropped by the screen model: {sc.get('reason', '')}"
        else:
            status = "not judged"
        shown = p.get("include") and not p.get("full_list_only")
        extra = f" What it does: {p['why']}" if shown and p.get("why") else ""
        extra += f' Quote: "{p["quote"]}"' if shown and p.get("quote") else ""
        lines.append(f"- [{r['tier']}] [{r['id']}]({r['url']}) {r['title']}. {status}.{extra}")
    return "\n".join(lines) + "\n"


def build(start: dt.date, use_llm: bool, cap: float | None = None, items: list[dict] | None = None) -> dict:
    c = config.load()
    items = data.week(start) if items is None else items
    ledger = None
    if use_llm:
        from . import llm
        ledger = llm.Ledger(cap if cap is not None else llm.WEEKLY_CAP)
    cands = [(it, screen.screen(it)) for it in items]
    cands = [(it, h) for it, h in cands if h]
    passed = {it["id"] for it, _ in cands}
    sampled = explore.sample([it for it in items if it["id"] not in passed], str(start)) if use_llm else []
    decisions, entries, explored = [], [], []
    for it, hits in cands:
        rec = judge(it, hits, "main", c, use_llm, ledger)
        decisions.append(rec)
        p = rec.get("pick")
        if p and use_llm and p["source"] == "code":
            p["full_list_only"] = True   # cap reached, refusal or failed checks: listed, not emailed
        if p and p["include"] and not p.get("full_list_only"):
            entries.append({"item": it, "pick": p, "tier": "main"})
    for s in sampled:
        rec = judge(s["item"], [], s["tier"], c, use_llm, ledger)
        rec["broad_terms"] = s["broad_terms"]
        decisions.append(rec)
        p = rec.get("pick")
        if p and p["include"] and p["source"] == "claude" and not p.get("full_list_only"):
            explored.append({"item": s["item"], "pick": p, "tier": s["tier"]})
    explored.sort(key=lambda e: (-e["pick"]["consequence"], e["item"]["id"]))
    entries += explored[:patterns.EMAIL_MAX_EXPLORED]
    no_llm = c["llm"] and not use_llm
    entries = render.emailed(entries, no_llm)   # passing mentions: full list only
    log = [{"week": str(start), "id": r["id"], "tier": r["tier"], "broad_terms": ";".join(r.get("broad_terms", [])),
            "title": r["title"], "url": r["url"],
            "in_scope": "" if "pick" not in r and "screen" not in r else str(bool((r.get("pick") or {}).get("include"))).lower(),
            "why": (r.get("pick") or {}).get("why", "")} for r in decisions if use_llm]
    meta = {"week_start": str(start), "items": len(items), "screen_passed": len(cands), "in_email": len(entries),
            "explore_sampled": len(sampled), "explored_in_email": min(len(explored), patterns.EMAIL_MAX_EXPLORED),
            "full_list_only": [r["id"] for r in decisions if (r.get("pick") or {}).get("full_list_only")],
            "mode": "claude" if use_llm else ("no-llm test" if no_llm else "code-only"),
            "cost": ledger.summary() if ledger else None, "quiet": not entries}
    out = {"meta": meta, "decisions": decisions, "log": log, "full_list": full_list(decisions, start),
           "subject": None, "body": None}
    if entries:
        facts = getattr(data, "standing", lambda _s: {})(start)
        before = json.loads(STATE.read_text()) if STATE.exists() else {}
        out["standing"] = facts
        out["subject"] = render.subject(c["topic"], start)
        out["body"] = render.body(entries, any_claude=any(e["pick"]["source"] == "claude" for e in entries),
                                  methods_url=config.methods_url(c), slug=c["slug"], code_url=config.code_url(c),
                                  show_labels=bool(c.get("show_labels")), no_llm=no_llm,
                                  standing=render.standing_lines(facts, before))
    return out


def publish_example(email_md: Path, start: dt.date, root: Path = Path(".")) -> Path:
    """posts/<slug>/<week>.md from an approved example's email file, exactly as approved, with example: true.
    The approved run's full list goes to lists/<week>.md. Emails no one."""
    c = config.load()
    subject, _, body = email_md.read_text(encoding="utf-8").partition("\n\n")
    subject = subject.removeprefix(render.text("example_prefix")).strip()
    if not subject.startswith(c["topic"]) or not body.strip():
        raise SystemExit(f"{email_md} doesn't look like a {c['slug']} email")
    if render.NO_LLM_BANNER in body:
        raise SystemExit("that email was built without Claude (no-LLM test mode); it can't be published")
    if f"week of {render.week_label(start)}" not in subject:
        raise SystemExit(f"{email_md} is for another week ({subject})")
    full = email_md.with_name(email_md.name.replace(".md", ".full.md"))
    if full.exists():
        (root / "lists").mkdir(exist_ok=True)
        (root / "lists" / f"{start}.md").write_text(full.read_text(encoding="utf-8"), encoding="utf-8")
    return posts.write_post(root, c["topic"], c["slug"], str(start), subject, body, example=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="story")
    ap.add_argument("--week", help="Monday the week starts (default: last full week)")
    ap.add_argument("--mode", choices=["dry-run", "draft", "send"], default="dry-run")
    ap.add_argument("--out", type=Path, default=Path("out"))
    ap.add_argument("--example", action="store_true", help="labelled draft plus a test copy to --preview-to only")
    ap.add_argument("--preview-to", action="append", default=[])
    ap.add_argument("--no-llm", action="store_true", help="skip Claude even if a key is set (test mode)")
    ap.add_argument("--publish-example", type=Path, metavar="EMAIL_MD")
    ap.add_argument("--log-exploration", action="store_true", help="update exploration/log.csv (Claude runs only)")
    ap.add_argument("--open-issues", action="store_true", help="open screen-proposal issues (needs GITHUB_TOKEN)")
    ap.add_argument("--scheduled", action="store_true", help="missing secrets: print a notice and exit 0")
    ap.add_argument("--cap", type=float, default=None, help="dollar cap on Claude calls for this run")
    a = ap.parse_args(argv)
    c = config.load()
    start = dt.date.fromisoformat(a.week) if a.week else last_full_week(today())
    if start.weekday() != 0:
        ap.error("--week must be a Monday")
    if today() <= start + dt.timedelta(days=6):
        ap.error("that week hasn't ended")
    if a.example and not a.preview_to:
        ap.error("--example needs --preview-to (the test copy goes there and nowhere else)")
    if a.preview_to and not a.example:
        ap.error("--preview-to is only for --example")

    if a.publish_example:
        p = publish_example(a.publish_example, start)
        print(json.dumps({"post": str(p)}))
        output(published=True)
        return 0

    has_key = bool(os.environ.get("ANTHROPIC_API_KEY", "").strip())
    if a.scheduled:
        missing = [k for k, need in (("BUTTONDOWN_API_KEY", True), ("ANTHROPIC_API_KEY", c["llm"]))
                   if need and not os.environ.get(k, "").strip()]
        if missing:
            print(f"::notice::Not set up yet ({', '.join(missing)} missing as repository secrets); nothing to do. "
                  "See the README's quickstart.")
            return 0
    use_llm = bool(c["llm"]) and has_key and not a.no_llm
    if c["llm"] and not use_llm:
        print("No-LLM test mode: listing keyword matches with code-written reasons; this edition is never sent",
              file=sys.stderr)

    e = build(start, use_llm, a.cap)
    a.out.mkdir(parents=True, exist_ok=True)
    stem = a.out / f"{start}_{c['slug']}"
    stem.with_suffix(".json").write_text(json.dumps({"meta": e["meta"], "decisions": e["decisions"]}, indent=1,
                                                    ensure_ascii=False, default=str))
    (a.out / f"{start}_{c['slug']}.full.md").write_text(e["full_list"])
    print(json.dumps(e["meta"]))
    if use_llm and a.log_exploration:
        explore.write_log(e["log"])
        props = explore.proposals(explore.read_log(), today())
        print(json.dumps({"proposals": [t for t, _ in props]}))
        if a.open_issues:
            print(json.dumps({"issues_opened": explore.open_issues(props)}))
        output(explored=True)
    if e["meta"]["quiet"]:
        print("Nothing passed this week; no email.", file=sys.stderr)
        return 0
    stem.with_suffix(".md").write_text(e["subject"] + "\n\n" + e["body"])
    print(f"wrote {stem.with_suffix('.md')}", file=sys.stderr)

    mode = "draft" if a.example else a.mode
    held = []   # safety checks that turn a send into a draft; a topic adds its own (stale data, fetch errors, ...)
    if mode == "send" and c["llm"] and not use_llm:
        held.append("built without Claude")
    if held:
        print("NOT SENDING: " + "; ".join(held) + ". Saving a draft instead.", file=sys.stderr)
        mode = "draft"
    if mode == "dry-run":
        return 0
    if mode == "send" and not config.methods_url(c):
        print("NOT SENDING: the footer has no link. Set site_url or github_repo in config/topic.yaml.", file=sys.stderr)
        return 1
    from .send import send
    subject = (render.text("example_prefix") if a.example else "") + (render.text("no_llm_test_prefix") if c["llm"] and not use_llm else "") + e["subject"]
    edition = f"{start}-example" if a.example else str(start)
    r = send(config.tag(c), c["slug"], subject[:250], e["body"], edition, mode, a.preview_to or None)
    print(json.dumps({k: r.get(k) for k in ("action", "id", "status")}))
    if held:
        # the draft is saved; the run fails (the workflow opens an issue) and nothing is committed as sent
        print("HELD: the send was saved as a draft, not sent: " + "; ".join(held), file=sys.stderr)
        return HELD_EXIT
    if mode == "send" and posts.was_sent(r):
        p = posts.write_post(Path("."), c["topic"], c["slug"], str(start), e["subject"], e["body"])
        Path("lists").mkdir(exist_ok=True)
        (Path("lists") / f"{start}.md").write_text(e["full_list"])
        if e.get("standing"):
            STATE.parent.mkdir(exist_ok=True)
            STATE.write_text(json.dumps(e["standing"], indent=1))
        print(json.dumps({"post": str(p)}))
        output(sent=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
