"""CI only: make the edits a newcomer makes, to prove the template's tests don't depend on the toy topic.

Run from the repo root on a throwaway checkout. Changes the slug, names the newsletter, sets a tag, turns
Claude off (and drops the Claude bullet from the methods page, as a code-only topic should), adds a screen group
and an action rule, and replaces the toy data source with an empty one.
"""
import re
from pathlib import Path

cfg = Path("config/topic.yaml")
s = cfg.read_text()
s = re.sub(r"(?m)^slug: \S+", "slug: my-topic", s)
s = re.sub(r"(?m)^topic: .*", "topic: My topic", s)
s = re.sub(r'(?m)^newsletter: .*', 'newsletter: "Someone Else\'s Newsletter"', s)
s = re.sub(r"(?m)^  tag: null", "  tag: My topic", s)
s = re.sub(r"(?m)^llm: true", "llm: false", s)
cfg.write_text(s)

old = next(Path("methods").glob("*.md"))
page = "\n".join(line for line in old.read_text().splitlines() if not line.startswith("- Claude:")) + "\n"
old.unlink()
Path("methods/my-topic.md").write_text(page)

p = Path("src/story/patterns.py")
p.write_text(p.read_text().replace('GROUPS: dict[str, list[str]] = {',
                                   'GROUPS: dict[str, list[str]] = {\n    "newcomer": [r"\\bzzqx-never-matches\\b"],'))
a = Path("src/story/actions.py")
a.write_text(a.read_text().replace("RULES: list[tuple[str, str, int, bool]] = [",
                                   'RULES: list[tuple[str, str, int, bool]] = [\n    (r"^became law", "Became law", 9, False),'))
Path("src/story/data.py").write_text('"""A newcomer\'s source, not written yet."""\n\n\ndef week(start):\n    return []\n\n\ndef freshness_problems(start):\n    return []\n')
for f in Path("data/sample").glob("*"):
    f.unlink()
print("mutated:", cfg, "methods/my-topic.md", p, a, "src/story/data.py", "data/sample/")
