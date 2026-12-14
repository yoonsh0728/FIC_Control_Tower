"""Application shell: design tokens (CSS), sidebar navigation, global view filter, page header."""
from datetime import date, datetime
from pathlib import Path

import streamlit as st

import config
from components.icons import icon
from database import db, export_data, seed_data

C = config
CSS = f"""
<style>
/* ---------- base ---------- */
.stApp {{ background: {C.LIGHT}; }}
.stApp p, .stApp label, .stApp li, .stApp input, .stApp textarea {{ font-feature-settings: "tnum" 1; }}
#MainMenu, footer, [data-testid="stDecoration"] {{ display: none; }}
header[data-testid="stHeader"] {{ background: transparent; height: 0; }}
.block-container {{ padding: 1.4rem 2rem 3rem 2rem; max-width: 1600px; }}
h3, h4 {{ letter-spacing: -0.015em; color: {C.INK}; }}

/* ---------- sidebar ---------- */
[data-testid="stSidebar"] {{ background: linear-gradient(180deg, #0E2547 0%, #0B1F3D 100%); border-right: none; }}
@media (min-width: 900px) {{ [data-testid="stSidebar"] {{ min-width: 276px !important; max-width: 276px !important; }} }}
[data-testid="stSidebar"] [data-testid="stExpander"] details {{ background: rgba(255,255,255,.04); border-color:#22406E; }}
[data-testid="stSidebar"] [data-testid="stExpander"] summary p {{ color:#C8D3E6; }}
[data-testid="stSidebar"] [data-testid="stExpander"] summary svg {{ color:#8FA3C3; }}
[data-testid="stSidebar"] .stButton button {{ background:#163563; color:#fff; border-color:#2A4B7D; }}
[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {{ padding: 1.1rem 1rem 1rem 1rem; }}
.brand {{ display:flex; align-items:center; gap:12px; padding: 4px 4px 20px 4px; }}
.brand .mark {{ width:38px; height:38px; border-radius:8px; background:linear-gradient(135deg,#2F6BD0,#1E4FA3);
  display:flex; align-items:flex-end; justify-content:center; gap:3px; padding:0 0 8px 0; }}
.brand .mark i {{ display:block; width:4px; background:#fff; border-radius:1px; }}
.brand .name {{ color:#fff; font-weight:700; font-size:16px; line-height:1.15; letter-spacing:-0.01em; }}
.brand .bsub {{ color:#8FA3C3; font-size:10.5px; line-height:1.35; margin-top:2px; }}
.nav-label {{ color:#6F87AC; font-size:10.5px; font-weight:600; letter-spacing:.09em; text-transform:uppercase; margin: 10px 0 6px 6px; }}
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] {{ border-radius:6px; padding: 8px 12px; margin-bottom:2px; }}
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] p {{ font-size:13.5px; color:#C8D3E6; font-weight:500; }}
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] span {{ color:#8FA3C3; }}
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"]:hover {{ background: rgba(255,255,255,.06); }}
[data-testid="stSidebar"] a[aria-current="page"] {{ background:#1E4FA3 !important; box-shadow: inset 3px 0 0 #7FB0FF; }}
[data-testid="stSidebar"] a[aria-current="page"] p, [data-testid="stSidebar"] a[aria-current="page"] span {{ color:#fff !important; font-weight:600; }}
.gv-box {{ background: rgba(255,255,255,.05); border:1px solid #22406E; border-radius:8px; padding:10px 12px 2px 12px; margin-top:6px; }}
.gv-title {{ color:#fff; font-size:12.5px; font-weight:600; display:flex; gap:8px; align-items:center; margin-bottom:4px; }}
[data-testid="stSidebar"] [data-baseweb="select"] > div {{ background:#13305A; border-color:#2A4B7D; }}
.user-box {{ display:flex; align-items:center; gap:10px; border-top:1px solid #22406E; padding-top:14px; margin-top:14px; }}
.user-box .av {{ width:34px; height:34px; border-radius:50%; background:#2F6BD0; color:#fff; font-weight:600; font-size:12px;
  display:flex; align-items:center; justify-content:center; }}
.user-box .un {{ color:#fff; font-size:12.5px; font-weight:600; }} .user-box .ur {{ color:#8FA3C3; font-size:11px; }}
.side-foot {{ color:#6F87AC; font-size:10.5px; line-height:1.55; margin-top:12px; }}

/* ---------- page header ---------- */
.ph {{ display:flex; justify-content:space-between; align-items:flex-end; gap:16px; flex-wrap:wrap; margin: 6px 0 16px 0; }}
.ph h1 {{ font-size:28px; font-weight:700; color:{C.NAVY}; margin:0; padding:0; letter-spacing:-0.025em; line-height:1.2; }}
.ph .sub {{ color:{C.MUTED}; font-size:14px; margin-top:4px; }}
.ph .meta {{ display:flex; gap:10px; align-items:center; color:{C.MUTED}; font-size:12px; line-height:1.45;
  background:#fff; border:1px solid {C.RULE}; border-radius:8px; padding:8px 14px; }}
.ph .meta b {{ color:{C.INK}; font-weight:600; }}
.crumb {{ color:#7C8AA0; font-size:11.5px; font-weight:600; letter-spacing:.06em; text-transform:uppercase; }}

/* ---------- cards ---------- */
[data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"]) {{ }}
div[data-testid="stVerticalBlockBorderWrapper"][data-test-border="true"],
div.st-key-card, [class*="st-key-card"] {{ background:#fff; border:1px solid {C.RULE} !important; border-radius:10px !important;
  box-shadow: 0 1px 2px rgba(16,24,40,.04); padding: 14px 16px 10px 16px; }}
.card-h {{ display:flex; justify-content:space-between; align-items:center; margin-bottom:6px; }}
.card-h .t {{ font-size:15px; font-weight:700; color:{C.NAVY}; letter-spacing:-0.01em; }}
.card-h .s {{ font-size:11.5px; color:{C.MUTED}; }}

/* ---------- KPI cards ---------- */
.kcards {{ display:grid; gap:14px; margin-bottom:14px; }}
.kc {{ background:#fff; border:1px solid {C.RULE}; border-radius:10px; padding:14px 14px; display:flex; gap:12px; align-items:center;
  box-shadow: 0 1px 2px rgba(16,24,40,.04); min-width:0; }}
.kc .ic {{ flex:0 0 42px; height:42px; border-radius:10px; display:flex; align-items:center; justify-content:center;
  background:#EAF1FC; color:{C.ACCENT}; }}
.kc .ic.dark {{ background:{C.NAVY}; color:#fff; }} .kc .ic.red {{ background:#FDECEC; color:{C.NEGATIVE}; }}
.kc .ic.green {{ background:#E7F6EE; color:{C.POSITIVE}; }}
.kc .body {{ min-width:0; }}
.kc .l {{ color:#475467; font-size:12.5px; font-weight:500; line-height:1.3; }}
.kc .v {{ color:{C.NAVY}; font-size:23px; font-weight:700; letter-spacing:-0.025em; line-height:1.25; white-space:nowrap; }}
.kc .v small {{ font-size:12px; color:{C.MUTED}; font-weight:500; margin-left:3px; }}
.kc .s {{ font-size:11.5px; color:#667085; line-height:1.35; margin-top:2px; }}
.kc .s.up {{ color:{C.NEGATIVE}; }} .kc .s.down {{ color:{C.POSITIVE}; }}
.kc.bad .v {{ color:{C.NEGATIVE}; }}
@media (max-width: 1280px) {{ .kcards {{ grid-template-columns: repeat(3, minmax(0,1fr)) !important; }} }}
@media (max-width: 760px) {{ .kcards {{ grid-template-columns: repeat(2, minmax(0,1fr)) !important; }}
  .block-container {{ padding: 1rem .8rem 2rem .8rem; }} .ph h1 {{ font-size:22px; }} }}

/* ---------- mobile / touch (PC layout above 760px is unchanged) ---------- */
@media (max-width: 760px) {{
  /* collapsible menu: the sidebar opens from a clear "메뉴" button pinned top-left */
  [data-testid="stExpandSidebarButton"] {{ position:fixed !important; top:10px; left:10px; z-index:1000; width:auto !important;
    height:44px !important; min-width:44px; padding:0 14px 0 10px !important; border-radius:10px !important;
    background:{C.NAVY} !important; color:#fff !important; box-shadow:0 2px 8px rgba(14,37,71,.25); display:flex; align-items:center; gap:6px; }}
  [data-testid="stExpandSidebarButton"] svg, [data-testid="stExpandSidebarButton"] span {{ display:none !important; }}
  [data-testid="stExpandSidebarButton"]::after {{ content:"☰  메뉴"; white-space:pre; font-size:15px; font-weight:600; color:#fff; }}
  [data-testid="stSidebarCollapseButton"] button {{ min-width:44px; min-height:44px; }}
  [data-testid="stSidebar"] [data-testid="stPageLink"] a {{ min-height:46px; display:flex; align-items:center; }}
  .block-container {{ padding: 64px .75rem 2.5rem .75rem !important; }}
  /* touch-friendly controls: 44px targets, 16px text (stops iOS zoom on focus) */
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
  /* readable charts and tables */
  .stApp [data-testid="stPlotlyChart"] {{ touch-action: pan-y; }}
  .stApp [data-testid="stDataFrame"] {{ font-size:13px; }}
  .stApp [data-testid="stMarkdownContainer"] table {{ display:block; overflow-x:auto; white-space:nowrap; font-size:13px; }}
}}
@media (max-width: 420px) {{
  .kc .v {{ font-size:20px; }}
  .kc {{ padding:12px !important; gap:10px !important; }}
}}

/* ---------- section / misc ---------- */
.sh {{ font-size:15px; font-weight:700; color:{C.NAVY}; padding:0; margin: 22px 0 10px 0; display:flex; justify-content:space-between; align-items:baseline; }}
.sh span {{ color:{C.MUTED}; font-weight:400; font-size:12px; }}
.tag {{ display:inline-block; border:1px solid #CFD6E1; color:{C.MUTED}; font-size:10.5px; font-weight:600; letter-spacing:.05em;
  padding:1px 7px; border-radius:4px; vertical-align:middle; margin-left:6px; background:#fff; }}
.tag.demo {{ border-color:#E7D49B; color:#8A6A12; background:#FDF8EA; }}
.pill {{ display:inline-block; font-size:11px; font-weight:600; padding:2px 9px; border-radius:999px; white-space:nowrap; }}
.pill.ok {{ background:#E7F6EE; color:#067647; }} .pill.risk {{ background:#FEF3E2; color:#B54708; }}
.pill.late {{ background:#FDECEC; color:#B42318; }} .pill.hold {{ background:#EEF2F7; color:#475467; }}
.pill.plan {{ background:#EAF1FC; color:#1E4FA3; }} .pill.done {{ background:#F2F4F7; color:#344054; }}
.note {{ color:{C.MUTED}; font-size:12px; border-left:3px solid #C9D6EA; padding:2px 0 2px 10px; margin:6px 0; }}
.formula {{ background:#F7F9FC; border:1px solid {C.RULE}; border-radius:8px; padding:10px 14px; font-size:12.5px;
  font-family:'JetBrains Mono', Consolas, monospace; color:{C.INK}; line-height:1.75; }}
.field-l {{ color:{C.MUTED}; font-size:11.5px; font-weight:500; margin-bottom:2px; }}
.field-v {{ color:{C.INK}; font-size:13.5px; margin-bottom:12px; white-space:pre-wrap; }}
.list-row {{ display:flex; justify-content:space-between; gap:10px; padding:8px 0; border-bottom:1px solid #EEF1F5; font-size:12.5px; }}
.list-row:last-child {{ border-bottom:none; }}
.list-row .m {{ color:{C.INK}; font-weight:500; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }}
.list-row .d {{ color:{C.MUTED}; font-size:11.5px; }}
.list-row .r {{ white-space:nowrap; font-weight:600; color:{C.INK}; }}
.list-row .r.neg {{ color:{C.NEGATIVE}; }}
.insight {{ display:flex; gap:12px; padding:9px 0; border-bottom:1px solid #EEF1F5; }}
.insight:last-child {{ border-bottom:none; }}
.insight .ii {{ flex:0 0 30px; height:30px; border-radius:8px; display:flex; align-items:center; justify-content:center; }}
.insight .it {{ font-size:13px; font-weight:600; color:{C.INK}; }} .insight .id {{ font-size:12px; color:{C.MUTED}; line-height:1.45; }}
.empty {{ color:#98A2B3; font-size:12.5px; padding:14px 0; text-align:center; }}

/* ---------- widgets ---------- */
.stTabs [data-baseweb="tab-list"] {{ gap: 24px; border-bottom:1px solid {C.RULE}; }}
.stTabs [data-baseweb="tab"] {{ padding: 10px 0; }} .stTabs [data-baseweb="tab"] p {{ font-size:13.5px; font-weight:600; }}
.stButton button, .stFormSubmitButton button, .stDownloadButton button {{ border-radius:6px; font-weight:600; font-size:13px; }}
[data-testid="stForm"] {{ background:#fff; border:1px solid {C.RULE}; border-radius:10px; padding: 18px 20px; }}
[data-testid="stExpander"] details {{ background:#fff; border-radius:8px; }}
[data-testid="stExpander"] summary p {{ font-size:13px; font-weight:600; }}
[data-testid="stAlert"] {{ border-radius:8px; }}
label p {{ font-size:12.5px !important; color:#344054; font-weight:500; }}
[data-testid="stDataFrame"] {{ border:1px solid {C.RULE}; border-radius:8px; overflow:hidden; background:#fff; }}
.stTextInput input {{ background:#fff; }}
.ko {{ word-break:keep-all; font-size:.72em; font-weight:500; color:#667085; letter-spacing:0; white-space:nowrap; }}
.ph h1 .ko {{ font-size:.62em; color:#5B6B82; margin-left:4px; }}
.kc .l .ko {{ font-size:.92em; color:#8A96A8; }}
.kc .l .tip {{ color:#98A2B3; font-size:11px; cursor:help; }}
.stTabs [data-baseweb="tab"] p {{ font-size:13px; }}
[data-testid="stSidebar"] [data-testid="stPageLink"] a, [data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] {{ height:auto !important; min-height:40px; }}
[data-testid="stSidebar"] [data-testid="stPageLink"] span, [data-testid="stSidebar"] [data-testid="stPageLink"] p {{ white-space:normal !important; overflow:visible !important; text-overflow:clip !important; line-height:1.3; word-break:keep-all; }}
</style>
"""

