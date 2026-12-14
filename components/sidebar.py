"""Application shell: design tokens (CSS), sidebar navigation, global view filter, page header."""
from datetime import date, datetime
from pathlib import Path

import streamlit as st

import config
from database import db, export_data, seed_data

C = config
CSS = f"""
<style>
/* ===== FIC Enterprise design system — tokens live in config.py (NAVY, ACCENT, RULE, LIGHT ...) ===== */
/* ---------- base ---------- */
.stApp {{ background: {C.LIGHT}; }}
.stApp p, .stApp label, .stApp li, .stApp input, .stApp textarea, .stApp td, .stApp th {{ font-feature-settings: "tnum" 1; }}
#MainMenu, footer, [data-testid="stDecoration"] {{ display: none; }}
header[data-testid="stHeader"] {{ background: transparent; height: 0; }}
.block-container {{ padding: 0 2rem 3rem 2rem; max-width: 1480px; }}
h3, h4 {{ letter-spacing: -0.015em; color: {C.NAVY}; }}
a {{ color: {C.ACCENT}; }}

/* ---------- sidebar ---------- */
[data-testid="stSidebar"] {{ background: {C.NAVY}; border-right: none; }}
@media (min-width: 900px) {{ [data-testid="stSidebar"] {{ min-width: 256px !important; max-width: 256px !important; }} }}
[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {{ padding: 1.1rem .75rem 1rem .75rem; }}
[data-testid="stSidebar"] [data-testid="stVerticalBlock"] {{ gap: 2px; }}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] {{ margin-bottom: 0 !important; }}
.brand {{ display:flex; align-items:center; gap:10px; padding: 2px 8px 18px 8px; border-bottom:1px solid #22364F; margin-bottom:6px; }}
.brand .mark {{ width:32px; height:32px; border-radius:4px; background:{C.ACCENT};
  display:flex; align-items:flex-end; justify-content:center; gap:3px; padding:0 0 7px 0; box-sizing:border-box; }}
.brand .mark i {{ display:block; width:3px; background:#fff; }}
.brand .name {{ color:#fff; font-weight:700; font-size:15px; line-height:1.15; letter-spacing:-0.01em; }}
.brand .bsub {{ color:#7186A3; font-size:10px; letter-spacing:.08em; margin-top:3px; text-transform:uppercase; }}
.nav-label {{ color:#5F7594; font-size:10.5px; font-weight:600; letter-spacing:.1em; text-transform:uppercase; margin: 16px 0 4px 12px; }}
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] {{ border-radius:4px; padding: 6px 12px; margin:1px 0; min-height:36px !important; }}
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] p {{ font-size:13px; color:#B4C0D3; font-weight:500; }}
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] p .ko, [data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] span {{ color:#7186A3; }}
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"]:hover {{ background: rgba(255,255,255,.06); }}
[data-testid="stSidebar"] a[aria-current="page"] {{ background:{C.NAVY_2} !important; box-shadow: inset 2px 0 0 {C.ACCENT}; }}
[data-testid="stSidebar"] a[aria-current="page"] p, [data-testid="stSidebar"] a[aria-current="page"] span {{ color:#fff !important; font-weight:600; }}
[data-testid="stSidebar"] [class*="st-key-navsub"] a[data-testid="stPageLink-NavLink"] {{ padding-left:38px; min-height:30px !important; }}
[data-testid="stSidebar"] [class*="st-key-navsub"] a[data-testid="stPageLink-NavLink"] p {{ font-size:12.5px; color:#93A3BA; }}
[data-testid="stSidebar"] [class*="st-key-navfoot"] {{ border-top:1px solid #22364F; margin-top:18px; padding-top:10px; }}
.user-box {{ display:flex; align-items:center; gap:10px; padding:14px 8px 0 8px; }}
.user-box .av {{ width:30px; height:30px; border-radius:50%; background:#2A4466; color:#fff; font-weight:600; font-size:11.5px;
  display:flex; align-items:center; justify-content:center; }}
.user-box .un {{ color:#fff; font-size:12.5px; font-weight:600; }} .user-box .ur {{ color:#7186A3; font-size:11px; }}
.side-foot {{ color:#5F7594; font-size:10.5px; line-height:1.55; margin:12px 8px 0 8px; }}

/* ---------- top bar (header) ---------- */
.st-key-topbar {{ background:#fff; border-bottom:1px solid {C.RULE}; margin: 0 0 0 -2rem; width: calc(100% + 4rem) !important; max-width:none !important; padding: 10px 2rem; box-sizing:border-box; }}
.stMainBlockContainer, [data-testid="stMainBlockContainer"] {{ padding-top: 0 !important; }}
.st-key-topbar [data-testid="stHorizontalBlock"] {{ align-items:center; }}
.st-key-topbar [data-testid="stSelectbox"] [data-baseweb="select"] > div, .st-key-topbar input {{ min-height:36px; font-size:13px; }}
.st-key-topbar a[data-testid="stPageLink-NavLink"] {{ border:1px solid #D8DEE7; border-radius:4px; padding:4px 12px; min-height:36px; justify-content:center; background:#fff; }}
.st-key-topbar a[data-testid="stPageLink-NavLink"] p {{ font-size:13px; font-weight:500; color:{C.NAVY}; }}
.sys {{ display:flex; align-items:center; gap:8px; height:36px; padding:0 12px; border-radius:4px; background:#F1F4F8; font-size:12px; color:#3D4B5E; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
.sys i {{ width:8px; height:8px; border-radius:50%; background:#1E9E61; flex:0 0 8px; }}
.sys.warn i {{ background:#E0A030; }}

/* ---------- page header ---------- */
.ph {{ display:flex; justify-content:space-between; align-items:flex-end; gap:16px; flex-wrap:wrap; margin: 22px 0 18px 0; }}
.ph h1 {{ font-size:26px; font-weight:700; color:{C.NAVY}; margin:0; padding:0; letter-spacing:-0.02em; line-height:1.25; }}
.ph .sub {{ color:{C.MUTED}; font-size:13.5px; margin-top:6px; }}
.ph .meta {{ color:{C.MUTED}; font-size:12px; line-height:1.5; text-align:right; }}
.ph .meta b {{ color:{C.INK}; font-weight:600; }}
.crumb {{ color:{C.MUTED}; font-size:12px; font-weight:500; margin-bottom:6px; }}
.crumb b {{ color:{C.NAVY}; font-weight:600; }}

/* ---------- cards ---------- */
div.st-key-card, [class*="st-key-card"] {{ background:#fff; border:1px solid {C.RULE} !important; border-radius:6px !important;
  padding: 18px 20px 12px 20px; }}
.card-h {{ display:flex; justify-content:space-between; align-items:baseline; gap:10px; margin-bottom:8px; }}
.card-h .t {{ font-size:15px; font-weight:600; color:{C.NAVY}; letter-spacing:-0.01em; }}
.card-h .s {{ font-size:12px; color:{C.MUTED}; }}

/* ---------- KPI cards ---------- */
.kcards {{ display:grid; gap:16px; margin-bottom:16px; }}
.kc {{ background:#fff; border:1px solid {C.RULE}; border-radius:6px; padding:16px 18px; display:flex; gap:12px; align-items:flex-start;
  min-width:0; flex-direction:row-reverse; justify-content:space-between; }}
.kc .ic {{ flex:0 0 34px; height:34px; border-radius:4px; display:flex; align-items:center; justify-content:center;
  background:#EBF2FE; color:{C.ACCENT}; }}
.kc .ic svg {{ width:18px; height:18px; }}
.kc .ic.dark {{ background:#E8ECF2; color:{C.NAVY}; }} .kc .ic.red {{ background:#FBE9E9; color:{C.NEGATIVE}; }}
.kc .ic.green {{ background:#E5F5EC; color:{C.POSITIVE}; }}
.kc .body {{ min-width:0; flex:1; }}
.kc .l {{ color:{C.MUTED}; font-size:12px; font-weight:600; line-height:1.3; letter-spacing:.01em; }}
.kc .v {{ color:{C.NAVY}; font-size:26px; font-weight:700; letter-spacing:-0.02em; line-height:1.25; white-space:nowrap; margin-top:8px; }}
.kc .v small {{ font-size:13px; color:{C.MUTED}; font-weight:500; margin-left:4px; }}
.kc .v .na {{ font-size:19px; color:#8A96A8; font-weight:600; letter-spacing:0; }}
.kc .s {{ font-size:12px; color:{C.MUTED}; line-height:1.4; margin-top:6px; }}
.kc .s.up {{ color:{C.NEGATIVE}; }} .kc .s.down {{ color:{C.POSITIVE}; }}
.kc.bad .v {{ color:{C.NEGATIVE}; }} .kc.good .v {{ color:{C.POSITIVE}; }}
.kc .bar {{ display:flex; gap:2px; height:6px; margin-top:12px; background:#EDF0F4; }}
.kc .bar i {{ display:block; height:6px; }}
.kc .bar.na {{ background:repeating-linear-gradient(90deg,#E3E8EF 0 6px,#fff 6px 10px); }}
@media (max-width: 1280px) {{ .kcards {{ grid-template-columns: repeat(3, minmax(0,1fr)) !important; }} }}
@media (max-width: 760px) {{ .kcards {{ grid-template-columns: repeat(2, minmax(0,1fr)) !important; }}
  .block-container {{ padding: 0 .8rem 2rem .8rem; }} .ph h1 {{ font-size:22px; }} }}

/* ---------- bar list (horizontal ranked bars, HTML) ---------- */
.bl {{ display:flex; flex-direction:column; gap:12px; margin-top:12px; font-size:13px; }}
.bl .r {{ display:grid; grid-template-columns: minmax(90px,140px) 1fr 104px; align-items:center; gap:12px; }}
.bl .r .k {{ color:{C.INK}; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }}
.bl .r .tr {{ background:#F1F4F8; height:16px; }} .bl .r .tr i {{ display:block; height:16px; min-width:3px; }}
.bl .r .tr.na {{ background:repeating-linear-gradient(90deg,#E3E8EF 0 6px,#fff 6px 10px); }}
.bl .r .v {{ text-align:right; font-weight:600; color:{C.NAVY}; white-space:nowrap; }} .bl .r .v.na {{ color:#8A96A8; font-weight:500; font-size:12px; }}
.foot {{ display:flex; flex-wrap:wrap; gap:6px 24px; margin-top:16px; padding-top:12px; border-top:1px solid #EDF0F4; font-size:12px; color:{C.MUTED}; }}
.foot b {{ color:{C.NAVY}; font-weight:600; }} .foot b.neg {{ color:{C.NEGATIVE}; }} .foot b.pos {{ color:{C.POSITIVE}; }}
.tbl {{ width:100%; border-collapse:collapse; font-size:13px; min-width:560px; }}
.tbl th {{ text-align:left; font-size:11.5px; font-weight:600; color:{C.MUTED}; background:#F8FAFC; padding:9px 12px; border-bottom:1px solid {C.RULE}; }}
.tbl td {{ padding:10px 12px; border-bottom:1px solid #EDF0F4; vertical-align:middle; color:{C.INK}; }}
.tbl tr:last-child td {{ border-bottom:none; }}
.tbl .n {{ text-align:right; white-space:nowrap; }} .tbl .m {{ font-weight:600; }} .tbl .d {{ color:{C.MUTED}; font-size:11.5px; }}
.mini {{ display:flex; gap:8px; margin:10px 0; }}
.mini div {{ flex:1; border:1px solid {C.RULE}; border-radius:4px; padding:8px 10px; font-size:12px; color:{C.MUTED}; }}
.mini b {{ display:block; font-size:19px; color:{C.NAVY}; margin-top:2px; }}
.callout {{ background:#F8FAFC; border:1px solid #EDF0F4; border-radius:4px; padding:10px 12px; font-size:12.5px; color:#3D4B5E; line-height:1.55; }}

/* ---------- mobile / touch (PC layout above 760px is unchanged) ---------- */
@media (max-width: 760px) {{
  [data-testid="stExpandSidebarButton"] {{ position:fixed !important; top:10px; left:10px; z-index:1000; width:auto !important;
    height:44px !important; min-width:44px; padding:0 14px 0 10px !important; border-radius:4px !important;
    background:{C.NAVY} !important; color:#fff !important; display:flex; align-items:center; gap:6px; }}
  [data-testid="stExpandSidebarButton"] svg, [data-testid="stExpandSidebarButton"] span {{ display:none !important; }}
  [data-testid="stExpandSidebarButton"]::after {{ content:"☰  메뉴"; white-space:pre; font-size:15px; font-weight:600; color:#fff; }}
  [data-testid="stSidebarCollapseButton"] button {{ min-width:44px; min-height:44px; }}
  [data-testid="stSidebar"] [data-testid="stPageLink"] a {{ min-height:46px !important; display:flex; align-items:center; }}
  .block-container {{ padding: 0 .75rem 2.5rem .75rem !important; }}
  .st-key-topbar {{ margin: 0 0 0 -.75rem; width: calc(100% + 1.5rem) !important; padding: 64px .75rem 10px .75rem; }}
  .stApp input, .stApp textarea, .stApp [data-baseweb="select"] div, .stApp [data-baseweb="input"] input {{ font-size:16px !important; }}
  .stApp [data-baseweb="input"], .stApp [data-baseweb="select"] > div, .stApp [data-baseweb="base-input"] {{ min-height:44px; }}
  .stApp .stButton button, .stApp .stDownloadButton button, .stApp [data-testid="stFormSubmitButton"] button {{ min-height:44px; padding:8px 16px; }}
  .stApp button[data-testid="stBaseButton-secondary"], .stApp button[data-testid="stBaseButton-primary"],
  .stApp button[data-testid="stBaseButton-secondaryFormSubmit"], .stApp button[data-testid="stBaseButton-primaryFormSubmit"],
  .stApp [data-testid="stForm"] button[kind] {{ min-height:44px; }}
  .stApp [data-testid="stFormSubmitButton"] button {{ width:100%; }}
  .stApp [data-testid="stNumberInputContainer"], .stApp [data-testid="stNumberInputContainer"] input {{ min-height:44px; }}
  .stApp [data-testid="stNumberInputStepDown"], .stApp [data-testid="stNumberInputStepUp"] {{ min-height:44px; min-width:40px; }}
  .stApp [data-testid="stTextInputRootElement"], .stApp [data-testid="stTextInputRootElement"] input {{ min-height:44px; }}
  .stApp [data-testid="stSelectbox"] [data-baseweb="select"] > div {{ min-height:44px; }}
  .stApp [data-testid="stDateInput"] input {{ min-height:44px; }}
  .stApp [role="tab"] {{ min-height:44px; padding:0 12px; }}
  .stApp [data-baseweb="tab-list"] {{ overflow-x:auto; scrollbar-width:none; }}
  .stApp [data-testid="stCheckbox"] label, .stApp [data-testid="stRadio"] label {{ min-height:40px; align-items:center; }}
  .stApp [data-testid="stNumberInput"] button {{ min-width:40px; }}
  .stApp [data-testid="stExpander"] summary {{ min-height:44px; }}
  .stApp [data-testid="stPlotlyChart"] {{ touch-action: pan-y; }}
  .stApp [data-testid="stDataFrame"] {{ font-size:13px; }}
  .stApp [data-testid="stMarkdownContainer"] table {{ display:block; overflow-x:auto; white-space:nowrap; font-size:13px; }}
  .bl .r {{ grid-template-columns: 90px 1fr 84px; }}
}}
@media (max-width: 420px) {{
  .kc .v {{ font-size:21px; }}
  .kc {{ padding:12px !important; gap:10px !important; }}
}}

/* ---------- section / misc ---------- */
.sh {{ font-size:15px; font-weight:600; color:{C.NAVY}; padding:0 0 8px 0; margin: 26px 0 12px 0; display:flex; justify-content:space-between;
  align-items:baseline; gap:12px; border-bottom:1px solid {C.RULE}; }}
.sh span {{ color:{C.MUTED}; font-weight:400; font-size:12px; }}
.tag {{ display:inline-block; border:1px solid #D8DEE7; color:{C.MUTED}; font-size:10.5px; font-weight:600; letter-spacing:.05em;
  padding:1px 7px; border-radius:3px; vertical-align:middle; margin-left:6px; background:#fff; }}
.tag.demo {{ border-color:#F1DDAE; color:#7A5A12; background:#FFF8E8; }}
.pill {{ display:inline-block; font-size:11.5px; font-weight:600; padding:2px 8px; border-radius:3px; white-space:nowrap; }}
.pill.ok {{ background:#E5F5EC; color:#167A4A; }} .pill.risk {{ background:#FDF3DC; color:#8A5D06; }}
.pill.late {{ background:#FBE9E9; color:#B33030; }} .pill.hold {{ background:#EEF1F5; color:#3D4B5E; }}
.pill.plan {{ background:#E6EFFE; color:#1F5FD6; }} .pill.done {{ background:#E8ECF2; color:{C.NAVY}; }}
.note {{ color:{C.MUTED}; font-size:12px; background:#F8FAFC; border:1px solid #EDF0F4; border-radius:4px; padding:7px 12px; margin:8px 0; line-height:1.5; }}
.note.demo {{ color:#7A5A12; background:#FFF8E8; border-color:#F1DDAE; font-size:12.5px; }}
.formula {{ background:#F8FAFC; border:1px solid {C.RULE}; border-radius:4px; padding:10px 14px; font-size:12.5px;
  font-family:'JetBrains Mono', Consolas, monospace; color:{C.INK}; line-height:1.75; }}
.field-l {{ color:{C.MUTED}; font-size:11.5px; font-weight:600; margin-bottom:2px; }}
.field-v {{ color:{C.INK}; font-size:13.5px; margin-bottom:12px; white-space:pre-wrap; }}
.list-row {{ display:flex; justify-content:space-between; align-items:center; gap:10px; padding:9px 0; border-bottom:1px solid #EDF0F4; font-size:13px; }}
.list-row:last-child {{ border-bottom:none; }}
.list-row .m {{ color:{C.INK}; font-weight:500; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }}
.list-row .d {{ color:{C.MUTED}; font-size:11.5px; }}
.list-row .r {{ white-space:nowrap; font-weight:600; color:{C.NAVY}; text-align:right; }}
.list-row .r.neg {{ color:{C.NEGATIVE}; }}
.insight {{ display:flex; gap:12px; padding:10px 0; border-bottom:1px solid #EDF0F4; }}
.insight:last-child {{ border-bottom:none; }}
.insight .ii {{ flex:0 0 30px; height:30px; border-radius:4px; display:flex; align-items:center; justify-content:center; }}
.insight .it {{ font-size:13px; font-weight:600; color:{C.INK}; }} .insight .id {{ font-size:12px; color:{C.MUTED}; line-height:1.45; }}
.empty {{ color:#8A96A8; font-size:12.5px; padding:18px 0; text-align:center; }}
.state {{ display:flex; flex-direction:column; align-items:center; text-align:center; gap:8px; padding:40px 24px;
  background:#fff; border:1px dashed #C9D2DE; border-radius:6px; }}
.state .st-t {{ font-size:15px; font-weight:600; color:{C.NAVY}; }} .state .st-d {{ font-size:13px; color:{C.MUTED}; max-width:560px; line-height:1.6; }}
.state.err {{ border:1px solid #F0C4C4; border-style:solid; }} .state.err .st-t {{ color:{C.NEGATIVE}; }}

/* ---------- widgets ---------- */
.stTabs [data-baseweb="tab-list"] {{ gap: 24px; border-bottom:1px solid {C.RULE}; }}
.stTabs [data-baseweb="tab"] {{ padding: 10px 0; }} .stTabs [data-baseweb="tab"] p {{ font-size:13.5px; font-weight:500; color:{C.MUTED}; }}
.stTabs [aria-selected="true"] p {{ color:{C.NAVY} !important; font-weight:600 !important; }}
.stTabs [data-baseweb="tab-highlight"] {{ background:{C.ACCENT}; height:2px; }}
.stButton button, .stFormSubmitButton button, .stDownloadButton button {{ border-radius:4px; font-weight:600; font-size:13px; min-height:36px; }}
[data-testid="stForm"] {{ background:#fff; border:1px solid {C.RULE}; border-radius:6px; padding: 18px 20px; }}
[data-testid="stExpander"] details {{ background:#fff; border-radius:6px; border-color:{C.RULE}; }}
[data-testid="stExpander"] summary p {{ font-size:13px; font-weight:600; color:{C.NAVY}; }}
[data-testid="stAlert"] {{ border-radius:4px; }}
label p {{ font-size:12.5px !important; color:#3D4B5E; font-weight:500; }}
[data-testid="stDataFrame"] {{ border:1px solid {C.RULE}; border-radius:6px; overflow:hidden; background:#fff; }}
.stTextInput input {{ background:#fff; }}
.ko {{ word-break:keep-all; font-size:.72em; font-weight:500; color:{C.MUTED}; letter-spacing:0; white-space:nowrap; }}
.ph h1 .ko {{ font-size:.68em; color:{C.MUTED}; margin-left:6px; }}
.kc .l .ko {{ font-size:.95em; color:#8A96A8; font-weight:500; }}
.kc .l .tip {{ color:#A9B6C8; font-size:11px; cursor:help; }}
[data-testid="stSidebar"] [data-testid="stPageLink"] span, [data-testid="stSidebar"] [data-testid="stPageLink"] p {{ white-space:normal !important; overflow:visible !important; text-overflow:clip !important; line-height:1.3; word-break:keep-all; }}
</style>
"""

