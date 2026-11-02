from dataclasses import dataclass, field


@dataclass
class UserPreferences:
    destination: str | None = None
    interests: list[str] = field(default_factory=list)
    admission_budget_usd: float | None = None
    available_time_minutes: int | None = None
