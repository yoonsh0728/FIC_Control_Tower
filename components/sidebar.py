import streamlit as st

import config
from database import db, seed_data

CSS = f"""
<style>
html, body, .stMarkdown, .stApp p, .stApp label, .stApp input, .stApp textarea, .stApp button p {{
  font-feature-settings: "tnum" 1; letter-spacing: -0.005em; }}
#MainMenu, footer, [data-testid="stDecoration"] {{ display: none; }}
header[data-testid="stHeader"] {{ background: transparent; height: 0; }}
.block-container {{ padding: 2.2rem 2.4rem 3rem 2.4rem; max-width: 1480px; }}

/* sidebar */
[data-testid="stSidebar"] {{ border-right: 1px solid #22344F; }}
[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {{ padding-top: 1.2rem; }}
.brand {{ display:flex; align-items:center; gap:10px; padding: 0 0 18px 0; border-bottom:1px solid #22344F; margin-bottom: 14px; }}
.brand .mark {{ width:30px; height:30px; background:{config.ACCENT}; color:#fff; font-weight:700; font-size:12px;
  display:flex; align-items:center; justify-content:center; letter-spacing:.04em; }}
.brand .name {{ color:#fff; font-weight:600; font-size:14px; line-height:1.2; }}
.brand .bsub {{ color:#8494AB; font-size:11px; line-height:1.3; }}
.nav-label {{ color:#6E7F97; font-size:10.5px; font-weight:600; letter-spacing:.08em; text-transform:uppercase; margin: 6px 0 4px 2px; }}
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] {{ border-radius:2px; padding: 6px 10px; }}
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] p {{ font-size:13px; color:#C9D2DF; }}
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"]:hover {{ background:#17263D; }}
[data-testid="stSidebar"] a[aria-current="page"] {{ background:#1B2E4A !important; box-shadow: inset 2px 0 0 #6FA1E3; }}
[data-testid="stSidebar"] a[aria-current="page"] p {{ color:#fff !important; font-weight:600; }}
.side-foot {{ color:#6E7F97; font-size:11px; line-height:1.5; border-top:1px solid #22344F; padding-top:12px; margin-top:8px; }}

/* page header */
.ph {{ border-bottom:1px solid {config.RULE}; padding-bottom:14px; margin-bottom:18px; }}
.ph .eyebrow {{ color:{config.MUTED}; font-size:11px; font-weight:600; letter-spacing:.08em; text-transform:uppercase; }}
.ph h1 {{ font-size:24px; font-weight:700; color:{config.INK}; margin:4px 0 2px 0; padding:0; letter-spacing:-0.02em; }}
.ph .sub {{ color:{config.MUTED}; font-size:13px; }}
.ph .meta {{ float:right; text-align:right; color:{config.MUTED}; font-size:11.5px; line-height:1.6; }}

/* section heading */
.sh {{ font-size:13px; font-weight:600; color:{config.INK}; border-bottom:1px solid {config.RULE};
       padding:0 0 6px 0; margin: 22px 0 10px 0; display:flex; justify-content:space-between; }}
.sh span {{ color:{config.MUTED}; font-weight:400; font-size:12px; }}
h3, h4 {{ letter-spacing:-0.015em; }}

/* KPI strip: one bordered grid, hairline dividers */
.kgrid {{ display:grid; border:1px solid {config.RULE}; background:#fff; margin-bottom:10px; }}
.kcell {{ padding:12px 16px 12px 16px; border-right:1px solid {config.RULE}; min-width:0; }}
.kcell:last-child {{ border-right:none; }}
.kcell .l {{ color:{config.MUTED}; font-size:11.5px; font-weight:500; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
.kcell .v {{ color:{config.INK}; font-size:22px; font-weight:600; letter-spacing:-0.02em; margin-top:2px; font-variant-numeric: tabular-nums; }}
.kcell .v small {{ font-size:12px; color:{config.MUTED}; font-weight:500; margin-left:3px; }}
.kcell .s {{ color:#7A8594; font-size:11.5px; margin-top:1px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
.kcell.bad .v {{ color:{config.NEGATIVE}; }} .kcell.good .v {{ color:{config.POSITIVE}; }}

/* tags, notes */
.tag {{ display:inline-block; border:1px solid #C5CCD6; color:{config.MUTED}; font-size:10.5px; font-weight:600;
        letter-spacing:.06em; padding:1px 6px; vertical-align:middle; margin-left:6px; background:#fff; }}
.tag.demo {{ border-color:#D9C48A; color:#8A6A12; background:#FCF8EC; }}
.note {{ color:{config.MUTED}; font-size:12px; border-left:2px solid {config.RULE}; padding:2px 0 2px 10px; margin:6px 0; }}
.formula {{ background:{config.LIGHT}; border:1px solid {config.RULE}; padding:10px 14px; font-size:12.5px;
            font-family:'JetBrains Mono', Consolas, monospace; color:{config.INK}; line-height:1.7; }}
.field-l {{ color:{config.MUTED}; font-size:11.5px; font-weight:500; margin-bottom:2px; }}
.field-v {{ color:{config.INK}; font-size:13.5px; margin-bottom:12px; white-space:pre-wrap; }}

/* tabs */
.stTabs [data-baseweb="tab-list"] {{ gap: 22px; border-bottom:1px solid {config.RULE}; }}
.stTabs [data-baseweb="tab"] {{ padding: 8px 0; font-size:13px; font-weight:500; }}
.stTabs [data-baseweb="tab"] p {{ font-size:13px; }}
/* buttons & inputs */
.stButton button, .stFormSubmitButton button, .stDownloadButton button {{ border-radius:2px; font-weight:500; font-size:13px; padding: 4px 14px; }}
[data-testid="stExpander"] details {{ border-radius:2px; }}
[data-testid="stExpander"] summary p {{ font-size:13px; font-weight:500; }}
[data-testid="stForm"] {{ border:1px solid {config.RULE}; border-radius:2px; padding: 18px 20px; }}
[data-testid="stAlert"] {{ border-radius:2px; }}
label p {{ font-size:12.5px !important; color:#344054; font-weight:500; }}
[data-testid="stDataFrame"] {{ border:1px solid {config.RULE}; }}
</style>
"""

