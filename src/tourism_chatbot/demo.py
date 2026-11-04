"""Fictional development catalogue; never use for research results."""
from tourism_chatbot.chatbot.preferences import DESTINATIONS
from tourism_chatbot.schemas import Attraction

DEMO_TICKET_CATEGORY = "Demo general admission"


def load_demo_catalogue() -> list[Attraction]:
    templates = [
        ("History Museum", ["history", "culture"], 5, 60),
        ("Nature Garden", ["nature"], 0, 45),
        ("Art Centre", ["culture"], 12, 90),
        ("Food Workshop", ["food", "culture"], 8, 60),
        ("Adventure Trail", ["adventure", "nature"], 15, 120),
        ("Beach Exhibit", ["beaches", "culture"], 3, 30),
        ("Unverified Gallery", ["history"], None, 60),
        ("Unverified Walk", ["nature"], 0, None),
    ]
    return [
        Attraction(
            attraction_id=f"DEMO-{area_index:02}-{index:02}",
            name=f"Demo {name}", destination=destination, categories=list(categories),
            admission_cost=cost, currency="USD", ticket_category=DEMO_TICKET_CATEGORY,
            estimated_visit_minutes=minutes,
        )
        for area_index, destination in enumerate(DESTINATIONS)
        for index, (name, categories, cost, minutes) in enumerate(templates)
    ]
