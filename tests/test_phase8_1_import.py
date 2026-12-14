"""Phase 8-1 (tests written before implementation; design approved 2026-12-14, P2·P3):
real-data import from an Excel template (CSV accepted per sheet). Flow: read → preview (each row 신규 / 같음 / 변경 / 오류)
→ apply. Existing values are overwritten only when the user confirms the shown differences; a blank cell never erases
an existing value. Rows with errors block the import unless the user chooses to skip them. Every import is logged in
data_imports; row changes are also in audit_log. Imported rows are real data (is_demo = 0). Existing tables unchanged."""
import io

import openpyxl
import pandas as pd
import pytest

from database import db, seed_data
from services import data_import as di


@pytest.fixture
def base(dbpath):
    seed_data.seed(dbpath)                       # DEMO sites, equipment types, equipment
    return dbpath


def site(path):
    return db.list_sites(path=path).name.iloc[0]


def etype(path):
    return db.list_lookup("equipment_types", path).name.iloc[0]


def frames(**sheets):
    return {k: pd.DataFrame(v) for k, v in sheets.items()}


EQ = di.SHEET_EQUIPMENT


def eq_row(path, name="신규 냉각탑 #9", **kw):
    r = {"사업장": site(path), "설비명": name, "설비 분류": etype(path), "용량 단위": "RT", "설치연도": 2005,
         "내용연수 (년)": 20, "상태 점수 (1~5)": 4, "연간 에너지비 (백만원)": 120.0, "연간 유지관리비 (백만원)": 15.0,
         "교체비 (백만원)": 900.0}
    r.update(kw)
    return r


# ---------------------------------------------------------------- template
def test_template_has_every_sheet_with_korean_headers():
    wb = openpyxl.load_workbook(io.BytesIO(di.template_bytes()))
    for spec in di.SPECS:
        assert spec.sheet in wb.sheetnames
        headers = [c.value for c in wb[spec.sheet][1]]
        assert headers[:len(spec.columns)] == [c.header for c in spec.columns]
    assert di.GUIDE_SHEET in wb.sheetnames


def test_template_round_trip_reads_back_empty(base):
    f = di.read_file("t.xlsx", di.template_bytes())
    p = di.preview(f, base)
    assert p["rows"] == [] and p["summary"]["오류"] == 0


def test_csv_needs_sheet_choice(base):
    csv = pd.DataFrame([eq_row(base)]).to_csv(index=False).encode("utf-8-sig")
    with pytest.raises(di.ImportError_):
        di.read_file("e.csv", csv)
    f = di.read_file("e.csv", csv, csv_sheet=EQ)
    assert list(f) == [EQ] and len(f[EQ]) == 1


# ---------------------------------------------------------------- preview
def test_new_row_is_marked_new_and_nothing_written(base):
    n0 = len(db.list_equipment(path=base))
    p = di.preview(frames(**{EQ: [eq_row(base)]}), base)
    assert [r["action"] for r in p["rows"]] == [di.NEW]
    assert len(db.list_equipment(path=base)) == n0


def test_unknown_site_type_and_bad_values_are_errors(base):
    rows = [eq_row(base, 사업장="없는 사업장"), eq_row(base, name="x2", **{"설비 분류": "없는 분류"}),
            eq_row(base, name="x3", **{"상태 점수 (1~5)": 7}), eq_row(base, name="x4", **{"연간 에너지비 (백만원)": -1}),
            eq_row(base, name="x5", **{"설치연도": "abc"}), eq_row(base, name="", )]
    p = di.preview(frames(**{EQ: rows}), base)
    assert all(r["action"] == di.ERROR and r["errors"] for r in p["rows"])
    assert p["summary"]["오류"] == 6
    assert p["rows"][0]["row"] == 2                       # Excel row number (header = row 1)


def test_existing_row_same_or_changed_with_field_diff(base):
    e = db.list_equipment(path=base).iloc[0]
    same = {"사업장": e.site_name, "설비명": e["name"], "설비 분류": e.type_name, "용량 단위": e.capacity_unit}
    changed = dict(same, **{"상태 점수 (1~5)": 1 if e.condition_score != 1 else 2})
    p = di.preview(frames(**{EQ: [same]}), base)
    assert p["rows"][0]["action"] == di.SAME             # blank cells = no change
    p = di.preview(frames(**{EQ: [changed]}), base)
    r = p["rows"][0]
    assert r["action"] == di.CHANGED and [c["field"] for c in r["changes"]] == ["condition_score"]


