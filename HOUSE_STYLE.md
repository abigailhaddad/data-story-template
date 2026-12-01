# House style

The rules for every email. Each one in the first list, and the spending and error rules under Runs, has a test in
`tests/` (`test_render.py`, `test_checks.py`, `test_subject.py`, `test_pipeline.py`).

## The email

- Lead: one or two plain sentences on the most significant item, under a "Top item" heading. Procedural steps ("received", "placed on the calendar"), routine paperwork and meetings can't lead. Neither can anything found by exploration.
- The lead item doesn't appear again below. The lead carries its linked ID and the what-it-does sentence; a section left empty loses its heading.
- After a lead, the other items sit under "What else happened this week", never "What happened this week".
- Entries: the item's short ID as the link, then the agency, date and what happened, then one plain sentence saying what it does.
- Never link a whole title. Show short or proper titles as plain text, up to about 90 characters.
- No short title, no title. For an official "A bill to…" / "To amend…" title, or any long descriptive one, show the ID, source and date, then the sentence. A cut-off official title just repeats the sentence.
- The "what it does" sentence starts with a verb, is 25 words or fewer, uses only names and numbers that are in the source, and doesn't restate the title. No hype, no advice to the reader. A sentence that fails is sent back once with the problems; if that answer fails only on length, it gets one more try. Then it goes in the full list only.
- Actions in plain English. Duplicates collapsed, procedural lines dropped when anything else happened, at most two per item. No raw API wording.
- No "also mentioned" section. Passing mentions and items without a checked sentence go in the full list only.
- No quotes in the email. Every quote is still checked word for word, and it goes in the full list.
- No topic labels unless every item in that email has one.
- No reader-facing marker for items found outside the usual search. Exploration is internal: full lists, logs and the methods page.
- Agency names as people say them ("Bureau of Labor Statistics", not "Labor Statistics Bureau").
- Footer: one line. `Written with Claude. [How this is made](…#how) · [Code](https://github.com/<owner>/<repo>)` for Claude topics; code-only topics drop the first sentence. The Code link is the topic's own repo. Details live on the methods page. The line comes from topic-mail (`topic_mail.footer`), after a `---` line.
- Standing facts (coverage notes and the like) appear only in the edition where they change.
- Subject: `Topic: <a short version of the top item>`. No date, no week, no day. Every number and name in it is in the top item, and it says nothing stronger than the top item does ("would" stays "would"). One cheap Claude call writes it and code checks it; otherwise it's the top item's own sentence cut at a word, never with an ellipsis. No top item: the topic's name alone. The week goes in the post's `period` front matter.
- When a limit cuts a list, the email says so with plain counts of real items: "This email shows 4 of the 5 items on this topic this week", "2 more actions not listed". Nothing about how items were found, and no counts of things only a heuristic flagged (keyword matches). Nothing is said when nothing was cut.
- Long is fine if it's readable.

## Runs

- Spending limit: `weekly_cap_usd`, about three times the biggest real run. Reaching it fails the run before anything is drafted, sent or saved (exit `4`, and the notify job opens an issue). No partial email with a note.
- Errors: if any item that should have been reviewed wasn't (a refusal or unusable answer from Claude), the email isn't sent. The draft is saved, the run fails, and the email says nothing about it.
- A prompt change applies from the next run on. Nothing already processed is redone.

## The methods page

- One sentence on what's covered and from what source, then one bullet per step (Data, Screen, Claude, Checks, Full lists), each linking to its file.
- Link to the config and code; don't describe them. No model names, dollar amounts, counts or keyword lists on the page (`tests/test_methods.py` fails if they creep in).

## Keeping it right

- A recall set (known positives, including ones that never use the obvious words) and named negatives, as tests (`tests/test_recall.py`), plus the Eval workflow that runs Claude over both.
- Exploration samples outside the screen each week. Terms that keep finding in-scope items open a `screen-proposal` issue. A person decides; nothing edits `patterns.py` on its own.
- When someone finds a miss or a bad sentence, add it to the fixtures or tests first, then fix it.
- Every "done" gets checked a second way: a different code path, or the source itself.
