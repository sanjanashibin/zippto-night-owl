# Dashboard guide (Stage 5)

## Run locally
```bash
pip install -r dashboard/requirements.txt         # streamlit, pandas, numpy, plotly (pinned to the tested versions)
streamlit run dashboard/app.py                    # opens http://localhost:8501
```
The app needs only the folder `dashboard/` (it reads `dashboard/data/`). It does not need the raw dataset, the Stage 2 tables, `outputs/` or any credentials.
Rebuild the data bundle after re-running Stages 2-4: `python src/build_dashboard_data.py`. Static preview without Streamlit: `docs/dashboard_preview.html`.

## Pages
| page | what it shows | where the numbers come from |
|---|---|---|
| Executive overview | 5 headline KPIs, observed / statistical / projection summary, per-order waterfall, city margins | validated Stage 4 files (margin_buildup, break_even, experiment) |
| Unit economics | margin build-up, fixed vs variable cost, night-vs-day gap, city profitability, break-even by refund scenario, store-night bands, levers | Stage 4 CSVs |
| Experiment analysis | design and randomisation, primary result with CI, all outcomes (Holm), baseline-adjusted result, conversion vs frequency, weekly lift with CI band, fading tests, financial impact, whole-business scenarios, subgroups, guardrails, limits | Stage 4 experiment CSV/JSON |
| City & store performance | explorer with filters (city, week, hour band, experiment group): orders, GMV, AOV, net revenue, contribution margin, margin per order, on-time %, refund rate, repeat rate; trend; by city and band; store and store-night drill-down with break-even | `dashboard_cube.csv`, `dashboard_repeat.csv`, `store_night_profitability.csv` |
| Scenario simulator | cities operating at night, volume change, fee mode and fee, fixed cost per store-night, rider cost, refund treatment, shifted-order share; presets; projected margin, break-even, curve | model in `dashboard/lib/sim.py` using observed city inputs |
| Recommendations | per decision: observed, statistical evidence, projection, proposed action (city actions follow the CI of the Stage 4 city scenarios) | Stage 4 files |
| Data & definitions | definitions, lineage, checksummed file list, limitations | manifest |

## How the filters stay correct
- **Additive measures** (orders, GMV, costs, on-time orders, refunds) are sums in a small cube at city x week x hour band x group. Any filter = add up the matching rows, then divide (AOV = GMV / orders). Ratios are never averaged.
- **Repeat rate** counts customers with 2+ orders, so it cannot be added across weeks or hour bands. It is pre-counted for every week and hour-band scope the app offers (82 scopes); city and group selections can be added because each customer belongs to one city and one group (checked when the bundle is built).
- **Contribution margin** in the explorer subtracts the store cost allocated to each order by the approved store-night method. Fixed cost is shared by both experiment groups, so when only one group is selected the page warns and tells you to compare groups on variable margin.
- The store-night drill-down is night-only; its fixed cost cannot be split by group.

## Scenario simulator model (PROJECTION)
Per city that keeps night service: `night margin = orders x (goods margin + fee - rider - packaging - refund drag) - store-nights x fixed cost per store-night`, with `orders = observed x (1 + volume change)`. Volume and fee are independent inputs: **no demand elasticity is estimated**. The presets use volumes measured in the randomised experiment, which tested only ₹0 and ₹25. A city that stops night service saves its fixed cost (assumed fully avoidable) and loses its orders; a chosen share reappears as day orders (illustrative). At default inputs the model reproduces the validated observed night result exactly (−₹6,31,513.43).

## Privacy and failure behaviour
- The bundle holds only aggregates (smallest cube cell: 140 orders). No customer, order, rider or refund identifiers, no timestamps of individual orders.
- On start the app checks: required files and columns, SHA-256 of every file against the manifest, no row-level columns or identifier patterns, non-negative measures, valid cities and groups, and consistency of the cube with the validated Stage 4 night order count. Any failure shows a plain explanation and **no numbers**.

## Deploying (not done yet; needs your go-ahead)
Streamlit Community Cloud: repository = your public repo; branch = main; main file path = `dashboard/app.py`; Python 3.12; dependencies file = `dashboard/requirements.txt`; no secrets. `dashboard/data/` must be committed (it is not git-ignored). `.streamlit/config.toml` exists at the root and in `dashboard/`.

## Tests
`python src/validate_dashboard.py` (66 independent checks, about 30 seconds) and `python src/test_dashboard_checks.py` (16 deliberate corruptions of code and data must each be caught; about 4 minutes, runnable in slices `0:5`, `5:11`, `11:16`).
