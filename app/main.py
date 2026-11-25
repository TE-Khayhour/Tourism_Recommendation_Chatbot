"""Run from the repository root: python -m streamlit run app/main.py."""

from pathlib import Path
import sys

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

st.set_page_config(page_title="Explore Cambodia", page_icon="🌿", layout="centered")

try:
    from chat_view import render_chat
except ImportError:
    st.error("Install the project requirements to use Explore Cambodia.")
else:
    render_chat()