def test_duplicate_key_inside_file_is_error(base):
    p = di.preview(frames(**{EQ: [eq_row(base), eq_row(base)]}), base)
    assert p["rows"][1]["action"] == di.ERROR and "중복" in " ".join(p["rows"][1]["errors"])


def test_child_rows_can_reference_equipment_new_in_same_file(base):
    f = frames(**{EQ: [eq_row(base)],
                  di.SHEET_EVENTS: [{"사업장": site(base), "설비명": "신규 냉각탑 #9", "발생일": "2024-03-02", "유형": "고장",
                                     "비용 (백만원)": 12.5, "데이터 출처": "실측"}],
                  di.SHEET_OM: [{"사업장": site(base), "설비명": "없는 설비", "연도": 2024, "비용 분류": "예방정비",
                                 "금액 (백만원)": 3}]})
    p = di.preview(f, base)
    by = {(r["sheet"], r["row"]): r for r in p["rows"]}
    assert by[(di.SHEET_EVENTS, 2)]["action"] == di.NEW
    assert by[(di.SHEET_OM, 2)]["action"] == di.ERROR and "설비" in by[(di.SHEET_OM, 2)]["errors"][0]


def test_excel_dates_and_numbers_are_normalised(base):
    import datetime as dt
    f = frames(**{EQ: [eq_row(base)],
                  di.SHEET_READINGS: [{"사업장": site(base), "설비명": "신규 냉각탑 #9", "기간 시작": dt.datetime(2024, 1, 1),
                                       "기간 종료": dt.datetime(2024, 12, 31), "에너지 사용량": 1000, "에너지 단위": "MWh"}]})
    p = di.preview(f, base)
    r = next(x for x in p["rows"] if x["sheet"] == di.SHEET_READINGS)
    assert r["action"] == di.NEW and r["values"]["period_start"] == "2024-01-01"


# ---------------------------------------------------------------- apply
def _all_sheets(path):
    s = site(path)
    return frames(**{
        EQ: [eq_row(path)],
        di.SHEET_PLANS: [{"사업장": s, "설비명": "신규 냉각탑 #9", "중요도 (1~5)": 4, "대응 전략": "교체", "계획 연도": 2028,
                          "예상 비용 (백만원)": 900}],
        di.SHEET_OM: [{"사업장": s, "설비명": "신규 냉각탑 #9", "연도": 2024, "비용 분류": "예방정비", "금액 (백만원)": 3.5}],
        di.SHEET_EVENTS: [{"사업장": s, "설비명": "신규 냉각탑 #9", "발생일": "2024-03-02", "유형": "고장", "비용 (백만원)": 12.5,
                           "생산 손실 (백만원)": 4, "데이터 출처": "실측"}],
        di.SHEET_READINGS: [{"사업장": s, "설비명": "신규 냉각탑 #9", "기간 시작": "2024-01-01", "기간 종료": "2024-12-31",
                             "에너지 사용량": 1000, "에너지 단위": "MWh", "효율": 0.7, "효율 단위": "kW/RT"}],
        di.SHEET_EFFICIENCY: [{"사업장": s, "설비명": "신규 냉각탑 #9", "신규 설비 효율": 0.55, "효율 단위": "kW/RT",
                               "높을수록 좋음 (예/아니오)": "아니오", "출처": "견적"}]})


def test_apply_all_sheets_creates_real_rows_and_logs(base):
    p = di.preview(_all_sheets(base), base)
    assert p["summary"]["신규"] == 6 and p["summary"]["오류"] == 0
    out = di.apply(p, filename="real.xlsx", actor="kim", path=base)
    assert out["created"] == 6 and out["failed"] == 0
    e = db.list_equipment(path=base).set_index("name").loc["신규 냉각탑 #9"]
    assert int(e.is_demo) == 0 and int(e.condition_score) == 4
    eid = int(e.id)
    assert len(db.list_asset_events(equipment_id=eid, path=base)) == 1
    assert len(db.list_asset_readings(equipment_id=eid, path=base)) == 1
    pl = db.list_replacement_plans(path=base).set_index("equipment_id").loc[eid]
    assert int(pl.criticality) == 4 and pl.strategy == "교체"
    eff = db.list_efficiency_specs(path=base).set_index("equipment_id").loc[eid]
    assert int(eff.higher_is_better) == 0
    log = db.list_data_imports(path=base)
    assert len(log) == 1 and log.filename.iloc[0] == "real.xlsx" and int(log.created.iloc[0]) == 6
    assert len(db.list_audit_log("equipment_systems", path=base)) > 0


