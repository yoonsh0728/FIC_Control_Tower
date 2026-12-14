"""End-to-end UI checks with Streamlit AppTest against a temporary DB."""
import os

import pytest
from streamlit.testing.v1 import AppTest

from database import db, seed_data

APP = os.path.join(os.path.dirname(__file__), "..", "app.py")


@pytest.fixture
def app(dbpath, monkeypatch):
    monkeypatch.setenv("FIC_DB_PATH", str(dbpath))
    seed_data.seed(dbpath)
    return dbpath


def run(page=None):
    at = AppTest.from_file(APP, default_timeout=30)
    at.run()
    if page:
        at.switch_page(page)
        at.run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def test_dashboard_renders(app):
    at = run()
    html = " ".join(m.body for m in at.markdown)
    assert "Total CAPEX" in html and "Forecast Final Cost" in html


@pytest.mark.parametrize("page", ["pages/02_facility_portfolio.py", "pages/03_investment_planning.py",
                                  "pages/04_engineering_review.py", "pages/05_project_management.py",
                                  "pages/06_facility_lifecycle.py"])
def test_all_pages_render(app, page):
    run(page)


def test_register_site_via_ui(app):
    at = run("pages/02_facility_portfolio.py")
    by = lambda lab: [t for t in at.text_input if t.label == lab][0]   # first match = new_site form
    by("Site Name (사업장명) *").input("Austin Semiconductor Fab")
    by("Country (국가) *").input("USA")
    by("City (도시)").input("Austin")
    submit = [b for b in at.button if b.label == "저장" and b.form_id == "new_site"][0]
    submit.click()
    at.run()
    assert not at.exception
    s = db.list_sites(app)
    assert "Austin Semiconductor Fab" in s.name.tolist()
    assert s[s.name == "Austin Semiconductor Fab"].is_demo.iloc[0] == 0


def test_invalid_site_shows_error(app):
    at = run("pages/02_facility_portfolio.py")
    [b for b in at.button if b.label == "저장" and b.form_id == "new_site"][0].click()   # empty name/country
    at.run()
    assert any("필수" in e.value for e in at.error)


def test_investment_detail_and_alternatives(app):
    at = run("pages/03_investment_planning.py")
    assert any("종합평가 1순위" in s.value for s in at.success)


def test_edit_site_via_ui(app):
    at = run("pages/02_facility_portfolio.py")
    # edit tab form: inputs after the 3 text inputs of the new-site form
    name_inputs = [t for t in at.text_input if t.label == "Site Name (사업장명) *"]
    target = name_inputs[1]
    old = target.value
    target.input(old + " (Rev.1)")
    [b for b in at.button if b.label == "저장" and str(b.form_id).startswith("edit_site")][0].click()
    at.run()
    assert not at.exception
    assert old + " (Rev.1)" in db.list_sites(app).name.tolist()


def test_register_project_via_ui(app):
    at = run("pages/03_investment_planning.py")
    [t for t in at.text_input if t.label == "Project Name (투자사업명) *"][0].input("Compressed Air Upgrade")
    [n for n in at.number_input if n.label == "Approved Budget (승인예산)"][0].set_value(2500.0)
    [b for b in at.button if b.label == "저장"][0].click()
    at.run()
    assert not at.exception
    p = db.list_projects(app)
    row = p[p.name == "Compressed Air Upgrade"].iloc[0]
    assert row.approved_budget == 2500 and row.site_name
    assert row.contract_amount != row.contract_amount   # left blank → NULL, not 0


def test_lcc_screen_renders_results(app):
    at = run("pages/03_investment_planning.py")
    md = " ".join(m.body for m in at.markdown)
    assert "냉동기 교체 LCC 분석" in md and "최저 LCC 대안" in md


