import streamlit as st

MONEY_COLS = ["CAPEX", "승인예산", "예상준공", "예산편차", "연면적(m²)", "전력", "LNG", "용수"]


def numfmt(extra: dict | None = None) -> dict:
    cfg = {c: st.column_config.NumberColumn(format="localized") for c in MONEY_COLS}
    cfg.update(extra or {})
    return cfg
