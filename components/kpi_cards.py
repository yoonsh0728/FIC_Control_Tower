import streamlit as st


def fmt_money(v, digits=0) -> str:
    if v is None or v != v:
        return "—"
    return f"{v:,.{digits}f}"


def kpi_row(items: list[dict]):
    """Single bordered KPI strip. items: {label, value, unit?, sub?, tone('good'|'bad'|None)}"""
    cells = "".join(
        f'<div class="kcell {it.get("tone") or ""}"><div class="l">{it["label"]}</div>'
        f'<div class="v">{it["value"]}{f"<small>{it["unit"]}</small>" if it.get("unit") else ""}</div>'
        f'<div class="s">{it.get("sub", "")}</div></div>' for it in items)
    st.markdown(f'<div class="kgrid" style="grid-template-columns:repeat({len(items)},minmax(0,1fr))">{cells}</div>',
                unsafe_allow_html=True)
