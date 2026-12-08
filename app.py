"""FIC Control Tower — entry point.  Run:  streamlit run app.py

Each page in pages/ bootstraps itself (page config, DB init, sidebar) via
components.sidebar.setup_page(), so direct URL access behaves identically.
"""
import streamlit as st

from components.sidebar import setup_page

setup_page("Home")
st.switch_page("pages/01_dashboard.py")