from components.terms import MENU, NAV_FOOTER, NAV_SECTIONS, SECTION_OF, bi, bi_html, section_title

ICONS = {"pages/01_dashboard.py": ":material/space_dashboard:", "pages/02_facility_portfolio.py": ":material/factory:",
         "pages/03_investment_planning.py": ":material/work:", "pages/04_engineering_review.py": ":material/engineering:",
         "pages/05_project_management.py": ":material/assignment:", "pages/06_facility_lifecycle.py": ":material/autorenew:",
         "pages/07_ai_investment_analyst.py": ":material/insights:", "pages/08_settings.py": ":material/tune:",
         "pages/09_validation.py": ":material/verified_user:", "pages/10_economic_analysis.py": ":material/bar_chart:",
         "pages/11_scenario_analysis.py": ":material/trending_up:", "pages/12_monte_carlo.py": ":material/scatter_plot:",
         "pages/13_reporting.py": ":material/description:", "pages/14_data_management.py": ":material/database:"}
NAV = [(path, bi(en, ko), ICONS[path]) for path, en, ko in MENU]
TITLE_OF = {path: (en, ko) for path, en, ko in MENU}

def mask_db_url(url: str) -> str:
    """Hide the password in a database address before showing it."""
    import re
    return re.sub(r"//([^:/@]*):[^/]*@", r"//\1:****@", url or "")


