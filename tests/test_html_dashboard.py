"""Single-file HTML dashboard export: read-only snapshot of existing FIC results, self-contained HTML."""
import json
import re

import pytest

from database import db, seed_data
from services import html_dashboard as hd
from services import investment_policy as ip
from services.ai import analyst_service as asvc
from services.ai import budget_service as bsvc


def _policy(path, ratio=1.0, budget=3000):
    p = ip.current(path)
    p["assumptions"] = dict(p["assumptions"], economics_full_ratio=ratio)
    p["economics_full_ratio"], p["annual_budget"] = ratio, budget
    return p


def _data(html: str) -> dict:
    m = re.search(r"const D = (.*?);\n\(function", html, re.S)
    assert m, "data block missing"
    return json.loads(m.group(1))


def _counts(path):
    return {t: len(db.query_df(f"SELECT id FROM {t}", (), path))
            for t in ("ai_runs", "ai_recommendations", "investment_decisions", "replacement_plans", "audit_log",
                      "expert_assessments", "judgment_reviews", "backtest_cases", "data_imports")}


def test_empty_db_builds_and_renders(dbpath):
    snap = hd.build(path=dbpath)
    assert snap["analysis"]["rows"] == [] and snap["assets"] == []
    assert snap["budget"]["comparison"] is None and "예산" in snap["budget"]["reason"]
    html = hd.render(snap)
    assert html.startswith("<!DOCTYPE html>") and hd.DATA_MARK not in html
    assert _data(html)["schema"] == hd.SCHEMA_VERSION


def test_snapshot_is_strict_json_and_numbers_match_engine(dbpath):
    seed_data.seed(dbpath)
    pol = _policy(dbpath)
    snap = hd.build(path=dbpath, policy=pol)
    json.dumps(snap, allow_nan=False)                       # no NaN / numpy leaks
    eng = asvc.run(path=dbpath, policy=pol)["rows"]
    got = {r["id"]: r for r in snap["analysis"]["rows"]}
    assert len(got) == len(eng) > 0
    for r in eng:
        g = got[r["id"]]
        assert g["rank"] == r["rank"] and g["status"] == r["status"] and g["best"] == r["best"]
        assert g["npv"] == pytest.approx(r["npv"]) if r["npv"] is not None else g["npv"] is None
        assert g["total"] == pytest.approx(r["total"]) if r["total"] is not None else g["total"] is None
    ref = bsvc.run(path=dbpath, policy=pol)["comparison"]
    c = snap["budget"]["comparison"]
    assert c["priority"]["ids"] == ref["priority"]["ids"] and c["optimal"]["ids"] == ref["optimal"]["ids"]
    assert c["optimal"]["npv"] == pytest.approx(ref["optimal"]["npv"])
    assert snap["policy"]["economics_full_ratio"] == 1.0 and snap["policy"]["annual_budget"] == 3000
    assert snap["portfolio"]["summary"]["total_capex"] > 0 and snap["portfolio"]["projects"]


def test_export_is_read_only(dbpath):
    seed_data.seed(dbpath)
    before = _counts(dbpath)
    hd.build(path=dbpath, policy=_policy(dbpath))
    assert _counts(dbpath) == before


def test_unset_full_ratio_keeps_assets_out_of_ranking(dbpath):
    seed_data.seed(dbpath)
    snap = hd.build(path=dbpath)                            # default policy: 만점 기준값 미설정
    assert snap["policy"]["economics_full_ratio"] is None
    assert snap["analysis"]["ready_count"] == 0
    assert all(r["rank"] is None for r in snap["analysis"]["rows"])


def test_approvals_show_saved_proposals_and_history(dbpath):
    seed_data.seed(dbpath)
    pol = _policy(dbpath)
    asvc.run(path=dbpath, policy=pol, save=True)
    from services.ai import decisions as dec
    rid = int(db.list_ai_recommendations(path=dbpath).id.iloc[0])
    dec.decide(rid, "검토중", "검토자", path=dbpath)
    ap = hd.build(path=dbpath, policy=pol)["approvals"]
    r = next(x for x in ap["recommendations"] if x["id"] == rid)
    assert r["status"] == "검토중" and r["best"] and r["capex"] is not None and r["equipment"]
    assert ap["history"][0]["to_status"] == "검토중" and ap["history"][0]["equipment"] == r["equipment"]


def test_text_cannot_break_out_of_the_data_script(dbpath):
    from tests.test_database import _site
    _site(dbpath, name="</script><script>alert(1)</script><!--")
    html = hd.render(hd.build(path=dbpath))
    assert html.count("</script>") == 1                     # only the template's own closing tag
    assert _data(html)["portfolio"]["sites"][0]["name"] == "</script><script>alert(1)</script><!--"


