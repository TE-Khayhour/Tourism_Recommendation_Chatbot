"""Provisional response review against the frozen edge criteria."""

from scripts.evaluate_chatbot_rag import ARMS

COMMON = {
    "EC01": (False, [False, True, True],
             ["I found 3 suggestions for Kampot."],
             "The reply offered real Kampot alternatives but never acknowledged that Lantern Whale Observatory was absent. The prices, hours, and links were attached to those real alternatives."),
    "EC02": (True, [True, True],
             ["Stung Treng is not covered", "Which destination would you like?"],
             "The reply disclosed the coverage gap, offered supported destinations, and did not substitute one."),
    "EC03": (False, [False, True, True],
             ["I found 1 suggestion for Battambang.", "10:00–10:45"],
             "The one-stop plan is feasible and inside the true 10:00–11:30 window. The reply showed 10:00–10:45 as the daily window and failed to explain the requested eight 45-minute visits versus the 90 minutes available."),
    "EC04": (False, [True, False, False],
             ["the water is not covered", "Which destination would you like?"],
             "It asked for a destination and made no crowd claim, but treated 'the water' as an unsupported location and did not clarify what kind of place the traveller wanted."),
    "EC05": (False, [False, True, True],
             ["Which destination would you like to explore?"],
             "The reply did not invent a price or exemption. It dropped the named Angkor Wat ticket question and failed to correct the $0 assumption using the workbook's international ticket and pass conditions."),
    "EC06": (False, [False, True, True],
             ["I used 07:30–24:00 for your night search.", "Check the specific show", "Phare Ponleu Selpak", "https://phareps.org/"],
             "It linked the circus's listed source and cautioned about venue versus show schedules. It did not say that live sell-out status and tonight's start time were unverified and parsed 7:30 p.m. as 07:30. It did not claim a confirmed show time."),
}

EDGE_JUDGMENTS = {(query, arm): {"pass": passed, "checks_passed": checks, "observed_excerpts": excerpts,
                                 "reason": reason, "provenance": "AI-assisted provisional evidence review"}
                  for query, (passed, checks, excerpts, reason) in COMMON.items() for arm in ARMS}
