/* FIC calculation engine for the single-file HTML dashboard (in-browser data entry).
 *
 * A line-by-line port of the existing Python engines — no new formula:
 *   services/lcc_calculator.py   compare / cash flows / IRR           (LCC engine)
 *   services/asset_rules.py      life_state                           (design-life rule)
 *   services/ai/analyst.py       generate_alternatives / economics / scores / evaluation_status / rank   (E03)
 *   services/ai/analyst_service.py  row assembly, verdict, cumulative CAPEX
 *   services/ai/budget.py        priority_fill / optimal / compare    (E04)
 * tests/test_html_engine.py runs this file in Node and checks that it returns the same results as Python.
 * When a Python formula changes, change it here too (the test fails until both agree).
 */
(function (root) {
  "use strict";
  const WON_PER_MILLION = 1000000;
  const KEEP = "현행 유지", SAME = "동일 사양 교체", HIGH_EFF = "고효율 교체";
  const SCENARIOS = ["비관", "기준", "낙관"];
  const SUBSCORES = ["economics", "energy", "stability", "urgency"];
  const NEED_CAPEX = "투자비 입력 필요", WAITING = "분석 대기", READY = "투자 우선순위 평가 가능";
  const OVERDUE = "내용연수 초과", NEAR = "내용연수 임박", NORMAL = "정상", UNKNOWN = "판단불가";
  const R_FULL_MISSING = "경제성 만점 기준값 (투자 정책, 미설정)";
  const NO_CAPEX = "교체비 또는 투자비 추정";
  const na = (v) => v === null || v === undefined || (typeof v === "number" && isNaN(v)) || v === "";
  /* Python f"{v:,.{d}f}": exact binary value, round half to even, thousands separators */
  function fmt(v, d) {
    v = Number(v);
    if (!isFinite(v)) return String(v);
    const [ip, fp] = Math.abs(v).toFixed(100).split(".");
    let digits = ip + fp.slice(0, d);
    const rest = fp.slice(d);
    const up = rest[0] > "5" || (rest[0] === "5" && (/[1-9]/.test(rest.slice(1)) || Number(digits[digits.length - 1]) % 2 === 1));
    if (up) {
      const a = digits.split("");
      let i = a.length - 1;
      while (i >= 0 && a[i] === "9") { a[i] = "0"; i--; }
      if (i < 0) a.unshift("1"); else a[i] = String(Number(a[i]) + 1);
      digits = a.join("");
    }
    const intPart = digits.slice(0, digits.length - d).replace(/^0+(?=\d)/, "") || "0";
    const frac = d ? "." + digits.slice(digits.length - d) : "";
    return (v < 0 || Object.is(v, -0) ? "-" : "") + intPart.replace(/\B(?=(\d{3})+(?!\d))/g, ",") + frac;
  }

  /* ---------------------------------------------------------------- asset_rules.life_state */
  function lifeState(age, life) {
    if (na(age) || na(life)) return UNKNOWN;
    const remaining = Math.trunc(life) - Math.trunc(age);
    if (remaining < 0) return OVERDUE;
    if (remaining * 5 <= Math.trunc(life)) return NEAR;
    return NORMAL;
  }

  /* ---------------------------------------------------------------- lcc_calculator */
  function fisherReal(nominal, inflation) { return (1 + nominal) / (1 + inflation) - 1; }
  function rates(a) {
    if (a.basis === "real") return {disc: fisherReal(a.discount_rate, a.inflation_rate), e: fisherReal(a.energy_escalation, a.inflation_rate),
      m: fisherReal(a.maintenance_escalation, a.inflation_rate), infl: 0};
    return {disc: a.discount_rate, e: a.energy_escalation, m: a.maintenance_escalation, infl: a.inflation_rate};
  }
  function validateAssumptions(a) {
    const n = Math.trunc(a.analysis_years);
    if (!(n >= 1 && n <= 60)) throw new Error("분석기간은 1~60년이어야 합니다.");
    [["할인율", a.discount_rate], ["물가상승률", a.inflation_rate], ["에너지 단가 상승률", a.energy_escalation], ["유지관리비 상승률", a.maintenance_escalation]]
      .forEach(([nm, v]) => { if (na(v) || !(v > -0.5 && v < 1)) throw new Error(`${nm}이(가) 유효 범위(-50%~100%)를 벗어났습니다.`); });
    if (a.discount_rate < 0) throw new Error("할인율은 음수일 수 없습니다.");
    if (a.basis !== "nominal" && a.basis !== "real") throw new Error("basis는 nominal 또는 real 이어야 합니다.");
  }
  function alternative(label, initial_capex, energy_use, energy_price, annual_maintenance, o) {
    o = o || {};
    return {label, initial_capex, energy_use, energy_price, annual_maintenance, energy_unit: o.energy_unit || "kWh",
      replacement_cost: o.replacement_cost || 0, replacement_interval: o.replacement_interval || null,
      residual_value: o.residual_value || 0, annual_other_benefit: o.annual_other_benefit || 0};
  }
  const annualEnergyCost = (alt) => alt.energy_use * alt.energy_price / WON_PER_MILLION;
  function cashFlows(alt, a) {
    validateAssumptions(a);
    const r = rates(a), n = Math.trunc(a.analysis_years), rows = [];
    for (let t = 0; t <= n; t++) {
      const capex = t === 0 ? alt.initial_capex : 0;
      const energy = t >= 1 ? annualEnergyCost(alt) * Math.pow(1 + r.e, t) : 0;
      const maint = t >= 1 ? alt.annual_maintenance * Math.pow(1 + r.m, t) : 0;
      const repl = (alt.replacement_interval && t >= 1 && t < n && t % alt.replacement_interval === 0) ? alt.replacement_cost * Math.pow(1 + r.infl, t) : 0;
      const resid = t === n ? alt.residual_value * Math.pow(1 + r.infl, t) : 0;
      const benefit = t >= 1 ? alt.annual_other_benefit * Math.pow(1 + r.infl, t) : 0;
      const df = 1 / Math.pow(1 + r.disc, t);
      const total = capex + energy + maint + repl - resid;
      rows.push({year: t, capex, energy, maintenance: maint, replacement: repl, residual: -resid, total_cost: total,
        other_benefit: benefit, discount_factor: df, pv_cost: total * df});
    }
    return rows;
  }
  function irr(flows, lo = -0.99, hi = 10.0, tol = 1e-10) {
    if (!flows.length || flows.every((v) => v === 0)) return null;
    const npv = (r) => flows.reduce((s, v, t) => s + v / Math.pow(1 + r, t), 0);
    let fLo = npv(lo); const fHi = npv(hi);
    if (fLo === 0) return lo;
    if (fLo * fHi > 0) return null;
    for (let i = 0; i < 300; i++) {
      const mid = (lo + hi) / 2, fMid = npv(mid);
      if (Math.abs(fMid) < tol || (hi - lo) < 1e-12) return mid;
      if (fLo * fMid < 0) hi = mid; else { lo = mid; fLo = fMid; }
    }
    return (lo + hi) / 2;
  }
  function signChanges(flows) {
    const s = flows.filter((v) => v !== 0);
    let c = 0;
    for (let i = 1; i < s.length; i++) if ((s[i - 1] > 0) !== (s[i] > 0)) c++;
    return c;
  }
  const sum = (xs) => xs.reduce((s, v) => s + v, 0);
  function lcc(alt, a) {
    const f = cashFlows(alt, a);
    const pv = (k) => sum(f.map((x) => x[k] * x.discount_factor));
    return {label: alt.label, lcc: sum(f.map((x) => x.pv_cost)),
      pv_breakdown: {"초기 투자비": pv("capex"), "에너지비 PV": pv("energy"), "유지관리비 PV": pv("maintenance"), "교체비 PV": pv("replacement"), "잔존가치 PV": pv("residual")},
      total_nominal_cost: sum(f.map((x) => x.total_cost)), annual_energy_cost: annualEnergyCost(alt), annual_maintenance: alt.annual_maintenance,
      flows: f, npv: null, simple_payback: null, discounted_payback: null, roi_pct: null, irr_pct: null, delta_capex: null, year1_net_saving: null, notes: []};
  }
  function compare(alts, a, baselineLabel) {
    if (!alts.length) return [];
    const labels = alts.map((x) => x.label);
    if (new Set(labels).size !== labels.length) throw new Error("대안명이 중복되었습니다.");
    const results = alts.map((x) => lcc(x, a));
    const base = results.find((r) => r.label === baselineLabel) || null;
    if (baselineLabel && !base) throw new Error(`기준 대안 '${baselineLabel}' 을(를) 찾을 수 없습니다.`);
    results.forEach((r) => {
      const f = r.flows;
      let saving, dCapex;
      if (base) {
        const bf = base.flows;
        saving = f.map((x, t) => (bf[t].total_cost - bf[t].capex) - (x.total_cost - x.capex) + (x.other_benefit - bf[t].other_benefit));
        dCapex = f[0].capex - bf[0].capex;
      } else {
        saving = f.map((x) => x.other_benefit - (x.total_cost - x.capex));
        dCapex = f[0].capex;
      }
      saving = saving.map((v, t) => (t >= 1 ? v : 0));
      const pvSaving = saving.map((v, t) => v * f[t].discount_factor);
      r.npv = sum(pvSaving) - dCapex;
      r.delta_capex = dCapex;
      r.year1_net_saving = saving.length > 1 ? saving[1] : 0;
      let acc = 0;
      const cumPvNet = pvSaving.map((v) => { acc += v; return acc - dCapex; });
      if (base && r.label === base.label) { r.notes.push("기준 대안"); return; }
      if (dCapex <= 0) {
        r.simple_payback = r.year1_net_saving > 0 ? 0 : null;
        r.discounted_payback = r.year1_net_saving > 0 ? 0 : null;
        r.notes.push("추가 투자 없음 (ΔCAPEX ≤ 0)");
      } else {
        r.simple_payback = r.year1_net_saving > 0 ? dCapex / r.year1_net_saving : null;
        r.discounted_payback = null;
        for (let t = 1; t < cumPvNet.length; t++) {
          if (cumPvNet[t] >= 0) {
            const prev = cumPvNet[t - 1];
            r.discounted_payback = (t - 1) + (cumPvNet[t] !== prev ? -prev / (cumPvNet[t] - prev) : 0);
            break;
          }
        }
        r.roi_pct = (sum(saving) - dCapex) / dCapex * 100;
        const cf = [-dCapex].concat(saving.slice(1));
        let k = irr(cf);
        if (k !== null) {
          if (a.basis === "real") k = (1 + k) * (1 + a.inflation_rate) - 1;
          r.irr_pct = k * 100;
        } else r.notes.push("IRR 산정 불가 (분석기간 내 순현금흐름 부호 변화 없음)");
        if (signChanges(cf) > 1) r.notes.push("현금흐름 부호가 여러 번 바뀜 → IRR 해가 여러 개일 수 있음, NPV 기준으로 판단");
      }
      if (r.simple_payback === null) r.notes.push("연간 순절감액 ≤ 0 → 투자회수 불가");
      if (r.discounted_payback === null && r.simple_payback !== null) r.notes.push("분석기간 내 할인 회수 불가");
    });
    return results;
  }

  /* ---------------------------------------------------------------- analyst (E03) */
  function efficiencyGainDefault(dflt) {
    return {gain: Number(dflt), source: "정책 기본값", detail: `정책 기본값 ${fmt(Number(dflt) * 100, 1)}% 적용 (설비 효율 데이터 없음)`};
  }
  /* failure_cost with entered totals: count = measured failure events (all with an amount), total = their cost + loss */
  function failureCost(count, total, historyYears, minYears) {
    const out = {applied: false, annual: null, count: 0, years: Math.trunc(historyYears || 0), total: null, reason: ""};
    if (na(count) || Number(count) <= 0) { out.reason = "실측 고장 이력 없음"; return out; }
    out.count = Math.trunc(count);
    if (na(total)) { out.reason = "실측 고장 이력에 비용·생산 손실 금액 없음"; return out; }
    if (out.years < Math.trunc(minYears)) { out.reason = `이력 ${out.years}개 연도 < 기준 ${Math.trunc(minYears)}개 연도`; return out; }
    out.applied = true; out.total = Number(total); out.annual = Number(total) / out.years;
    out.reason = `실측 고장 ${out.count}건 · ${out.years}개 연도 평균`;
    return out;
  }
  function generateAlternatives(asset, gainInfo, failure) {
    const notes = [], skipped = [];
    let energy = na(asset.annual_energy_cost) ? null : Number(asset.annual_energy_cost);
    let om = asset.annual_om;
    if (na(om)) { om = 0; notes.push("유지관리비 미입력 → 모든 대안 0으로 동일 처리 (대안 간 차이에는 영향 없음)"); }
    om = Number(om);
    let capex = asset.replacement_cost, capexSrc = "설비 대장 교체비";
    if (na(capex)) { capex = asset.capex_estimate; capexSrc = "설비 대장 투자비 추정"; }
    capex = na(capex) ? null : Number(capex);
    const e = energy === null ? 0 : energy;
    if (energy === null) notes.push("연간 에너지비 미입력 → 에너지비 0으로 처리");
    const alt = (label, cx, en, extra = 0) => alternative(label, cx, en * WON_PER_MILLION, 1.0, om + extra, {energy_unit: "원"});
    let keepExtra = 0;
    if (failure) {
      if (failure.applied) {
        keepExtra = Number(failure.annual);
        notes.push(`고장·정지 비용 연 ${fmt(keepExtra, 1)}백만원을 현행 유지 대안에만 반영 (${failure.reason}) — 교체 대안은 신규 설비 고장 실적이 없어 0으로 둠 (교체 시 이 비용이 없어진다는 가정)`);
      } else notes.push(`고장·정지 비용 미반영 — ${failure.reason || "근거 없음"}`);
    }
    const alts = [alt(KEEP, 0, e, keepExtra)];
    if (capex === null || capex <= 0) {
      skipped.push(`${SAME}: 교체비·투자비 추정 미입력`, `${HIGH_EFF}: 교체비·투자비 추정 미입력`);
      return {alts, notes, skipped};
    }
    alts.push(alt(SAME, capex, e));
    notes.push(`${SAME} 투자비 ${fmt(capex, 0)}백만원 (${capexSrc})`);
    if (energy === null || energy <= 0) skipped.push(`${HIGH_EFF}: 연간 에너지비 미입력 → 에너지 절감 산정 불가`);
    else {
      const g = Number(gainInfo.gain);
      alts.push(alt(HIGH_EFF, capex, energy * (1 - g)));
      notes.push(`고효율 교체 투자비는 동일 사양 교체와 같다고 가정 (${fmt(capex, 0)}백만원) — 견적 확보 시 갱신 필요`);
      notes.push(`고효율 교체 에너지비 = ${fmt(energy, 1)} × (1 − ${fmt(g * 100, 1)}%) [${gainInfo.source}]`);
    }
    return {alts, notes, skipped};
  }
  function economics(alts, a, scenarios) {
    const res = {};
    compare(alts, a, KEEP).forEach((r) => { res[r.label] = r; });
    const out = {results: {}, best: null, scenarios: {}, energy_saving_y1: null};
    Object.keys(res).forEach((k) => {
      const r = res[k];
      out.results[k] = {npv: r.npv, irr_pct: r.irr_pct, lcc: r.lcc, simple_payback: r.simple_payback, discounted_payback: r.discounted_payback,
        roi_pct: r.roi_pct, annual_energy_cost: r.annual_energy_cost, notes: r.notes.slice()};
    });
    const cands = Object.keys(res).filter((k) => k !== KEEP);
    if (!cands.length) return out;
    let best = cands[0];
    cands.forEach((k) => { if (res[k].npv > res[best].npv) best = k; });
    out.best = best;
    SCENARIOS.forEach((s) => {
      const a2 = Object.assign({}, a, {energy_escalation: Number(scenarios[s])});
      out.scenarios[s] = compare(alts, a2, KEEP).find((r) => r.label === best).npv;
    });
    out.energy_saving_y1 = res[KEEP].annual_energy_cost - res[best].annual_energy_cost;
    return out;
  }
  function stabilityScore(condition, fpy, fullAt) {
    const parts = [];
    if (!na(condition)) parts.push((Number(condition) - 1) / 4 * 100);
    if (!na(fpy)) parts.push(Math.min(100, Number(fpy) / Number(fullAt) * 100));
    return parts.length ? Math.max.apply(null, parts) : null;
  }
  function urgencyScore(age, life) {
    const st = lifeState(age, life);
    if (st === OVERDUE) return 100;
    if (st === NEAR) return 70;
    if (st === NORMAL) return Number(age) / Number(life) * 50;
    return null;
  }
  function economicsScore(npv, capex, fullRatio) {
    if (na(npv) || na(capex) || na(fullRatio)) return null;
    capex = Number(capex); npv = Number(npv); fullRatio = Number(fullRatio);
    if (capex <= 0 || fullRatio <= 0) return null;
    if (npv <= 0) return 0;
    return 100 * Math.min(npv / capex / fullRatio, 1);
  }
  function statusFromMissing(missing) {
    if (missing.indexOf(NO_CAPEX) >= 0) return NEED_CAPEX;
    return missing.length ? WAITING : READY;
  }
  function evaluationStatus(asset, rFull) {
    const missing = [];
    if (na(asset.replacement_cost) && na(asset.capex_estimate)) missing.push(NO_CAPEX);
    [["install_year", "설치연도"], ["design_life_years", "내용연수"], ["condition_score", "상태 점수"], ["annual_energy_cost", "연간 에너지비"]]
      .forEach(([f, lab]) => { if (na(asset[f])) missing.push(lab); });
    if (na(rFull) || Number(rFull) <= 0) missing.push(R_FULL_MISSING);
    return {status: statusFromMissing(missing), missing};
  }
  function rank(cands, weights) {
    const vals = cands.map((c) => c.energy).filter((v) => !na(v));
    const lo = vals.length ? Math.min.apply(null, vals) : 0, hi = vals.length ? Math.max.apply(null, vals) : 0;
    const out = cands.map((c) => {
      const e = c.energy;
      const s = {economics: na(c.economics) ? null : Number(c.economics),
        energy: na(e) ? null : (hi === lo ? 100 : (e - lo) / (hi - lo) * 100),
        stability: na(c.stability) ? null : Number(c.stability), urgency: na(c.urgency) ? null : Number(c.urgency)};
      const used = SUBSCORES.filter((k) => s[k] !== null);
      const wsum = sum(used.map((k) => Number(weights[k])));
      const total = wsum ? sum(used.map((k) => s[k] * Number(weights[k]))) / wsum : null;
      return Object.assign({}, c, {scores: s, total, excluded: SUBSCORES.filter((k) => s[k] === null), rank: null});
    });
    out.filter((o) => o.total !== null).sort((x, y) => y.total - x.total).forEach((o, i) => { o.rank = i + 1; });
    return out;
  }
  function verdict(row) {
    if (row.status !== READY) return `${row.status} — ` + row.missing.join(", ");
    if (row.best === null) return "교체 대안 산정 불가 — 교체비 미입력";
    if (row.npv !== null && row.npv > 0) return `${row.best} 경제성 있음 (현행 유지 대비 NPV +${fmt(row.npv, 0)}백만원)`;
    if (row.life_state === OVERDUE || row.life_state === NEAR) return `경제성 부족하나 ${row.life_state} — 교체 시기 검토 (${row.best} 기준)`;
    return "현행 유지 — 교체 경제성 부족";
  }

  /* One entered asset → an analysis row (same keys as the Python snapshot rows). entry fields:
     id, name, site_name, type_name, install_year, design_life_years, condition_score, annual_energy_cost, annual_om,
     replacement_cost, capex_estimate, history_years, failure_count, failure_cost_total */
  function analyzeEntry(x, basis, policy, cy) {
    const age = na(x.install_year) ? null : cy - Number(x.install_year);
    const life = na(x.design_life_years) ? null : Number(x.design_life_years);
    const pa = policy.assumptions || {};
    const g = efficiencyGainDefault(policy.efficiency_gain);
    const hy = na(x.history_years) ? 0 : Math.trunc(x.history_years);
    const fail = failureCost(x.failure_count, x.failure_cost_total, hy, na(pa.failure_cost_min_years) ? 3 : pa.failure_cost_min_years);
    const gen = generateAlternatives({annual_energy_cost: x.annual_energy_cost, annual_om: x.annual_om, replacement_cost: x.replacement_cost,
      capex_estimate: x.capex_estimate}, g, fail);
    const e = economics(gen.alts, basis.assumptions, basis.scenarios);
    const best = e.best;
    const fpy = (na(x.failure_count) || Number(x.failure_count) <= 0 || !hy) ? null : Number(x.failure_count) / hy;
    const stab = stabilityScore(na(x.condition_score) ? null : x.condition_score, fpy, na(pa.failure_per_year_full_score) ? 2 : pa.failure_per_year_full_score);
    const urg = urgencyScore(age, life);
    const row = {id: x.id, name: x.name, site_name: x.site_name, type_name: x.type_name || null, sufficiency: "직접 입력", needs: [],
      history_years: hy, life_state: lifeState(age, life), age, design_life: life, condition: na(x.condition_score) ? null : Number(x.condition_score),
      failures_per_year: fpy, gain: g.gain, gain_source: g.source, gain_detail: g.detail, alternatives: e.results, notes: gen.notes,
      skipped: gen.skipped, best, npv: best === null ? null : e.results[best].npv, irr_pct: best === null ? null : e.results[best].irr_pct,
      simple_payback: best === null ? null : e.results[best].simple_payback,
      capex: best === null ? null : gen.alts.find((a) => a.label === best).initial_capex,
      scenarios: e.scenarios, energy_saving_y1: e.energy_saving_y1, stability: stab, urgency: urg, total: null, rank: null, scores: null,
      excluded: null, failure: fail, local: true};
    const st = evaluationStatus(x, policy.economics_full_ratio);
    row.status = st.status; row.missing = st.missing; row.install_year_error = false;
    row.economics_score = economicsScore(row.npv, row.capex, policy.economics_full_ratio);
    return row;
  }
  /* Re-apply the policy's R_full to a row computed elsewhere (snapshot rows): status + economics score, same rules. */
  function applyFullRatio(row, rFull) {
    const missing = (row.missing || []).filter((m) => m !== R_FULL_MISSING);
    if (na(rFull) || Number(rFull) <= 0) missing.push(R_FULL_MISSING);
    return Object.assign({}, row, {missing, status: statusFromMissing(missing), economics_score: economicsScore(row.npv, row.capex, rFull)});
  }
  /* analyst_service.run tail: rank READY rows, verdict, sort, cumulative CAPEX vs budget */
  function finish(rows, policy) {
    rows = rows.map((r) => Object.assign({}, r, {total: null, rank: null, scores: null, excluded: null}));
    const cands = rows.filter((r) => r.status === READY).map((r) => ({id: r.id, economics: r.economics_score, energy: r.energy_saving_y1,
      stability: r.stability, urgency: r.urgency}));
    const ranked = {};
    rank(cands, policy.weights).forEach((c) => { ranked[c.id] = c; });
    rows.forEach((r) => {
      const c = ranked[r.id];
      if (c) Object.assign(r, {total: c.total, rank: c.rank, scores: c.scores, excluded: c.excluded});
      r.verdict = verdict(r);
    });
    rows = rows.map((r, i) => [r, i]).sort((p, q) => {
      const a = p[0].rank === null ? 1 : 0, b = q[0].rank === null ? 1 : 0;
      return a - b || (p[0].rank || 0) - (q[0].rank || 0) || p[1] - q[1];
    }).map((p) => p[0]);
    const budget = policy.annual_budget;
    let cum = 0;
    rows.forEach((r) => {
      r.cum_capex = r.within_budget = null;
      if (r.rank !== null && r.capex !== null) { cum += r.capex; r.cum_capex = cum; r.within_budget = na(budget) ? null : cum <= budget; }
    });
    return rows;
  }
  function analyze(entries, basis, policy, cy) {
    return finish(entries.map((x) => analyzeEntry(x, basis, policy, cy)), policy);
  }

  /* ---------------------------------------------------------------- budget (E04) */
  const ROUNDING_NOTE = "최적 조합 탐색은 투자비를 백만원 단위로 올림(예산은 내림)해 계산 — 선정 결과는 항상 실제 예산 이내";
  const CONSTRAINTS = [
    "대상: 평가 상태 '투자 우선순위 평가 가능' 설비만 (투자비 입력 필요·분석 대기 설비는 제외)",
    "투자비 = 설비별 최적 교체 대안의 초기 투자비 (LCC 엔진 입력값), 선정 설비 투자비 합계 ≤ 연간 예산",
    "설비당 1건, 부분 선정 없음 (0/1)",
    "우선순위 순 배분: 순위대로 담고, 남은 예산에 안 들어가면 건너뛰고 다음 순위 확인 (NPV 조건 없음)",
    "최적 조합: NPV(기준) > 0 설비만 후보, NPV 합계 최대 · 동률이면 투자비 합계 작은 쪽 · 그다음 점수 합계 큰 쪽",
    "필수 포함 설비(선택 기능, 기본 꺼짐): 두 방식 모두 먼저 포함하고 나머지 예산으로 배분",
    ROUNDING_NOTE];
  const byRankId = (x, y) => ((x.rank === null ? 1 : 0) - (y.rank === null ? 1 : 0)) || ((x.rank || 0) - (y.rank || 0)) || (x.id < y.id ? -1 : x.id > y.id ? 1 : 0);
  function summary(sel, budget) {
    sel = sel.slice().sort(byRankId);
    const s = (k) => sum(sel.map((x) => (na(x[k]) ? 0 : Number(x[k]))));
    const capex = s("capex");
    return {ids: sel.map((x) => x.id), count: sel.length, capex, remaining: Number(budget) - capex, npv: s("npv"), npv_pess: s("npv_pess"),
      npv_opt: s("npv_opt"), saving_y1: s("saving_y1"), score_sum: s("total")};
  }
  function checkBudget(b) {
    if (na(b)) throw new Error("연간 예산이 설정되지 않았습니다");
    if (Number(b) < 0) throw new Error("연간 예산은 0 이상");
    return Number(b);
  }
  const valid = (items) => items.filter((x) => !na(x.capex) && Number(x.capex) > 0 && !na(x.npv));
  function priorityFill(items, budget) {
    budget = checkBudget(budget);
    items = valid(items);
    const out = {mandatory: [], infeasible: false, reason: "", skipped: []};
    let used = 0;
    const sel = [];
    items.slice().sort(byRankId).forEach((x) => {
      if (used + Number(x.capex) <= budget + 1e-9) { sel.push(x); used += Number(x.capex); } else out.skipped.push(x.id);
    });
    return Object.assign(summary(sel, budget), out);
  }
  const units = (capex) => Math.ceil(Number(capex) - 1e-9);
  const r6 = (v) => Math.round(v * 1e6) / 1e6;
  const gt = (a, b) => { for (let i = 0; i < 3; i++) { const x = r6(a[i]), y = r6(b[i]); if (x !== y) return x > y; } return false; };
  function optimal(items, budget) {
    budget = checkBudget(budget);
    items = valid(items);
    const out = {mandatory: [], infeasible: false, reason: "", rounding_note: ROUNDING_NOTE};
    const cand = items.filter((x) => Number(x.npv) > 0);
    const cap = Math.floor(budget + 1e-9);
    let dp = [];
    for (let c = 0; c <= cap; c++) dp.push({v: [0, 0, 0], m: []});
    cand.forEach((x, i) => {
      const w = units(x.capex);
      if (w > cap) return;
      const v = [Number(x.npv), -Number(x.capex), na(x.total) ? 0 : Number(x.total)];
      for (let c = cap; c >= w; c--) {
        const p = dp[c - w], nv = [p.v[0] + v[0], p.v[1] + v[1], p.v[2] + v[2]];
        if (gt(nv, dp[c].v)) dp[c] = {v: nv, m: p.m.concat([i])};
      }
    });
    const pick = cap >= 0 ? dp[cap].m : [];
    return Object.assign(summary(pick.map((i) => cand[i]), budget), out);
  }
  function itemsFrom(rows) {
    return rows.filter((r) => r.status === READY && r.rank !== null).map((r) => ({id: r.id, name: r.name, site_name: r.site_name, rank: r.rank,
      best: r.best, capex: r.capex, npv: r.npv, npv_pess: (r.scenarios || {})["비관"], npv_opt: (r.scenarios || {})["낙관"],
      saving_y1: r.energy_saving_y1, total: r.total}));
  }
  function budgetCompare(rows, budget) {
    budget = checkBudget(budget);
    const items = itemsFrom(rows), ok = valid(items);
    const excluded = items.filter((x) => ok.indexOf(x) < 0).map((x) => ({id: x.id, name: x.name, reason: "투자비 또는 NPV 없음"}));
    const p = priorityFill(ok, budget), o = optimal(ok, budget);
    return {budget, items: ok, excluded, mandatory: [], priority: p, optimal: o,
      added: o.ids.filter((i) => p.ids.indexOf(i) < 0), removed: p.ids.filter((i) => o.ids.indexOf(i) < 0), constraints: CONSTRAINTS};
  }

  const API = {KEEP, SAME, HIGH_EFF, READY, WAITING, NEED_CAPEX, R_FULL_MISSING, lifeState, alternative, compare, irr, failureCost,
    generateAlternatives, economics, stabilityScore, urgencyScore, economicsScore, evaluationStatus, rank, verdict, analyzeEntry,
    applyFullRatio, finish, analyze, priorityFill, optimal, budgetCompare, itemsFrom};
  if (typeof module !== "undefined" && module.exports) module.exports = API; else root.FIC_ENGINE = API;
})(typeof window !== "undefined" ? window : this);
