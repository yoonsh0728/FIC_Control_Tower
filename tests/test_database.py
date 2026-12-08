import sqlite3

import pytest

from database import db, seed_data


def _ids(p):
    ind = db.list_lookup("industries", p)
    ft = db.list_lookup("facility_types", p)
    return int(ind.id.iloc[0]), int(ft.id.iloc[0])


def _site(p, name="Test Site", **kw):
    i, f = _ids(p)
    return db.create_site(dict(name=name, country="Korea", industry_id=i, facility_type_id=f, gfa_m2=10000, **kw), p)


def test_init_is_idempotent_and_keeps_data(dbpath):
    sid = _site(dbpath)
    db.init_db(dbpath)
    db.init_db(dbpath)
    assert db.get_site(sid, dbpath)["name"] == "Test Site"
    assert len(db.list_lookup("cost_categories", dbpath)) == 11


def test_site_crud(dbpath):
    sid = _site(dbpath)
    s = db.get_site(sid, dbpath)
    s.update(name="Renamed", gfa_m2=20000)
    db.update_site(sid, s, dbpath)
    assert db.get_site(sid, dbpath)["gfa_m2"] == 20000
    db.delete_site(sid, dbpath)
    assert db.get_site(sid, dbpath) is None


def test_custom_industry_and_facility_type(dbpath):
    iid = db.add_lookup("industries", "Hydrogen Fuel Cell", dbpath)
    fid = db.add_lookup("facility_types", "Pilot Line", dbpath)
    sid = db.create_site(dict(name="H2 Pilot", country="Japan", industry_id=iid, facility_type_id=fid), dbpath)
    s = db.get_site(sid, dbpath)
    assert s["industry"] == "Hydrogen Fuel Cell" and s["facility_type"] == "Pilot Line"
    with pytest.raises(db.ValidationError):
        db.add_lookup("industries", "hydrogen fuel cell", dbpath)   # case-insensitive duplicate


@pytest.mark.parametrize("bad", [dict(name=""), dict(country=" "), dict(gfa_m2=-1), dict(completion_year=1800),
                                 dict(aging_score=9), dict(gfa_m2="abc")])
def test_site_validation(dbpath, bad):
    i, f = _ids(dbpath)
    d = dict(name="X", country="Korea", industry_id=i, facility_type_id=f)
    d.update(bad)
    with pytest.raises(db.ValidationError):
        db.create_site(d, dbpath)


def test_duplicate_site(dbpath):
    _site(dbpath)
    with pytest.raises(db.ValidationError):
        _site(dbpath)


def test_project_link_capex_and_cascade(dbpath):
    sid = _site(dbpath)
    pid = db.create_project(dict(site_id=sid, name="P1", investment_type="증축", approved_budget=1000,
                                 start_date="2026-01-01", end_date="2026-12-31"), dbpath)
    cats = db.list_lookup("cost_categories", dbpath).set_index("name").id
    db.add_capex_item(pid, int(cats["건축"]), 600, path=dbpath)
    db.add_capex_item(pid, int(cats["예비비"]), 50, path=dbpath)
    p = db.get_project(pid, dbpath)
    assert p["site_name"] == "Test Site" and p["capex_total"] == 650
    with pytest.raises(db.ValidationError):
        db.delete_site(sid, dbpath)              # RESTRICT: site has projects
    db.upsert_alternative(dict(project_id=pid, label="A", initial_capex=1, annual_energy_cost=0,
                               annual_maintenance_cost=0, annual_benefit=0, production_impact=1,
                               operational_stability=1, expandability=1), path=dbpath)
    db.delete_project(pid, dbpath)
    assert db.list_capex_items(pid, dbpath).empty and db.list_alternatives(pid, dbpath).empty
    db.delete_site(sid, dbpath)


@pytest.mark.parametrize("bad", [dict(name=""), dict(site_id=None), dict(approved_budget=-5),
                                 dict(actual_progress=150), dict(start_date="2026-05-01", end_date="2026-01-01")])
def test_project_validation(dbpath, bad):
    sid = _site(dbpath)
    d = dict(site_id=sid, name="P", investment_type="증축")
    d.update(bad)
    with pytest.raises(db.ValidationError):
        db.create_project(d, dbpath)


def test_capex_and_alt_validation(dbpath):
    sid = _site(dbpath)
    pid = db.create_project(dict(site_id=sid, name="P", investment_type="증축"), dbpath)
    cid = int(db.list_lookup("cost_categories", dbpath).id.iloc[0])
    for bad in (-1, None, "x"):
        with pytest.raises(db.ValidationError):
            db.add_capex_item(pid, cid, bad, path=dbpath)
    with pytest.raises(db.ValidationError):
        db.upsert_alternative(dict(project_id=pid, label="A", initial_capex=None, annual_energy_cost=0,
                                   annual_maintenance_cost=0, annual_benefit=0, production_impact=1,
                                   operational_stability=1, expandability=1), path=dbpath)


def test_db_check_constraint_backstop(dbpath):
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO sites(name, country, gfa_m2) VALUES ('Z','K',-1)", path=dbpath)


def test_persistence_across_connections(dbpath):
    _site(dbpath, "Persistent")
    # brand-new connection/process-equivalent read
    con = sqlite3.connect(dbpath)
    assert con.execute("SELECT name FROM sites").fetchone()[0] == "Persistent"
    con.close()


def test_seed_is_separate_and_demo_flagged(dbpath):
    assert db.list_sites(dbpath).empty               # init does not seed
    _site(dbpath, "User Site")
    assert seed_data.seed(dbpath) is True
    assert seed_data.seed(dbpath) is False           # no duplicate seeding
    s = db.list_sites(dbpath)
    assert s[s.name == "User Site"].is_demo.iloc[0] == 0
    assert s[s.name.str.startswith("[DEMO]")].is_demo.all()
    db.delete_demo_data(dbpath)
    assert db.list_sites(dbpath).name.tolist() == ["User Site"]   # user data untouched
