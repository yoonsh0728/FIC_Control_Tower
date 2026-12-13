"""Phase 7-4 (tests written before implementation): common economic basis defaults & scenarios, investment policy,
version comparison. Policy values live in config; calculation modules take them as parameters."""
import pytest

import config
from database import db, seed_data
from services import economic_basis as eb
from services import investment_policy as ip
from services import lcc_calculator as L


# ------------------------------------------------------------------ decided defaults (2026-12-14)
def test_econ_defaults_are_the_decided_values():
    d = config.ECON_DEFAULTS
    assert d["analysis_years"] == 15 and d["discount_rate"] == 0.05 and d["energy_escalation"] == 0.02
    assert d["energy_escalation_low"] == 0.01 and d["energy_escalation_high"] == 0.03
    assert config.ECON_PERIOD_OPTIONS == [10, 15, 20]


def test_current_basis_falls_back_to_config_defaults(dbpath):
    cur = eb.current(dbpath)
    a = cur["assumptions"]
    assert cur["version"] is None
    assert (a.analysis_years, a.discount_rate, a.energy_escalation) == (15, 0.05, 0.02)
    assert cur["scenarios"] == {"비관": 0.01, "기준": 0.02, "낙관": 0.03}


def test_scenario_assumptions_only_change_energy_escalation(dbpath):
    cur = eb.current(dbpath)
    sc = eb.scenario_assumptions(cur)
    assert list(sc) == ["비관", "기준", "낙관"]
    assert [s.energy_escalation for s in sc.values()] == [0.01, 0.02, 0.03]
    assert all(s.discount_rate == 0.05 and s.analysis_years == 15 for s in sc.values())


def test_saved_version_with_scenarios(dbpath):
    v = db.add_economic_basis(dict(analysis_years=20, discount_rate=0.06, inflation_rate=0.02, energy_escalation=0.025,
                                   maintenance_escalation=0.02, basis="nominal", effective_from="2027-01-01",
                                   energy_escalation_low=0.015, energy_escalation_high=0.04), dbpath)
    cur = eb.current(dbpath)
    assert cur["version"] == v and cur["scenarios"] == {"비관": 0.015, "기준": 0.025, "낙관": 0.04}


def test_scenario_order_validated(dbpath):
    with pytest.raises(db.ValidationError):            # 비관 > 기준
        db.add_economic_basis(dict(analysis_years=15, discount_rate=0.05, inflation_rate=0.02, energy_escalation=0.02,
                                   maintenance_escalation=0.02, effective_from="2027-01-01",
                                   energy_escalation_low=0.03, energy_escalation_high=0.04), dbpath)


def test_version_without_scenarios_uses_base_rate(dbpath):
    db.add_economic_basis(dict(analysis_years=15, discount_rate=0.05, inflation_rate=0.02, energy_escalation=0.02,
                               maintenance_escalation=0.02, effective_from="2027-01-01"), dbpath)
    assert eb.current(dbpath)["scenarios"] == {"비관": 0.02, "기준": 0.02, "낙관": 0.02}


def test_get_version_and_list_choices(dbpath):
    v = db.add_economic_basis(dict(analysis_years=10, discount_rate=0.07, inflation_rate=0.02, energy_escalation=0.02,
                                   maintenance_escalation=0.02, effective_from="2027-01-01"), dbpath)
    assert eb.get_version(v, dbpath)["assumptions"].analysis_years == 10
    assert eb.get_version(None, dbpath)["assumptions"].analysis_years == 15     # None = config defaults
    assert [c[0] for c in eb.version_choices(dbpath)] == [None, v]


# ------------------------------------------------------------------ version comparison
ALTS = [L.Alternative("A", 0, 1_000_000, 150, 60), L.Alternative("C", 900, 700_000, 150, 60)]


def test_compare_versions_recomputes_every_metric():
    old = L.Assumptions(15, 0.05, 0.02, 0.02, 0.025)
    new = L.Assumptions(20, 0.06, 0.02, 0.03, 0.025)
    t = eb.compare_versions(ALTS, "A", old, new)
    row = t[t["대안"] == "C"].iloc[0]
    direct_old = next(r for r in L.compare(ALTS, old, "A") if r.label == "C")
    direct_new = next(r for r in L.compare(ALTS, new, "A") if r.label == "C")
    assert row["NPV (변경 전)"] == pytest.approx(direct_old.npv) and row["NPV (변경 후)"] == pytest.approx(direct_new.npv)
    assert row["IRR% (변경 전)"] == pytest.approx(direct_old.irr_pct) and row["IRR% (변경 후)"] == pytest.approx(direct_new.irr_pct)
    assert row["LCC (변경 후)"] == pytest.approx(direct_new.lcc)
    assert row["단순 회수 (변경 후)"] == pytest.approx(direct_new.simple_payback)
    assert row["NPV 차이"] == pytest.approx(direct_new.npv - direct_old.npv)


