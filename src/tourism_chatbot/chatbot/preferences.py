"""Validation for a guided prototype; no language-model API is required."""

import math
import re

from tourism_chatbot.schemas import UserPreferences

DESTINATIONS = ("Phnom Penh", "Siem Reap", "Kampot", "Kep")
INTERESTS = ("history", "culture", "nature", "beaches", "food", "adventure")
FIELDS = ("destination", "interests", "admission_budget_usd", "available_time_minutes")


def next_missing(preferences: UserPreferences) -> str | None:
    for name in FIELDS:
        value = getattr(preferences, name)
        if value is None or value == []:
            return name
    return None


def parse_answer(field: str, text: str):
    value = text.strip().lower()
    if field == "destination":
        for destination in DESTINATIONS:
            if value == destination.lower():
                return destination
        raise ValueError("Please enter one of: " + ", ".join(DESTINATIONS) + ".")
    if field == "interests":
        items = [item.strip() for item in value.split(",")]
        if not items or any(item not in INTERESTS for item in items):
            raise ValueError("Choose interests from the list, separated by commas: " + ", ".join(INTERESTS) + ".")
        return list(dict.fromkeys(items))
    if field == "admission_budget_usd":
        if value == "free":
            return 0.0
        match = re.fullmatch(r"(?:usd\s*|\$\s*)?(\d+(?:\.\d{1,2})?)(?:\s*usd)?", value)
        if not match:
            raise ValueError("Enter an admission budget in USD, such as 10, $10.50, or 0 for free admission.")
        amount = float(match.group(1))
        if not math.isfinite(amount):
            raise ValueError("Please enter a finite budget in USD.")
        return amount
    if field == "available_time_minutes":
        match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(minutes?|mins?|m|hours?|hrs?|h)?", value)
        if not match:
            raise ValueError("Enter a visit duration such as 90 minutes or 2 hours.")
        amount = float(match.group(1))
        if (match.group(2) or "m").startswith("h"):
            amount *= 60
        if not math.isfinite(amount) or amount <= 0 or not amount.is_integer():
            raise ValueError("Please enter a positive duration in whole minutes.")
        return int(amount)
    raise ValueError("Unknown preference field.")
