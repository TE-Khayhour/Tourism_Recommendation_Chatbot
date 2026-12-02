"""Streamlit view for Explore Cambodia."""

from html import escape
import logging
import os
from pathlib import Path
import re
from urllib.parse import urlsplit
from zipfile import BadZipFile

import streamlit as st

from components import reveal_new_reply
from tourism_chatbot.catalogue import WORKBOOK, load_catalogue
from tourism_chatbot.chatbot.explanations import explain_with_status, explanation_interest
from tourism_chatbot.chatbot.destinations import suggest_destinations
from tourism_chatbot.chatbot.llm_client import LocalGenerator
from tourism_chatbot.chatbot.engine import (
    RESET_REQUEST, TripRequest, WEEKDAYS, interpret_request, optional_follow_up,
)
from tourism_chatbot.chatbot.scope import validate_scope
from tourism_chatbot.chatbot.trip_summary import (
    ADMISSION_FOLLOWUP, SCHEDULE_REFERENCE, SUMMARY_REQUEST, latest_attractions, summarize_admission, summarize_trip,
)
from tourism_chatbot.recommendation.itinerary import ESTIMATE_NOTE, scheduled_lunch, visit_window
from tourism_chatbot.recommendation.encoder_selection import (
    DEFAULT_ATTRACTION_ENCODER, EXPANDED_CHECKPOINT, EXPANDED_ENCODER, EXPANDED_FILES_SHA256,
    AttractionEncoderRanker, load_expanded_index,
)
from tourism_chatbot.recommendation.semantic import SemanticRanker
from tourism_chatbot.recommendation.trip import (
    MIXED_STAY_PRICE, admission, recommend_trip, shared_pass, shared_ticket_notes,
)


logger = logging.getLogger(__name__)
STAY_NOTE = (
    "Prices are estimates, and availability can change. Check the property's official website or "
    "a booking site for rates and availability on your travel dates."
)
FOOD_NOTE = (
    "Price ranges are estimates from our team. Check the venue's current menu or ask the venue "
    "directly for exact prices."
)
PRICE_UNITS = {"per_room": "per room", "per_bed": "per bed", "per_dish": "per dish", "per_person": "per person"}
BUDGET_LABELS = {
    "confirmed": "Listed prices within budget",
    "possible": "Some listed prices may fit your budget",
    "conditional": "Per-dish prices · meal total unverified",
}
EXAMPLES = (
    ("Attractions", "What are the must-visit places in Phnom Penh?"),
    ("Plan a trip", "Plan a two-day temple trip in Siem Reap."),
    ("Accommodation", "Find peaceful riverside accommodation in Kampot."),
    ("Local food", "Where can I enjoy fresh seafood in Kep?"),
)
HELP_QUESTIONS = {
    "Attractions": "Which waterfalls can I visit in Koh Kong?",
    "Accommodation": "Find a riverside hotel in Kampot under $80 per room.",
    "Food": "Find a vegan lunch in Kampot.",
    "Trip Planning": "Plan an itinerary in Phnom Penh on Monday from 09:00 to 13:00.",
    "Place Information": "When does the National Museum of Cambodia close?",
    "Follow-up Questions": "Summarize my trip.",
}
CHAT_INPUT_KEY = "tourism_chat_input"
DISCLAIMER = "Recommendations are based on our tourism dataset. Prices, opening hours, and availability may change."
ATTRACTION_ENCODER_LABELS = {
    DEFAULT_ATTRACTION_ENCODER: "Original pretrained SBERT (Default)",
    EXPANDED_ENCODER: "Expanded fine-tuned SBERT (345 triplets)",
}


@st.cache_resource(show_spinner=False)
def read_catalogue(workbook_path, modified_ns):
    return load_catalogue(workbook_path)


def configured_attraction_encoder():
    mode = os.environ.get("EXPLORE_CAMBODIA_ATTRACTION_ENCODER", "").strip().casefold()
    return mode if mode in ATTRACTION_ENCODER_LABELS else DEFAULT_ATTRACTION_ENCODER


