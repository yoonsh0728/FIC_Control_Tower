"""Install year after the current year (decision 2026-12-14, option A; tests written before the fix).
- Direct input (db.upsert_equipment) and Excel import both refuse it, with the allowed range and the reason.
- Rows already stored with such a year (older data, backups) must not stop any screen: the year is treated as unusable
  for lifecycle calculations only at the call sites, and flagged. The calculators themselves are unchanged.
- The Validation menu lists these rows."""
from datetime import date

import pandas as pd
import pytest

from database import db, seed_data
from services import asset_rules as ar
from services import data_import as di
from services import lifecycle_calculator as lc
from services import lifecycle_service as ls
from services import utility_calculator as uc
from services.ai import analyst as an
from services.ai import analyst_service as svc
from services.validation import quality as q
from services.validation import quality_service as qs

CY = date.today().year


@pytest.fixture
def base(dbpath):
    seed_data.seed(dbpath)
    return dbpath


def _eq(path, **kw):
    s = db.list_sites(path=path).iloc[0]
    t = db.list_lookup("equipment_types", path).iloc[0]
    d = dict(site_id=int(s.id), type_id=int(t.id), name="미래연도 설비", capacity_unit="RT", install_year=2010,
             design_life_years=20, condition_score=3, annual_energy_cost=100.0, replacement_cost=500.0)
    d.update(kw)
    return db.upsert_equipment(d, path=path)


def _stored_future(path):
    """Simulates data saved before this rule (or restored from a backup): bypasses the input check."""
    eid = _eq(path)
    db.execute("UPDATE equipment_systems SET install_year=? WHERE id=?", (CY + 3, eid), path)
    return eid


# ------------------------------------------------------------------ input blocked
def test_direct_input_refuses_future_install_year(base):
    with pytest.raises(db.ValidationError) as e:
        _eq(base, install_year=CY + 1)
    msg = str(e.value)
    assert "설치연도" in msg and f"1950~{CY}" in msg and str(CY + 1) in msg


def test_direct_input_accepts_current_year_and_edit_is_checked_too(base):
    eid = _eq(base, install_year=CY)
    with pytest.raises(db.ValidationError):
        db.upsert_equipment(dict(db.list_equipment(path=base).set_index("id").loc[eid].to_dict(),
                                 install_year=CY + 2), equip_id=eid, path=base)


def test_import_refuses_future_install_year(base):
    s = db.list_sites(path=base).name.iloc[0]
    t = db.list_lookup("equipment_types", base).name.iloc[0]
    row = {"사업장": s, "설비명": "가져오기 미래", "설비 분류": t, "용량 단위": "RT", "설치연도": CY + 1}
    p = di.preview({di.SHEET_EQUIPMENT: pd.DataFrame([row])}, base)
    r = p["rows"][0]
    assert r["action"] == di.ERROR
    err = " ".join(r["errors"])
    assert "설치연도" in err and f"1950~{CY}" in err
    ok = di.preview({di.SHEET_EQUIPMENT: pd.DataFrame([dict(row, 설치연도=CY)])}, base)
    assert ok["rows"][0]["action"] == di.NEW


# ------------------------------------------------------------------ formulas unchanged
def test_calculators_unchanged():
    with pytest.raises(ValueError):
        lc.asset_lifecycle(CY + 1, 20, 3, CY)
    with pytest.raises(ValueError):
        uc.equipment_assessment(None, None, CY + 1, 20, 3, None, None, CY)
    assert lc.asset_lifecycle(CY - 10, 20, 3, CY)["age"] == 10


def test_future_install_rule():
    assert ar.future_install(CY + 1, CY) and not ar.future_install(CY, CY) and not ar.future_install(None, CY)
    assert not ar.future_install(float("nan"), CY)


# ------------------------------------------------------------------ stored data does not stop the screens
def test_lifecycle_assets_flags_instead_of_failing(base):
    eid = _stored_future(base)
    A = ls.assets(current_year=CY, path=base).set_index("id")
    assert bool(A.loc[eid, "install_year_error"])
    assert pd.isna(A.loc[eid, "age"]) and A.loc[eid, "life_state"] == ar.UNKNOWN
    assert int(A.loc[eid, "install_year"]) == CY + 3                 # stored value shown as is, never changed
    assert not A.drop(index=eid).install_year_error.any()


