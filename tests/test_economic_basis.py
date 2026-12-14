"""Phase 7-2: common economic basis — versioning, defaults, differences, engine cross-check."""
import pytest

from database import db, seed_data
from services import economic_basis as eb
from services import investment_analyzer as ia
from services import lcc_calculator as L


def test_default_when_unset_equals_policy_defaults(dbpath):
    """Phase 7-4 decision (2026-12-14): the unset default is config.ECON_DEFAULTS (15y · 5% · energy 2%),
    no longer the LCC engine's dataclass defaults (20y · 6% · 3%)."""
    import config
    cur = eb.current(dbpath)
    assert cur["version"] is None and cur["source"] == "기본값 (미설정)"
    d = config.ECON_DEFAULTS
    assert cur["assumptions"] == L.Assumptions(d["analysis_years"], d["discount_rate"], d["inflation_rate"],
                                               d["energy_escalation"], d["maintenance_escalation"], d["basis"])


def test_versions_are_insert_only(dbpath):
    v1 = db.add_economic_basis(dict(analysis_years=15, discount_rate=0.05, inflation_rate=0.02, energy_escalation=0.03,
                                    maintenance_escalation=0.025, basis="nominal", effective_from="2027-01-01"), dbpath)
    v2 = db.add_economic_basis(dict(analysis_years=20, discount_rate=0.07, inflation_rate=0.02, energy_escalation=0.03,
                                    maintenance_escalation=0.025, basis="real", effective_from="2027-07-01",
                                    approved_by="CFO", notes="WACC"), dbpath)
    assert v2 > v1
    cur = eb.current(dbpath)
    assert cur["version"] == v2 and cur["assumptions"].discount_rate == 0.07 and cur["assumptions"].basis == "real"
    assert len(db.list_economic_basis(dbpath)) == 2          # v1 kept


@pytest.mark.parametrize("bad", [dict(analysis_years=0), dict(discount_rate=-0.01), dict(discount_rate=1.2),
                                 dict(basis="x"), dict(effective_from="2027-13-01"), dict(effective_from="")])
def test_basis_validation(dbpath, bad):
    d = dict(analysis_years=20, discount_rate=0.06, inflation_rate=0.02, energy_escalation=0.03,
             maintenance_escalation=0.025, basis="nominal", effective_from="2027-01-01") | bad
    with pytest.raises(db.ValidationError):
        db.add_economic_basis(d, dbpath)


def test_differences_listed():
    cur = {"version": 3, "assumptions": L.Assumptions(20, 0.06, 0.02, 0.03, 0.025, "nominal")}
    assert eb.differences(L.Assumptions(20, 0.06, 0.02, 0.03, 0.025, "nominal"), cur) == []
    d = eb.differences(L.Assumptions(15, 0.05, 0.02, 0.03, 0.025, "real"), cur)
    assert len(d) == 3 and any("할인율 5.0% (공통 6.0%)" in x for x in d)


ALTS = [ia.AltInput("A안: 기존 설비 유지", 0, 900, 300, 20, 0, 4, 2, 2),
        ia.AltInput("B안: 교체", 4200, 700, 120, 20, 0, 3, 4, 3),
        ia.AltInput("C안: 고효율", 5600, 480, 110, 10, 150, 2, 5, 4)]


@pytest.mark.parametrize("base", [None, "A안: 기존 설비 유지"])
def test_engines_agree_on_same_terms(base):
    """Constant cash flows through the LCC engine (escalation 0) must reproduce the screen NPV exactly."""
    cur = {"version": None, "assumptions": L.Assumptions(20, 0.06, 0.02, 0.03, 0.025, "nominal")}
    xc = eb.cross_check(ALTS, 15, 0.05, base, cur)
    assert len(xc) == (2 if base else 3)
    assert (xc["일치"] == "일치").all()
    assert xc["화면 NPV (일정 현금흐름)"].values == pytest.approx(xc["LCC 엔진 NPV (같은 조건)"].values, abs=1e-6)


def test_cross_check_uses_common_basis():
    a = L.Assumptions(20, 0.06, 0.02, 0.03, 0.025, "nominal")
    xc = eb.cross_check(ALTS, 15, 0.05, "A안: 기존 설비 유지", {"version": 1, "assumptions": a})
    la = [eb.to_lcc(x) for x in ALTS]
    direct = {r.label: r.npv for r in L.compare(la, a, "A안: 기존 설비 유지")}
    for _, r in xc.iterrows():
        assert r["공통 기준 NPV"] == pytest.approx(direct[r["대안"]])


def test_demo_data_engines_agree(dbpath):
    seed_data.seed(dbpath)
    cur = eb.current(dbpath)
    for p in db.list_projects(dbpath).itertuples():
        al = db.list_alternatives(int(p.id), dbpath)
        if al.empty:
            continue
        ins = [ia.AltInput(r.label, r.initial_capex, r.annual_energy_cost, r.annual_maintenance_cost, r.annual_other_opex,
                           r.annual_benefit, r.production_impact, r.operational_stability, r.expandability) for r in al.itertuples()]
        assert (eb.cross_check(ins, 15, 0.05, None, cur)["일치"] == "일치").all()
