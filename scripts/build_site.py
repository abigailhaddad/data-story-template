"""Build a small static site from posts/ and methods/: an index of editions with the methods section (#how), one
page per edition, and an RSS feed. The Pages workflow runs it; locally:

    python scripts/build_site.py --out _site
    python -m http.server 8000 --bind 127.0.0.1 --directory _site

Relative links in the methods page are rewritten to this repo's files on GitHub.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import re
import sys
from email.utils import format_datetime
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from story import config  # noqa: E402
from story.render import text  # noqa: E402   fixed wording: config/topic.yaml, text:

CSS = """
:root{--bg:#fdfdfb;--fg:#1d1d1b;--muted:#5d5d58;--link:#1f5f8b;--rule:#ddd}
@media (prefers-color-scheme:dark){:root{--bg:#161615;--fg:#ecece8;--muted:#a3a39c;--link:#8cc3ea;--rule:#333}}
body{background:var(--bg);color:var(--fg);font:17px/1.55 Georgia,serif;max-width:42rem;margin:0 auto;padding:1.5rem 16px}
a{color:var(--link)} h1{font-size:1.6rem;line-height:1.25} h2{font-size:1.2rem;margin-top:2rem}
.meta{color:var(--muted);font-size:.9rem} hr{border:0;border-top:1px solid var(--rule)} li{margin:.3rem 0}
"""


def page(title: str, body: str, feed: str = "feed.xml") -> str:
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>{html.escape(title)}</title>'
            f'<link rel="alternate" type="application/rss+xml" href="{feed}"><style>{CSS}</style></head>'
            f"<body>{body}</body></html>\n")


def read_post(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    m = re.match(r"---\n(.*?)\n---\n(.*)", text, re.S)
    if not m:
        raise SystemExit(f"{path}: no front matter")
    meta = dict(line.split(": ", 1) for line in m.group(1).splitlines() if ": " in line)
    meta = {k: v.strip().strip('"') for k, v in meta.items()}
    return {**meta, "body": m.group(2), "path": path}


def github_links(md: str, repo: str, root: Path = ROOT) -> str:
    """../config/topic.yaml -> https://github.com/<repo>/blob/main/config/topic.yaml (tree/ for folders)."""
    def fix(m):
        target = m.group(2)
        if re.match(r"[a-z]+://|#|mailto:", target) or not repo:
            return m.group(0)
        rel = Path(target.removeprefix("../"))
        kind = "tree" if (root / rel).is_dir() else "blob"
        return f"{m.group(1)}(https://github.com/{repo}/{kind}/main/{rel.as_posix()})"
    return re.sub(r"(\[[^\]]*\])\(([^)]+)\)", fix, md)


def edition_label(p: dict) -> str:
    """'Sent November 24, 2026'; for an example, never emailed, the week it covers: its `period` front matter, or
    the same wording worked out from its week."""
    week = dt.date.fromisoformat(p["week"])
    if p.get("example") == "true":
        if p.get("period"):
            return p["period"]
        end = week + dt.timedelta(days=6)
        return text("period").format(start=f"{week:%b} {week.day}", end=f"{end:%b} {end.day}")
    sent = dt.datetime.fromisoformat(p["sent_at"].replace("Z", "+00:00"))
    return text("site_edition_sent").format(date=f"{sent:%B} {sent.day}, {sent.year}")


def build(out: Path, root: Path = ROOT) -> list[Path]:
    c = config.load()
    slug, repo = c["slug"], config.repo(c)
    site = (c.get("site_url") or "").rstrip("/") or (
        f"https://{repo.split('/')[0]}.github.io/{repo.split('/')[1]}" if repo else "")
    posts = sorted((read_post(p) for p in (root / "posts" / slug).glob("*.md")), key=lambda p: p["week"], reverse=True)
    methods = root / "methods" / f"{slug}.md"
    how = markdown.markdown(github_links(methods.read_text(encoding="utf-8"), repo, root)) if methods.exists() else ""
    written = []
    out.mkdir(parents=True, exist_ok=True)
    for p in posts:
        d = out / p["week"]
        d.mkdir(exist_ok=True)
        body = (f'<p class="meta"><a href="../">{html.escape(c["topic"])}</a> · {edition_label(p)}</p>'
                f'<h1>{html.escape(p["subject"])}</h1>{markdown.markdown(p["body"])}')
        (d / "index.html").write_text(page(p["subject"], body, "../feed.xml"), encoding="utf-8")
        written.append(d / "index.html")
    items = "".join(f'<li><a href="{p["week"]}/">{html.escape(p["subject"])}</a> '
                    f'<span class="meta">{edition_label(p)}</span></li>' for p in posts) or f"<li>{text('site_no_editions')}</li>"
    index = (f'<h1>{html.escape(c["topic"])}</h1><p class="meta"><a href="feed.xml">{text("site_rss")}</a></p>'
             f'<h2>{text("site_editions")}</h2><ul>{items}</ul><h2 id="how">{text("how_made")}</h2>{how}')
    (out / "index.html").write_text(page(c["topic"], index), encoding="utf-8")
    written.append(out / "index.html")
    rss_items = "".join(
        f"<item><title>{html.escape(p['subject'])}</title><link>{site}/{p['week']}/</link>"
        f"<guid>{site}/{p['week']}/</guid>"
        f"<pubDate>{format_datetime(dt.datetime.fromisoformat(p['sent_at'].replace('Z', '+00:00')))}</pubDate>"
        f"<description>{html.escape(markdown.markdown(p['body']))}</description></item>" for p in posts)
    (out / "feed.xml").write_text(
        f'<?xml version="1.0" encoding="utf-8"?><rss version="2.0"><channel><title>{html.escape(c["topic"])}</title>'
        f"<link>{site}/</link><description>{html.escape(c['topic'])}</description>{rss_items}</channel></rss>\n",
        encoding="utf-8")
    written.append(out / "feed.xml")
    return written


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=ROOT / "_site")
    a = ap.parse_args(argv)
    for p in build(a.out):
        print(p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
