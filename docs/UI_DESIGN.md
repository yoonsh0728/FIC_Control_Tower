# FIC Control Tower — Enterprise UI (2026-12)

Display-only redesign. No formula, calculation, data structure or DB change.

## Design tokens (config.py)
| Token | Value | Use |
|---|---|---|
| NAVY | #14243A | sidebar, headings, key numbers |
| NAVY_2 | #1F3A5C | active menu |
| SLATE | #4A6283 | secondary |
| ACCENT | #3478F6 | buttons, links, primary series |
| LIGHT | #F5F7FA | page background |
| RULE | #E3E8EF | borders |
| POSITIVE / WARNING / NEGATIVE | #16824F / #A86A0C / #C93636 | status text |

Cards: white, 1px border, 6px radius, no shadow, no gradient. Numbers use tabular figures and right alignment.
All CSS lives in `components/sidebar.py` (`CSS`); chart palette in `components/charts.py`.

## Layout
- Sidebar (`components/terms.py: NAV_SECTIONS`): Overview · Assets & Projects · Analytics · Assurance, with
  Data Management and Settings at the bottom. Existing pages stay as sub-items (Facility Lifecycle, Engineering Review,
  Project Management).
- Header bar (`render_topbar`): view scope (country / site), search, Data Management, system status.
- Page header (`page_header`): breadcrumb, English + Korean title, description, scope and data date.
- Detail pages: summary numbers → charts → tables → rationale. Empty / pending / error states: `empty_state()`.

## New menu pages (no new calculation)
| Page | Content |
|---|---|
| 10 Economic Analysis | existing LCC screen (`lcc_view`) |
| 11 Scenario Analysis | existing energy-price scenarios + sensitivity (Tornado) |
| 12 Monte Carlo | placeholder: no simulation logic yet (needs approved method) |
| 13 Reporting | catalogue of existing reports + investment summary export |
| 14 Data Management | data import, DEMO data, backup (moved from the sidebar) |

## Dashboard
Row 1: Total Assets, Total Investment, Expected Savings (sum of LCC first-year energy saving of the best alternative),
Investment ROI (shown as "합산 방식 미확정": only per-alternative ROI exists; no portfolio aggregation formula approved).
Row 2: investment portfolio by type, asset distribution by life state. Row 3: project progress, AI proposals, recent changes.
The previous dashboard cards follow under "Operations Detail".

## HTML results dashboard (single file)
`static/dashboard_template.html` uses the same tokens: navy sidebar with the six result sections, white header bar
(title, basis/policy chips, print), flat 6px cards, tabular numbers. Data, calculations and the snapshot JSON are unchanged
(`services/html_dashboard.py`). Export: Dashboard › Export HTML Dashboard; listed in Reporting.

### In-browser data entry (설비 입력 · 기준 설정)
For users without the app: assets can be registered, edited and deleted inside the HTML file and are calculated there.
- Engine: `static/fic_engine.js` is a port of `lcc_calculator.compare`, `asset_rules.life_state`, `ai/analyst`
  (alternatives, economics, scores, status, rank), the `analyst_service.run` assembly/verdict, and `ai/budget`
  (priority fill, optimal). No new formula. `tests/test_html_engine.py` runs it in Node against the Python functions
  (random inputs, full pipeline, budget, re-ranking of snapshot rows); change both together.
- Inlined by `html_dashboard.render` at `/*__FIC_ENGINE__*/` (same single `<script>`).
- Entered assets use the economic basis exported in the file and the policy's default efficiency gain; failure cost
  from entered measured totals (same ≥ N-year rule). FIC assets' results are not changed; all READY rows are re-ranked.
- Calculation settings (R만점, annual budget) can be set temporarily in the browser on '기준 설정'; shown as "시험용", FIC policy untouched.
- Storage: localStorage (`fic_dashboard_local_v1`), plus "HTML로 저장" (writes entries into `const LOCAL0`),
  JSON backup/restore, and a CSV in the FIC import '설비 대장' sheet format. Input rules follow `data_import._parse`.

### Menu order and guidance (for first-time users)
The menu follows the order a person uses the file, grouped in the sidebar: 시작하기 → 1단계 설비 입력 → 2단계 기준 설정 →
3단계 결과 (투자 우선순위 · 예산 배분 비교 · 설비 수명 현황 · 투자사업 현황) → 참고 (승인 현황 · 판단 검증).
Old `#hash` ids still open the same screens; the file opens on 시작하기.
- 시작하기: three step cards with live state (assets entered, R만점/budget set, ranked count) and a button to each step,
  why assets are not ranked yet (counts of missing items), menu guide and a glossary. Not printed.
- Empty states say what fills them and carry a button to the screen that does it; texts that pointed at app menus
  (Settings › …, Validation › …) now say the data comes from the company FIC system and cannot be entered in the file.
- Terms (NPV, IRR, 회수기간, 투자비, 종합점수, 최적 대안, 내용연수, 경제성 만점 기준값, 평가 상태) have hover explanations;
  status pills explain each state. Form fields needed for ranking carry a '순위' tag.
- Screens and wording only: snapshot JSON, engine and calculations unchanged.
- Result screens open with a collapsible "이 화면 읽는 법" list. The priority screen states that rank = review order,
  not profit order. The budget screen opens with a one-line conclusion (② empty / same as ① / what ② adds and drops).
- Asset detail opens with a 판단 요약 card: the verdict, reasons (NPV sign and size, scenario signs, life state,
  largest weighted score) and next steps (quote for high-efficiency replacement, efficiency data, propose or record a
  non-economic reason). It only reads fields already in the row; no new formula. Number tiles carry a plain reading.