@st.cache_resource(show_spinner=False, max_entries=1)
def _load_original_index(workbook_path, modified_ns):
    return SemanticRanker(read_catalogue(workbook_path, modified_ns))


@st.cache_resource(show_spinner=False, max_entries=1)
def _load_expanded_index(workbook_path, modified_ns, expanded_path, checkpoint_version):
    # The version participates in the cache key so a restored checkpoint can be retried.
    return load_expanded_index(read_catalogue(workbook_path, modified_ns), expanded_path)


def checkpoint_version(path):
    version = []
    for filename in EXPANDED_FILES_SHA256:
        try:
            stat = (path / filename).stat()
        except OSError:
            version.append(None)
        else:
            version.append((stat.st_size, stat.st_mtime_ns))
    return tuple(version)


def load_ranker(workbook_path, modified_ns):
    original = _load_original_index(workbook_path, modified_ns)
    mode = st.session_state.get("attraction_encoder", configured_attraction_encoder())
    if mode != EXPANDED_ENCODER:
        return original
    checkpoint = os.environ.get("EXPLORE_CAMBODIA_EXPANDED_ENCODER_PATH")
    try:
        path = Path(checkpoint).expanduser().resolve() if checkpoint else EXPANDED_CHECKPOINT
        version = checkpoint_version(path)
    except (OSError, RuntimeError, ValueError) as error:
        logger.warning("Invalid expanded checkpoint path. Using the original encoder: %s", error)
        return original
    expanded = _load_expanded_index(workbook_path, modified_ns, path, version)
    return AttractionEncoderRanker(original, expanded) if expanded is not None else original


@st.cache_resource(show_spinner=False)
def load_generator():
    return LocalGenerator(os.environ.get("EXPLORE_CAMBODIA_QWEN_DEVICE", "auto"))


def reset_pilot():
    st.session_state.pilot_request = TripRequest()
    st.session_state.pilot_messages = []
    st.session_state.pop("example_prompt", None)
    st.session_state.clear_chat_draft = True


def select_attraction_encoder():
    reset_pilot()
    st.session_state.pop("active_attraction_encoder", None)
    st.session_state.encoder_switch_pending = True


def activate_ranker(workbook_path, modified_ns):
    ranker = load_ranker(workbook_path, modified_ns)
    active = getattr(ranker, "attraction_encoder", DEFAULT_ATTRACTION_ENCODER)
    previous = st.session_state.get("active_attraction_encoder")
    if previous is not None and previous != active:
        reset_pilot()
        st.session_state.encoder_reset_notice = True
    st.session_state.active_attraction_encoder = active
    return ranker


def queue_example(prompt):
    st.session_state.example_prompt = prompt


def draft_example(question):
    st.session_state[CHAT_INPUT_KEY] = question


def display_text(text):
    """Use traveller-facing terminology while leaving the chatbot reply data intact."""
    text = re.sub(r"\bworkbook-listed\b", "dataset-listed", text, flags=re.I)
    return re.sub(
        r"\b(?:tourism )?workbook\b",
        lambda match: "Tourism dataset" if match[0][0].isupper() else "tourism dataset",
        text, flags=re.I,
    )


def render_links(record, website=None, source=None, *, booking_links=False):
    links = []
    if record.map_url:
        links.append(("Open in Maps", record.map_url))
    if source and source != website:
        links.append(("View source", source))
    if website:
        domain = urlsplit(website).hostname or ""
        providers = ("booking.com", "agoda.com", "expedia.com", "hotels.com", "trip.com", "hostelworld.com")
        is_booking = any(domain == provider or domain.endswith("." + provider) for provider in providers)
        label = "Booking site" if booking_links and is_booking else "Website"
        links.append((label, website))
    if links:
        with st.container(horizontal=True, gap="small"):
            for label, url in links:
                st.link_button(label, url)


