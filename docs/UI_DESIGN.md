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
