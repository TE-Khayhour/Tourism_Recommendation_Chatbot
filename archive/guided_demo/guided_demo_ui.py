"""Legacy Guided demo UI used by its original regression tests."""

from pathlib import Path
import sys

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))

from components import reveal_new_reply
from tourism_chatbot.chatbot.conversation import welcome
from tourism_chatbot.chatbot.preferences import FIELDS, next_missing
from tourism_chatbot.schemas import RecommendationResult, UserPreferences
from tourism_chatbot.service import handle_message, recommend_demo

def render_recommendations(result: RecommendationResult) -> None:
    if result.is_demo:
        st.warning("Fictional development data — these places and prices are invented. Results respond to your preferences but are not real travel advice.")
    if result.message:
        st.info(result.message)
    for item in result.recommendations[:3]:
        with st.container(border=True):
            st.subheader(item.name)
            st.caption(item.destination)
            if item.admission_cost is None or item.currency is None:
                cost = "Unknown — verify before visiting"
            elif item.admission_cost == 0:
                cost = f"Free admission ({item.currency})"
            else:
                cost = f"{item.admission_cost:,.2f} {item.currency} per person"
            st.write(f"**Admission:** {cost}")
            st.write(f"**Ticket category:** {item.ticket_category or 'Unknown'}")
            duration = f"{item.estimated_visit_minutes} minutes (estimate)" if item.estimated_visit_minutes is not None else "Unknown"
            st.write(f"**Visit duration:** {duration}")
            if item.admission_note:
                st.caption(item.admission_note)
            st.write(item.explanation)
            if item.matched_interests:
                st.write("**Matching interests:** " + ", ".join(item.matched_interests))
            # Only allow web links; the catalogue loader will verify sources later.
            if item.source_url and item.source_url.startswith(("https://", "http://")):
                st.link_button("View source", item.source_url)


st.set_page_config(page_title="Explore Cambodia", page_icon="🌿", layout="centered")

def reset_chat():
    st.session_state.preferences = UserPreferences()
    st.session_state.messages = [{"role": "assistant", "content": welcome()}]


if "preferences" not in st.session_state:
    reset_chat()

with st.sidebar:
    st.title("🌿 Explore Cambodia")
    st.caption("Your next discovery starts with a conversation.")
    st.button("Start a new conversation", on_click=reset_chat, use_container_width=True)
    st.divider()
    st.subheader("How to try it")
    st.write("Answer one question at a time using the suggested choices.")
    st.code("Siem Reap\nhistory, culture\n20\n2 hours", language=None)
    st.caption("Send each line as a separate message.")
    st.write("To change an answer, type `edit destination`, `edit interests`, `edit budget`, or `edit time`.")
    st.caption("This guided prototype runs locally without an API key. Preferences stay in the current browser session.")

st.title("Where will curiosity take you?")
st.write("Tell us what you enjoy, and build your Cambodia travel preferences.")
st.info("Development demo · Results use fictional attractions and category matching.")

with st.bottom:
    message = st.chat_input("Type your answer here…", max_chars=500)

if message:
    st.session_state.messages.append({"role": "user", "content": message})
    response = handle_message(st.session_state.preferences, message)
    st.session_state.messages.append({"role": "assistant", "content": response})

preferences = st.session_state.preferences
completed = sum(getattr(preferences, name) is not None and getattr(preferences, name) != [] for name in FIELDS)
st.progress(completed / len(FIELDS), text=f"{completed} of 4 preferences collected")

for index, entry in enumerate(st.session_state.messages):
    with st.chat_message(entry["role"]):
        st.write(entry["content"])
        if message and index == len(st.session_state.messages) - 1:
            reveal_new_reply()

if next_missing(preferences) is None:
    with st.container(border=True):
        st.subheader("Your trip preferences")
        st.write(f"**Destination:** {preferences.destination}")
        st.write(f"**Interests:** {', '.join(preferences.interests)}")
        left, right = st.columns(2)
        left.metric("Admission budget / person", f"${preferences.admission_budget_usd:,.2f}")
        right.metric("Available visit time", f"{preferences.available_time_minutes} min")
        st.caption("Budget covers admission to an individual attraction. Time covers the visit, excluding travel.")

    st.divider()
    st.subheader("Demo recommendations for you")
    render_recommendations(recommend_demo(preferences))