def display_fact(label, value):
    text = f"**{literal_dollars(label)}**"
    if value:
        text += f" · {literal_dollars(value)}"
    st.markdown(text)


def display_hours(record):
    hours = " · ".join(filter(None, (record.open_days, record.opening_hours)))
    if hours:
        display_fact("Listed hours", hours)


def price_text(minimum, maximum, unit):
    if minimum is None and maximum is None:
        return "Price estimate unavailable"
    if minimum is None:
        return f"Up to ${maximum:g} {unit}".strip()
    if maximum is None:
        return f"From ${minimum:g} {unit}".strip()
    return (f"${minimum:g} {unit}" if minimum == maximum else f"${minimum:g}–${maximum:g} {unit}").strip()


def literal_dollars(text):
    """Escape USD signs in text rendered as Streamlit Markdown."""
    return text.replace("$", r"\$")


def clock_time(minutes):
    if minutes > 1440:
        return f"{(minutes // 60) % 24:02d}:{minutes % 60:02d} next day"
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def display_budget_status(record, statuses):
    if label := BUDGET_LABELS.get(statuses.get(record)):
        st.markdown(f"**{label}**")


def render_follow_up(question):
    st.html(f"""
        <section style="padding: 1rem 1.25rem; border-radius: 0.75rem;
            background: color-mix(in srgb, currentColor 7%, transparent);
            border: 1px solid color-mix(in srgb, currentColor 23%, transparent);">
            <h3 style="margin: 0; padding: 0; font-size: 1rem;">Personalize your trip</h3>
            <p style="margin: 0.35rem 0; font-size: 1.125rem; line-height: 1.45; font-weight: 650;">
                {escape(question)}
            </p>
            <p style="margin: 0;">Reply if you’d like to refine these suggestions.</p>
        </section>
    """)


def render_attractions(places, visitor, evidence=None, visit=None):
    for place in places:
        with st.container(border=True):
            st.subheader(place.name)
            if visit:
                display_fact("Suggested visit", f"{clock_time(visit.start)}–{clock_time(visit.end)}")
                if visit.transfer_minutes:
                    display_fact("Estimated transfer buffer", f"{visit.transfer_minutes} minutes from the previous stop")
            st.write(" · ".join(filter(None, (place.category, place.sub_category, place.area or place.destination))))
            detail = (evidence or {}).get(place, "")
            if detail.casefold() in {place.category.casefold(), place.sub_category.casefold()}:
                detail = ""
            st.write(literal_dollars(detail or place.description))
            if visit:
                display_fact("Estimated visit", f"{visit.end - visit.start} minutes")
            elif place.estimated_visit_minutes:
                display_fact("Estimated visit", f"{place.estimated_visit_minutes} minutes")
            display_hours(place)
            pass_name = shared_pass(place)
            with st.container(horizontal=True, gap="medium"):
                for category, label in (("local", "Cambodian visitors"), ("foreign", "International visitors")):
                    if visitor and category != visitor:
                        continue
                    amount = admission(place, category)
                    includes_pass = category == "foreign" and pass_name
                    standalone = includes_pass and "standalone" in place.extra_fee_note.casefold() and amount is not None
                    if standalone:
                        value = f"${amount:g} standalone ticket"
                    elif includes_pass:
                        value = "Shared ticket"
                    elif amount is None:
                        value = "Admission price unknown"
                    else:
                        value = "Free admission" if amount == 0 else f"${amount:g} admission"
                    with st.container(width=200, gap="xxsmall"):
                        st.write(label)
                        st.markdown(f"**{literal_dollars(value)}**")
                        if standalone:
                            st.write(f"Also included in {pass_name}")
            conditions = place.ticket_conditions
            if pass_name == "Angkor Pass":
                conditions = re.sub(r"^Covered by Angkor Pass.*?\.\s+(?=[A-Z])", "", conditions, count=1)
            elif pass_name:
                conditions = ""
            notes = [conditions]
            if not pass_name and place.extra_fee_note.casefold() != "none / included":
                notes.append(place.extra_fee_note)
            if any(notes):
                with st.container(border=True, gap="xxsmall"):
                    st.markdown("**Before you visit**")
                    st.markdown("\n\n".join(literal_dollars(note) for note in notes if note))
            render_links(place, source=place.source_url)


