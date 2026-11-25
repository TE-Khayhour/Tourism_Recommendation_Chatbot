"""Read and validate the three recommendation tables in the team's workbook."""

from dataclasses import dataclass
import math
from pathlib import Path
from urllib.parse import urlsplit

from openpyxl import load_workbook


WORKBOOK = Path(__file__).resolve().parents[2] / "data" / "Cambodia_Tourism_Dataset_Updated_Final.xlsx"


@dataclass(frozen=True)
class CataloguePlace:
    attraction_id: str
    name: str
    destination: str
    category: str
    sub_category: str
    description: str
    area: str
    coordinates: tuple[float, float] | None
    open_days: str
    source_url: str | None
    map_url: str | None
    opening_hours: str = ""
    admission_price_local_usd: float | None = None
    admission_price_foreign_usd: float | None = None
    ticket_conditions: str = ""
    district: str = ""
    is_main_attraction: bool = False
    estimated_visit_minutes: int | None = None
    extra_fee_note: str = ""
    verification_status: str = ""
    date_checked: str = ""
    popularity_score: float | None = None
    rating: float | None = None
    review_count: int | None = None

    @property
    def search_text(self) -> str:
        return f"{self.name}. {self.category}. {self.sub_category}. {self.description}"


@dataclass(frozen=True)
class Accommodation:
    accommodation_id: str
    name: str
    destination: str
    kind: str
    environment: str
    area: str
    star_class: int | None
    price_tier: str
    price_unit: str
    min_price_usd: float | None
    max_price_usd: float | None
    entry_room_type: str
    top_room_type: str
    has_dorm: bool
    max_guests: int | None
    popularity_score: float | None
    map_url: str | None
    website_url: str | None
    date_checked: str
    coordinates: tuple[float, float] | None = None

    @property
    def search_text(self) -> str:
        return f"{self.name}. {self.kind}. {self.environment}. {self.area}. {self.entry_room_type}. {self.top_room_type}."


@dataclass(frozen=True)
class FoodPlace:
    place_id: str
    name: str
    destination: str
    kind: str
    cuisine: str
    dining_style: str
    environment: str
    meals: str
    vegan_friendly: bool
    district: str
    area: str
    opening_hours: str
    open_days: str
    price_unit: str
    min_price_usd: float | None
    max_price_usd: float | None
    map_url: str | None
    website_url: str | None
    source_url: str | None
    verification_status: str
    date_checked: str
    coordinates: tuple[float, float] | None = None
    price_level: str = ""

    @property
    def search_text(self) -> str:
        vegan = "Vegan options." if self.vegan_friendly else ""
        return f"{self.name}. {self.kind}. {self.cuisine}. {self.dining_style}. {self.environment}. {self.meals}. {vegan}"


@dataclass(frozen=True)
class Catalogue:
    attractions: list[CataloguePlace]
    accommodations: list[Accommodation]
    food: list[FoodPlace]

    @property
    def destinations(self) -> tuple[str, ...]:
        return tuple(sorted({record.destination for record in (
            *self.attractions, *self.accommodations, *self.food,
        )}))