from components.terms import MENU, bi, bi_html, section_title

ICONS = {"pages/01_dashboard.py": ":material/space_dashboard:", "pages/02_facility_portfolio.py": ":material/apartment:",
         "pages/03_investment_planning.py": ":material/request_quote:", "pages/04_engineering_review.py": ":material/engineering:",
         "pages/05_project_management.py": ":material/assignment:", "pages/06_facility_lifecycle.py": ":material/autorenew:",
         "pages/07_ai_investment_analyst.py": ":material/insights:", "pages/08_settings.py": ":material/tune:",
         "pages/09_validation.py": ":material/fact_check:"}
NAV = [(path, bi(en, ko), ICONS[path]) for path, en, ko in MENU]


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
    st.markdown(CSS, unsafe_allow_html=True)
    with st.sidebar:
        st.markdown('<div class="brand"><div class="mark"><i style="height:9px"></i><i style="height:14px"></i>'
                    '<i style="height:19px"></i></div><div><div class="name">FIC Control Tower</div>'
                    '<div class="bsub">Facility Investment &amp;<br>Construction Control Tower</div></div></div>',
                    unsafe_allow_html=True)
        st.markdown('<div class="nav-label">Menu · 메뉴</div>', unsafe_allow_html=True)
        for path, label, ic in NAV:
            st.page_link(path, label=label, icon=ic)

        sites = db.list_sites()
        countries = ["All"] + sorted(sites.country.unique().tolist()) if len(sites) else ["All"]
        st.markdown('<div class="gv-box"><div class="gv-title">'
                    f'{icon("search", 14, "#8FA3C3")} Global View</div></div>', unsafe_allow_html=True)
        if st.session_state.get("gv_country") not in countries:
            st.session_state["gv_country"] = "All"
        ctry = st.selectbox("국가", countries, key="gv_country", label_visibility="collapsed",
                            format_func=lambda c: "전체 국가 (Global)" if c == "All" else c)
        sub = sites if ctry == "All" else sites[sites.country == ctry]
        site_opts = [None] + sub.id.tolist()
        if st.session_state.get("gv_site") not in site_opts:
            st.session_state["gv_site"] = None
        st.selectbox("사업장", site_opts, key="gv_site", label_visibility="collapsed",
                     format_func=lambda i: "전체 사업장" if i is None else sub.set_index("id").name[i])

        with st.expander("Demo Data (샘플 데이터)", expanded=False):
            if db.has_demo_data():
                st.caption("[DEMO] 데이터는 가상값이며 사용자 입력과 분리 저장됩니다.")
                if st.button("Delete Demo Data (샘플 삭제)", key="del_demo", use_container_width=True):
                    db.delete_demo_data()
                    st.rerun()
            elif st.button("Load Demo Data (샘플 불러오기)", key="load_demo", use_container_width=True):
                seed_data.seed()
                st.rerun()

        with st.expander("Backup (데이터 백업·복원)", expanded=False):
            data_backup_panel()

        st.markdown('<div class="user-box"><div class="av">DU</div><div><div class="un">DEMO USER</div>'
                    '<div class="ur">Facility Investment · Owner</div></div></div>'
                    f'<div class="side-foot">v0.8 · {"PostgreSQL" if db.backend() == "postgresql" else "SQLite"}<br>단위 {config.MONEY_LABEL}<br>{config.DISCLAIMER}</div>',
                    unsafe_allow_html=True)
        import streamlit.components.v1 as components
        components.html(MOBILE_JS, height=0)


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
    gf = global_filter()
    scope = "Global" if gf["country"] == "All" else gf["country"]
    st.markdown(
        f'<div class="ph"><div><div class="crumb">{code + " · " if code else ""}{scope} view</div><h1>{bi_html(title, ko) if ko else title}</h1>'
        f'<div class="sub">{subtitle}</div></div>'
        f'<div class="meta">{icon("calendar", 18, config.MUTED)}<div>Today <b>{date.today():%Y-%m-%d}</b><br>'
        f'Data as of <b>{data_as_of()}</b> UTC</div></div></div>', unsafe_allow_html=True)


def section(title: str, note: str = ""):
    st.markdown(f'<div class="sh"><div>{section_title(title)}</div><span>{note}</span></div>', unsafe_allow_html=True)


def card_header(title: str, note: str = ""):
    st.markdown(f'<div class="card-h"><span class="t">{section_title(title)}</span><span class="s">{note}</span></div>', unsafe_allow_html=True)


def demo_tag(is_demo) -> str:
    return '<span class="tag demo">DEMO</span>' if is_demo else '<span class="tag">USER</span>'