def render_accommodations(stays, evidence, statuses, requested_unit="", budget_units=None, estimates=None):
    st.markdown("**Places to stay**")
    for stay in stays:
        with st.container(border=True):
            st.subheader(stay.name)
            labels = [stay.kind, stay.area, stay.price_tier]
            if stay.star_class:
                labels.append(f"{stay.star_class}-star")
            st.write(" · ".join(filter(None, labels)))
            if detail := evidence.get(stay) or stay.environment:
                if detail not in (stay.entry_room_type, stay.top_room_type):
                    st.write(literal_dollars(detail))
            unit = (budget_units or {}).get(stay, requested_unit)
            if stay.price_unit == MIXED_STAY_PRICE:
                if unit != "room" and stay.min_price_usd is not None:
                    price = f"Dorm beds from ${stay.min_price_usd:g} per bed"
                    display_fact(price, stay.entry_room_type)
                if unit != "bed" and stay.max_price_usd is not None:
                    price = f"Private rooms up to ${stay.max_price_usd:g} per room"
                    display_fact(price, stay.top_room_type)
                if stay.min_price_usd is None and stay.max_price_usd is None:
                    st.markdown("**Price estimate unavailable**")
            else:
                price = price_text(
                    stay.min_price_usd, stay.max_price_usd, PRICE_UNITS.get(stay.price_unit, ""),
                )
                st.markdown(f"**{literal_dollars(price)}**")
                rooms = " · ".join(dict.fromkeys(filter(None, (stay.entry_room_type, stay.top_room_type))))
                if rooms:
                    display_fact("Listed room options", rooms)
            display_budget_status(stay, statuses)
            if estimate := (estimates or {}).get(stay):
                display_fact("Estimated stay cost", estimate)
            if stay.max_guests:
                display_fact("Maximum listed room capacity", f"{stay.max_guests} guests")
            render_links(stay, website=stay.website_url, booking_links=True)
    st.info(STAY_NOTE)


def render_food(places, evidence, statuses, heading="Food places"):
    st.markdown(f"**{heading}**")
    for place in places:
        with st.container(border=True):
            st.subheader(place.name)
            detail = evidence.get(place)
            if detail and detail not in (place.cuisine, place.meals):
                st.write(literal_dollars(detail))
            st.write(" · ".join(filter(None, (place.kind, place.area or place.destination, place.cuisine))))
            price = price_text(
                place.min_price_usd, place.max_price_usd, PRICE_UNITS.get(place.price_unit, ""),
            )
            display_fact(price, place.price_level)
            display_budget_status(place, statuses)
            display_hours(place)
            if place.vegan_friendly and not (detail and "Vegan options listed." in detail):
                st.write("Vegan options listed")
            if place.meals and not (detail and "Listed meal options include" in detail):
                display_fact("Meals", place.meals)
            render_links(place, website=place.website_url, source=place.source_url)


def generate_locally(*args, **kwargs):
    try:
        return load_generator().generate(*args, **kwargs)
    except (ImportError, OSError, RuntimeError, ValueError):
        logger.exception("Could not run the local Qwen model")
        raise


