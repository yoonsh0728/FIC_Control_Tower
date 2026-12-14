"""Data Management (데이터 관리) — data import, DEMO sample data and backup in one place (moved from the sidebar).

Display only: the same import, demo and backup functions as before.
"""
import streamlit as st

from components import import_view
from components.sidebar import data_backup_panel, demo_panel, page_header, section, setup_page
from database import db

setup_page("Data Management")
page_header("Data Management", "실제 데이터 가져오기, 샘플(DEMO) 데이터, 백업·복원을 관리합니다", ko="데이터 관리")
backend = "PostgreSQL" if db.backend() == "postgresql" else "SQLite"
t_imp, t_demo, t_bk = st.tabs(["Data Import (실제 데이터 가져오기)", "Demo Data (샘플 데이터)", "Backup (백업·복원)"])
with t_imp:
    import_view.render("dm_imp")
with t_demo:
    section("Demo Data", "가상값 · 사용자 데이터와 분리 저장")
    demo_panel()
with t_bk:
    section("Backup", f"저장소 {backend}")
    data_backup_panel()