def pg_error_hint(e: Exception) -> str:
    """Most likely cause of a PostgreSQL connection error, in plain words."""
    m = str(e).lower()
    if isinstance(e, ImportError) or "psycopg" in m and "no module" in m:
        return "PostgreSQL 드라이버(psycopg)가 설치되지 않았습니다. setup_windows.bat 또는 pip install -r requirements.txt 를 다시 실행하세요."
    if "password authentication failed" in m or "no password supplied" in m:
        return "사용자 이름 또는 비밀번호가 틀렸습니다. 비밀번호의 특수문자(@ : / ? #)는 URL 인코딩이 필요합니다 (예: @ → %40)."
    if "does not exist" in m and "database" in m:
        return "주소 끝의 데이터베이스 이름이 서버에 없습니다."
    if "role" in m and "does not exist" in m:
        return "사용자(role)가 서버에 없습니다."
    if "could not translate host name" in m or "name or service not known" in m or "nodename nor servname" in m:
        return "호스트 이름을 찾을 수 없습니다. 주소의 호스트 부분 오타와 인터넷 연결을 확인하세요."
    if "connection refused" in m:
        return "서버가 그 주소·포트에서 응답하지 않습니다. 포트 번호(기본 5432)와 DB 서버 실행 여부를 확인하세요."
    if "timeout" in m or "timed out" in m:
        return "연결 시간이 초과되었습니다. 방화벽 / DB 서비스의 외부 접속 허용(IP 허용 목록)을 확인하세요."
    if "ssl" in m:
        return "SSL 설정 문제입니다. 클라우드 DB 는 주소 끝에 ?sslmode=require 를 붙이세요."
    if "permission denied" in m:
        return "이 사용자에게 테이블 생성 권한이 없습니다. DB 소유자 계정을 사용하거나 권한을 부여하세요."
    return "주소·비밀번호·포트·sslmode 와 DB 서버의 외부 접속 허용을 확인하세요."


