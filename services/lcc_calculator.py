"""Generic Life-Cycle Cost (LCC) & investment economics engine (equipment-agnostic).

Conventions (shown in the UI)
-----------------------------
* Year 0 = investment date. Initial CAPEX occurs at t=0. Operating costs occur at the end of years 1..N.
* Base prices are today's (year-0) prices. Cost in year t = base × (1+escalation)^t.
* Replacement cost (today's price) occurs every `replacement_interval` years strictly before N,
  escalated at the general inflation rate.  Residual value (today's price) is credited at year N,
  escalated at inflation.
* Basis
    - "nominal": escalation rates and discount rate are nominal (include inflation).
    - "real":    all rates are converted with the Fisher relation  (1+nominal) = (1+real)(1+inflation)
                 and cash flows are kept in today's money. PV results are identical in both bases —
                 this is tested.
* LCC = CAPEX + PV(energy) + PV(maintenance) + PV(replacement) − PV(residual)
* Against a baseline alternative (e.g. A안 기존 설비 유지) all economics use the SAME cash flows:
    net saving_t = cost_base,t − cost_alt,t (+ Δ other benefit_t);  NPV = Σ PV(net saving_t) − ΔCAPEX
    which equals LCC_base − LCC_alt (+ PV Δbenefit).
* Simple payback = ΔCAPEX / year-1 net saving (≤ 0 → None, never shown as a positive number).
* Discounted payback = first year cumulative PV(net saving) ≥ ΔCAPEX (interpolated); None if not reached.
* ROI = (Σ undiscounted net saving over N − ΔCAPEX) / ΔCAPEX × 100.
* IRR (Phase 7-1) = rate r where −ΔCAPEX + Σ net saving_t / (1+r)^t = 0 over the same cash flows.
  Always reported as a NOMINAL rate: under the "real" basis the real IRR is converted with Fisher,
  so both bases give the same IRR (tested). None when ΔCAPEX ≤ 0 or no root in (−99 %, 1000 %).
Energy: annual energy cost [백만원] = energy use [unit/yr] × unit price [원/unit] / 1,000,000.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

WON_PER_MILLION = 1_000_000


@dataclass
class Assumptions:
    analysis_years: int = 20
    discount_rate: float = 0.06          # nominal, decimal
    inflation_rate: float = 0.02
    energy_escalation: float = 0.03      # nominal
    maintenance_escalation: float = 0.025
    basis: str = "nominal"               # "nominal" | "real"

    def validate(self):
        if not 1 <= int(self.analysis_years) <= 60:
            raise ValueError("분석기간은 1~60년이어야 합니다.")
        for n, v in [("할인율", self.discount_rate), ("물가상승률", self.inflation_rate),
                     ("에너지 단가 상승률", self.energy_escalation), ("유지관리비 상승률", self.maintenance_escalation)]:
            if v is None or v != v or not -0.5 < v < 1:
                raise ValueError(f"{n}이(가) 유효 범위(-50%~100%)를 벗어났습니다.")
        if self.discount_rate < 0:
            raise ValueError("할인율은 음수일 수 없습니다.")
        if self.basis not in ("nominal", "real"):
            raise ValueError("basis는 nominal 또는 real 이어야 합니다.")


@dataclass
class Alternative:
    label: str
    initial_capex: float                 # 백만원, t=0
    energy_use: float                    # unit / yr
    energy_price: float                  # 원 / unit (year-0 price)
    annual_maintenance: float            # 백만원 / yr (year-0 price)
    energy_unit: str = "kWh"
    replacement_cost: float = 0.0        # 백만원 (year-0 price)
    replacement_interval: int | None = None
    residual_value: float = 0.0          # 백만원 at year N (year-0 price)
    annual_other_benefit: float = 0.0    # 백만원 / yr, e.g. production gain (escalated at inflation)

    def validate(self):
        if not str(self.label).strip():
            raise ValueError("대안명이 누락되었습니다.")
        for n, v in [("초기 투자비", self.initial_capex), ("에너지 사용량", self.energy_use), ("에너지 단가", self.energy_price),
                     ("유지관리비", self.annual_maintenance), ("교체비", self.replacement_cost),
                     ("잔존가치", self.residual_value), ("기타 편익", self.annual_other_benefit)]:
            if v is None or v != v:
                raise ValueError(f"{self.label}: {n} 값이 누락되었습니다.")
            if v < 0:
                raise ValueError(f"{self.label}: {n}은(는) 음수일 수 없습니다.")
        if self.replacement_interval is not None and self.replacement_interval <= 0:
            raise ValueError(f"{self.label}: 교체 주기는 1년 이상이어야 합니다.")
        if self.replacement_cost > 0 and not self.replacement_interval:
            raise ValueError(f"{self.label}: 교체비가 있으면 교체 주기를 입력해야 합니다.")

    @property
    def annual_energy_cost(self) -> float:
        return self.energy_use * self.energy_price / WON_PER_MILLION


def fisher_real(nominal: float, inflation: float) -> float:
    return (1 + nominal) / (1 + inflation) - 1


def _rates(a: Assumptions) -> dict:
    if a.basis == "real":
        return {"disc": fisher_real(a.discount_rate, a.inflation_rate), "e": fisher_real(a.energy_escalation, a.inflation_rate),
                "m": fisher_real(a.maintenance_escalation, a.inflation_rate), "infl": 0.0}
    return {"disc": a.discount_rate, "e": a.energy_escalation, "m": a.maintenance_escalation, "infl": a.inflation_rate}


def cash_flows(alt: Alternative, a: Assumptions) -> pd.DataFrame:
    """Yearly cost cash flows (positive = cost) and their present values."""
    alt.validate()
    a.validate()
    r = _rates(a)
    n = int(a.analysis_years)
    rows = []
    for t in range(0, n + 1):
        capex = alt.initial_capex if t == 0 else 0.0
        energy = alt.annual_energy_cost * (1 + r["e"]) ** t if t >= 1 else 0.0
        maint = alt.annual_maintenance * (1 + r["m"]) ** t if t >= 1 else 0.0
        repl = (alt.replacement_cost * (1 + r["infl"]) ** t
                if (alt.replacement_interval and 1 <= t < n and t % alt.replacement_interval == 0) else 0.0)
        resid = alt.residual_value * (1 + r["infl"]) ** t if t == n else 0.0
        benefit = alt.annual_other_benefit * (1 + r["infl"]) ** t if t >= 1 else 0.0
        df = 1 / (1 + r["disc"]) ** t
        total = capex + energy + maint + repl - resid
        rows.append(dict(year=t, capex=capex, energy=energy, maintenance=maint, replacement=repl, residual=-resid,
                         total_cost=total, other_benefit=benefit, discount_factor=df, pv_cost=total * df,
                         pv_benefit=benefit * df))
    out = pd.DataFrame(rows)
    out["cum_cost"] = out.total_cost.cumsum()
    out["cum_pv_cost"] = out.pv_cost.cumsum()
    return out


@dataclass
class LCCResult:
    label: str
    lcc: float
    pv_breakdown: dict
    total_nominal_cost: float
    annual_energy_cost: float
    annual_maintenance: float
    flows: pd.DataFrame
    npv: float | None = None
    simple_payback: float | None = None
    discounted_payback: float | None = None
    roi_pct: float | None = None
    irr_pct: float | None = None          # nominal, % (Phase 7-1)
    delta_capex: float | None = None
    year1_net_saving: float | None = None
    notes: list[str] = field(default_factory=list)


def irr(flows: list[float], lo: float = -0.99, hi: float = 10.0, tol: float = 1e-10) -> float | None:
    """Internal rate of return of yearly flows (t = 0, 1, ...), by bisection. None if no sign change in [lo, hi]."""
    if not flows or all(v == 0 for v in flows):
        return None
    npv = lambda r: sum(v / (1 + r) ** t for t, v in enumerate(flows))
    f_lo, f_hi = npv(lo), npv(hi)
    if f_lo == 0:
        return lo
    if f_lo * f_hi > 0:
        return None
    for _ in range(300):
        mid = (lo + hi) / 2
        f_mid = npv(mid)
        if abs(f_mid) < tol or (hi - lo) < 1e-12:
            return mid
        if f_lo * f_mid < 0:
            hi = mid
        else:
            lo, f_lo = mid, f_mid
    return (lo + hi) / 2


def sign_changes(flows: list[float]) -> int:
    s = [v for v in flows if v != 0]
    return sum(1 for x, y in zip(s, s[1:]) if (x > 0) != (y > 0))


def lcc(alt: Alternative, a: Assumptions) -> LCCResult:
    f = cash_flows(alt, a)
    pv = lambda col: float((f[col] * f.discount_factor).sum())
    br = {"초기 투자비": pv("capex"), "에너지비 PV": pv("energy"), "유지관리비 PV": pv("maintenance"),
          "교체비 PV": pv("replacement"), "잔존가치 PV": pv("residual")}
    return LCCResult(alt.label, float(f.pv_cost.sum()), br, float(f.total_cost.sum()), alt.annual_energy_cost,
                     alt.annual_maintenance, f)


def compare(alts: list[Alternative], a: Assumptions, baseline_label: str | None = None) -> list[LCCResult]:
    """LCC for every alternative; NPV/payback/ROI against the baseline (same cash flows, same discounting).

    Without a baseline, economics use each alternative's own other-benefit stream:
    NPV = PV(other benefit) − LCC.
    """
    if not alts:
        return []
    labels = [x.label for x in alts]
    if len(set(labels)) != len(labels):
        raise ValueError("대안명이 중복되었습니다.")
    results = [lcc(x, a) for x in alts]
    base = next((r for r in results if r.label == baseline_label), None)
    if baseline_label and base is None:
        raise ValueError(f"기준 대안 '{baseline_label}' 을(를) 찾을 수 없습니다.")
    for r in results:
        f = r.flows
        if base is not None:
            bf = base.flows
            saving = (bf.total_cost - bf.capex) - (f.total_cost - f.capex) + (f.other_benefit - bf.other_benefit)
            d_capex = float(f.capex.iloc[0] - bf.capex.iloc[0])
        else:
            saving = f.other_benefit - (f.total_cost - f.capex)
            d_capex = float(f.capex.iloc[0])
        saving = saving.where(f.year >= 1, 0.0)
        pv_saving = saving * f.discount_factor
        r.npv = float(pv_saving.sum() - d_capex)
        r.delta_capex = d_capex
        r.year1_net_saving = float(saving.iloc[1]) if len(saving) > 1 else 0.0
        f["net_saving"] = saving
        f["pv_net_saving"] = pv_saving
        f["cum_pv_net"] = pv_saving.cumsum() - d_capex
        if base is not None and r.label == base.label:
            r.notes.append("기준 대안")
            continue
        if d_capex <= 0:
            r.simple_payback = 0.0 if r.year1_net_saving > 0 else None
            r.discounted_payback = 0.0 if r.year1_net_saving > 0 else None
            r.notes.append("추가 투자 없음 (ΔCAPEX ≤ 0)")
        else:
            r.simple_payback = d_capex / r.year1_net_saving if r.year1_net_saving > 0 else None
            cum = f.cum_pv_net.tolist()
            r.discounted_payback = None
            for t in range(1, len(cum)):
                if cum[t] >= 0:
                    prev = cum[t - 1]
                    r.discounted_payback = (t - 1) + (-prev / (cum[t] - prev) if cum[t] != prev else 0)
                    break
            r.roi_pct = (float(saving.sum()) - d_capex) / d_capex * 100
            cf = [-d_capex] + [float(v) for v in saving.iloc[1:]]
            k = irr(cf)
            if k is not None:
                if a.basis == "real":                      # real cash flows → real IRR → nominal (Fisher)
                    k = (1 + k) * (1 + a.inflation_rate) - 1
                r.irr_pct = k * 100
            else:
                r.notes.append("IRR 산정 불가 (분석기간 내 순현금흐름 부호 변화 없음)")
            if sign_changes(cf) > 1:
                r.notes.append("현금흐름 부호가 여러 번 바뀜 → IRR 해가 여러 개일 수 있음, NPV 기준으로 판단")
        if r.simple_payback is None:
            r.notes.append("연간 순절감액 ≤ 0 → 투자회수 불가")
        if r.discounted_payback is None and r.simple_payback is not None:
            r.notes.append("분석기간 내 할인 회수 불가")
    return results


def sensitivity(alts: list[Alternative], a: Assumptions, baseline_label: str, target_label: str,
                deltas=(-0.02, 0.02)) -> pd.DataFrame:
    """NPV of target vs baseline when one assumption moves by ±delta (absolute rate points)."""
    from dataclasses import replace
    base_npv = next(r for r in compare(alts, a, baseline_label) if r.label == target_label).npv
    rows = []
    for field_, name in [("discount_rate", "할인율"), ("energy_escalation", "에너지 단가 상승률"),
                         ("maintenance_escalation", "유지관리비 상승률"), ("inflation_rate", "물가상승률")]:
        vals = []
        for d in deltas:
            a2 = replace(a, **{field_: max(0.0, getattr(a, field_) + d) if field_ == "discount_rate" else getattr(a, field_) + d})
            vals.append(next(r for r in compare(alts, a2, baseline_label) if r.label == target_label).npv)
        rows.append({"변수": name, "하향": vals[0], "기준": base_npv, "상향": vals[1], "범위": abs(vals[1] - vals[0])})
    # energy price ±10 %
    vals = []
    for k in (0.9, 1.1):
        alts2 = [replace(x, energy_price=x.energy_price * k) for x in alts]
        vals.append(next(r for r in compare(alts2, a, baseline_label) if r.label == target_label).npv)
    rows.append({"변수": "에너지 단가 ±10%", "하향": vals[0], "기준": base_npv, "상향": vals[1], "범위": abs(vals[1] - vals[0])})
    return pd.DataFrame(rows).sort_values("범위")
