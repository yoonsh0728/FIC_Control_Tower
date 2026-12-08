"""Phase 4: project control calculations, registers and validation."""
from datetime import date

import pandas as pd
import pytest

from database import db, seed_data
from services import pm_service, report_generator
from services import project_control as pcx


def _plans(vals, start="2026-01"):
    return pd.DataFrame({"month": pd.period_range(start, periods=len(vals), freq="M").astype(str), "planned_amount": vals})


def _acts(vals, start="2026-01"):
    return pd.DataFrame({"month": pd.period_range(start, periods=len(vals), freq="M").astype(str), "amount": vals})


def test_evm_hand_calc():
    e = pcx.evm(1000, 40, _plans([100, 200, 300, 400]), _acts([120, 250]))
    assert e.as_of == "2026-02"
    assert e.pv == 300 and e.ac == 370 and e.ev == 400
    assert e.cv == 30 and e.sv == 100
    assert e.cpi == pytest.approx(400 / 370) and e.spi == pytest.approx(400 / 300)
    assert e.eac == pytest.approx(1000 / (400 / 370)) and e.vac == pytest.approx(1000 - 925)
    assert e.tcpi == pytest.approx(600 / 630)
    assert e.notes == []


def test_evm_validation_and_notes():
    with pytest.raises(ValueError):
        pcx.evm(None, 10, _plans([1]), _acts([1]))
    with pytest.raises(ValueError):
        pcx.evm(100, 120, _plans([100]), _acts([1]))
    with pytest.raises(ValueError):
        pcx.evm(100, 10, pd.DataFrame(columns=["month", "planned_amount"]), _acts([1]))
    e = pcx.evm(1000, 0, _plans([100], "2026-05"), _acts([0], "2026-01"))
    assert e.cpi is None and e.spi is None and e.eac is None          # AC=0, PV=0 → not computed
    assert any("BAC" in n for n in e.notes)                             # plan total ≠ BAC flagged


def test_scurve_leaves_future_actuals_blank():
    sc = pcx.scurve(_plans([100, 100, 100]), _acts([90]))
    assert sc.cum_plan.tolist() == [100, 200, 300]
    assert sc.cum_actual.iloc[0] == 90 and sc.cum_actual.iloc[1:].isna().all()


def test_milestone_status():
    t = date(2026, 12, 8)
    assert pcx.milestone_status("2026-10-01", None, "2026-09-28", t) == ("완료", -3)
    assert pcx.milestone_status("2026-10-01", None, "2026-10-21", t) == ("완료(지연)", 20)
    assert pcx.milestone_status("2026-12-30", "2027-01-09", None, t) == ("지연 예상", 10)
    assert pcx.milestone_status("2026-12-01", None, None, t) == ("기한 경과", 7)
    assert pcx.milestone_status("2027-03-01", None, None, t) == ("예정", None)
    assert pcx.milestone_status("2027-03-01", float("nan"), float("nan"), t) == ("예정", None)


def test_change_summary_and_ratios():
    cos = pd.DataFrame({"amount": [250, 100, 180, -30, 50], "schedule_days": [10, 0, 14, 0, 5],
                        "status": ["승인", "승인", "검토중", "승인", "반려"]})
    s = pcx.change_summary(cos)
    assert s["approved"] == 320 and s["pending"] == 180 and s["rejected"] == 50
    assert s["approved_days"] == 10 and s["pending_count"] == 1
    assert pcx.award_ratio(7800, 8300) == pytest.approx(93.976, abs=1e-3)
    assert pcx.award_ratio(100, 0) is None and pcx.award_ratio(None, 100) is None
    assert pcx.exposure(9450, 180) == 9630


