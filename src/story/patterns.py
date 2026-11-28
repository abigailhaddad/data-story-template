"""The keyword screen: edit this file to change what reaches Claude (or, for a code-only topic, the email).

An item passes if any pattern below matches its title, summary or agency (screen.py also searches the full text).
Passing only means Claude reads it. Patterns are Python regular expressions, matched case-insensitively; use \\b
where a short word would otherwise match inside longer ones. Too broad is cheaper than too narrow: a false pass
costs a fraction of a cent at the screen, and a miss is an item nobody sees.

After a change, run `pytest tests/test_recall.py`: every known positive must still pass and every named negative
must still fail. Changes here are made by a person. The weekly run only proposes terms, as GitHub issues.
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
