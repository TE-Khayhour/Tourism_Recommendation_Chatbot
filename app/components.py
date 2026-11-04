"""Presentation of recommendation results; no ranking logic lives here."""

import streamlit as st

from tourism_chatbot.schemas import RecommendationResult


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