def test_other_assets_unchanged_by_flag(base):
    before = ls.assets(current_year=CY, path=base)
    _stored_future(base)
    after = ls.assets(current_year=CY, path=base)
    cols = [c for c in before.columns if c != "install_year_error"]
    pd.testing.assert_frame_equal(before[cols].reset_index(drop=True),
                                  after[after.id.isin(before.id)][cols].reset_index(drop=True), check_dtype=False)


def test_analyst_keeps_running_and_does_not_rank_the_asset(base):
    eid = _stored_future(base)
    rows = {r["id"]: r for r in svc.run(path=base, current_year=CY)["rows"]}
    r = rows[eid]
    assert r["status"] != an.READY and r["rank"] is None
    assert ar.INSTALL_YEAR_ISSUE in r["missing"]


def test_validation_lists_stored_future_install_year(base):
    eid = _stored_future(base)
    res = qs.run(path=base, current_year=CY)
    a = res["anomalies"]
    hit = a[(a.rule == q.R_FUTURE_INSTALL) & (a.equipment == "미래연도 설비")]
    assert len(hit) == 1 and int(hit.iloc[0].value) == CY + 3
    assert res["install_year_errors"] == 1


# ------------------------------------------------------------------ follow-up checks asked in review (2026-12-14)
def test_fixing_the_year_returns_the_asset_to_analysis_and_ranking(base):
    import copy
    from services import investment_policy as ip
    eid = _stored_future(base)
    pol = copy.deepcopy(ip.current(base))
    pol["economics_full_ratio"] = 1.0              # test-only value so ranking runs; the default stays unset (None)
    r = {x["id"]: x for x in svc.run(path=base, current_year=CY, policy=pol)["rows"]}[eid]
    assert r["install_year_error"] and r["rank"] is None
    row = db.list_equipment(path=base).set_index("id").loc[eid].to_dict()
    db.upsert_equipment(dict(row, install_year=CY - 12), equip_id=eid, path=base)     # corrected through the normal input
    A = ls.assets(current_year=CY, path=base).set_index("id")
    assert not A.loc[eid, "install_year_error"] and A.loc[eid, "age"] == 12
    r = {x["id"]: x for x in svc.run(path=base, current_year=CY, policy=pol)["rows"]}[eid]
    assert not r["install_year_error"] and r["status"] == an.READY and r["rank"] is not None
    assert ar.INSTALL_YEAR_ISSUE not in r["missing"]
    res = qs.run(path=base, current_year=CY)
    assert res["install_year_errors"] == 0 and (res["anomalies"].rule != q.R_FUTURE_INSTALL).all()


def test_import_with_good_and_future_rows_blocks_only_the_future_row(base):
    s = db.list_sites(path=base).name.iloc[0]
    t = db.list_lookup("equipment_types", base).name.iloc[0]
    rows = [{"사업장": s, "설비명": "정상 설비 1", "설비 분류": t, "용량 단위": "RT", "설치연도": CY - 5},
            {"사업장": s, "설비명": "미래 설비", "설비 분류": t, "용량 단위": "RT", "설치연도": CY + 1},
            {"사업장": s, "설비명": "정상 설비 2", "설비 분류": t, "용량 단위": "RT", "설치연도": CY}]
    p = di.preview({di.SHEET_EQUIPMENT: pd.DataFrame(rows)}, base)
    assert [r["action"] for r in p["rows"]] == [di.NEW, di.ERROR, di.NEW]
    with pytest.raises(di.ImportError_):            # default: errors block the whole import, nothing saved
        di.apply(p, "mixed.xlsx", path=base)
    assert not db.list_equipment(path=base).name.isin(["정상 설비 1", "정상 설비 2"]).any()
    out = di.apply(p, "mixed.xlsx", skip_errors=True, path=base)
    names = set(db.list_equipment(path=base).name)
    assert {"정상 설비 1", "정상 설비 2"} <= names and "미래 설비" not in names
    assert out["created"] == 2 and out["errors"] == 1 and out["failed"] == 0