def process_message(message, use_generation):
    request = st.session_state.pilot_request
    if SUMMARY_REQUEST.fullmatch(message.strip()):
        return {"role": "assistant", "content": summarize_trip(request, st.session_state.pilot_messages)}
    if ADMISSION_FOLLOWUP.fullmatch(message.strip()) and "attractions" in request.sections:
        previous = latest_attractions(request, st.session_state.pilot_messages)
        return {"role": "assistant", "content": summarize_admission(request, previous, message)}
    try:
        modified_ns = WORKBOOK.stat().st_mtime_ns
        catalogue = read_catalogue(WORKBOOK, modified_ns)
    except (BadZipFile, OSError, ValueError):
        logger.exception("Could not read the workbook")
        return {"role": "assistant", "content": "I couldn’t read the tourism dataset. Check the setup in the README."}
    scope = validate_scope(request, message, catalogue)
    if scope.answer:
        return {"role": "assistant", "content": "\n".join(filter(None, (scope.answer, scope.notice))), "links": scope.links}
    if scope.discovery:
        try:
            answer = suggest_destinations(scope.discovery, catalogue, activate_ranker(WORKBOOK, modified_ns))
        except (ImportError, OSError, RuntimeError, ValueError):
            logger.exception("Could not rank destinations")
            answer = "I couldn’t compare destinations right now. Try choosing one from the workbook: " + ", ".join(catalogue.destinations) + "."
        return {"role": "assistant", "content": answer}
    generate = generate_locally if use_generation else None
    previous_attractions = ()
    parser_message = scope.message
    if "attractions" in request.sections and SCHEDULE_REFERENCE.search(parser_message):
        previous = latest_attractions(request, st.session_state.pilot_messages)
        if previous:
            previous_attractions = tuple(previous.attractions)
            parser_message = SCHEDULE_REFERENCE.sub(r"Plan\1 attractions", parser_message, count=1)
    previous_destination = request.destination
    if clarification := interpret_request(request, parser_message, catalogue.destinations, generate):
        return {"role": "assistant", "content": "\n".join(filter(None, (clarification, scope.notice))), "links": scope.links}
    try:
        options = {"previous_attractions": previous_attractions} if previous_attractions and request.destination == previous_destination else {}
        results = recommend_trip(catalogue, activate_ranker(WORKBOOK, modified_ns), request, **options)
    except (ImportError, OSError, RuntimeError, ValueError):
        logger.exception("Could not load the Sentence-BERT model or rank results")
        return {"role": "assistant", "content": "I couldn’t load the ranking model. Check the setup in the README and try again."}

    count = len(results.attractions) + len(results.accommodations) + len(results.food)
    noun = "suggestion" if count == 1 else "suggestions"
    content = f"I found {count} {noun} for {request.destination}." if count else f"No matches in {request.destination}."
    if results.food_alternatives:
        conditional = len(results.food_alternatives)
        notice = f"I found {conditional} conditional food {'alternative' if conditional == 1 else 'alternatives'} for {request.destination}."
        content = f"{content}\n{notice}" if count else notice
    if any(place.min_price_usd is not None or place.max_price_usd is not None or place.price_level
           for place in (*results.food, *results.food_alternatives)):
        content += f"\n{FOOD_NOTE}"
    if scope.notice:
        content += "\n" + scope.notice
    attraction_search = request.searches.get("attractions")
    if "attractions" in request.sections and attraction_search and attraction_search.budget is not None:
        budget_scope = "total per visitor" if request.admission_total else "per visitor, per attraction"
        bound = "under" if attraction_search.strict_budget else "up to"
        content += f"\nAdmission limit · {bound} ${attraction_search.budget:g} {budget_scope}."
    for visitor, total in results.admission_totals.items():
        label = "Cambodian" if visitor == "local" else "international"
        if visitor in results.same_day_admission:
            same_day = results.same_day_admission[visitor]
            estimate = "unavailable" if same_day is None else f"${same_day:g}"
            content += f"\nAdmission for one {label} visitor on an eligible same-day visit · {estimate}."
            if attraction_search and attraction_search.budget is not None and request.admission_total:
                content += "\nWithout visit days, the budget check uses individual listed prices."
            continue
        value = "unavailable because of missing ticket information" if total is None else f"${total:g}"
        visit_basis = " on an eligible same-day visit" if results.plan is None and request.same_day_visits else ""
        content += f"\nEstimated admission for one {label} visitor{visit_basis} · {value}."
        if total is not None and request.travellers and request.travellers > 1 and not request.children:
            content += f"\nEstimated admission for {request.travellers} {label} visitors{visit_basis} · ${total * request.travellers:g}."
    if results.admission_totals:
        content += "\nAllow separately for transport, food, stays, and optional fees."
    for category in results.empty:
        content += f"\nI couldn’t find {category} that matched your request."
    stay_search = request.searches.get("accommodations")
    if stay_search and "accommodations" in request.sections:
        guests = stay_search.guests or request.travellers
        details = [f"{guests} guests" if guests else "", f"{request.nights} nights" if request.nights is not None else ""]
        if stay_search.budget is not None:
            bound = "under" if stay_search.strict_budget else "up to"
            total = stay_search.stay_budget_basis == "stay"
            unit = (f" per {stay_search.price_unit}" if stay_search.price_unit and
                    (not total or stay_search.stay_budget_per_unit) else " for the listed room or beds" if total else "")
            basis = " for the stay" if total else " per night"
            details.append(f"{bound} ${stay_search.budget:g}{unit}{basis}")
        if any(details):
            content += "\nAccommodation search · " + " · ".join(filter(None, details)) + "."
    if results.accommodations and stay_search and stay_search.nightly_budget:
        content += "\nI compared your nightly cap with the listed bed or room prices shown below. Confirm the nightly rate and availability."
    evidence = {}
    for category, records in (
        ("attractions", results.attractions), ("accommodations", results.accommodations),
        ("food", results.food or results.food_alternatives),
    ):
        for index, record in enumerate(records):
            explanation = explain_with_status(
                generate if index == 0 else None, explanation_interest(request, category), record,
            )
            if explanation.text:
                evidence[record] = explanation.text.split(" · ", 1)[1]
    start, end = visit_window(request)
    window = f"{clock_time(start)}–{clock_time(end)}"
    result_sections = tuple(
        section for section in request.sections
        if getattr(results, section) or (section == "food" and results.food_alternatives)
    )
    return {
        "role": "assistant", "content": content, "results": results,
        "destination": request.destination, "trip_revision": request.trip_revision,
        "sections": request.sections, "travellers": request.travellers,
        "searches": request.searches.copy(),
        "visitor": request.visitor, "evidence": evidence,
        "weekday": request.weekday, "window": window,
        "lunches": [scheduled_lunch(request, visits) for visits in results.plan or ()],
        "stay_price_unit": stay_search.price_unit if stay_search else "",
        "follow_up": optional_follow_up(request, result_sections),
        "links": scope.links,
    }


