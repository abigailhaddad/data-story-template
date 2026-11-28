"""Copies of the toy topic's keyword screen and action rules. tests/conftest.py swaps these in for every test
except the ones marked `topic`, so editing src/story/patterns.py or actions.py for your source never breaks the
template's own tests. Leave this file alone; your topic's checks are tests/test_recall.py and test_methods.py.
"""

GROUPS: dict[str, list[str]] = {
    # Lead pipes and the lead rule.
    "lead": [r"\blead (?:service|pipe|line)s?", r"lead and copper", r"\blead action level"],
    # Contaminant limits.
    "contaminants": [r"\bPFAS\b", r"contaminant", r"\bnitrates?\b", r"\barsenic\b", r"\bcoliform"],
    # Drinking water and the systems that deliver it.
    "drinking_water": [r"drinking[- ]water", r"tap water", r"public water systems?", r"community water systems?",
                       r"water utilit(?:y|ies)"],
}

# Looser terms for exploration: each week a seeded sample of items that miss GROUPS but match one of these gets the
# same classification, and terms that keep finding in-scope items are proposed for GROUPS.
EXPLORE: dict[str, str] = {
    "wells": r"\bwells?\b",
    "groundwater": r"groundwater|aquifer",
    "water": r"\bwater\b",
}

EXPLORE_SAMPLE = 10     # items per week that miss GROUPS but match EXPLORE
CONTROL_SAMPLE = 3      # items per week that match nothing (a control)
EMAIL_MAX_EXPLORED = 2  # explored in-scope items allowed in the email (never the lead, never marked)
PROMOTE_MIN_HITS = 3    # in-scope items a term needs over the window ...
PROMOTE_MIN_RATE = 0.30  # ... and the share of its sampled items that were in scope
PROMOTE_WEEKS = 8

RULES: list[tuple[str, str, int, bool]] = [
    # pattern, plain wording ({date}: the action's date written out; without one, the part after ';' is dropped),
    # rank, procedural
    (r"final rule published\.?(?: effective (?P<date>\d{4}-\d{2}-\d{2}))?", "Final rule; takes effect {date}", 5, False),
    (r"proposed rule published;? comments due (?P<date>\d{4}-\d{2}-\d{2})", "Proposed; comments due {date}", 4, False),
    (r"request for information published;? comments due (?P<date>\d{4}-\d{2}-\d{2})", "Asks for information; comments due {date}", 3, False),
    (r"notice of funding availability published", "Funding offered", 4, False),
    (r"comment period extended to (?P<date>\d{4}-\d{2}-\d{2})", "Comment deadline moved to {date}", 2, False),
    (r"information collection submitted for review", "Paperwork renewal sent for review", 1, False),
    (r"meeting notice published", "Meeting announced", 1, False),
    (r"received in the", "Received", 0, True),
    (r"placed on (?:the )?calendar", "Placed on the calendar", 0, True),
    (r"notice published", "Published", 1, False),
]