NAV = [("pages/01_dashboard.py", "Executive Dashboard", ":material/space_dashboard:"),
       ("pages/02_facility_portfolio.py", "Facility Portfolio", ":material/factory:"),
       ("pages/03_investment_planning.py", "Investment Planning", ":material/request_quote:"),
       ("pages/04_engineering_review.py", "Engineering Review", ":material/engineering:"),
       ("pages/05_project_management.py", "Project Management", ":material/assignment:"),
       ("pages/06_facility_lifecycle.py", "Facility Lifecycle", ":material/autorenew:")]


def setup_page(title: str):
    """Common bootstrap for every page (works for direct URL access as well)."""
    st.set_page_config(page_title=f"{title} | {config.APP_TITLE}", page_icon=":material/domain:", layout="wide")
    db.init_db()   # idempotent; never resets user data
    render_sidebar()


def render_sidebar():
    st.markdown(CSS, unsafe_allow_html=True)
    with st.sidebar:
        st.markdown('<div class="brand"><div class="mark">FIC</div><div><div class="name">FIC Control Tower</div>'
                    '<div class="bsub">Owner\'s Facility Investment &amp; PM</div></div></div>', unsafe_allow_html=True)
        st.markdown('<div class="nav-label">Modules</div>', unsafe_allow_html=True)
        for path, label, icon in NAV:
            st.page_link(path, label=label, icon=icon)
        st.markdown('<div class="nav-label" style="margin-top:18px">Data</div>', unsafe_allow_html=True)
        with st.expander("Demo data", expanded=False):
            if db.has_demo_data():
                st.caption("[DEMO] 표기 데이터는 가상값이며 사용자 입력과 분리 저장됩니다.")
                if st.button("Demo data 삭제", key="del_demo", use_container_width=True):
                    db.delete_demo_data()
                    st.rerun()
            else:
                if st.button("Demo data 로드", key="load_demo", use_container_width=True):
                    seed_data.seed()
                    st.rerun()
        st.markdown(f'<div class="side-foot">Currency unit · {config.MONEY_LABEL}<br><br>{config.DISCLAIMER}</div>',
                    unsafe_allow_html=True)


def page_header(title: str, subtitle: str = "", code: str = ""):
    from datetime import date
    meta = f'<div class="meta">{code}<br>As of {date.today():%Y-%m-%d}</div>' if code else ""
    st.markdown(f'<div class="ph">{meta}<div class="eyebrow">FIC Control Tower</div><h1>{title}</h1>'
                f'<div class="sub">{subtitle}</div></div>', unsafe_allow_html=True)


def section(title: str, note: str = ""):
    st.markdown(f'<div class="sh">{title}<span>{note}</span></div>', unsafe_allow_html=True)


def demo_tag(is_demo) -> str:
    return '<span class="tag demo">DEMO</span>' if is_demo else '<span class="tag">USER</span>'
