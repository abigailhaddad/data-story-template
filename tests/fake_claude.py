"""Canned Claude answers for the sample week, so the Claude path is tested without a key or any spend."""
import re

from story import classify, subject

PICKS = {
    "SR-2026-0101": dict(include=True, label="Lead and pipes", centrality="main", consequence=3,
                         what_it_does="Requires community water systems to replace lead service lines within 10 years.",
                         quote="requires each community water system to identify and replace all lead service lines under its control"),
    "SR-2026-0102": dict(include=True, label="PFAS and contaminants", centrality="main", consequence=2,
                         what_it_does="Proposes enforceable limits for four more PFAS compounds in public water systems.",
                         quote="Public water systems would monitor quarterly for two years"),
    "SR-2026-0103": dict(include=True, label="Utilities and funding", centrality="substantial", consequence=2,
                         what_it_does="Offers $40 million in grants to small rural water systems, including for lead pipe removal.",
                         quote="Eligible projects include treatment upgrades, new wells, and removal of lead service lines."),
    "SR-2026-0104": dict(include=True, label="Other", centrality="passing", consequence=1,
                         what_it_does="Announces a December advisory council meeting on the lead and PFAS rules.",
                         quote="discuss implementation of the lead service line rule and PFAS monitoring schedules"),
    "SR-2026-0105": dict(include=True, label="Utilities and funding", centrality="main", consequence=1,
                         what_it_does="Seeks approval to keep collecting monthly monitoring reports from public water systems.",
                         quote="request to renew the collection of monthly monitoring reports from public water systems"),
    "SR-2026-0107": dict(include=False, label="Other", centrality="passing", consequence=1,
                         what_it_does="Changes bottled water labels.", quote=""),
    "SR-2026-0109": dict(include=True, label="Other", centrality="main", consequence=2,
                         what_it_does="Asks how often towns that rely on groundwater wells test their water supply.",
                         quote="how often towns that rely on groundwater wells for their supply test that water"),
    # Claude invents a number the source doesn't have: fails the checks every time, so it stays off the email.
    "SR-2026-0111": dict(include=True, label="PFAS and contaminants", centrality="main", consequence=2,
                         what_it_does="Extends the PFAS comment period by 45 days.",
                         quote="extends the comment period on its proposed maximum contaminant levels"),
    "SR-2026-0112": dict(include=True, label="Utilities and funding", centrality="main", consequence=2,
                         what_it_does="Schedules a hearing on water utility rates for low-income households.",
                         quote="will hold a hearing on water utility rates and assistance for low-income households"),
}
OUT_OF_SCOPE = {"SR-2026-0106", "SR-2026-0108", "SR-2026-0110"}
# The subject call's options, longest first: the first adds a date, the second a number the top item doesn't state.
SUBJECT = ["Utilities must replace lead service lines by Nov 2036",
           "Utilities must replace 9 million lead service lines",
           "Water systems must replace lead service lines"]


def parse(model, output_cls, system, user, ledger, purpose, max_tokens, effort):
    ledger.check(model, len(system) + len(user), max_tokens)   # as llm.parse does before every call
    if output_cls is subject.Options:
        return subject.Options(options=SUBJECT)
    item_id = re.search(r"SR-\d{4}-\d{4}", purpose).group(0)
    if output_cls is classify.Screen:
        return classify.Screen(relevant=item_id not in OUT_OF_SCOPE, reason="canned")
    if item_id in OUT_OF_SCOPE:
        return classify.Pick(include=False, label="Other", centrality="passing", consequence=1, what_it_does="", quote="")
    return classify.Pick(**PICKS[item_id])