# ------------------------------------------------------------------ investment policy
def test_policy_defaults():
    p = config.POLICY_DEFAULTS
    assert p["weights"] == {"economics": 40, "energy": 25, "stability": 20, "urgency": 15}
    assert p["annual_budget"] is None and p["assumptions"]["efficiency_gain"] == 0.10


@pytest.mark.parametrize("w", [{"economics": 40, "energy": 25, "stability": 20, "urgency": 10},
                               {"economics": 50, "energy": 25, "stability": 20, "urgency": 15},
                               {"economics": -5, "energy": 50, "stability": 40, "urgency": 15},
                               {"economics": 40, "energy": 25, "stability": 35}])
def test_weights_must_sum_to_100(w):
    with pytest.raises(ValueError):
        ip.validate_weights(w)


def test_valid_weights_pass():
    assert ip.validate_weights({"economics": 30, "energy": 30, "stability": 25, "urgency": 15}) is None


def test_current_policy_default_and_saved(dbpath):
    cur = ip.current(dbpath)
    assert cur["version"] is None and cur["weights"]["economics"] == 40 and cur["efficiency_gain"] == 0.10
    assert cur["annual_budget"] is None
    v = ip.save(dict(name="2027", annual_budget=9000, weights={"economics": 30, "energy": 30, "stability": 25, "urgency": 15},
                     efficiency_gain=0.12, effective_from="2027-01-01"), dbpath)
    cur = ip.current(dbpath)
    assert cur["version"] == v and cur["annual_budget"] == 9000 and cur["efficiency_gain"] == 0.12
    with pytest.raises(db.ValidationError):
        ip.save(dict(name="bad", weights={"economics": 90, "energy": 25, "stability": 20, "urgency": 15},
                     efficiency_gain=0.1, effective_from="2027-01-01"), dbpath)
    with pytest.raises(db.ValidationError):
        ip.save(dict(name="bad", weights=config.POLICY_DEFAULTS["weights"], efficiency_gain=1.5,
                     effective_from="2027-01-01"), dbpath)


# ------------------------------------------------------------------ efficiency spec table
def test_efficiency_spec_upsert(dbpath):
    seed_data.seed(dbpath)
    eid = int(db.list_equipment(path=dbpath).id.iloc[0])
    db.upsert_efficiency_spec(dict(equipment_id=eid, current_efficiency=4.5, new_efficiency=6.0, unit="COP",
                                   higher_is_better=1, source="제조사 견적"), dbpath)
    db.upsert_efficiency_spec(dict(equipment_id=eid, current_efficiency=4.4, new_efficiency=6.1, unit="COP",
                                   higher_is_better=1), dbpath)            # same equipment → update
    s = db.list_efficiency_specs(dbpath)
    assert len(s) == 1 and s.iloc[0].new_efficiency == 6.1
    with pytest.raises(db.ValidationError):
        db.upsert_efficiency_spec(dict(equipment_id=eid, new_efficiency=0, unit="COP", higher_is_better=1), dbpath)
    with pytest.raises(db.ValidationError):
        db.upsert_efficiency_spec(dict(equipment_id=eid, new_efficiency=5, unit="", higher_is_better=1), dbpath)


def test_migration_adds_scenario_columns_to_old_table(tmp_path):
    """A DB created by PR #2 (economic_basis without scenario columns) gains them on init_db, rows kept."""
    import sqlite3
    p = tmp_path / "old.db"
    con = sqlite3.connect(p)
    con.execute("""CREATE TABLE economic_basis (id INTEGER PRIMARY KEY AUTOINCREMENT, analysis_years INTEGER NOT NULL,
                   discount_rate REAL NOT NULL, inflation_rate REAL NOT NULL DEFAULT 0, energy_escalation REAL NOT NULL DEFAULT 0,
                   maintenance_escalation REAL NOT NULL DEFAULT 0, basis TEXT NOT NULL DEFAULT 'nominal',
                   effective_from TEXT NOT NULL, approved_by TEXT, notes TEXT, is_demo INTEGER NOT NULL DEFAULT 0,
                   created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
    con.execute("INSERT INTO economic_basis(analysis_years, discount_rate, effective_from) VALUES (12, 0.04, '2026-12-01')")
    con.commit()
    con.close()
    db.init_db(p)
    cur = eb.current(p)
    assert cur["version"] == 1 and cur["assumptions"].analysis_years == 12
    assert cur["scenarios"]["낙관"] == cur["assumptions"].energy_escalation
