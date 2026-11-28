# data-story-template

A starting point for a weekly email built from a public data source: a keyword screen, an optional Claude step,
code checks on everything Claude writes, and a send through your own Buttondown newsletter. It ships with a toy
source (a made-up "Sample Register" of drinking-water notices) so the tests and a dry run work before you change
anything.

```bash
pip install -e ".[test]"
pytest -q
story --week 2026-11-16 --mode dry-run      # no keys needed; writes out/2026-11-16_water.md
```

Without an Anthropic key, a Claude topic runs in a labelled test mode (keyword matches, no picks) that never sends.
Set `llm: false` in `config/topic.yaml` for a topic written by code alone.

## Quickstart

1. Click **Use this template** on GitHub and create your repo.
2. Get a Buttondown API key (in Buttondown: API → Keys, https://buttondown.com/keys). For a Claude topic, also get
   an Anthropic API key (Claude Console → API keys).
3. Add them as repository secrets, with the address that should get test copies:
   ```bash
   gh secret set BUTTONDOWN_API_KEY
   gh secret set ANTHROPIC_API_KEY
   gh secret set PREVIEW_TO
   ```
4. Run **Actions → Check setup**. It lists anything missing and sends nothing. Tick `create_tag` if you're using a
   tag that doesn't exist yet.
5. Run **Actions → Weekly email** with `example` ticked. You get a test copy at PREVIEW_TO, and nobody else
   gets anything. The run's artifact has the email and the full list.
6. When the examples look right: `gh variable set SEND_ENABLED --body true`. Until then, scheduled runs (Mondays
   14:00 UTC) save drafts in Buttondown instead of sending.

Before any secrets exist, the scheduled run prints a notice and stops. It doesn't fail or email anyone.

## Making it your topic

- `src/story/data.py`: replace the toy source. The docstring lists the fields the rest of the code needs.
- `config/topic.yaml`: slug, topic name, Buttondown tag (or none), footer link, the Claude prompts, scope, labels,
  models, the cost cap, and the email's and site's fixed wording (`text:`). Prompts and wording live here, not in
  Python.
- `src/story/patterns.py`: the keyword screen and the looser exploration terms.
- `src/story/actions.py`: how your source's action wording turns into plain English.
- `methods/<slug>.md`: rename it to match the slug and rewrite the one sentence. Keep the bullets as links.
- `tests/fixtures/recall.json` and `negatives.json`: real known positives and named negatives from your source.
- `HOUSE_STYLE.md`: the email rules. The renderer tests enforce them.

## Sending

With `buttondown.tag` set, editions go only to subscribers with that tag, through
[topic-mail](https://github.com/abigailhaddad/topic-mail) (pinned by commit in `pyproject.toml`). Tags need
Buttondown's paid Tags add-on. With `tag: null`, editions go to the whole list through a small sender in
`src/story/send.py` that follows the same steps: save a draft, read it back, never send the same week twice.

Modes: `dry-run` writes files only, `draft` saves a Buttondown draft, `send` emails subscribers. A real send
commits the email to `posts/<slug>/` and the full list (every item Claude read, its decision and the checked
quote) to `lists/`. An approved example can be published to `posts/` without emailing anyone: run Weekly email
with `publish_example_from_run` set to the example run's id, and `week`.

## Where editions are posted

- GitHub Pages (the default): Settings → Pages → Source: GitHub Actions, then `gh variable set PAGES_ENABLED --body
  true` and set `site_url` in `config/topic.yaml` to the Pages address. The Site workflow builds an index, one page
  per edition, the methods page and an RSS feed from `posts/` and `methods/`.
- Federal Data Stories hub (Abigail's topics only): add the topic to `src/data_stories/topics.py` and a checkout to
  `.github/workflows/deploy.yml` in abigailhaddad/data-stories, set `site_url` to the hub page, make `topic` match
  the Buttondown tag exactly (the hub checks), and switch the methods page's links to full github.com URLs.

Without `site_url`, the footer links to the methods file on GitHub. Its Code link always points at your repo.

## Costs

- Anthropic: `weekly_cap_usd` in `config/topic.yaml` is a hard ceiling per run, checked before each call. At the
  default of $1, a weekly topic spends at most $5 in a month with five Mondays. Each Eval run is capped at $0.50. Set
  `llm: false` and it spends nothing.
- Buttondown: what your plan includes (API access, subscriber count, the Tags add-on) is on Buttondown's pricing
  page. A single-topic newsletter doesn't need tags.
- GitHub Actions: a few minutes a week, free on public repos.

## Quality

`pytest -m "not topic"` checks the template's machinery against its own fixtures (`tests/fixtures/`,
`tests/fixture_story.py`), so editing your config, screen, actions or data source can't break it; the weekly run
gates on these. `pytest -m topic` checks your files, and the Tests workflow runs everything on each push:

- `tests/test_recall.py`: every known positive passes the screen and every named negative fails it.
- **Actions → Eval**: Claude over the recall set and the negatives that reach it. Red if anything goes the wrong way.
- Exploration: each week a seeded sample of items the screen missed gets the same classification. Terms that keep
  finding in-scope items open a `screen-proposal` issue. A person decides; nothing edits `patterns.py` on its own.
- `tests/test_methods.py`: the methods page stays one sentence plus linked bullets, with no model names, dollar
  amounts, digits or copied keyword patterns.

MIT license.