def test_reimport_same_file_changes_nothing(base):
    di.apply(di.preview(_all_sheets(base), base), filename="a.xlsx", actor="kim", path=base)
    p = di.preview(_all_sheets(base), base)
    assert p["summary"]["같음"] == 6 and p["summary"]["신규"] == 0


def test_changes_require_confirmation_and_blank_never_erases(base):
    di.apply(di.preview(_all_sheets(base), base), filename="a.xlsx", actor="kim", path=base)
    row = eq_row(base, **{"상태 점수 (1~5)": 2, "연간 에너지비 (백만원)": None})
    p = di.preview(frames(**{EQ: [row]}), base)
    assert p["rows"][0]["action"] == di.CHANGED
    out = di.apply(p, filename="b.xlsx", actor="kim", path=base)            # not confirmed → skipped
    assert out["updated"] == 0 and out["skipped_changes"] == 1
    e = db.list_equipment(path=base).set_index("name").loc["신규 냉각탑 #9"]
    assert int(e.condition_score) == 4
    out = di.apply(p, filename="b.xlsx", actor="kim", confirm_changes=True, path=base)
    e = db.list_equipment(path=base).set_index("name").loc["신규 냉각탑 #9"]
    assert out["updated"] == 1 and int(e.condition_score) == 2 and float(e.annual_energy_cost) == 120.0


def test_errors_block_unless_skipped(base):
    f = frames(**{EQ: [eq_row(base), eq_row(base, name="bad", **{"상태 점수 (1~5)": 9})]})
    p = di.preview(f, base)
    n0 = len(db.list_equipment(path=base))
    with pytest.raises(di.ImportError_):
        di.apply(p, filename="c.xlsx", actor="kim", path=base)
    assert len(db.list_equipment(path=base)) == n0 and db.list_data_imports(path=base).empty
    out = di.apply(p, filename="c.xlsx", actor="kim", skip_errors=True, path=base)
    assert out["created"] == 1 and out["errors"] == 1
    assert len(db.list_equipment(path=base)) == n0 + 1


def test_protected_plan_is_not_changed(base):
    di.apply(di.preview(_all_sheets(base), base), filename="a.xlsx", actor="kim", path=base)
    eid = int(db.list_equipment(path=base).set_index("name").id["신규 냉각탑 #9"])
    pid = int(db.list_projects(path=base).id.iloc[0])
    db.upsert_replacement_plan(dict(equipment_id=eid, strategy="교체", planned_year=2028, estimated_cost=900, criticality=4,
                                    status="투자사업 전환", project_id=pid), path=base)
    p = di.preview(frames(**{di.SHEET_PLANS: [{"사업장": site(base), "설비명": "신규 냉각탑 #9", "중요도 (1~5)": 2}]}), base)
    assert p["rows"][0]["action"] == di.ERROR and "투자사업 전환" in p["rows"][0]["errors"][0]


def test_ambiguous_existing_match_is_error(base):
    di.apply(di.preview(_all_sheets(base), base), filename="a.xlsx", actor="kim", path=base)
    eid = int(db.list_equipment(path=base).set_index("name").id["신규 냉각탑 #9"])
    db.upsert_asset_event(dict(equipment_id=eid, event_date="2024-03-02", event_type="고장", cost=1.0), path=base)
    p = di.preview(frames(**{di.SHEET_EVENTS: [{"사업장": site(base), "설비명": "신규 냉각탑 #9", "발생일": "2024-03-02",
                                                "유형": "고장", "비용 (백만원)": 12.5}]}), base)
    assert p["rows"][0]["action"] == di.ERROR and "2건" in p["rows"][0]["errors"][0]


def test_import_table_is_additive_and_exported(dbpath):
    from database import export_data
    assert "data_imports" in db.list_tables(dbpath) and "data_imports" in export_data.ORDER