def render_message_results(message):
    if links := message.get("links"):
        with st.container(horizontal=True, gap="small"):
            for label, url in links:
                st.link_button(label, url)
    results = message.get("results")
    if results is None:
        return
    evidence = message.get("evidence", {})
    if results.trip_budget_note:
        st.warning(literal_dollars(display_text(results.trip_budget_note)))
    if results.notes:
        st.info("\n\n".join(literal_dollars(display_text(note)) for note in results.notes))
    if results.attractions:
        st.markdown("**Attractions**")
        for note in shared_ticket_notes(results.attractions, message["visitor"]):
            st.info(literal_dollars(note))
        if results.plan is None:
            render_attractions(results.attractions, message["visitor"], evidence)
        else:
            display_fact("Daily visit window", message["window"])
            st.info(
                "Transfer buffers are planning estimates based on straight-line distance. "
                "Check road travel times before leaving."
            )
            st.write(ESTIMATE_NOTE)
            if message["weekday"] is None:
                st.write("No weekday given. These stops have daily hours listed.")
            for day, visits in enumerate(results.plan):
                weekday = "" if message["weekday"] is None else (
                    " · " + WEEKDAYS[(message["weekday"] + day) % 7].capitalize()
                )
                st.markdown(f"**Day {day + 1}{weekday}**")
                lunch = message["lunches"][day]
                for visit in visits:
                    if lunch and visit.start >= lunch[1]:
                        display_fact("Suggested lunch and rest", f"{clock_time(lunch[0])}–{clock_time(lunch[1])}")
                        lunch = None
                    render_attractions([visit.place], message["visitor"], evidence, visit)
                if lunch:
                    display_fact("Suggested lunch and rest", f"{clock_time(lunch[0])}–{clock_time(lunch[1])}")
                if not visits:
                    st.write("Open day.")
    if results.accommodations:
        render_accommodations(
            results.accommodations, evidence, results.budget_statuses.get("accommodations", {}),
            message.get("stay_price_unit", ""),
            getattr(results, "stay_budget_units", {}),
            getattr(results, "stay_estimates", {}),
        )
    if results.food:
        render_food(results.food, evidence, results.budget_statuses.get("food", {}))
    if results.food_alternatives:
        render_food(
            results.food_alternatives, evidence, dict.fromkeys(results.food_alternatives, "conditional"),
            heading="Conditional food alternatives · listed per dish",
        )
    if message.get("follow_up"):
        render_follow_up(message["follow_up"])