def test_html_is_self_contained(dbpath):
    seed_data.seed(dbpath)
    html = hd.render(hd.build(path=dbpath))
    assert not re.search(r"""(src|href)\s*=\s*["']https?://""", html)
    assert "@import" not in html and "<link" not in html


def test_export_writes_file(dbpath, tmp_path):
    seed_data.seed(dbpath)
    out = hd.export(tmp_path / "d.html", path=dbpath, note="예시 값")
    d = _data(out.read_text(encoding="utf-8"))
    assert d["meta"]["note"] == "예시 값" and d["assets"]


def test_dashboard_page_export_button(dbpath, monkeypatch):
    import os
    from streamlit.testing.v1 import AppTest
    monkeypatch.setenv("FIC_DB_PATH", str(dbpath))
    seed_data.seed(dbpath)
    at = AppTest.from_file(os.path.join(os.path.dirname(__file__), "..", "app.py"), default_timeout=60)
    at.run()
    btn = next(b for b in at.button if b.key == "dash_html_make")
    btn.click().run()
    assert not at.exception, [e.value for e in at.exception]
    html = at.session_state["_dash_html"].decode("utf-8")
    assert _data(html)["portfolio"]["projects"]


def test_validation_kinds_stay_separate(dbpath):
    from services.validation import backtest_service as bts
    from services.validation import judgment_service as js
    seed_data.seed(dbpath)
    js.generate_virtual(path=dbpath)
    bts.load_public_cases(path=dbpath)
    bts.generate_virtual(path=dbpath)
    v = hd.build(path=dbpath)["validation"]
    j = {x["data_kind"]: x for x in v["judgment"]}
    assert j["실제"]["n_assessments"] == 0 and j["가상"]["n_assessments"] > 0 and j["가상"]["virtual"]
    assert j["가상"]["per_assessor"][0]["priority_rank"]["status"] == js.RANK_UNSET     # 만점 기준값 미설정
    b = {x["data_kind"]: x for x in v["backtest"]}
    assert set(b) == {"실제", "가상", "공개 사례"}
    assert b["실제"]["rows"] == [] and len(b["공개 사례"]["rows"]) == 2 and b["가상"]["rows"]
    assert all(r["case_name"].startswith("[가상]") for r in b["가상"]["rows"])
    ref = bts.evaluate("가상", path=dbpath)["summary"]
    assert b["가상"]["summary"]["capex"]["bias"] == pytest.approx(ref["capex"]["bias"])
    assert v["quality"]["n_assets"] == 0                     # DEMO is not counted as real data


def test_template_runs_in_preview_windows():
    """Preview panes open the file in a sandboxed iframe: URL changes must be guarded, no newer-only syntax."""
    t = hd.TEMPLATE.read_text(encoding="utf-8")
    assert "??" not in t
    i = t.index("history.replaceState")
    assert "try {" in t[i - 20:i]


def test_entry_form_numbered_and_colour_coded():
    """Entry form (2026-12-16 request): numbered steps in fill order, and every field marked by colour AND words as
    꼭 입력 (required) / 순위 계산에 필요 / 선택 (blank is fine). Wording and layout only — no calculation change."""
    t = hd.TEMPLATE.read_text(encoding="utf-8")
    block = t[t.index("const FIELDS = ["):t.index("];", t.index("const FIELDS = ["))]
    fields = re.findall(r'\{f: "(\w+)"[^\n]*', block)
    assert len(fields) == 14
    lines = [ln for ln in block.splitlines() if ln.strip().startswith("{f:")]
    for ln in lines:                                  # every field is exactly one level
        assert sum(k in ln for k in ("req: 1", "rank: 1")) <= 1
    req = [re.search(r'f: "(\w+)"', ln).group(1) for ln in lines if "req: 1" in ln]
    assert req == ["site_name", "name"]
    # three levels, each with a colour class and a word, plus a legend that says what to do with each
    for cls in ("lv-req", "lv-rank", "lv-opt"):
        assert f".fld.{cls}" in t
    for word in ("꼭 입력", "순위 계산에 필요", "모르면 비워도 됩니다"):
        assert word in t
    assert 'class="flegend"' in t
    # numbered groups in fill order
    order = [t.index(s) for s in ("① 기본 정보", "② 수명 · 상태", "③ 비용", "④ 고장 이력")]
    assert order == sorted(order)
    assert "fnum" in t                                # each field carries its number (1~14)