def test_register_validation(dbpath):
    seed_data.seed(dbpath)
    pid = int(db.list_projects(dbpath).id.iloc[0])
    with pytest.raises(db.ValidationError):
        db.upsert_contract(dict(project_id=pid, title="X", status="이행중"), path=dbpath)       # signed w/o amount
    with pytest.raises(db.ValidationError):
        db.upsert_contract(dict(project_id=pid, title="X", contract_amount=-1), path=dbpath)
    with pytest.raises(db.ValidationError):
        db.upsert_change_order(dict(project_id=pid, title="X", reason="설계변경", amount=10, status="승인"), path=dbpath)
    with pytest.raises(db.ValidationError):
        db.upsert_change_order(dict(project_id=pid, title="X", reason="설계변경", amount=None), path=dbpath)
    with pytest.raises(db.ValidationError):
        db.upsert_milestone(dict(project_id=pid, name="X", planned_date="2026-13-01"), path=dbpath)
    with pytest.raises(db.ValidationError):
        db.set_monthly_plan(pid, "2026-7", 10, dbpath)
    with pytest.raises(db.ValidationError):
        db.set_monthly_actual(pid, "2026-07", -5, dbpath)
    with pytest.raises(db.ValidationError):
        db.upsert_decision(dict(project_id=pid, title="X", status="승인"), path=dbpath)
    with pytest.raises(db.ValidationError):
        db.upsert_risk(dict(project_id=pid, category="예산", title="X", likelihood=6, impact=1), path=dbpath)
    oid = db.upsert_change_order(dict(project_id=pid, title="감액", reason="설계변경", amount=-20, status="승인",
                                      decided_date="2026-01-02", rationale="VE"), path=dbpath)
    assert db.list_change_orders(pid, dbpath).set_index("id").amount[oid] == -20
    db.set_monthly_plan(pid, "2030-01", 10, dbpath)
    db.set_monthly_plan(pid, "2030-01", 25, dbpath)                       # upsert, no duplicate
    pl = db.list_monthly_plans(pid, dbpath)
    assert (pl.month == "2030-01").sum() == 1 and pl.set_index("month").planned_amount["2030-01"] == 25


def test_demo_bundle_matches_hand_calc(dbpath, monkeypatch):
    seed_data.seed(dbpath)
    P = db.list_projects(dbpath).set_index("name")
    b = pm_service.project_bundle(int(P.loc["Chiller Plant Replacement", "id"]))
    e = b["evm"]
    assert (e.as_of, e.pv, e.ev, e.ac) == ("2026-11", 6700, 5225, 4300)
    assert e.cpi == pytest.approx(5225 / 4300) and e.spi == pytest.approx(5225 / 6700)
    assert b["checks"] == []                                             # registers reconcile with project fields
    assert b["change_summary"]["approved"] == 350 and b["exposure"] == 9450 + 180
    assert e.notes == []                                                 # plan total == BAC
    t = pm_service.portfolio_table()
    assert t.set_index("name").CPI.isna()["GMP Test Building"]           # no budget → no EVM, nothing invented
    assert len(report_generator.monthly_text(b)) >= 5


def test_reconciliation_check_and_sync(dbpath):
    seed_data.seed(dbpath)
    pid = int(db.list_projects(dbpath).set_index("name").id["Chiller Plant Replacement"])
    db.upsert_change_order(dict(project_id=pid, title="추가", reason="기타", amount=40, status="승인",
                                decided_date="2026-12-01", rationale="t"), path=dbpath)
    b = pm_service.project_bundle(pid)
    assert [k for k, _, _ in b["checks"]] == ["change"]
    db.sync_project_controls(pid, change_amount=b["checks"][0][1], path=dbpath)
    assert pm_service.project_bundle(pid)["checks"] == []
    assert db.get_project(pid, dbpath)["change_amount"] == 390


def test_monthly_report_export(dbpath, tmp_path):
    seed_data.seed(dbpath)
    bs = [pm_service.project_bundle(int(i)) for i in db.list_projects(dbpath).id]
    path = report_generator.export_monthly_report(bs, "2026-12", tmp_path)
    x = pd.ExcelFile(path)
    assert x.sheet_names == ["Cover", "Narrative", "Cost", "EVM", "Milestones", "Changes", "Risks", "Decisions"]
    assert len(pd.read_excel(x, "EVM")) == 3


def test_demo_delete_cascades(dbpath):
    seed_data.seed(dbpath)
    db.delete_demo_data(dbpath)
    for t in ("contracts", "change_orders", "milestones", "monthly_plans", "decisions"):
        assert db.query_df(f"SELECT COUNT(*) n FROM {t}", path=dbpath).n[0] == 0
