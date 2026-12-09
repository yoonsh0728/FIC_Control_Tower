import streamlit as st

from components.icons import icon
from components.terms import kpi_label


def fmt_money(v, digits=0) -> str:
    if v is None or v != v:
        return "—"
    return f"{v:,.{digits}f}"


def kpi_cards(items: list[dict], cols: int | None = None):
    """Card KPIs. item: label, value, unit?, sub?, sub_tone('up'|'down')?, icon?, icon_tone('dark'|'red'|'green')?, tone?"""
    n = cols or len(items)
    html = ""
    for it in items:
        ic = f'<div class="ic {it.get("icon_tone", "")}">{icon(it["icon"], 22)}</div>' if it.get("icon") else ""
        unit = f'<small>{it["unit"]}</small>' if it.get("unit") else ""
        lab, hp = kpi_label(it["label"])
        tip = f' <span class="tip" title="{hp}">ⓘ</span>' if hp else ""
        ttl = f' title="{hp}"' if hp else ""
        html += (f'<div class="kc {it.get("tone") or ""}"{ttl}>{ic}<div class="body"><div class="l">{lab}{tip}</div>'
                 f'<div class="v">{it["value"]}{unit}</div><div class="s {it.get("sub_tone", "")}">{it.get("sub", "")}</div></div></div>')
    st.markdown(f'<div class="kcards" style="grid-template-columns:repeat({n},minmax(0,1fr))">{html}</div>', unsafe_allow_html=True)


def kpi_row(items: list[dict]):
    """Backwards-compatible KPI strip used by module pages — same card system, no icons."""
    for it in items:
        if it.get("tone") == "good":
            it["tone"] = None
    kpi_cards(items)