def web_url(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    value = value.strip()
    try:
        url = urlsplit(value)
        return value if url.scheme in {"https", "http"} and url.hostname else None
    except ValueError:
        return None


def nonnegative_number(value: object) -> float | None:
    if type(value) in (int, float) and math.isfinite(value) and value >= 0:
        return float(value)
    return None


def positive_integer(value: object) -> int | None:
    number = nonnegative_number(value)
    return int(number) if number and number.is_integer() else None


def _text(row, key):
    value = row.get(key)
    return str(value).strip() if value is not None else ""


def _rows(workbook, sheet, id_column, name_column, fields):
    if sheet not in workbook.sheetnames:
        raise ValueError(f"The workbook needs a {sheet} sheet.")
    values = workbook[sheet].values
    header = next(values, ())
    required_text = (id_column, name_column, "province")
    required = set(required_text).union(fields.split())
    if missing := required.difference(header):
        raise ValueError(f"Missing {sheet} columns: " + ", ".join(sorted(missing)))
    seen = set()
    for row_number, cells in enumerate(values, 2):
        if all(value is None for value in cells):
            continue
        row = dict(zip(header, cells))
        for key in required_text:
            if not isinstance(row[key], str) or not row[key].strip():
                raise ValueError(f"{sheet} row {row_number} has no {key}.")
        record_id = _text(row, id_column)
        if record_id in seen:
            raise ValueError(f"Duplicate ID in {sheet}: {record_id}")
        seen.add(record_id)
        yield row
    if not seen:
        raise ValueError(f"The {sheet} sheet has no records.")


def _coordinates(row):
    lat, lon = row.get("latitude"), row.get("longitude")
    if all(type(value) in (int, float) and math.isfinite(value) for value in (lat, lon)):
        if abs(lat) <= 90 and abs(lon) <= 180:
            return lat, lon
    return None


def _attraction(row):
    popularity = nonnegative_number(row.get("popularity_score"))
    rating = nonnegative_number(row.get("rating"))
    return CataloguePlace(
        attraction_id=_text(row, "attraction_id"), name=_text(row, "attraction_name"),
        destination=_text(row, "province"), category=_text(row, "primary_category"),
        sub_category=_text(row, "sub_category"), description=_text(row, "description"),
        area=_text(row, "district_area"), coordinates=_coordinates(row),
        open_days=_text(row, "open_days"), source_url=web_url(row["source_url"]),
        map_url=web_url(row["google_map_url"]), opening_hours=_text(row, "opening_hours"),
        admission_price_local_usd=nonnegative_number(row["admission_price_local_usd"]),
        admission_price_foreign_usd=nonnegative_number(row["admission_price_foreign_usd"]),
        ticket_conditions=_text(row, "ticket_conditions"), district=_text(row, "district"),
        is_main_attraction=row["is_main_attraction"] == 1,
        estimated_visit_minutes=positive_integer(row["estimated_visit_minutes"]),
        extra_fee_note=_text(row, "transport_or_extra_fee_note"),
        verification_status=_text(row, "verification_status"), date_checked=_text(row, "date_checked"),
        popularity_score=popularity if popularity is not None and popularity <= 100 else None,
        rating=rating if rating is not None and 0 < rating <= 5 else None,
        review_count=positive_integer(row.get("review_count")),
    )


def _accommodation(row):
    stars = positive_integer(row["star_class"])
    popularity = nonnegative_number(row["popularity_score"])
    return Accommodation(
        accommodation_id=_text(row, "accommodation_id"), name=_text(row, "accommodation_name"),
        destination=_text(row, "province"), kind=_text(row, "accommodation_type"),
        environment=_text(row, "environment_tag"), area=_text(row, "area"),
        star_class=stars if stars and stars <= 5 else None, price_tier=_text(row, "price_tier"),
        price_unit=_text(row, "price_unit"), min_price_usd=nonnegative_number(row["min_price_usd"]),
        max_price_usd=nonnegative_number(row["max_price_usd"]),
        entry_room_type=_text(row, "entry_room_type"), top_room_type=_text(row, "top_room_type"),
        has_dorm=row["has_dorm"] == 1, max_guests=positive_integer(row["max_guests"]),
        popularity_score=popularity if popularity is not None and popularity <= 100 else None,
        map_url=web_url(row["google_map_url"]), website_url=web_url(row["official_website_url"]),
        date_checked=_text(row, "date_checked"), coordinates=_coordinates(row),
    )


def _food_place(row):
    return FoodPlace(
        place_id=_text(row, "place_id"), name=_text(row, "place_name"), destination=_text(row, "province"),
        kind=_text(row, "place_type"), cuisine=_text(row, "cuisine_types"),
        dining_style=_text(row, "dining_style"), environment=_text(row, "environment_tag"),
        meals=_text(row, "meal_times"), vegan_friendly=row["vegan_friendly"] == 1,
        district=_text(row, "district"), area=_text(row, "district_area"),
        opening_hours=_text(row, "opening_hours"), open_days=_text(row, "open_days"),
        price_unit=_text(row, "price_unit"), min_price_usd=nonnegative_number(row["min_price_usd"]),
        max_price_usd=nonnegative_number(row["max_price_usd"]),
        map_url=web_url(row["google_maps_url"]), website_url=web_url(row["official_website_url"]),
        source_url=web_url(row["source_url"]), verification_status=_text(row, "verification_status"),
        date_checked=_text(row, "date_checked"), coordinates=_coordinates(row),
        price_level=_text(row, "price_level"),
    )


def load_catalogue(path: Path = WORKBOOK) -> Catalogue:
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        attractions = [_attraction(row) for row in _rows(
            workbook, "Attractions", "attraction_id", "attraction_name",
            "primary_category sub_category description district district_area latitude longitude "
            "opening_hours open_days google_map_url source_url is_main_attraction estimated_visit_minutes "
            "admission_price_local_usd admission_price_foreign_usd ticket_conditions "
            "transport_or_extra_fee_note verification_status date_checked",
        )]
        accommodations = [_accommodation(row) for row in _rows(
            workbook, "Accommodations", "accommodation_id", "accommodation_name",
            "accommodation_type environment_tag area star_class price_tier min_price_usd max_price_usd "
            "price_unit entry_room_type top_room_type has_dorm max_guests popularity_score "
            "google_map_url official_website_url date_checked",
        )]
        food = [_food_place(row) for row in _rows(
            workbook, "Food_Places", "place_id", "place_name",
            "place_type cuisine_types dining_style environment_tag meal_times vegan_friendly district "
            "district_area opening_hours open_days price_unit min_price_usd max_price_usd google_maps_url "
            "official_website_url source_url verification_status date_checked",
        )]
        return Catalogue(attractions, accommodations, food)
    finally:
        workbook.close()