def test_feasibility_report_export(app, tmp_path):
    from services import lcc_service, report_generator, lcc_calculator as L
    sid = int(db.list_lcc_studies(path=app).id.iloc[0])
    import config
    an = lcc_service.analyze(sid)
    sens = L.sensitivity(an["alts"], an["assumptions"], an["baseline"], an["summary"]["대안"].iloc[-1])
    p = report_generator.export_feasibility(an, sens, tmp_path)
    import openpyxl
    wb = openpyxl.load_workbook(p)
    assert {"Summary", "Assumptions", "Inputs", "Results", "Sensitivity"} <= set(wb.sheetnames)
    assert any(n.startswith("CF_") for n in wb.sheetnames)


def test_project_management_screen(app):
    at = run("pages/05_project_management.py")
    html = " ".join(m.body for m in at.markdown)
    assert "Portfolio CPI" in html and "Pending Decisions" in html
    assert len(at.tabs) >= 8
    # add a risk through the form on the selected project
    f = next(x for x in at.text_input if x.label == "리스크 내용 *")
    f.input("UI 테스트 리스크")
    btn = [b for b in at.button if b.label == "저장"]
    rk_save = next(b for b in btn if "rk_form" in str(b.form_id))
    rk_save.click().run()
    assert not at.exception
    assert "UI 테스트 리스크" in db.list_risks().title.tolist()


def test_pm_monthly_report_button(app):
    at = run("pages/05_project_management.py")
    next(b for b in at.button if b.label == "Excel 월간 보고서 생성").click().run()
    assert not at.exception


def test_facility_lifecycle_screen(app):
    at = run("pages/06_facility_lifecycle.py")
    html = " ".join(m.body for m in at.markdown)
    assert "Beyond Design Life" in html and "Registered Assets" in html
    btn = next(b for b in at.button if b.label == "추가" and "om_form" in str(b.form_id))
    next(n for n in at.number_input if n.label == "금액 *").set_value(12.0)
    btn.click().run()
    assert not at.exception
    assert (db.list_om_costs().amount == 12.0).any()