def render_sidebar():
    with st.sidebar, st.container(key="explore-sidebar"):
        st.header("Explore Cambodia")
        st.button("New conversation", icon=":material/add:", width="stretch", on_click=reset_pilot)
        st.divider()
        st.markdown("**Explore your way**")
        st.markdown("- Attractions and landmarks\n- Places to stay\n- Local food and dining\n- Personalized itineraries")
        st.divider()
        st.markdown("**Destination coverage**")
        coverage = st.container()
        st.divider()
        with st.expander("Advanced Settings"):
            use_generation = st.checkbox(
                "Use local Qwen for interpretation and top explanations", value=True, key="use_local_qwen",
            )
            choice = st.selectbox(
                "Attraction encoder", tuple(ATTRACTION_ENCODER_LABELS),
                index=tuple(ATTRACTION_ENCODER_LABELS).index(configured_attraction_encoder()),
                format_func=ATTRACTION_ENCODER_LABELS.__getitem__, key="attraction_encoder",
                on_change=select_attraction_encoder,
            )
            status = st.empty()
            status.caption("The attraction encoder loads on the first recommendation.")
            st.caption("The pretrained local models may download on first use. Settings stay in this browser session.")
    return use_generation, choice, coverage, status


def render_destination_coverage(coverage, help_coverage=None):
    try:
        destinations = read_catalogue(WORKBOOK, WORKBOOK.stat().st_mtime_ns).destinations
    except (BadZipFile, OSError, ValueError):
        coverage.caption("The destination list is currently unavailable.")
        if help_coverage is not None:
            help_coverage.caption("The destination list is currently unavailable.")
        return
    with coverage:
        st.write(f"{len(destinations)} tourism destinations")
        with st.expander("View supported destinations"):
            st.markdown("\n".join(f"- {destination}" for destination in destinations))
    if help_coverage is not None:
        help_coverage.caption(f"{len(destinations)} supported destinations · {', '.join(destinations)}.")


def refresh_attraction_encoder():
    try:
        activate_ranker(WORKBOOK, WORKBOOK.stat().st_mtime_ns)
    except (ImportError, OSError, RuntimeError, ValueError):
        logger.exception("Could not initialize the attraction encoder")
        st.session_state.pop("active_attraction_encoder", None)
        return False
    return True


def render_encoder_status(status, selected, reset_notice, encoder_ready):
    with status.container():
        if not encoder_ready:
            st.warning("The attraction encoder could not load. Check the dataset and model setup in the README.")
        elif active := st.session_state.get("active_attraction_encoder"):
            st.caption(f"Active attraction encoder: {ATTRACTION_ENCODER_LABELS[active]}")
            if selected != active:
                st.warning("The expanded checkpoint could not load. Attractions are using the original encoder.")
        else:
            st.caption("The attraction encoder loads on the first recommendation.")
        if reset_notice:
            st.info("A new conversation has started. Previous trip preferences were cleared.")


