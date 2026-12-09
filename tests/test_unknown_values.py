"""Unknown (모름) handling: NULL stays NULL through forms, and screens show 미입력 / 판단불가 instead of None.

No DB schema or calculation change — these tests pin the UI behaviour only.
"""
import os

import pytest
from streamlit.testing.v1 import AppTest

from database import db, seed_data
from services.lifecycle_calculator import asset_lifecycle

APP = os.path.join(os.path.dirname(__file__), "..", "app.py")


@pytest.fixture
def app(dbpath, monkeypatch):
    monkeypatch.setenv("FIC_DB_PATH", str(dbpath))
    seed_data.seed(dbpath)
    return dbpath


def run(page):
    at = AppTest.from_file(APP, default_timeout=30)
    at.run()
    at.switch_page(page)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def _site(app, name, **kw):
    return db.create_site(dict(name=name, country="KR", **kw), app)


def _equipment(app, sid, name, **kw):
    t = db.list_lookup("equipment_types", app).iloc[0]
    return db.upsert_equipment(dict(site_id=sid, type_id=int(t.id), name=name, capacity_unit="kW", **kw), None, app)


def _texts(at):
    out = [m.body for m in at.markdown] + [i.value for i in at.info] + [c.value for c in at.caption]
    out += [str(e.label) for e in at.expander]
    for df in at.dataframe:
        out += df.value.astype(str).values.ravel().tolist()
    return " ".join(map(str, out))


# ---------------------------------------------------------------- site
def test_new_site_saves_null_year_and_aging(app):
    at = run("pages/02_facility_portfolio.py")
    by = lambda lab: [t for t in at.text_input if t.label == lab][0]
    by("Site Name (사업장명) *").input("Unknown Year Site")
    by("Country (국가) *").input("KR")
    [b for b in at.button if b.label == "저장" and b.form_id == "new_site"][0].click()
    at.run()
    assert not at.exception
    s = db.list_sites(app).set_index("name").loc["Unknown Year Site"]
    assert s.completion_year is None or s.completion_year != s.completion_year
    assert s.aging_score is None or s.aging_score != s.aging_score


def test_edit_site_without_change_keeps_null(app):
    sid = _site(app, "Null Site")
    at = run("pages/02_facility_portfolio.py")
    at.selectbox(key="edit_site").set_value(sid).run()
    [b for b in at.button if b.label == "저장" and str(b.form_id) == f"edit_site_{sid}"][0].click()
    at.run()
    assert not at.exception
    s = db.get_site(sid, app)
    assert s["completion_year"] is None and s["aging_score"] is None


def test_site_unknown_displayed_as_not_entered(app):
    sid = _site(app, "Null Site")
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["selected_site_id"] = sid
    at.run()
    at.switch_page("pages/02_facility_portfolio.py")
    at.session_state["selected_site_id"] = sid
    at.run()
    txt = _texts(at)
    assert "노후도 미입력" in txt and "None/5" not in txt


def test_site_default_combo_listed_for_review_not_modified(app):
    sid = _site(app, "Old Default Site", completion_year=2000, aging_score=3)
    at = run("pages/02_facility_portfolio.py")
    assert any("확인 필요" in str(e.label) for e in at.expander)
    s = db.get_site(sid, app)
    assert s["completion_year"] == 2000 and s["aging_score"] == 3   # never auto-corrected


# ---------------------------------------------------------------- equipment
def _first_site(app):
    return int(db.list_sites(app).id.iloc[0])


def test_new_equipment_saves_nulls(app):
    sid = _first_site(app)
    at = run("pages/04_engineering_review.py")
    at.selectbox(key="eq_site").set_value(sid).run()
    form = [t for t in at.text_input if t.label == "설비명 *"][0]
    form.input("Unknown Pump")
    [b for b in at.button if b.label == "설비 저장"][0].click()
    at.run()
    assert not at.exception
    e = db.list_equipment(sid, app).set_index("name").loc["Unknown Pump"]
    for c in ("install_year", "design_life_years", "condition_score"):
        assert e[c] is None or e[c] != e[c], c


def test_edit_equipment_without_change_keeps_null(app):
    sid = _first_site(app)
    xid = _equipment(app, sid, "Null Chiller")
    at = run("pages/04_engineering_review.py")
    at.selectbox(key="eq_site").set_value(sid).run()
    at.selectbox(key="eq_edit").set_value(xid).run()
    [b for b in at.button if b.label == "설비 저장"][0].click()
    at.run()
    assert not at.exception
    e = db.list_equipment(sid, app).set_index("id").loc[xid]
    for c in ("install_year", "design_life_years", "condition_score"):
        assert e[c] is None or e[c] != e[c], c


def test_equipment_default_combo_listed_for_review_not_modified(app):
    sid = _first_site(app)
    xid = _equipment(app, sid, "Default Combo Boiler", install_year=2010, design_life_years=15, condition_score=3)
    at = run("pages/04_engineering_review.py")
    at.selectbox(key="eq_site").set_value(sid).run()
    assert any("확인 필요" in str(e.label) for e in at.expander)
    e = db.list_equipment(sid, app).set_index("id").loc[xid]
    assert (e.install_year, e.design_life_years, e.condition_score) == (2010, 15, 3)


# ---------------------------------------------------------------- lifecycle / risk
def test_calculation_unknown_life_and_condition():
    a = asset_lifecycle(None, None, None, 2026)
    assert a["remaining_life"] is None and a["life_state"] == "판단불가"
    assert a["risk"] is None and a["risk_level"] is None      # no arbitrary risk without condition
    b = asset_lifecycle(2010, 15, 4, 2026)                     # criticality missing -> assumed 3
    assert b["criticality"] == 3 and b["risk"] == 12


def test_lifecycle_screen_shows_judgement_impossible(app):
    sid = _first_site(app)
    _equipment(app, sid, "Null Asset")
    at = run("pages/06_facility_lifecycle.py")
    txt = _texts(at)
    assert "판단불가 (설치연도·내용연수 미입력)" in txt
    assert "판단불가 (상태 미입력)" in txt
    assert "보통(3)으로 가정" in txt and "3 (가정)" in txt
