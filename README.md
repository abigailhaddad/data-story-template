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
6. Start the scheduled runs (next section).
7. When the examples look right: `gh variable set SEND_ENABLED --body true`. Until then, scheduled runs save drafts
   in Buttondown instead of sending.

Before any secrets exist, the scheduled run prints a notice and stops. It doesn't fail or email anyone.

## Scheduling

The workflow has no GitHub `schedule:` trigger: GitHub started these runs hours late, or not at all. The scheduled
run is a dispatch of **Weekly email** with the input `scheduled` set to `true`, which acts exactly as a scheduled run
(topic-mail's send-mode action and notify workflow read it).

For a Federal Data Stories topic, the newsletter-cron Cloudflare Worker sends that dispatch. To give a new topic a
job:

1. In [topic-mail](https://github.com/abigailhaddad/topic-mail), add a row to `JOBS` in `cron-trigger/worker.js`:
   `{ id: "<slug>-weekly", repo: "<repo>", workflow: "weekly.yml", et: "<cron, US Eastern>", inputs: S, enabled: true }`.
   `S` is `{ scheduled: "true" }`. Times are US Eastern, year-round; pick one that isn't crowded.
2. Add the job to the table in `cron-trigger/README.md` and to `cron-trigger/worker.test.mjs`, then run
   `node --test worker.test.mjs` there.
3. Give the Worker's `GITHUB_TOKEN` secret (a fine-grained token, Actions: Read and write) access to the new repo.
4. Deploy with wrangler, as `cron-trigger/README.md` says, and check the first dispatched run in the Actions tab.

Outside Federal Data Stories, anything that can call GitHub's workflow dispatch API with `scheduled: "true"` works
the same way.

## Making it your topic

- `src/story/data.py`: replace the toy source. The docstring lists the fields the rest of the code needs.
- `config/topic.yaml`: slug, topic name, Buttondown tag (or none), footer link, dataset link, the Claude prompts,
  scope, labels, models, the spending limit, the subject's rules (`subject:`), and the email's and site's fixed
  wording (`text:`). Prompts and wording live here, not in Python. The footer line's words are [topic-mail](https://github.com/abigailhaddad/topic-mail)'s.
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

A send can be held: a safety check in `src/story/run.py` turns it into a draft, saves the draft, and exits with
topic-mail's `HELD_EXIT`. The workflow still commits the exploration log, then fails, and its notify job opens an
issue (or comments on the open one). The checks today:

- the edition was built without Claude;
- an item Claude should have reviewed wasn't (a refusal or an answer that didn't parse: a model error). Explored
  items count too. The email never goes out with an item missing, and it carries no note about it.

A topic adds its own checks to the `held` list there (stale data, fetch errors).

A run that reaches its spending limit stops before anything is written, drafted, sent or saved, and exits `4`
(`CAP_EXIT`). The run fails and notify opens an issue. There is no partial email.

The workflow's send logic is topic-mail's send-mode action and its failure issue is topic-mail's notify workflow,
both pinned to the same full commit SHA as `pyproject.toml`.

## Subjects and posts

A subject is the topic's name and a short version of the email's top item: `<topic>: <top item>`. It has no date. One
cheap Claude call writes three options from the top item as the email shows it, and `src/story/subject.py` takes the
first that fits and passes its checks (no date, every number and name in the top item, no stronger verb than the top
item uses). Otherwise the subject is the top item's own sentence, cut at a word. An email with no top item gets the
topic's name alone. The prompt, the length limit and the word lists are under `subject:` in `config/topic.yaml`.

The week an edition covers goes in the post's front matter as `period` (the `period` wording in `text:`). The hub
labels an example edition with it when the topic sets `period_from_post: true` in `site.yaml`, which a topic whose
week isn't Monday to Sunday needs.

## Where editions are posted

- GitHub Pages (the default): Settings → Pages → Source: GitHub Actions, then `gh variable set PAGES_ENABLED --body
  true` and set `site_url` in `config/topic.yaml` to the Pages address. The Site workflow builds an index, one page
  per edition, the methods page and an RSS feed from `posts/` and `methods/`.
- Federal Data Stories hub (Abigail's topics only): see the next section.

Without `site_url`, the footer links to the methods file on GitHub. Its Code link always points at your repo.

## Launching a new Federal Data Stories topic

Every email stands alone: it makes sense to someone who never saw an earlier one, so nothing says "as last week"
and nothing is left out because a past email had it. A new topic is an issue a specific group of people tracks, not
a whole source's feed.

1. Build the pipeline (above): data, screen, prompts, recall set, methods page.
2. Reader text in YAML. Every word the email or site shows is in `text:` in `config/topic.yaml`, once, and
   `tests/test_copy.py` fails if any of it is typed into the code or a key goes unused. Prompts live in the same
   file.
3. Buttondown tag, created through the API. Use the exact name subscribers will see; if the issue already has a
   tag (another email covers it), reuse that one. A new tag needs a hex color, `subscriber_editable` on and a public
   description: set `buttondown.tag` and `tag_public_description` in `config/topic.yaml` and run **Actions → Check
   setup** with `create_tag` ticked (`scripts/check_setup.py` creates it with those settings).
4. In [abigailhaddad/data-stories](https://github.com/abigailhaddad/data-stories), add the topic to
   `src/data_stories/site.yaml`: the tag, exactly; its `group`; the description; `slug` and `repo`. When the issue
   already has a tag, add this email as one more entry under that topic's `sources:` instead. Add the repo's
   checkout and its `--posts`/`--methods` lines to `.github/workflows/deploy.yml` there. Then run
   `scripts/sync_buttondown.py --apply`, which copies the description in `site.yaml` to Buttondown.
5. Here, set `site_url` to the hub page (`https://data-stories.abigailhaddad.com/<slug>`), `dataset_url` to the
   source's dataset, and make `topic` match the tag exactly (the hub's build stops on a post whose topic isn't its
   tag). Switch the methods page's links to full github.com URLs. The README must link the dataset, the hub page
   and its `#how` section; `tests/test_house_rules.py` checks.
6. When the tag is shared, editions are slug-prefixed: topic-mail finds drafts and refuses a second send by tag name
   plus edition, so two emails under one tag need different editions. Change `edition` in `src/story/run.py` to
   start with the slug (`<slug>-<week>`, and `<slug>-<week>-example`).
7. Run **Actions → Weekly email** with `example` ticked: a draft plus a test copy to PREVIEW_TO, nobody else.
8. Once the example is approved, run Weekly email with `publish_example_from_run` (that run's id) and `week`. It
   commits `posts/<slug>/<week>.md` marked as an example and emails no one.
9. Deploy the hub: run **Actions → Build and deploy** (`deploy.yml`) in data-stories.
10. Add the Worker job (see Scheduling).
11. After the OK on the hub page: `gh variable set SEND_ENABLED --body true`.

## Costs

- Anthropic: `weekly_cap_usd` in `config/topic.yaml` is a spending limit per run, checked before each call and
  against the running total after it. Set it to about three times the biggest real run (each run's
  `out/<week>_<slug>.json` has the cost) and write that evidence beside it, so it is reached only when something is
  wrong. Reaching it fails the run with nothing drafted or sent. A month costs at most that times the number of runs
  (the Worker job's schedule). Each Eval run is capped by `--cap` in `src/story/evaluate.py`. Set `llm: false` and it
  spends nothing.
- Buttondown: what your plan includes (API access, subscriber count, the Tags add-on) is on Buttondown's pricing
  page. A single-topic newsletter doesn't need tags.
- GitHub Actions: a few minutes a week, free on public repos.

## Changing a prompt

A new prompt applies from the next run on. Nothing already built, sent or posted is redone with it: each run builds
only its own week, and a sent edition's post is never rewritten.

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
- `tests/test_house_rules.py`: the README states nothing that drifts and links what it must, and `posts/` meets the
  hub's contract. These rules, and the copy and footer checks, are `topic_mail.checks`.

MIT license.
