"""Run from the repository root: python -m streamlit run app/main.py."""

from pathlib import Path
import sys

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from components import render_recommendations
from tourism_chatbot.chatbot.conversation import welcome
from tourism_chatbot.chatbot.preferences import FIELDS, next_missing
from tourism_chatbot.schemas import UserPreferences
from tourism_chatbot.service import handle_message, recommend_demo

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
st.info("Development demo · Results use fictional attractions and category matching. Real data and trained models are not connected yet.")

if message := st.chat_input("Type your answer here…", max_chars=500):
    st.session_state.messages.append({"role": "user", "content": message})
    response = handle_message(st.session_state.preferences, message)
    st.session_state.messages.append({"role": "assistant", "content": response})

preferences = st.session_state.preferences
completed = sum(getattr(preferences, name) is not None and getattr(preferences, name) != [] for name in FIELDS)
st.progress(completed / len(FIELDS), text=f"{completed} of 4 preferences collected")

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.write(message["content"])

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
