"""
make_dashboard_preview.py -- a STATIC HTML preview of the dashboard's key charts (for reviewers without Streamlit).
Uses the dashboard's own chart functions and data bundle, so it shows exactly what the app draws. It is not the app:
no filters, no simulator. Needs internet when opened (Plotly.js is loaded from a CDN).
RUN  python src/make_dashboard_preview.py     OUTPUT  docs/dashboard_preview.html
"""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "dashboard"))
import pandas as pd
from lib import charts, data, fmt, kpi, sim

B = data.load_bundle(ROOT / "dashboard" / "data")
mb = B["margin_buildup"].set_index("period"); N, D = mb.loc["Night"], mb.loc["Day"]
FIN, EX = B["experiment"]["financial"], B["experiment"]; lift = B["experiment_outcomes"].set_index("outcome").loc["night_orders"]
base = sim.build_base(B["city_economics"]); curve = sim.margin_curve(base, list(base.index), range(-60, 151, 5))
_, s0 = sim.simulate(base, list(base.index))
cards = [("Night margin per order", fmt.inr(N.contribution_margin_per_order, 2)), ("Total night result (8 weeks)", fmt.inr(N.total_contribution_margin)),
         ("Volume needed to break even", f"+{B['break_even'][(B['break_even'].scope == 'All cities') & B['break_even'].refund_scenario.str.startswith('A')].volume_uplift_needed_pct.iloc[0]:.1f}%"),
         ("Free-delivery lift (night orders)", fmt.pct(lift.lift_pct, 2, True)), ("Free delivery: effect on night margin", fmt.inr(FIN["delta_total"]))]
figs = [charts.per_order_waterfall(N, D), charts.city_margin_bars(B["city_economics"].query("period == 'Night'")), charts.exp_weekly(B["experiment_weekly"]),
        charts.fin_waterfall(FIN["volume_effect"], FIN["fee_effect"], FIN["other_effect"], FIN["delta_total"]), charts.weekly_fin(B["experiment_weekly_financials"]),
        charts.store_scatter(B["store_economics"]), charts.sim_curve(curve, 0.0, s0["night_margin"])]
html = ["<html><head><meta charset='utf-8'><title>Dashboard preview</title><style>body{font-family:Inter,Segoe UI,Arial;margin:24px;max-width:1200px}"
        ".cards{display:flex;gap:12px;flex-wrap:wrap}.card{background:#F6F7FB;border:1px solid #E3E6EE;border-radius:10px;padding:12px 16px;min-width:190px}.card b{font-size:1.4rem}</style></head><body>",
        "<h1>🌙 Zippto Night Owl: dashboard preview (static)</h1><p>Charts drawn by the dashboard's own functions from dashboard/data. Open the Streamlit app for filters and the simulator.</p><div class='cards'>"]
html += [f"<div class='card'>{k}<br><b>{v}</b></div>" for k, v in cards] + ["</div>"]
html += [f.to_html(full_html=False, include_plotlyjs="cdn" if i == 0 else False) for i, f in enumerate(figs)] + ["</body></html>"]
(ROOT / "docs" / "dashboard_preview.html").write_text("\n".join(html))
print("wrote docs/dashboard_preview.html", round(len("\n".join(html)) / 1024), "KB,", len(figs), "charts")
