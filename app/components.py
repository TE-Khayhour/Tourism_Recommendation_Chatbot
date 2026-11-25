"""Presentation of recommendation results; no ranking logic lives here."""

import streamlit as st

def reveal_new_reply() -> None:
    """Show the response to a new submission without tracking later scrolling."""
    st.html(
        """
        <script>
        (() => {
            const reply = document.currentScript?.closest('[data-testid="stChatMessage"]');
            if (reply) {
                requestAnimationFrame(() => reply.scrollIntoView({block: "start", behavior: "instant"}));
            }
        })();
        </script>
        """,
        unsafe_allow_javascript=True,
    )
