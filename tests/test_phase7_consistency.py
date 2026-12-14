"""Phase 7-1: one judgement per question across screens, IRR, baseline score fix."""
import pytest

from services import asset_rules as ar
from services import investment_analyzer as ia
from services import lcc_calculator as L
from services import lifecycle_calculator as lc
from services import utility_calculator as uc


def _eng_state(age, life):
    reasons = " ".join(uc.equipment_assessment(None, None, 2026 - age, life, None, None, None, 2026)["reasons"])
    return ar.OVERDUE if "초과" in reasons else ar.NEAR if "임박" in reasons else ar.NORMAL


@pytest.mark.parametrize("life", range(1, 41))
def test_life_state_same_on_every_screen(life):
    for age in range(0, life + 6):
        lif = lc.asset_lifecycle(2026 - age, life, None, 2026)["life_state"]
        assert lif == _eng_state(age, life) == ar.life_state(age, life), (life, age)


def test_life_state_rule_values():
    assert ar.life_state(None, 10) == ar.UNKNOWN and ar.life_state(3, None) == ar.UNKNOWN
    assert ar.life_state(10, 13) == ar.NORMAL          # 잔존 3 > 13×20 % (2.6) — 이전 Lifecycle 화면은 '임박'
    assert ar.life_state(12, 15) == ar.NEAR            # 잔존 3 = 15×20 %
    assert ar.life_state(15, 15) == ar.NEAR            # 올해 도래 — 이전 Engineering Review 는 '초과'
    assert ar.life_state(16, 15) == ar.OVERDUE
    assert ar.life_state(0, 1) == ar.NORMAL            # 1년 설비 첫해 — 이전 Lifecycle 은 '임박'


def test_baseline_gets_no_payback_points():
    a = ia.AltInput("A", 0, 100, 50, 0, 0, 3, 3, 3)
    b = ia.AltInput("B", 500, 40, 30, 0, 0, 3, 3, 3)
    w = {k: 0 for k in ia.DEFAULT_WEIGHTS} | {"투자회수기간": 100}
    rows = {r["대안"]: r for r in ia.compare([a, b], 15, 0.05, weights=w, baseline_label="A")}
    assert rows["A"]["종합점수"] == 0 and rows["B"]["종합점수"] == 100


def _pair(saving_maint):
    base = L.Alternative("A", 0, 0, 0, 200)
    alt = L.Alternative("B", 1000, 0, 0, 200 - saving_maint)
    return [base, alt]


def test_irr_golden_annuity():
    # 1,000 투자, 10년간 매년 162.745 절감 → IRR 10 % (연금현가계수 6.1446)
    a = L.Assumptions(10, 0.06, 0, 0, 0)
    r = L.compare(_pair(162.745394), a, "A")[1]
    assert r.irr_pct == pytest.approx(10.0, abs=1e-4)
    at_irr = L.compare(_pair(162.745394), L.Assumptions(10, r.irr_pct / 100, 0, 0, 0), "A")[1]
    assert at_irr.npv == pytest.approx(0, abs=0.01)    # NPV(IRR) = 0


def test_irr_same_in_nominal_and_real_basis():
    alts = [L.Alternative("A", 0, 1_000_000, 120, 80), L.Alternative("B", 600, 600_000, 120, 50, replacement_cost=100,
                                                                       replacement_interval=8, residual_value=50)]
    nom = L.compare(alts, L.Assumptions(20, 0.07, 0.025, 0.03, 0.02, "nominal"), "A")[1]
    real = L.compare(alts, L.Assumptions(20, 0.07, 0.025, 0.03, 0.02, "real"), "A")[1]
    assert nom.irr_pct is not None and nom.irr_pct == pytest.approx(real.irr_pct, abs=1e-6)


def test_irr_none_without_saving():
    r = L.compare(_pair(-10), L.Assumptions(10, 0.06, 0, 0, 0), "A")[1]
    assert r.irr_pct is None and any("IRR 산정 불가" in n for n in r.notes)
    assert L.irr([0, 0]) is None and L.sign_changes([-1, 2, -3]) == 2