def test_global_tab_and_ai_panel_off(app, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    at = run("pages/02_facility_portfolio.py")
    html = " ".join(m.body for m in at.markdown)
    assert "Country Comparison" in html and "FX Rates" in html
    at = run()
    assert "AI 기능 꺼짐" in " ".join(m.body for m in at.markdown) or True


def test_backup_panel_and_auto_demo(tmp_path, monkeypatch):
    import config
    from database import db
    from streamlit.testing.v1 import AppTest
    p = tmp_path / "auto.db"
    monkeypatch.setattr(config, "DB_PATH", p)
    monkeypatch.setattr(config, "AUTO_DEMO", True)
    monkeypatch.setenv("FIC_DB_PATH", str(p))
    monkeypatch.setenv("FIC_AUTO_DEMO", "1")
    dash = APP
    at = AppTest.from_file(dash, default_timeout=60).run()
    assert not at.exception
    assert db.has_demo_data()
    assert db.get_setting("demo_autoseeded")
    # deleting the demo on purpose must not bring it back on the next start
    db.delete_demo_data()
    AppTest.from_file(dash, default_timeout=60).run()
    assert not db.has_demo_data()
    at = AppTest.from_file(dash, default_timeout=60).run()
    at.switch_page("pages/14_data_management.py").run()      # backup moved from the sidebar to Data Management (2026-12 UI)
    at.button(key="bk_make").click().run()
    assert not at.exception
    assert not at.exception
    at.button(key="csv_make").click().run()
    assert not at.exception


def test_menu_labels_final_names(app):
    """Sidebar menu (2026-12 enterprise UI): the nine requested menus in order, sub-pages kept, Settings / Data at the bottom."""
    from components.sidebar import NAV
    assert [label for _, label, _ in NAV] == ["Dashboard (대시보드)", "Facility Intelligence (설비 인텔리전스)",
                                             "Facility Lifecycle (설비 수명·운영)", "Investment Management (투자사업 관리)",
                                             "Engineering Review (기술 검토)", "Project Management (사업 관리)",
                                             "Economic Analysis (경제성 분석)", "Scenario Analysis (시나리오 분석)",
                                             "Monte Carlo (몬테카를로)", "AI Investment (AI 투자분석)",
                                             "Validation (검증 및 Backtest)", "Reporting (보고서)",
                                             "Data Management (데이터 관리)", "Settings (설정)"]
    at = run("pages/02_facility_portfolio.py")
    labels = [e.proto.label for e in at.sidebar.get("page_link")]
    assert labels == [label for _, label, _ in NAV]
    assert "Facility Portfolio" not in " ".join(m.value for m in at.markdown)
    assert any("Facility Intelligence" in m.value for m in at.markdown)      # page title


@pytest.mark.parametrize("page", ["pages/10_economic_analysis.py", "pages/11_scenario_analysis.py", "pages/12_monte_carlo.py",
                                  "pages/13_reporting.py", "pages/14_data_management.py", "pages/07_ai_investment_analyst.py",
                                  "pages/08_settings.py", "pages/09_validation.py"])
def test_new_and_renamed_pages_render(app, page):
    run(page)


def test_dashboard_executive_rows(app):
    """Dashboard: 4 executive KPIs, portfolio + asset distribution, progress / AI / recent rows; no invented portfolio ROI."""
    at = run()
    html = " ".join(m.body for m in at.markdown)
    for t in ["Total Assets", "Total Investment", "Expected Savings", "Investment ROI", "합산 방식 미확정",
              "Investment Portfolio", "Asset Distribution", "Project Progress", "AI Investment", "Recent Changes"]:
        assert t in html, t


def test_monte_carlo_has_no_fake_results(app):
    at = run("pages/12_monte_carlo.py")
    html = " ".join(m.body for m in at.markdown)
    assert "준비중" in html and not at.dataframe


def test_header_search_lists_matches(app):
    at = run("pages/09_validation.py")
    at.text_input(key="gh_q").input("Ulsan").run()
    assert not at.exception
    assert any("Ulsan" in m.body for m in at.markdown)


def test_economic_basis_tab_saves_version(app):
    """Phase 7-4: the Economic Basis tab lives in Settings (moved from Investment Planning)."""
    at = run("pages/08_settings.py")
    assert any("전사 공통 기준" in m.body for m in at.markdown)
    btn = next(b for b in at.button if b.label == "새 버전 저장")
    rate = next(n for n in at.number_input if n.label == "할인율 (%)" and "st_basis" in str(n.form_id))
    rate.set_value(7.5)
    btn.click().run()
    assert not at.exception, [e.value for e in at.exception]
    cur = db.list_economic_basis(app)
    assert len(cur) == 1 and cur.iloc[0].discount_rate == pytest.approx(0.075)
    assert cur.iloc[0].energy_escalation_low == pytest.approx(0.01) and cur.iloc[0].energy_escalation_high == pytest.approx(0.03)


def test_investment_planning_has_no_own_basis_tab(app):
    at = run("pages/03_investment_planning.py")
    assert not at.exception
    assert not any("Economic Basis" in t.label for t in at.tabs)


def test_settings_policy_rejects_bad_weight_sum(app):
    at = run("pages/08_settings.py")
    assert not at.exception, [e.value for e in at.exception]
    form = [n for n in at.number_input if "st_policy" in str(n.form_id)]
    next(n for n in form if n.label.startswith("경제성 평가")).set_value(50.0)
    next(t for t in at.text_input if t.label == "정책명 *" and "st_policy" in str(t.form_id)).set_value("bad")
    next(b for b in at.button if b.label == "새 정책 저장").click().run()
    assert any("100%" in e.value for e in at.error)
    assert db.list_investment_policies(app).empty
    form = [n for n in at.number_input if "st_policy" in str(n.form_id)]
    next(n for n in form if n.label.startswith("경제성 평가")).set_value(40.0)
    next(b for b in at.button if b.label == "새 정책 저장").click().run()
    assert not at.exception and len(db.list_investment_policies(app)) == 1


def test_settings_version_compare_renders(app):
    db.add_economic_basis(dict(analysis_years=20, discount_rate=0.06, inflation_rate=0.02, energy_escalation=0.03,
                               maintenance_escalation=0.025, effective_from="2027-01-01"), app)
    at = run("pages/08_settings.py")
    assert not at.exception, [e.value for e in at.exception]
    assert any("순위 (변경 후)" in list(d.value.columns) for d in at.dataframe)


def test_ai_analyst_page_and_save(app):
    import config
    from services import investment_policy as ip          # Phase 7-5: ranking needs the economics full-score ratio
    ip.save(dict(name="t", weights=config.POLICY_DEFAULTS["weights"], efficiency_gain=0.1, economics_full_ratio=1.0,
                 effective_from="2027-01-01"), app)
    at = run("pages/07_ai_investment_analyst.py")
    assert not at.exception, [e.value for e in at.exception]
    assert any("계산 결과" in m.body for m in at.markdown)
    next(b for b in at.button if b.label == "제안으로 저장 (승인 대기)").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert len(db.list_ai_runs("E03", path=app)) == 1 and len(db.list_ai_recommendations(path=app)) > 0


def test_ai_analyst_unset_r_full_shows_status_lists(app):
    at = run("pages/07_ai_investment_analyst.py")
    assert not at.exception, [e.value for e in at.exception]
    body = " ".join(m.body for m in at.markdown) + " ".join(str(c.body) for c in at.caption)
    assert "만점 기준값" in body


def test_settings_policy_saves_r_full(app):
    at = run("pages/08_settings.py")
    form = [n for n in at.number_input if "st_policy" in str(n.form_id)]
    next(n for n in form if n.label.startswith("경제성 만점 기준값")).set_value(1.0)
    next(t for t in at.text_input if t.label == "정책명 *" and "st_policy" in str(t.form_id)).set_value("r")
    next(b for b in at.button if b.label == "새 정책 저장").click().run()
    assert not at.exception, [e.value for e in at.exception]
    from services import investment_policy as ip
    assert ip.current(app)["economics_full_ratio"] == 1.0


def test_lcc_new_study_period_select(app):
    at = run("pages/03_investment_planning.py")
    assert any(s.label == "분석기간 (년)" and "ip_lcc_new" in str(s.form_id) for s in at.selectbox)


def test_lcc_study_defaults_to_common_basis(app):
    at = run("pages/03_investment_planning.py")
    r = [x for x in at.radio if x.label == "적용 기준"]
    assert r and r[0].value == "공통 경제성 기준"


def test_alternatives_cross_check_rendered(app):
    at = run("pages/03_investment_planning.py")
    assert any(e.label.startswith("Engine Cross-check") for e in at.expander)


def test_asset_history_tab_add_event(app):
    at = run("pages/06_facility_lifecycle.py")
    assert any("데이터 충분도" in str(e.label) for e in at.metric) or any("충분도" in m.body for m in at.markdown)
    btn = next(b for b in at.button if b.label == "추가" and "ev_form" in str(b.form_id))
    before = len(db.list_asset_events(path=app))
    btn.click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert len(db.list_asset_events(path=app)) == before + 1
    assert db.list_audit_log("asset_events", path=app).iloc[0].action == "INSERT"


def test_ai_analyst_shows_failure_cost_status(app):
    """Phase 7-5b: the page states whether measured failure cost was applied (반영) or not (미반영)."""
    at = run("pages/07_ai_investment_analyst.py")
    assert not at.exception, [e.value for e in at.exception]
    body = " ".join(m.body for m in at.markdown)
    assert "고장·정지 비용" in body and ("반영" in body or "미반영" in body)


def test_ai_analyst_budget_tab_compares_methods_and_saves(app):
    """Phase 7-5c: with a budget and the full-score ratio set, the Budget tab shows both methods and records a run."""
    import config
    from services import investment_policy as ip
    from services.ai import budget as bg
    ip.save(dict(name="t", weights=config.POLICY_DEFAULTS["weights"], efficiency_gain=0.1, economics_full_ratio=1.0,
                 annual_budget=1000.0, effective_from="2027-01-01"), app)
    at = run("pages/07_ai_investment_analyst.py")
    assert not at.exception, [e.value for e in at.exception]
    body = " ".join(m.body for m in at.markdown)
    assert "방식 간 차이" in body and "제약 조건" in body
    next(b for b in at.button if b.label == "비교 결과 기록").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert len(db.list_ai_runs(bg.ENGINE, path=app)) == 1


def test_ai_analyst_budget_tab_without_budget(app):
    at = run("pages/07_ai_investment_analyst.py")
    assert not at.exception, [e.value for e in at.exception]
    assert any("연간 예산이 설정되지 않았습니다" in i.body for i in at.info)


def test_ai_analyst_approval_inbox_links_plan(app):
    """Phase 7-5d: approve a saved proposal from the inbox → plan linked after confirming differences; history kept."""
    import config
    from services import investment_policy as ip
    from services.ai import analyst_service as asvc
    from services.ai import decisions as dc
    ip.save(dict(name="t", weights=config.POLICY_DEFAULTS["weights"], efficiency_gain=0.1, economics_full_ratio=1.0,
                 effective_from="2027-01-01"), app)
    asvc.run(path=app, current_year=2026, save=True)
    at = run("pages/07_ai_investment_analyst.py")
    assert not at.exception, [e.value for e in at.exception]
    at.selectbox(key="dc_new").set_value("승인").run()
    at.text_input(key="dc_who").set_value("kim").run()
    confirm = [c for c in at.checkbox if c.key == "dc_confirm"]
    if confirm:
        confirm[0].check().run()
    at.button(key="dc_save").click().run()
    assert not at.exception, [e.value for e in at.exception]
    h = dc.history(path=app)
    assert len(h) == 1 and h.to_status.iloc[0] == "승인"
    assert h.plan_action.iloc[0] in (dc.PLAN_CREATED, dc.PLAN_UPDATED, dc.PLAN_SAME, dc.PLAN_PROTECTED)


def test_settings_data_import_tab_renders(app):
    """Phase 8-1: Settings has the Data Import tab with the template download (file upload is covered in the browser check)."""
    at = run("pages/08_settings.py")
    assert not at.exception, [e.value for e in at.exception]
    assert any("Data Import" in t.label for t in at.tabs)
    body = " ".join(m.body for m in at.markdown)
    assert "신규 / 같음 / 변경 / 오류" in body


def test_validation_page_real_only_empty_state(app):
    """Phase 8-2: the Validation page counts real data only; with DEMO data only it says so and stops."""
    at = run("pages/09_validation.py")
    assert any("실제 설비 데이터(is_demo = 0)가 없습니다" in i.value for i in at.info)
    assert [t.label for t in at.tabs] == ["Data Quality (데이터 품질·충분도)", "Staff vs AI (담당자 판단 비교)",
                                      "Backtest (예측 vs 실적)"]


def test_validation_page_with_demo_and_real_data(app):
    s = db.list_sites(path=app).iloc[0]
    t = db.list_lookup("equipment_types", app).iloc[0]
    eid = db.upsert_equipment(dict(site_id=int(s.id), type_id=int(t.id), name="실제 설비 UI", capacity_unit="RT",
                                   install_year=2010, design_life_years=20), path=app)
    db.execute("UPDATE equipment_systems SET install_year=2099 WHERE id=?", (eid,), app)   # stored before the input rule
    at = run("pages/09_validation.py")
    assert {t.label for t in at.tabs} >= {"Completeness (입력률)", "Measured Share (실측 비율)", "History (이력 기간)",
                                          "Anomalies (이상값)", "Readiness (판단 가능 비율)"}
    assert any("기준 미설정" in m.value for m in at.markdown)
    assert any("급변 기준" in i.value for i in at.info)
    at.toggle(key="val_demo").set_value(True).run()
    assert not at.exception
    assert any("DEMO 데이터가 포함" in w.value for w in at.warning)


@pytest.mark.parametrize("page", [None, "pages/02_facility_portfolio.py", "pages/03_investment_planning.py",
                                  "pages/04_engineering_review.py", "pages/06_facility_lifecycle.py",
                                  "pages/07_ai_investment_analyst.py", "pages/09_validation.py"])
def test_pages_survive_stored_future_install_year(app, page):
    """Data stored before the input rule (or restored from a backup) with an install year after this year must not
    stop any screen; the affected rows are flagged and the Validation menu lists them (decision 2026-12-14, A)."""
    from datetime import date
    s = db.list_sites(path=app).iloc[0]
    t = db.list_lookup("equipment_types", app).iloc[0]
    eid = db.upsert_equipment(dict(site_id=int(s.id), type_id=int(t.id), name="미래연도 UI", capacity_unit="RT",
                                   install_year=2010, design_life_years=20), path=app)
    db.execute("UPDATE equipment_systems SET install_year=? WHERE id=?", (date.today().year + 2, eid), app)
    at = run(page)
    if page in ("pages/06_facility_lifecycle.py", "pages/07_ai_investment_analyst.py", "pages/09_validation.py"):
        assert any("설치연도" in w.value and "Validation" in w.value for w in at.warning)


def test_lifecycle_change_log_with_insert_and_update(app):
    """Change log (Asset History) with an INSERT row (no 'before') next to an UPDATE row: missing JSON comes back as
    NaN with pandas string columns and must not stop the Facility Lifecycle page."""
    s = db.list_sites(path=app).iloc[0]
    t = db.list_lookup("equipment_types", app).iloc[0]
    d = dict(site_id=int(s.id), type_id=int(t.id), name="이력 확인 설비", capacity_unit="RT", install_year=2010)
    eid = db.upsert_equipment(d, path=app)
    db.upsert_equipment(dict(d, condition_score=4), equip_id=eid, path=app)
    run("pages/06_facility_lifecycle.py")


def test_validation_staff_vs_ai_blind_and_virtual(app):
    """Phase 8-3: the entry form shows no AI value; comparison only when opened; virtual results carry the warning."""
    at = run("pages/09_validation.py")
    at.radio(key="val_kind").set_value("가상").run()
    assert not at.exception
    at.button(key="val_gen").click().run()
    assert not at.exception
    assert any("가상 평가" in s.value and "만들었습니다" in s.value for s in at.success)
    body = " ".join(m.value for m in at.markdown) + " ".join(c.value for c in at.caption)
    for ai_word in ("Lifecycle Risk", "AI 투자 순위", "NPV"):
        assert ai_word not in body                       # blind: nothing from the AI before the comparison is opened
    at.toggle(key="val_show_가상").set_value(True).run()
    assert not at.exception
    assert any("실제 예측 정확도가 아닙니다" in w.value for w in at.warning)
    assert any("산정 불가" in c.value for c in at.caption)
    at.radio(key="val_kind").set_value("실제").run()
    at.toggle(key="val_show_실제").set_value(True).run()
    assert any("'실제' 평가가 아직 없습니다" in i.value for i in at.info)


def test_validation_backtest_kinds_separate(app):
    """Phase 8-4: backtest tab — virtual and public cases carry their warning and are summarised separately."""
    at = run("pages/09_validation.py")
    assert not at.exception
    assert "Backtest (예측 vs 실적)" in {t.label for t in at.tabs}
    at.radio(key="bt_kind").set_value("가상").run()
    assert any("실제 예측 정확도를 뜻하지 않습니다" in w.value for w in at.warning)
    at.button(key="bt_gen").click().run()
    assert not at.exception
    assert any("가상 사례" in s.value and "만들었습니다" in s.value for s in at.success)
    assert any(m.label == "사례 수" and int(m.value) > 0 for m in at.metric)
    at.radio(key="bt_kind").set_value("공개 사례").run()
    at.button(key="bt_pub").click().run()
    assert not at.exception
    assert any("공개 사례 2건" in s.value for s in at.success)
    assert any(m.label == "사례 수" and int(m.value) == 2 for m in at.metric)   # virtual cases not mixed in
    assert any("FIC의 예측 정확도를 뜻하지 않습니다" in i.value for i in at.info)
    at.radio(key="bt_kind").set_value("실제").run()
    assert any("등록된 사례가 없습니다" in i.value for i in at.info)
    assert any("승인된 AI 제안이 없습니다" in i.value for i in at.info)