def render_welcome():
    st.html("""
        <section class="explore-intro">
            <h1>Explore Cambodia</h1>
            <p class="explore-tagline">Your journey, your interests, your way.</p>
            <p>Discover attractions, local food, places to stay, and personalized itineraries across Cambodia.</p>
        </section>
    """)
    with st.container(key="welcome-cards"):
        for title, question in EXAMPLES:
            st.button(
                f"**{title}**\n\n{question}", key=f"example_{title.lower().replace(' ', '_')}",
                width="stretch", on_click=queue_example, args=(question,),
            )
    with st.expander("What can I ask?", key="question_help"):
        category = st.selectbox("Question category", tuple(HELP_QUESTIONS), key="help_category")
        if category == "Follow-up Questions":
            st.caption("Try this after getting recommendations or an itinerary.")
        question = HELP_QUESTIONS[category]
        st.button(
            literal_dollars(question), key="help_draft_question", width="stretch",
            on_click=draft_example, args=(question,), help="Put this question in the chat input.",
        )
        st.caption("Select the question to fill the chat input. Edit it before sending.")
        st.caption(
            "Budgets in USD · Total stay covers all nights. Per room per night covers one room for one night. "
            "For dorms, use per bed per night. For food, use per person for a meal or per dish for one item."
        )
        help_coverage = st.empty()
        st.caption("Listed prices are estimates. Live prices, availability and complete trip costs are unverified.")
        return help_coverage


def render_chat():
    if "pilot_messages" not in st.session_state:
        reset_pilot()
    st.html(Path(__file__).with_name("welcome.css"))
    use_generation, selected, coverage, status = render_sidebar()
    switched = st.session_state.pop("encoder_switch_pending", False)
    encoder_ready = True
    if selected == EXPANDED_ENCODER and "active_attraction_encoder" in st.session_state:
        # A restored or replaced checkpoint can change the active encoder mid-session.
        encoder_ready = refresh_attraction_encoder()
    if st.session_state.pop("clear_chat_draft", False):
        st.session_state[CHAT_INPUT_KEY] = ""
    with st.bottom:
        prompt = st.chat_input("Ask me about your trip to Cambodia...", key=CHAT_INPUT_KEY, max_chars=500)
        with st.container(key="chat-disclaimer", gap=None):
            st.caption(DISCLAIMER)

    example = st.session_state.pop("example_prompt", None)
    prompt = prompt or example
    if prompt and RESET_REQUEST.fullmatch(prompt.strip()):
        reset_pilot()
        prompt = None

    help_coverage = None
    if st.session_state.pilot_messages or prompt:
        render_conversation(prompt, use_generation)
    else:
        help_coverage = render_welcome()
    render_destination_coverage(coverage, help_coverage)
    if switched:
        status.caption("Loading the selected attraction encoder…")
        encoder_ready = refresh_attraction_encoder()
    reset_notice = st.session_state.pop("encoder_reset_notice", False)
    render_encoder_status(status, selected, switched or reset_notice, encoder_ready)


def render_conversation(prompt, use_generation):
    st.title("Explore Cambodia")
    for message in st.session_state.pilot_messages:
        with st.chat_message(message["role"]):
            text = display_text(message["content"]) if message["role"] == "assistant" else message["content"]
            st.text(text)
            render_message_results(message)

    if prompt:
        with st.chat_message("user"):
            st.text(prompt)
        with st.chat_message("assistant"):
            content = st.empty()
            content.caption("Looking through the tourism dataset…")
            reveal_new_reply()
            response = process_message(prompt, use_generation)
            content.text(display_text(response["content"]))
            render_message_results(response)
        st.session_state.pilot_messages.extend(({"role": "user", "content": prompt}, response))