def setup_page(title: str):
    """Common bootstrap for every page (direct URL access behaves the same)."""
    st.set_page_config(page_title=f"{title} | {config.APP_TITLE}", page_icon=":material/domain:", layout="wide",
                       initial_sidebar_state="auto")
    if config.DATABASE_URL and db.backend() != "postgresql":
        st.error("데이터베이스 주소(FIC_DATABASE_URL / DATABASE_URL) 형식이 올바르지 않습니다: "
                 f"`{mask_db_url(config.DATABASE_URL)}`\n\n"
                 "`postgresql://사용자:비밀번호@호스트:5432/DB이름` 형식이어야 합니다. "
                 "SQLite 로 실행하려면 이 설정을 지우세요 (.env 또는 Windows 환경변수).")
        st.stop()
    try:
        db.init_db()   # idempotent; never resets user data
    except Exception as e:
        if db.backend() != "postgresql":
            raise
        detail = " ".join(str(e).split())[:400] or type(e).__name__
        st.error(f"PostgreSQL 에 연결할 수 없습니다: `{mask_db_url(config.DATABASE_URL)}`\n\n"
                 f"**원인 추정:** {pg_error_hint(e)}\n\n"
                 f"오류 내용 ({type(e).__name__}): {detail}\n\n"
                 "확인 후 앱을 다시 실행하세요. SQLite 로 실행하려면 FIC_DATABASE_URL / DATABASE_URL 설정을 지우면 됩니다 "
                 "(SQLite 와 PostgreSQL 의 데이터는 자동으로 동기화되지 않습니다).")
        st.stop()
    if (config.IN_BROWSER or config.AUTO_DEMO) and not st.session_state.get("_browser_seeded"):
        # load DEMO data only once, into an empty database (existing data is never touched). The flag is kept in the
        # database itself (app_settings), so DEMO data the user deleted on purpose does not come back after a restart -
        # also on Streamlit Cloud, where local files are wiped. The legacy marker file is still honoured.
        marker = Path(config.DB_PATH).with_suffix(".demo_seeded")
        if db.list_sites().empty and not db.get_setting("demo_autoseeded") and not marker.exists():
            seed_data.seed()
            db.set_setting("demo_autoseeded", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        st.session_state["_browser_seeded"] = True
    render_sidebar()
    render_topbar()


def global_filter() -> dict:
    """Current Global View filter (country / site) chosen in the sidebar."""
    return {"country": st.session_state.get("gv_country", "All"), "site_id": st.session_state.get("gv_site")}


MOBILE_JS = """
<script>
// Phones (<=760px): close the slide-in menu after a menu item is tapped, so the chosen page is visible.
// The listener is installed in the main page (not in this iframe, which is replaced on every page change).
(function () {
  const d = window.parent.document;
  if (d.getElementById("fic-mobile-nav")) return;
  const s = d.createElement("script");
  s.id = "fic-mobile-nav";
  s.textContent = `
    document.addEventListener("click", function (ev) {
      const a = ev.target.closest('[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"]');
      if (!a || window.innerWidth > 760) return;
      setTimeout(function () {
        const btn = document.querySelector('[data-testid="stSidebarCollapseButton"] button');
        if (btn) btn.click();
      }, 200);
    }, true);`;
  d.head.appendChild(s);
})();
</script>
"""


def render_sidebar():
    with st.sidebar:
        st.markdown(CSS, unsafe_allow_html=True)       # global styles; placed in the sidebar so the main area starts with the header
        st.markdown('<div class="brand"><div class="mark"><i style="height:8px"></i><i style="height:14px"></i>'
                    '<i style="height:11px"></i></div><div><div class="name">FIC Control Tower</div>'
                    '<div class="bsub">Facility Investment</div></div></div>', unsafe_allow_html=True)
        n = 0
        for sec, items in NAV_SECTIONS:
            st.markdown(f'<div class="nav-label">{sec}</div>', unsafe_allow_html=True)
            for path, en, ko, level in items:
                if level:
                    n += 1
                    with st.container(key=f"navsub_{n}"):
                        st.page_link(path, label=bi(en, ko))
                else:
                    st.page_link(path, label=bi(en, ko), icon=ICONS[path])
        with st.container(key="navfoot"):
            for path, en, ko, _ in NAV_FOOTER:
                st.page_link(path, label=bi(en, ko), icon=ICONS[path])
        st.markdown('<div class="user-box"><div class="av">DU</div><div><div class="un">DEMO USER</div>'
                    '<div class="ur">Facility Investment · Owner</div></div></div>'
                    f'<div class="side-foot">v0.9 · {"PostgreSQL" if db.backend() == "postgresql" else "SQLite"} · 단위 {config.MONEY_LABEL}<br>{config.DISCLAIMER}</div>',
                    unsafe_allow_html=True)
        import streamlit.components.v1 as components
        components.html(MOBILE_JS, height=0)


def render_topbar():
    """Header bar on every page: view scope (country / site), search, data management, system status."""
    sites = db.list_sites()
    countries = ["All"] + sorted(sites.country.unique().tolist()) if len(sites) else ["All"]
    with st.container(key="topbar"):
        c1, c2, c3, c4, c5 = st.columns([1.5, 1.7, 2.4, 1.15, 2.1], gap="small", vertical_alignment="center")
        if st.session_state.get("gv_country") not in countries:
            st.session_state["gv_country"] = "All"
        ctry = c1.selectbox("국가", countries, key="gv_country", label_visibility="collapsed",
                            format_func=lambda c: "전체 국가 (Global)" if c == "All" else c)
        sub = sites if ctry == "All" else sites[sites.country == ctry]
        site_opts = [None] + sub.id.tolist()
        if st.session_state.get("gv_site") not in site_opts:
            st.session_state["gv_site"] = None
        c2.selectbox("사업장", site_opts, key="gv_site", label_visibility="collapsed",
                     format_func=lambda i: "전체 사업장" if i is None else sub.set_index("id").name[i])
        q = c3.text_input("검색", placeholder="설비 · 투자사업 · 사업장 검색", label_visibility="collapsed", key="gh_q")
        c4.page_link("pages/14_data_management.py", label="데이터 관리", icon=":material/database:")
        backend = "PostgreSQL" if db.backend() == "postgresql" else "SQLite"
        demo = db.has_demo_data()
        c5.markdown(f'<div class="sys" role="status" title="데이터 기준 {data_as_of()} UTC"><i></i>시스템 정상 · {backend}'
                    f'{" · DEMO 포함" if demo else ""}</div>', unsafe_allow_html=True)
    if q:
        _search_results(q)


def _search_results(q: str):
    from services import dashboard_data as dd
    res = dd.search(q)
    with st.container(key="card_search"):
        card_header(f"Search results · “{q}”", f"{len(res)}건")
        if res.empty:
            st.markdown('<div class="empty">일치하는 사업장·프로젝트가 없습니다.</div>', unsafe_allow_html=True)
        for r in res.itertuples():
            c1, c2 = st.columns([5, 1], vertical_alignment="center")
            c1.markdown(f'<div class="list-row"><div><div class="m">{r.name}</div><div class="d">{r.kind} · {r.detail}</div></div></div>',
                        unsafe_allow_html=True)
            if c2.button("열기", key=f"sr_{r.kind}_{r.id}"):
                if r.kind == "Site":
                    st.session_state["selected_site_id"] = int(r.id)
                    st.switch_page("pages/02_facility_portfolio.py")
                st.session_state["selected_project_id"] = int(r.id)
                st.switch_page("pages/03_investment_planning.py")


def demo_panel():
    """Load / delete the DEMO sample data (kept separate from user data)."""
    if db.has_demo_data():
        st.caption("[DEMO] 데이터는 가상값이며 사용자 입력과 분리 저장됩니다.")
        if st.button("Delete Demo Data (샘플 삭제)", key="del_demo", use_container_width=True):
            db.delete_demo_data()
            st.rerun()
    else:
        st.caption("샘플 사업장·투자사업·설비를 [DEMO] 표시로 불러옵니다. 사용자 데이터는 건드리지 않습니다.")
        if st.button("Load Demo Data (샘플 불러오기)", key="load_demo", use_container_width=True):
            seed_data.seed()
            st.rerun()


def data_backup_panel():
    """Download / restore the whole SQLite DB, and CSV export for PostgreSQL migration."""
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    is_pg = db.backend() == "postgresql"
    if is_pg:
        st.caption("저장소: PostgreSQL (서버에 영구 저장). DB 백업은 PostgreSQL 서비스의 자동 백업 / pg_dump 를 사용하고, "
                   "아래 CSV 내보내기로 전체 데이터를 내려받을 수 있습니다.")
    else:
        st.caption("저장소: SQLite 파일. Streamlit Cloud 등 서버가 재시작되면 파일이 초기화될 수 있습니다. "
                   "입력 후 DB 백업 파일을 내려받아 두세요.")
    if not is_pg and st.button("백업 파일 만들기", key="bk_make", use_container_width=True):
        st.session_state["_bk_bytes"] = db.backup_bytes()
        st.session_state["_bk_name"] = f"fic_control_tower_{stamp}.db"
    if st.session_state.get("_bk_bytes"):
        st.download_button("DB 백업 다운로드 (.db)", st.session_state["_bk_bytes"], st.session_state["_bk_name"],
                           mime="application/octet-stream", key="bk_dl", use_container_width=True)
    if st.button("CSV 내보내기 만들기", key="csv_make", use_container_width=True):
        st.session_state["_csv_bytes"] = export_data.export_zip_bytes()
        st.session_state["_csv_name"] = f"fic_export_csv_{stamp}.zip"
    if st.session_state.get("_csv_bytes"):
        st.download_button("전체 테이블 CSV (.zip)", st.session_state["_csv_bytes"], st.session_state["_csv_name"],
                           mime="application/zip", key="csv_dl", use_container_width=True)
    if is_pg:
        return
    up = st.file_uploader("백업 복원 (.db)", type=["db", "sqlite", "sqlite3"], key="bk_up")
    if up is not None:
        st.warning("복원하면 현재 데이터가 백업 파일 내용으로 바뀝니다. 현재 DB는 data/backups/ 에 자동 보관됩니다.")
        if st.button("복원 실행", key="bk_restore", type="primary", use_container_width=True):
            try:
                safety = db.restore_from_bytes(up.getvalue())
            except ValueError as e:
                st.error(str(e))
            else:
                for k in ("_bk_bytes", "_csv_bytes"):
                    st.session_state.pop(k, None)
                st.success(f"복원 완료. 이전 DB 보관: {safety.name}")
                st.rerun()


def data_as_of() -> str:
    try:
        with db.get_conn() as conn:
            v = conn.execute("SELECT MAX(t) FROM (SELECT MAX(updated_at) t FROM sites UNION ALL "
                             "SELECT MAX(updated_at) FROM projects UNION ALL SELECT MAX(created_at) FROM capex_items) u").fetchone()[0]
        return v[:16] if v else "—"
    except Exception:
        return "—"


def page_header(title: str, subtitle: str = "", code: str = "", ko: str = ""):
    """Page title block: breadcrumb (menu section / page), bilingual title, description, scope and data date."""
    gf = global_filter()
    scope = "Global" if gf["country"] == "All" else gf["country"]
    path = next((p for p, (en, _) in TITLE_OF.items() if en == title), None)
    sec = SECTION_OF.get(path, "")
    crumb = f'{sec} <span aria-hidden="true">/</span> <b>{title}</b>' if sec else f"<b>{title}</b>"
    st.markdown(
        f'<div class="ph"><div><div class="crumb">{crumb}</div><h1>{bi_html(title, ko) if ko else title}</h1>'
        f'<div class="sub">{subtitle}</div></div>'
        f'<div class="meta">조회 범위 <b>{scope}</b> · 오늘 <b>{date.today():%Y-%m-%d}</b><br>'
        f'데이터 기준 <b>{data_as_of()}</b> UTC</div></div>', unsafe_allow_html=True)


def empty_state(title: str, desc: str = "", kind: str = ""):
    """Designed empty / pending / error state (kind: '' | 'err')."""
    st.markdown(f'<div class="state {kind}"><div class="st-t">{title}</div><div class="st-d">{desc}</div></div>',
                unsafe_allow_html=True)


def section(title: str, note: str = ""):
    st.markdown(f'<div class="sh"><div>{section_title(title)}</div><span>{note}</span></div>', unsafe_allow_html=True)


def card_header(title: str, note: str = ""):
    st.markdown(f'<div class="card-h"><span class="t">{section_title(title)}</span><span class="s">{note}</span></div>', unsafe_allow_html=True)


def demo_tag(is_demo) -> str:
    return '<span class="tag demo">DEMO</span>' if is_demo else '<span class="tag">USER</span>'
