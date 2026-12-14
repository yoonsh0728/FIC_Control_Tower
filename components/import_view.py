"""Settings › Data Import (실제 데이터 가져오기) — Phase 8-1. Screen only; logic in services/data_import.py."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from components.kpi_cards import kpi_row
from components.sidebar import section
from database import db
from services import data_import as di


def _v(x):
    if x is None or (isinstance(x, float) and x != x):
        return "—"
    return f"{x:,.10g}" if isinstance(x, (int, float)) and not isinstance(x, bool) else str(x)


def render(key: str = "imp") -> None:
    section("Data Import (실제 데이터 가져오기)", "템플릿 작성 → 올리기 → 미리보기 확인 → 반영")
    st.markdown('<div class="note">엑셀 템플릿의 시트(설비 대장 · 교체계획·중요도 · 유지관리비 · 고장·정지 이력 · 운영 측정 · 효율 데이터)를 '
                '채워 올립니다. 올리면 먼저 행마다 <b>신규 / 같음 / 변경 / 오류</b>를 보여주고, 아무것도 저장하지 않습니다. '
                '빈 칸은 기존 값을 지우지 않습니다. 기존 값과 다른 항목은 확인을 선택해야 반영되고, 오류 행이 있으면 건너뛰기를 선택해야 나머지가 반영됩니다. '
                '가져온 데이터는 실제 데이터(DEMO 아님)로 저장되고, 가져오기마다 이력이 남습니다.</div>', unsafe_allow_html=True)
    st.download_button("템플릿 내려받기 (.xlsx)", di.template_bytes(), file_name="FIC_실제데이터_템플릿.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", key=f"{key}_tpl")
    n = st.session_state.get(f"{key}_nonce", 0)          # new uploader after each apply (clears the file)
    up = st.file_uploader("작성한 파일 올리기 (.xlsx 또는 .csv)", type=["xlsx", "csv"], key=f"{key}_file_{n}")
    if up is not None:
        content = up.getvalue()
        csv_sheet = None
        if up.name.lower().endswith(".csv"):
            csv_sheet = st.selectbox("CSV 데이터 종류 (시트)", [s.sheet for s in di.SPECS], key=f"{key}_csvsheet")
        try:
            frames = di.read_file(up.name, content, csv_sheet)
            prev = di.preview(frames)
        except di.ImportError_ as e:
            st.error(str(e))
            prev = None
        if prev is not None:
            _preview(prev, up.name, content, key)
    section("Import History (가져오기 이력)", "가져오기마다 한 줄 · 개별 변경은 변경 이력(audit_log)에도 기록")
    h = db.list_data_imports()
    if h.empty:
        st.caption("아직 가져오기 이력이 없습니다.")
    else:
        st.dataframe(h[["id", "created_at", "filename", "actor", "created", "updated", "unchanged", "skipped_changes", "errors",
                        "failed"]].rename(columns={"id": "이력", "created_at": "시각", "filename": "파일", "actor": "실행자",
                                                   "created": "신규", "updated": "변경", "unchanged": "같음",
                                                   "skipped_changes": "변경 건너뜀", "errors": "오류", "failed": "실패"}).fillna("—"),
                     hide_index=True, use_container_width=True)


def _preview(prev: dict, filename: str, content: bytes, key: str) -> None:
    sm = prev["summary"]
    kpi_row([{"label": "신규", "value": sm[di.NEW], "unit": "행"}, {"label": "같음", "value": sm[di.SAME], "unit": "행"},
             {"label": "변경", "value": sm[di.CHANGED], "unit": "행", "tone": "bad" if sm[di.CHANGED] else None},
             {"label": "오류", "value": sm[di.ERROR], "unit": "행", "tone": "bad" if sm[di.ERROR] else None}])
    if not prev["rows"]:
        st.info("읽은 행이 없습니다. 템플릿 시트 이름과 열 제목을 확인하세요.")
        return
    if prev.get("ignored_sheets"):
        st.caption("읽지 않은 시트: " + ", ".join(prev["ignored_sheets"]))
    st.dataframe(pd.DataFrame([{"시트": r["sheet"], "행": r["row"], "대상": r["label"] or "—", "판정": r["action"],
                                "변경 항목": ", ".join(c["label"] for c in r["changes"]) or "—",
                                "오류": "; ".join(r["errors"]) or "—"} for r in prev["rows"]]),
                 hide_index=True, use_container_width=True)
    ch = [(r, c) for r in prev["rows"] if r["action"] == di.CHANGED for c in r["changes"]]
    if ch:
        st.markdown("**기존 값과 다른 항목**")
        st.dataframe(pd.DataFrame([{"시트": r["sheet"], "행": r["row"], "대상": r["label"], "항목": c["label"],
                                    "현재": _v(c["current"]), "가져올 값": _v(c["new"])} for r, c in ch]),
                     hide_index=True, use_container_width=True)
    c1, c2, c3 = st.columns(3)
    confirm = c1.checkbox(f"변경 {sm[di.CHANGED]}행 반영 (위 차이를 확인함)", key=f"{key}_confirm",
                          disabled=not sm[di.CHANGED])
    skip = c2.checkbox(f"오류 {sm[di.ERROR]}행 건너뛰고 반영", key=f"{key}_skip", disabled=not sm[di.ERROR])
    actor = c3.text_input("실행자", key=f"{key}_actor")
    writable = sm[di.NEW] + (sm[di.CHANGED] if confirm else 0)
    blocked = sm[di.ERROR] and not skip
    if blocked:
        st.warning("오류 행이 있습니다. 파일을 고쳐 다시 올리거나 '오류 행 건너뛰고 반영'을 선택하세요.")
    if st.button(f"반영 ({writable}행)", type="primary", key=f"{key}_apply", disabled=bool(blocked) or writable == 0):
        try:
            out = di.apply(prev, filename=filename, actor=actor, confirm_changes=confirm, skip_errors=skip, content=content)
            st.session_state["flash"] = (f"가져오기 #{out['import_id']}: 신규 {out['created']} · 변경 {out['updated']} · "
                                         f"같음 {out['unchanged']} · 오류 건너뜀 {out['errors']} · 실패 {out['failed']}")
            st.session_state[f"{key}_nonce"] = st.session_state.get(f"{key}_nonce", 0) + 1
            st.rerun()
        except di.ImportError_ as e:
            st.error(str(e))
