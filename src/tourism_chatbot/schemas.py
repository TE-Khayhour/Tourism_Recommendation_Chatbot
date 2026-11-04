from dataclasses import dataclass, field
from typing import Literal


@dataclass
class UserPreferences:
    destination: str | None = None
    interests: list[str] = field(default_factory=list)
    admission_budget_usd: float | None = None
    available_time_minutes: int | None = None


@dataclass
class Attraction:
    """Catalogue facts without a ranking score. Missing facts remain None."""

    attraction_id: str
    name: str
    destination: str
    categories: list[str]
    admission_cost: float | None
    currency: str | None
    ticket_category: str | None
    estimated_visit_minutes: int | None
    admission_note: str | None = None
    source_url: str | None = None


@dataclass
class Recommendation:
    """Draft card contract for team review; unknown facts stay None.

    Admission is per person for the stated ticket category. Preserve the
    source currency and shared-pass notes; do not silently convert currencies.
    Scores are internal ranking values, not necessarily probabilities.
    """

    attraction_id: str
    name: str
    destination: str
    admission_cost: float | None
    currency: str | None
    ticket_category: str | None
    estimated_visit_minutes: int | None
    explanation: str
    matched_interests: list[str] = field(default_factory=list)
    admission_note: str | None = None
    source_url: str | None = None
    score: float | None = None


@dataclass
class RecommendationResult:
    """Ranked results in display order, including a supported empty result.

    The provider returns at most three recommendations. The UI preserves order
    and never calculates ranking scores. Demo results must be labelled.
    """

    method: str
    score_kind: Literal["none", "interest_overlap", "relevance_probability"]
    recommendations: list[Recommendation] = field(default_factory=list)
    message: str = ""
    is_demo: bool = False
