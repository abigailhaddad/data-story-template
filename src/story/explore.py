"""Exploration: look outside the keyword screen for terms it should have.

1. sample(): of the week's items the screen missed, a seeded random sample of those matching a looser term in
   patterns.EXPLORE, plus a few matching nothing (a control).
2. The run classifies them exactly like screened items. Up to patterns.EMAIL_MAX_EXPLORED in-scope finds go in
   the email in the normal list: never the lead, and not marked for readers (the full list and the log mark them).
3. Every judged item is logged to exploration/log.csv. proposals() finds looser terms that keep turning up
   in-scope items, and open_issues() files each as a GitHub issue labelled screen-proposal. Nothing edits
   patterns.py: a person reads the issue and decides.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import os
import random
import re
from pathlib import Path

from . import patterns
from .screen import fields

LOG = Path("exploration/log.csv")
COLUMNS = ["week", "id", "tier", "broad_terms", "title", "url", "in_scope", "why"]
EXPLORE_RX = {k: re.compile(v, re.I) for k, v in patterns.EXPLORE.items()}


def broad_terms(item: dict) -> list[str]:
    text = "\n".join(fields(item).values())
    return [k for k, rx in EXPLORE_RX.items() if rx.search(text)]


def sample(missed: list[dict], week: str, n_explore: int | None = None, n_control: int | None = None) -> list[dict]:
    """[{'item', 'tier': 'explore'|'control', 'broad_terms'}], the same every time for a given week."""
    n_explore = patterns.EXPLORE_SAMPLE if n_explore is None else n_explore
    n_control = patterns.CONTROL_SAMPLE if n_control is None else n_control
    rng = random.Random(f"explore-{week}")
    missed = sorted(missed, key=lambda it: it["id"])
    tagged = [(it, broad_terms(it)) for it in missed]
    broad = [x for x in tagged if x[1]]
    none = [x for x in tagged if not x[1]]
    pick_b = rng.sample(broad, min(n_explore, len(broad)))
    pick_c = rng.sample(none, min(n_control, len(none)))
    return ([{"item": it, "tier": "explore", "broad_terms": t} for it, t in pick_b] +
            [{"item": it, "tier": "control", "broad_terms": []} for it, _ in pick_c])


def read_log(path: Path = LOG) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_log(rows: list[dict], path: Path = LOG) -> None:
    """Append this week's rows, replacing any earlier rows for the same week (a rerun doesn't double-count)."""
    weeks = {r["week"] for r in rows}
    keep = [r for r in read_log(path) if r["week"] not in weeks]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(keep + rows)


def proposals(rows: list[dict], today: dt.date) -> list[tuple[str, str]]:
    """(title, body) for each looser term with at least PROMOTE_MIN_HITS in-scope items and an in-scope rate of at
    least PROMOTE_MIN_RATE over the last PROMOTE_WEEKS weeks."""
    since = (today - dt.timedelta(weeks=patterns.PROMOTE_WEEKS)).isoformat()
    stats: dict[str, list[dict]] = {}
    for r in rows:
        if r["tier"] == "explore" and r["week"] >= since and r["in_scope"] in ("true", "false"):
            for t in filter(None, r["broad_terms"].split(";")):
                stats.setdefault(t, []).append(r)
    out = []
    for term, rs in sorted(stats.items()):
        hits = [r for r in rs if r["in_scope"] == "true"]
        rate = len(hits) / len(rs)
        if len(hits) >= patterns.PROMOTE_MIN_HITS and rate >= patterns.PROMOTE_MIN_RATE:
            examples = "\n".join(f"- [{r['title']}]({r['url']}) (week of {r['week']}): {r['why']}" for r in hits[:5])
            out.append((f"Screen proposal: move '{term}' into the main patterns",
                        f"The exploration term **{term}** (`{patterns.EXPLORE.get(term, '')}` in "
                        f"`src/story/patterns.py`) matched {len(rs)} sampled items outside the screen in the last "
                        f"{patterns.PROMOTE_WEEKS} weeks; Claude judged {len(hits)} in scope ({rate:.0%}).\n\n"
                        f"{examples}\n\nTo accept, add a pattern to GROUPS and a known positive to "
                        f"tests/fixtures/recall.json. To reject, close this issue. Nothing changes until a person "
                        f"edits patterns.py."))
    return out


def open_issues(props: list[tuple[str, str]]) -> list[str]:
    """One issue per proposal, skipped when an issue with that title exists (open or closed, so a rejected
    proposal isn't reopened every week). Needs GITHUB_TOKEN and GITHUB_REPOSITORY, which Actions provides."""
    import requests
    repo, token = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_TOKEN")
    if not (repo and token and props):
        return []
    h = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    r = requests.get(f"https://api.github.com/repos/{repo}/issues", headers=h, timeout=30,
                     params={"state": "all", "per_page": 100, "labels": "screen-proposal"})
    r.raise_for_status()
    existing = {i["title"] for i in r.json()}
    opened = []
    for title, body in props:
        if title not in existing:
            r = requests.post(f"https://api.github.com/repos/{repo}/issues", headers=h, timeout=30,
                              data=json.dumps({"title": title, "body": body, "labels": ["screen-proposal"]}))
            r.raise_for_status()
            opened.append(r.json()["html_url"])
    return opened
