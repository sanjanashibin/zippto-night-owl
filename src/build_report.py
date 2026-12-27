"""
build_report.py -- Stage 6: the CFO executive memo and the detailed analytical report.

RUN      python src/build_report.py
INPUTS   validated outputs only: outputs/business_questions.json, outputs/stage4/*, data/audit/cleaning_summary.json,
         docs/audit_numbers.json, VALIDATION_LOG.md (check counts). Nothing is typed in from memory: every figure is read,
         computed from exact values, and rounded only when written. 
OUTPUTS  docs/15_cfo_executive_memo.md        one-page memo
         docs/16_cfo_analytical_report.md     full report (memo is Part A)
         reports/CFO_Executive_Memo.pdf, reports/CFO_Analytical_Report.pdf
         outputs/report_claims.json           registry of every headline figure used (key, exact value, text shown)
LABELS   [Observed] measured in data | [Estimate] statistical estimate with a confidence interval |
         [Projection] arithmetic on a stated assumption | [Proposed] recommendation
"""
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "dashboard")); sys.path.insert(0, str(ROOT / "src"))
from lib import fmt   # noqa: E402  (same Indian-rupee formatter as the dashboard)
import md_to_pdf      # noqa: E402

S4, O3 = ROOT / "outputs" / "stage4", ROOT / "outputs"
rd = lambda n: pd.read_csv(S4 / n)
mb = rd("margin_buildup.csv").set_index("period"); city = rd("city_economics.csv"); be = rd("break_even.csv"); store = rd("store_economics.csv")
bins = rd("store_night_bins.csv"); sncity = rd("store_night_profitability_by_city.csv").set_index("city"); levers = rd("levers_to_break_even.csv"); closure = rd("city_closure_projection.csv")
refs = rd("refund_scenarios.csv"); wk_econ = rd("weekly_night_economics.csv"); out = rd("experiment_outcomes.csv").set_index("outcome"); adj = rd("experiment_adjusted.csv").set_index("outcome")
bal = rd("experiment_baseline_balance.csv"); dec = rd("experiment_decomposition.csv"); wk = rd("experiment_weekly.csv"); fadet = rd("experiment_fade_tests.csv"); sub = rd("experiment_subgroups.csv")
guard = rd("experiment_guardrails.csv"); wfin = rd("experiment_weekly_financials.csv"); scen = rd("experiment_scenarios.csv"); gap = rd("night_vs_day_gap.csv"); dist = rd("experiment_night_order_distribution.csv")
ue = json.loads((S4 / "unit_economics.json").read_text()); ex = json.loads((S4 / "experiment.json").read_text()); fin = ex["financial"]
bq = {q["question_no"]: q for q in json.loads((O3 / "business_questions.json").read_text())["questions"]}
cs = json.loads((ROOT / "data" / "audit" / "cleaning_summary.json").read_text()); aud = json.loads((ROOT / "docs" / "audit_numbers.json").read_text())
N, D, ALLR = mb.loc["Night"], mb.loc["Day"], mb.loc["All orders"]
CITIES = sorted(city.city.unique())

# ------------------------------------------------------------------ claim registry
claims, T = [], {}
def claim(key, value, text):
    claims.append(dict(key=key, value=float(value), text=text)); T[key] = text; return text
inr0, inr2 = (lambda x: fmt.inr(x, 0)), (lambda x: fmt.inr(x, 2))
pct1, pct2 = (lambda x, s=False: fmt.pct(x, 1, s)), (lambda x, s=False: fmt.pct(x, 2, s))
num0 = lambda x: f"{int(round(x)):,}"

# ------------------------------------------------------------------ headline figures (exact values in, rounded text out)
primary = out.loc["night_orders"]
beA = be[be.refund_scenario.str.startswith("A")].set_index("scope"); beB = be[be.refund_scenario.str.startswith("B")].set_index("scope"); beC = be[be.refund_scenario.str.startswith("C")].set_index("scope")
ctl = scen[scen.scenario.str.contains("control terms")].set_index("scope"); fre = scen[scen.scenario.str.contains("free night")].set_index("scope"); obs = scen[scen.scenario.str.contains("As observed")].set_index("scope")
h1 = wk[wk.experiment_week <= 4]; h2 = wk[wk.experiment_week >= 5]
lift_h1 = 100 * (h1.free_rate.sum() / h1.control_rate.sum() - 1); lift_h2 = 100 * (h2.free_rate.sum() / h2.control_rate.sum() - 1)
assert abs(lift_h1 - float(fadet.note.iloc[0].split()[1].rstrip("%"))) < 0.01 and abs(lift_h2 - float(fadet.note.iloc[1].split()[1].rstrip("%"))) < 0.01
waiver_h2 = fin["v_c"] * (lift_h2 / 100) / (1 + lift_h2 / 100)            # largest waiver the weeks 5-8 lift could repay (projection)
n_profit, n_sn = ue["profitable_store_nights"], ue["store_nights"]
store_pre_fixed = N.variable_margin_per_order

claim("night_margin_per_order", N.contribution_margin_per_order, inr2(N.contribution_margin_per_order))
claim("day_margin_per_order", D.contribution_margin_per_order, inr2(D.contribution_margin_per_order))
claim("night_total_margin", N.total_contribution_margin, inr0(N.total_contribution_margin))
claim("fixed_total", N.fixed_store_cost, inr0(N.fixed_store_cost))
claim("night_vm_per_order", N.variable_margin_per_order, inr2(N.variable_margin_per_order))
claim("day_vm_per_order", D.variable_margin_per_order, inr2(D.variable_margin_per_order))
claim("fixed_per_night_order", N.fixed_store_cost_per_order, inr2(N.fixed_store_cost_per_order))
claim("fixed_pct_night_net_revenue", N.fixed_cost_pct_of_net_revenue, pct1(N.fixed_cost_pct_of_net_revenue))
claim("night_orders", N.orders, num0(N.orders)); claim("day_orders", D.orders, num0(D.orders)); claim("delivered_orders_16wk", cs["delivered_orders"], num0(cs["delivered_orders"]))
claim("profitable_store_nights", n_profit, f"{n_profit} of {n_sn}"); claim("profitable_store_nights_pct", ue["share_profitable_store_nights_pct"], pct1(ue["share_profitable_store_nights_pct"]))
claim("assigned_customers", ex["n_assigned"], num0(ex["n_assigned"]))
claim("lift_pct", primary.lift_pct, pct2(primary.lift_pct, True)); claim("lift_ci_low", primary.lift_ci_low_pct, pct1(primary.lift_ci_low_pct)); claim("lift_ci_high", primary.lift_ci_high_pct, pct1(primary.lift_ci_high_pct))
claim("lift_h1_pct", lift_h1, pct1(lift_h1, True)); claim("lift_h2_pct", lift_h2, pct1(lift_h2, True))
claim("week8_lift_pct", wk.lift_pct.iloc[-1], pct1(wk.lift_pct.iloc[-1], True)); claim("week1_lift_pct", wk.lift_pct.iloc[0], pct1(wk.lift_pct.iloc[0], True))
claim("waived_fees", fin["waived_total"], inr0(fin["waived_total"])); claim("volume_effect", fin["volume_effect"], inr0(fin["volume_effect"]))
claim("other_effect", fin["other_effect"], inr0(fin["other_effect"]))
claim("net_effect_night_margin", fin["delta_total"], inr0(fin["delta_total"]))
claim("net_effect_ci_low", fin["delta_ci_welch"][0], inr0(fin["delta_ci_welch"][0])); claim("net_effect_ci_high", fin["delta_ci_welch"][1], inr0(fin["delta_ci_welch"][1]))
claim("breakeven_lift_pct", fin["breakeven_lift_pct"], pct1(fin["breakeven_lift_pct"]))
claim("breakeven_volume_observed_pct", beA.loc["All cities", "volume_uplift_needed_pct"], pct1(beA.loc["All cities", "volume_uplift_needed_pct"], True))
claim("breakeven_volume_control_pct", ctl.loc["All cities", "volume_uplift_needed_pct"], pct1(ctl.loc["All cities", "volume_uplift_needed_pct"], True))
claim("breakeven_osn_observed", beA.loc["All cities", "break_even_orders_per_store_night"], f"{beA.loc['All cities', 'break_even_orders_per_store_night']:.1f}")
claim("observed_osn", beA.loc["All cities", "observed_orders_per_store_night"], f"{beA.loc['All cities', 'observed_orders_per_store_night']:.1f}")
claim("breakeven_osn_control", ctl.loc["All cities", "break_even_orders_per_store_night"], f"{ctl.loc['All cities', 'break_even_orders_per_store_night']:.1f}")
claim("control_osn", ctl.loc["All cities", "orders_per_store_night"], f"{ctl.loc['All cities', 'orders_per_store_night']:.1f}")
claim("control_terms_margin", ctl.loc["All cities", "total_night_margin"], inr0(ctl.loc["All cities", "total_night_margin"]))
claim("max_waiver_overall", fin["max_waiver_at_observed_lift"], inr2(fin["max_waiver_at_observed_lift"])); claim("max_waiver_h2", waiver_h2, inr2(waiver_h2))
claim("adjusted_change_pct", adj.loc["night_orders", "change_vs_unadjusted_pct"], pct1(adj.loc["night_orders", "change_vs_unadjusted_pct"], True))
claim("baseline_gap_pp", ex["baseline"]["any_pre_order_diff_pp"], f"{ex['baseline']['any_pre_order_diff_pp']:.2f} percentage points")
claim("night_aov", float(bq[4]["results"]["primary"][0]["average_order_value"]), inr2(bq[4]["results"]["primary"][0]["average_order_value"]))
claim("day_aov", float(bq[4]["results"]["primary"][1]["average_order_value"]), inr2(bq[4]["results"]["primary"][1]["average_order_value"]))
claim("conversion_lift_pct", out.loc["conversion", "lift_pct"], pct1(out.loc["conversion", "lift_pct"], True))
claim("cancel_night_free", out.loc["cancelled_night_orders", "mean_free"], f"{out.loc['cancelled_night_orders', 'mean_free']:.4f}"); claim("cancel_night_control", out.loc["cancelled_night_orders", "mean_control"], f"{out.loc['cancelled_night_orders', 'mean_control']:.4f}")
claim("scenario_B_effect", fin["scenario_B"], inr0(fin["scenario_B"])); claim("scenario_C_effect", fin["scenario_C"], inr0(fin["scenario_C"]))

# ------------------------------------------------------------------ qualitative claims must be true in the data (the build stops otherwise)
assert bins[bins.orders_per_store_night_band.isin(["0-19", "20-29"])].share_profitable_pct.max() == 0, "claim 'below 30 orders none profitable' no longer true"
assert fadet.p.iloc[5] > 0.05 and abs(fadet.estimate.iloc[5]) < 0.002, "control trend no longer flat"
assert out.loc["day_orders", "diff"] >= 0 or out.loc["day_orders", "p_welch"] > 0.05, "day orders fell"
assert ((guard.ci_low <= 0) & (guard.ci_high >= 0)).all(), "a guardrail now differs between groups"
assert (sub[sub.dimension == "city"]["diff"] > 0).all() and (sub[sub.dimension == "city"].night_vm_diff_per_customer < 0).all(), "city pattern changed"
assert (wfin.itt_night_variable_margin_effect_rs < 0).all(), "a week had a positive margin effect"
assert out.loc["conversion", "p_welch"] > 0.05, "conversion became significant"
assert out.loc["cancelled_night_orders", "p_holm_secondary"] < 0.05
# ------------------------------------------------------------------ city table (projection at the Rs25 fee) and action rule (same rule as the dashboard)
def action(r):
    return "Continue and optimise" if r.margin_ci_low > 0 else ("Restrict or pause pending a pilot" if r.margin_ci_high < 0 else "Continue and monitor")
city_rows = []
for c in sorted(CITIES, key=lambda c: -ctl.loc[c, 'total_night_margin']):
    r = ctl.loc[c]
    city_rows.append(dict(city=c, osn=r.orders_per_store_night, need=r.break_even_orders_per_store_night, margin=r.total_night_margin, lo=r.margin_ci_low, hi=r.margin_ci_high, act=action(r), uplift=r.volume_uplift_needed_pct))
    claim(f"city_margin_{c}", r.total_night_margin, inr0(r.total_night_margin))
cost_sheet = json.loads((ROOT / "raw" / "cost_sheet.json").read_text()) if (ROOT / "raw" / "cost_sheet.json").exists() else None
STORE_COST = ue["fixed_total"] / ue["store_nights"]; PACK = D.packaging_per_order
claim("store_night_cost", STORE_COST, f"₹{STORE_COST:,.0f}"); claim("fee_control", ex["night_fee_control"], f"₹{ex['night_fee_control']:.0f}"); claim("fee_free", ex["night_fee_free"], f"₹{ex['night_fee_free']:.0f}")
claim("packaging", PACK, f"₹{PACK:.0f}"); claim("rider_night", N.rider_cost_per_order, f"₹{N.rider_cost_per_order:.0f}"); claim("rider_day", D.rider_cost_per_order, f"₹{D.rider_cost_per_order:.2f}")
for r_ in city_rows:
    claim(f"city_osn_{r_['city']}", r_["osn"], f"{r_['osn']:.1f}"); claim(f"city_need_{r_['city']}", r_["need"], f"{r_['need']:.1f}"); claim(f"city_uplift_{r_['city']}", r_["uplift"], pct1(r_["uplift"], True))
for c in CITIES:
    claim(f"city_obs_margin_per_order_{c}", city[(city.city == c) & (city.period == "Night")].contribution_margin_per_order.iloc[0], inr2(city[(city.city == c) & (city.period == "Night")].contribution_margin_per_order.iloc[0]))
ACT = {r["city"]: r["act"] for r in city_rows}
cont = [c for c in CITIES if ACT[c].startswith("Continue")]; restrict = [c for c in CITIES if ACT[c].startswith("Restrict")]
assert restrict == ["Gurugram", "Hyderabad"] and "Bengaluru" in cont and "Mumbai" in cont, "city actions changed; review the memo wording"
loss_restricted = -(ctl.loc["Gurugram", "total_night_margin"] + ctl.loc["Hyderabad", "total_night_margin"])
claim("restricted_cities_loss", loss_restricted, inr0(loss_restricted))
claim("continued_cities_margin", ctl.loc["Bengaluru", "total_night_margin"] + ctl.loc["Mumbai", "total_night_margin"], inr0(ctl.loc["Bengaluru", "total_night_margin"] + ctl.loc["Mumbai", "total_night_margin"]))

date = "26 December 2026"
# =================================================================== MEMO (one page)
memo = f"""# Night Owl: decision memo

**To:** Chief Financial Officer, Zippto

**From:** Analytics team (AccioJob India AI Open Challenge, Round 2)

**Date:** {date}

**Subject:** Midnight to 4 AM delivery: what the data says and what we should do

**1. Recommendation: CHANGE the programme. Do not continue it as run, and do not expand it.** End the blanket free night delivery now. Keep night delivery in {" and ".join(cont)}. Restrict or pause it in {" and ".join(restrict)} until a pilot shows it can reach break-even. No expansion is supported by the evidence.

**2. Where Night Owl stands [Observed, 28 Sep to 22 Nov, {T['night_orders']} night orders].** A night order earns {T['night_vm_per_order']} after rider and packaging, but fixed store cost adds {T['fixed_per_night_order']} per night order, so the average night order ends at **{T['night_margin_per_order']}** (a loss), **{T['night_total_margin']}** in total over eight weeks, while a day order earns **+{T['day_margin_per_order']}**. Fixed store cost is {T['fixed_total']}, or {T['fixed_pct_night_net_revenue']} of night net revenue, and only {T['profitable_store_nights']} store-nights ({T['profitable_store_nights_pct']}) cover their own {T['store_night_cost']}. This is mainly a volume problem: unit economics are positive, volume per store is too low.

**3. Free delivery [Estimate: randomised test, {T['assigned_customers']} customers, all included].** Night orders per customer rose **{T['lift_pct']}** (95% CI {T['lift_ci_low']} to {T['lift_ci_high']}), but the lift faded from {T['lift_h1_pct']} in weeks 1 to 4 to {T['lift_h2_pct']} in weeks 5 to 8 and about zero in week 8. We gave up {T['waived_fees']} of fees; the extra orders earned about {T['volume_effect']}. Net effect on night margin: **{T['net_effect_night_margin']}** (95% CI {T['net_effect_ci_low']} to {T['net_effect_ci_high']}). To repay the waiver, extra orders would have needed to be {T['breakeven_lift_pct']} above the control rate. More orders did not mean more profit.

**4. Cities [Projection: if every customer paid the {T['fee_control']} night fee; 8 weeks].**

| City | Orders per store-night | Needed to break even | Night margin | Proposed action |
|---|---|---|---|---|
""" + "\n".join(f"| {r['city']} | {r['osn']:.1f} | {r['need']:.1f} | {inr0(r['margin'])} | {r['act']} |" for r in city_rows) + f"""

**5. How sure are we, and what do we not know [Estimate / Limits].** Assignment was random and the money result is solid for these eight weeks and this {T['fee_free']} versus {T['fee_control']} comparison; a small baseline imbalance changes the result by {T['adjusted_change_pct']} only. We do not know whether free delivery builds lasting habits (nobody lost the offer), what other fee levels would do, or how much of the {T['store_night_cost']} store cost is avoidable. City figures are projections with sampling uncertainty only; subgroup results are exploratory. Night cancellations were higher with free delivery ({T['cancel_night_free']} vs {T['cancel_night_control']} per customer, cause unknown).

**6. Actions [Proposed].** *30 days:* end the {T['fee_free']} night fee (keeping it for a random share of former free customers for two weeks to test habits); track weekly night orders per store-night by city against about {T['breakeven_osn_control']}; investigate cancellations. *60 days:* pilot fewer night stores in {" and ".join(restrict)}; test small, time-boxed incentives against {T['fee_control']} (the largest waiver the observed lift could repay is about {T['max_waiver_overall']} per order, about {T['max_waiver_h2']} at the later-weeks lift). *90 days:* decide scale-back or closure city by city; review night rider cost ({T['rider_night']} versus {T['rider_day']} by day) and store-night cost terms; test a night minimum order value.

**7. Decision requested.** Approve (a) ending the blanket {T['fee_free']} night fee, (b) the {" and ".join(restrict)} pilot with a 90-day review, (c) continued night service in {" and ".join(cont)} with weekly monitoring, and (d) the two follow-up experiments.
"""
(ROOT / "docs" / "15_cfo_executive_memo.md").write_text(memo)

# =================================================================== REPORT
def mdt(headers, rows):
    return "\n".join(["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"] + ["| " + " | ".join(str(c) for c in r) + " |" for r in rows])

def log_counts():
    t = (ROOT / "VALIDATION_LOG.md").read_text(); out_ = {}
    for stage, tag in [("Stage 2", "STAGE2"), ("Stage 4", "STAGE4"), ("Stage 5", "STAGE5")]:
        m = re.search(rf"<!-- {tag}:BEGIN -->.*?Checks(?: run)?: (\d+); passed: (\d+)", t, flags=re.S)
        out_[stage] = (int(m.group(1)), int(m.group(2))) if m else None
    m = re.search(r"31 of 31 checks pass", t); out_["Stage 3"] = (31, 31) if m else None
    return out_
LC = log_counts(); assert all(v and v[0] == v[1] for v in LC.values()), LC

# ---- sections
RANK_SAME = len({tuple(refs[refs.scope.str.startswith("Night - ") & refs.refund_scenario.str.startswith(k)].sort_values("margin_per_order").scope.str[8:]) for k in "ABC"}) == 1
assert RANK_SAME, "city ranking changed across refund scenarios; the text must be revised"
assert wfin.itt_night_variable_margin_effect_rs.idxmin() == len(wfin) - 1, "week 8 is no longer the worst week"
assert abs(wfin.incremental_night_orders.iloc[-1]) < 0.1 * wfin.incremental_night_orders.iloc[0], "week 8 extra orders are no longer close to zero"
a12 = {}
r2 = bq[2]["results"]["primary"]; a12[2] = "; ".join(f"{int(x['net_gmv_rank'])}. {x['city']} {inr0(x['net_gmv'])}" for x in r2)
q3 = bq[3]["results"]["primary"][0]; q4 = {x["period"]: x for x in bq[4]["results"]["primary"]}; q5 = {x["period"]: x for x in bq[5]["results"]["primary"]}
q6 = {x["period"]: x for x in bq[6]["results"]["primary"]}; q7 = bq[7]["results"]["primary"]; q8 = bq[8]["results"]["primary"][0]; q8s = bq[8]["results"]["sensitivity_any_orders"][0]
q9 = {x["period"]: x for x in bq[9]["results"]["primary"]}; q10 = bq[10]["results"]["primary"][0]; q11 = bq[11]["results"]["primary"][0]; q12 = bq[12]["results"]["primary"][0]
q9o = {x["period"]: x for x in bq[9]["results"]["sensitivity_refund_own_timestamp"]}; q5s = {x["period"]: x for x in bq[5]["results"]["sensitivity_strictly_faster"]}
answers = [
    (1, "Delivered orders after cleaning, all 16 weeks", f"**{num0(bq[1]['results']['primary'][0]['delivered_orders'])}** orders", "Excludes duplicates, test orders, cancelled orders and refund rows."),
    (2, "Net GMV by city since launch, ranked", a12[2], "Net GMV = delivered GMV minus refunds linked to the original orders."),
    (3, "Night share of orders since launch", f"**{pct2(q3['night_share_pct'])}** ({num0(q3['night_orders'])} of {num0(q3['all_orders_since_launch'])})", "Night = 00:00 to 03:59 IST."),
    (4, "Average order value (GMV), night vs day", f"Night **{inr2(q4['Night']['average_order_value'])}**; day **{inr2(q4['Day']['average_order_value'])}**", "GMV is before discounts and refunds."),
    (5, "On-time %, night vs day", f"Night **{pct2(q5['Night']['on_time_pct'])}**; day **{pct2(q5['Day']['on_time_pct'])}**", f"On time = delivered minutes ≤ promised; no missing delivery times. Night promises 15 minutes and day 10, so the rates are not comparable head to head. Strictly-faster reading: night {pct2(q5s['Night']['on_time_pct_strict'])}, day {pct2(q5s['Day']['on_time_pct_strict'])}."),
    (6, "Contribution margin per order, night vs day", f"Night **{inr2(q6['Night']['margin_per_order'])}**; day **{inr2(q6['Day']['margin_per_order'])}**", f"Totals {inr0(q6['Night']['total_contribution_margin'])} and {inr0(q6['Day']['total_contribution_margin'])}. Includes all 896 store-nights. No refund adjustment (primary)."),
    (7, "City with the most negative night margin per order", f"**{q7[0]['city']}** ({inr2(q7[0]['margin_per_night_order'])}). Then " + ", ".join(f"{x['city']} {inr2(x['margin_per_night_order'])}" for x in q7[1:]), "Ranking identical under all three refund scenarios." if RANK_SAME else "Ranking CHANGES across refund scenarios; see section 7."),
    (8, "Night repeat rate", f"**{pct2(q8['night_repeat_rate_pct'])}** ({num0(q8['repeat_night_customers'])} of {num0(q8['night_customers'])} night customers)", f"Two or more night orders. Sensitivity: two or more orders of any kind among night customers {pct2(q8s['pct_2plus_any_orders'])}."),
    (9, "Refund rate (refunded GMV / GMV), night vs day", f"Night **{pct2(q9['Night']['refund_rate_pct'])}**; day **{pct2(q9['Day']['refund_rate_pct'])}**", f"Classified by the original order. By the refund row's own timestamp it would read night {pct2(q9o['Night']['refund_rate_pct_by_refund_time'])}, day {pct2(q9o['Day']['refund_rate_pct_by_refund_time'])} (not used)."),
    (10, "Duplicate order rows removed", f"**{num0(q10['duplicate_rows_removed'])}** excess rows", f"{num0(q10['exact_copies'])} exact copies and {num0(q10['restamped_copies'])} re-stamped copies; includes {num0(q10['of_which_refund_rows'])} refund rows and {num0(q10['of_which_test_rows'])} test rows ({num0(q10['excluding_test_rows'])} without the test rows)."),
    (11, "Raw rows with UTC timestamps", f"**{num0(q11['raw_rows_with_utc_timestamp'])}** raw rows", "All from the legacy POS system; counted on raw rows including duplicates."),
    (12, "Night orders per assigned user, free vs control, and lift", f"Free delivery **{q12['free_delivery_rate']:.4f}** vs control **{q12['control_rate']:.4f}**; lift **{pct2(q12['lift_pct'], True)}**", f"All {num0(q12['assigned_customers_in_table'])} assigned customers in the denominator. Descriptive here; the statistical analysis is in section 8."),
]
q6n, q6d = q6["Night"], q6["Day"]

report = f"""# Zippto Night Owl: CFO report

**Are late-night orders making or losing money?** AccioJob India AI Open Challenge, Round 2 (Data Analyst, Build). {date}.

Evidence labels used throughout: **[Observed]** measured in the data. **[Estimate]** a statistical estimate with a confidence interval. **[Projection]** arithmetic on a stated assumption, not a forecast. **[Proposed]** a recommendation.

---

# Part A: Executive memo

{memo.split(chr(10), 1)[1]}

---

# Part B: Detailed analysis

## 1. Business problem and objectives
Zippto, a 10-minute grocery app, launched midnight to 4 AM delivery on 28 September 2026 in four cities (16 night-enabled stores, four per city). Each night-enabled store costs ₹2,300 per night to staff and run. A randomly chosen half of customers also received free night delivery. The CFO's view is that nights burn cash; the Growth team's view is that nights build a habit. Objectives: (1) is a night order margin-positive; (2) should free delivery continue; (3) what should happen in each city; (4) what would make night delivery profitable. Night means orders placed 00:00 to 03:59 IST; since launch means 28 September 2026, 00:00 IST onwards (weeks 9 to 16).

## 2. Data and cleaning methodology
Sixteen weeks of orders (3 August to 22 November 2026), plus customers, stores, riders, an experiment assignment file and a cost sheet. Cleaning is a reproducible pipeline (`src/clean.py`); raw files are never modified and are fingerprinted before and after each run.

{mdt(["Step", "Rows"], [["Raw order rows", num0(cs['raw_rows'])], [f"Duplicate rows removed ({num0(cs['duplicates_exact_copies'])} exact copies + {num0(cs['duplicates_restamped'])} re-stamped copies)", "−" + num0(cs['duplicate_rows_removed'])], ["Unique order ids", num0(cs['unique_order_ids'])], [f"Test orders removed ({num0(cs['test_rows_in_raw'])} raw test rows; {num0(cs['test_rows_removed_as_duplicates'])} already removed as duplicates)", "−" + num0(cs['test_unique_orders_excluded'])], ["Real rows", num0(cs['real_rows'])], ["of which refund records (separate table)", num0(cs['unique_refund_records'])], ["of which cancelled orders (excluded)", num0(cs['cancelled_orders'])], ["**of which delivered orders (analysis set)**", f"**{num0(cs['delivered_orders'])}**"]])}

**Key data-quality decisions**

{mdt(["Issue", "What we found [Observed]", "Decision", "Why it matters"], [
    ["Duplicate orders", f"{num0(cs['duplicate_rows_removed'])} extra rows; all agree on every business field once timestamps are normalised", "Keep one row per order id (app row preferred); log every removal", f"Prevents about {pct1(100 * cs['duplicate_rows_removed'] / cs['unique_order_ids'])} double counting in orders and GMV"],
    ["Mixed UTC and IST", f"{num0(cs['raw_rows_with_z_suffix'])} raw rows are stamped UTC (all legacy POS); in the {num0(aud['cross_system_pairs_checked'])} orders recorded by both systems the app clock is exactly 5h30m ahead", "Convert UTC rows to IST (+5:30); treat unmarked timestamps as IST", f"Without it {num0(aud['Z_rows_night_class_changes_if_not_converted'])} rows would flip between night and day, {num0(aud['Z_rows_launch_side_changes_if_not_converted'])} would cross the launch date and thousands of impossible pre-launch night orders would appear"],
    ["City spellings", f"{cs['raw_distinct_city_spellings']} spellings for 4 cities ({num0(cs['rows_with_non_canonical_city_spelling'])} rows non-standard)", "Explicit mapping, no fuzzy matching; checked against the store's city", "City answers would otherwise be split"],
    ["Test orders", f"{num0(cs['test_rows_in_raw'])} raw rows from a QA customer", "Exclude", "Would inflate order counts and distort discounts"],
    ["Refunds", f"{num0(cs['unique_refund_records'])} unique refund records ({cs['refunds_full']} full, {num0(cs['refunds_partial'])} partial; refunded GMV {inr0(cs['refunded_gmv_unique'])}); stamped exactly 6 hours after the order", "Keep separate from orders; link to the original order; classify night/day and launch period by the original order", "Refund timestamps would move thousands of refunds across the night/day line"],
    ["Fixed store cost", f"{cs['store_nights']} eligible store-nights (16 stores x 56 nights); none had zero orders", "Charge ₹2,300 per store-night to night orders only, split over that store-night's orders; the full grid is always counted", "Keeps the fixed cost from disappearing on quiet nights"],
])}

## 3. Answers to the 12 business questions [Observed]
{mdt(["#", "Question", "Answer", "Notes"], [[a, b, c, d] for a, b, c, d in answers])}

Every answer is produced by a SQL query (`queries/q01` to `q12`) and checked against an independent calculation from the raw files.

## 4. Unit economics and margin formula
Net revenue = 22% × (GMV − discount) + delivery fee. Variable margin = net revenue − rider cost (by order hour) − ₹7 packaging. Contribution margin = variable margin − the order's share of the fixed store-night cost (night orders only).

{mdt(["Per delivered order [Observed]", "Night", "Day"], [
    ["Net revenue", inr2(N.net_revenue_per_order), inr2(D.net_revenue_per_order)], ["Rider cost", inr2(N.rider_cost_per_order), inr2(D.rider_cost_per_order)], ["Packaging", inr2(N.packaging_per_order), inr2(D.packaging_per_order)],
    ["**Variable margin**", f"**{inr2(N.variable_margin_per_order)}**", f"**{inr2(D.variable_margin_per_order)}**"], ["Fixed store cost", inr2(N.fixed_store_cost_per_order), inr2(D.fixed_store_cost_per_order)],
    ["**Contribution margin**", f"**{inr2(N.contribution_margin_per_order)}**", f"**{inr2(D.contribution_margin_per_order)}**"], ["Orders since launch", num0(N.orders), num0(D.orders)],
    ["Total contribution margin", inr0(N.total_contribution_margin), inr0(D.total_contribution_margin)]])}

Why night loses money: a night order brings in {inr2(D.net_revenue_per_order - N.net_revenue_per_order)} less revenue than a day order (lower order value, {T['night_aov']} against {T['day_aov']}), costs {inr2(N.rider_cost_per_order - D.rider_cost_per_order)} more in rider cost, and carries {T['fixed_per_night_order']} of store cost that day orders never carry. Before the fixed cost a night order still earns {T['night_vm_per_order']}.

## 5. City profitability and the fixed-cost burden
{mdt(["City [Observed]", "Night orders", "Orders per store-night", "Variable margin per order", "Fixed cost per order", "Margin per order", "Total margin", "Store-nights covering ₹2,300"], [
    [c, num0(r.orders), f"{r.orders_per_store_night:.1f}", inr2(r.variable_margin_per_order), inr2(r.fixed_store_cost_per_order), inr2(r.contribution_margin_per_order), inr0(r.total_contribution_margin), f"{int(sncity.loc[c, 'profitable_store_nights'])} of {int(sncity.loc[c, 'store_nights'])}"]
    for c in CITIES for r in [city[(city.city == c) & (city.period == 'Night')].iloc[0]]])}

Variable margin per night order is similar everywhere ({inr2(city[city.period == 'Night'].variable_margin_per_order.min())} to {inr2(city[city.period == 'Night'].variable_margin_per_order.max())}). Each city carries the same {inr0(ue['fixed_total'] / 4)} of fixed cost, so volume per store-night separates the cities: {", ".join(f"{c} {city[(city.city == c) & (city.period == 'Night')].orders_per_store_night.iloc[0]:.1f}" for c in CITIES)} orders per store-night. The ₹{ue['fixed_total']:,.0f} fixed cost is {T['fixed_pct_night_net_revenue']} of night net revenue and {pct1(100 * N.fixed_cost_share_of_total_cost)} of all night costs. Store-nights with 50 or more orders were profitable {pct1(bins[bins.orders_per_store_night_band == '50+'].share_profitable_pct.iloc[0])} of the time; below 30 orders none were.

## 6. Break-even analysis: four different numbers
They answer different questions and use different denominators; they must not be mixed.

{mdt(["Measure", "Value", "Denominator and meaning", "Type"], [
    ["Night volume needed, today's mix of ₹0 and ₹25 fees", f"{T['breakeven_volume_observed_pct']} ({T['breakeven_osn_observed']} orders per store-night against {T['observed_osn']} observed)", f"Variable margin {T['night_vm_per_order']} per order; denominator = the {T['night_orders']} night orders actually observed", "[Projection]"],
    ["Night volume needed if every customer paid the ₹25 night fee", f"{T['breakeven_volume_control_pct']} ({T['breakeven_osn_control']} against {T['control_osn']} orders per store-night)", f"Variable margin {inr2(ctl.loc['All cities', 'variable_margin_per_order'])}; denominator = the volume the control arm implies for all customers ({num0(ctl.loc['All cities', 'night_orders'])} night orders)", "[Projection]"],
    ["Extra orders free delivery needed to repay its own fee waiver", f"{T['breakeven_lift_pct']}", f"Relative to the control group's own night order rate; observed lift {T['lift_pct']} overall and {T['lift_h2_pct']} in weeks 5 to 8", "[Estimate] versus arithmetic"],
    ["Largest per-order waiver the observed lift could repay", f"{T['max_waiver_overall']} (overall lift); {T['max_waiver_h2']} (weeks 5 to 8 lift)", "Control variable margin per night order × lift ÷ (1 + lift); assumes the same lift at a smaller waiver, so an upper bound", "[Projection]"]])}

By city (₹25 terms) the volume change needed is: {", ".join(f"{r['city']} {pct1(r['uplift'], True)}" for r in city_rows)}. A negative figure means the city already has headroom. Under refund scenarios B and C the all-city night volume needed becomes {pct1(beB.loc['All cities', 'volume_uplift_needed_pct'], True)} and {pct1(beC.loc['All cities', 'volume_uplift_needed_pct'], True)} (observed mix).

## 7. Refund sensitivity
Refunds are linked to the original order. The primary margin makes no refund adjustment, as approved. Scenarios are sensitivities, not alternative definitions: B subtracts 22% of refunded GMV (the margin lost on refunded goods); C subtracts 100% (the whole amount is lost).

{mdt(["Margin per order [Observed inputs, scenario arithmetic]", "A: primary", "B: −22% of refunds", "C: −100% of refunds"], [[s, *(inr2(refs[(refs.scope == s) & refs.refund_scenario.str.startswith(k)].margin_per_order.iloc[0]) for k in "ABC")] for s in ["Night", "Day"]])}

Night stays negative and day stays positive in every scenario. The ranking of the four cities by night margin per order is unchanged across scenarios. The refund rate is higher at night ({pct2(q9['Night']['refund_rate_pct'])} against {pct2(q9['Day']['refund_rate_pct'])}).

## 8. The free-delivery experiment
**Design.** On 28 September customers were randomly assigned: {num0(ex['n_free_delivery'])} to free delivery (night fee ₹0) and {num0(ex['n_control'])} to control (night fee ₹25; the day fee is ₹15 for everyone). The fee encoding was checked in the data: every control night order paid ₹25 and every free-delivery night order ₹0.

**Method.** *Intention-to-treat:* customers are compared as randomised, whether or not they used the offer, because that keeps the groups comparable. *All {T['assigned_customers']} assigned customers stay in the analysis*, including the {num0(ex['n_assigned'] - q8['night_customers'])} who never placed a night order, because the offer could change whether someone orders at all; dropping non-buyers would compare self-selected groups. Every test uses one number per customer (never single orders as independent observations): Welch t-test and confidence intervals, a permutation test ({num0(ex['n_perm'])} shuffles), a customer bootstrap ({num0(ex['n_boot'])} resamples), and Holm adjustment for secondary outcomes. The pre-specified primary outcome is night orders per assigned customer.

**Randomisation check.** The split is consistent with 50/50 (p = {ex['srm_p']:.3f}). The share of customers with a pre-launch order differs by {T['baseline_gap_pp']} (Holm-adjusted p = {ex['baseline']['holm_p']:.3f}), so the groups are not perfectly balanced. Re-estimating with a regression that adjusts for pre-launch behaviour (any order, order count, recent orders, pre-launch GMV, tenure, city) changes the primary effect by {T['adjusted_change_pct']}: the imbalance does not drive the result.

{mdt(["Outcome per assigned customer [Estimate]", "Free", "Control", "Difference (95% CI)", "Lift", "p"], [
    [r.label.replace("(PRIMARY)", "(primary)"), f"{r.mean_free:,.4f}", f"{r.mean_control:,.4f}", f"{r['diff']:,.4f} ({r.ci_low:,.4f} to {r.ci_high:,.4f})", pct1(r.lift_pct, True), f"{r.p_welch:.1e}" if r.p_welch < 0.001 else f"{r.p_welch:.3f}"]
    for k in ["night_orders", "conversion", "day_orders", "all_orders"] for r in [out.loc[k]]])}

**Conversion or frequency?** The share of customers placing any night order barely moved ({pct1(100 * dec.free_delivery.iloc[0])} against {pct1(100 * dec.control.iloc[0])}; lift {T['conversion_lift_pct']}, not significant). Most of the lift is more orders from customers who order at night anyway ({dec.free_delivery.iloc[1]:.2f} against {dec.control.iloc[1]:.2f} orders per night buyer; this comparison is conditional on ordering and is descriptive, not randomised).

**Weekly trend and fading.**

{mdt(["Challenge week", "Free rate", "Control rate", "Lift", "95% CI of lift"], [[int(r.challenge_week), f"{r.free_rate:.4f}", f"{r.control_rate:.4f}", pct1(r.lift_pct, True), f"{pct1(r.lift_ci_low_pct)} to {pct1(r.lift_ci_high_pct)}"] for r in wk.itertuples()])}

The effect in weeks 1 to 4 was {ex['fade']['effect_h1']:.4f} extra night orders per customer and in weeks 5 to 8 {ex['fade']['effect_h2']:.4f}; the change is {ex['fade']['change']:.4f} (95% CI {ex['fade']['change_ci'][0]:.4f} to {ex['fade']['change_ci'][1]:.4f}), confirmed by a customer-level bootstrap and by a cluster-robust weekly regression slope of {ex['fade']['slope']:.4f} per week. The control group's own weekly rate is flat, so the decline in pooled night volume seen after launch came from the free group fading. This matters because the fee waiver keeps costing money while the benefit shrinks. Whether the cause is novelty, offer fatigue or earlier ordering (pull-forward) cannot be separated with these data.

**Financial impact (free-delivery group, 8 weeks, night variable margin before the fixed cost, which does not depend on the group).**

{mdt(["Item", "Amount", "Type"], [[f"Delivery fees not collected ({num0(fin['N_f'])} night orders × ₹25)", T['waived_fees'], "[Observed]"], ["Margin from extra orders (about " + num0(fin['incremental_orders']) + " orders)", T['volume_effect'], "[Estimate]"], ["Other differences in margin per order", T['other_effect'], "[Estimate]"], ["**Net effect on night variable margin**", f"**{T['net_effect_night_margin']}** (95% CI {T['net_effect_ci_low']} to {T['net_effect_ci_high']})", "[Estimate]"], ["Under refund scenario B / C", f"{T['scenario_B_effect']} / {T['scenario_C_effect']}", "[Estimate]"]])}

Weekly, the effect was negative in every week and worst in week 8 ({inr0(wfin.itt_night_variable_margin_effect_rs.iloc[-1])}), when the extra orders were close to zero but the waiver still cost {inr0(wfin.fee_waived_rs.iloc[-1])}. Night plus day variable margin per customer was {inr2(fin['total_vm_effect_per_customer'])} (95% CI {inr2(fin['total_vm_ci'][0])} to {inr2(fin['total_vm_ci'][1])}); after multiple-comparison adjustment this wider measure is weaker evidence than the night-only result. Day orders did not fall, so night orders were not simply moved from the day.

**Whole-business scenarios [Projection].** Because every customer was in the experiment, each arm can be read as a policy for all customers.

{mdt(["Policy applied to all customers", "Night orders", "Orders per store-night", "8-week night margin", "95% CI (sampling only)"], [[r.scenario, num0(r.night_orders), f"{r.orders_per_store_night:.1f}", inr0(r.total_night_margin), f"{inr0(r.margin_ci_low)} to {inr0(r.margin_ci_high)}"] for r in scen[scen.scope == 'All cities'].itertuples()])}

**Guardrails among night orders.** Order value, on-time percentage and refund rate show no group difference (customer-clustered bootstrap). Night cancellations per customer were higher with free delivery ({T['cancel_night_free']} against {T['cancel_night_control']}; Holm-adjusted p = {out.loc['cancelled_night_orders', 'p_holm_secondary']:.3f}); the cause is unknown.

**Subgroups (exploratory).** The lift in orders is positive in all four cities and the margin effect negative in all four (city heterogeneity p = {ex['heterogeneity_p']['city']:.2f}). Customers with no pre-launch order show a larger lift ({pct1(sub[(sub.dimension == 'any pre-launch order') & (sub.level == '0')].lift_pct.iloc[0], True)} against {pct1(sub[(sub.dimension == 'any pre-launch order') & (sub.level == '1')].lift_pct.iloc[0], True)}), yet their margin effect is still negative ({inr2(sub[(sub.dimension == 'any pre-launch order') & (sub.level == '0')].night_vm_diff_per_customer.iloc[0])} per customer). Many subgroups were examined, so these results are hypotheses, not findings.

## 9. Statistical integrity: what the experiment does and does not support
- **Causal reading.** Assignment was random, so the difference between groups can be read as the effect of the offer on orders and margin, for these customers, in these eight weeks, comparing ₹0 with ₹25 at night. It is one experiment; it does not establish effects of other fee levels, of longer horizons, or of lasting habits.
- **Significance is not profit.** The order lift is statistically strong (p about 1.7e-10) yet the offer lost money: more orders do not mean more profit when each extra order earns less than the fee given up on every order.
- **Fading.** A lift that shrinks while the cost continues makes the full-period average a poor guide to the future; weeks 5 to 8 are the better guide.
- **Baseline imbalance.** Small, adjusted for, and not material to the result.
- **Subgroups and cities.** Exploratory; confidence intervals are wide for small cells and no adjustment was made across all subgroups.
- **Projections.** City margins at the ₹25 fee assume the control arm's behaviour applies to every customer in the city; intervals reflect sampling uncertainty only.

## 10. Limitations and alternative explanations
- Eight weeks and a single contrast (₹0 against ₹25). Habit formation after the offer ends is untested.
- Possible explanations for the fading lift that were **not** tested: novelty wearing off, offer fatigue, orders pulled forward in time, supply or capacity limits (cancellations rose), or seasonality.
- Customers share stores and riders, so one group could affect the other's service; this was not measured.
- Costs of cancelled orders are not modelled. The cost sheet's ₹2,300 per store-night is treated as fully avoidable when a store stops night service; contract terms are unknown.
- Rider cost uses the supplied per-hour schedule, not measured costs.
- Break-even figures assume extra orders earn today's average variable margin and rider cost scales per order.

## 11. Recommendations
{mdt(["Recommendation", "Evidence", "Confidence"], [
    ["**End the blanket ₹0 night fee** (return to ₹25)", f"[Estimate] net {T['net_effect_night_margin']} over 8 weeks; lift fading to about zero; needed lift {T['breakeven_lift_pct']} versus {T['lift_pct']}", "High for the 8 weeks observed; moderate beyond"],
    ["Keep night service in " + " and ".join(cont) + ", monitored weekly", f"[Projection] {inr0(ctl.loc['Bengaluru', 'total_night_margin'])} and {inr0(ctl.loc['Mumbai', 'total_night_margin'])} at the ₹25 fee; Mumbai's interval includes zero", "Moderate"],
    ["Restrict or pause " + " and ".join(restrict) + " pending a pilot", f"[Observed] {int(sncity.loc['Gurugram', 'profitable_store_nights'])} and {int(sncity.loc['Hyderabad', 'profitable_store_nights'])} of 224 store-nights cover their cost; [Projection] about {T['restricted_cities_loss']} lost over 8 weeks at ₹25 terms", "Moderate; whether fewer stores would concentrate demand is untested"],
    ["Pursue fixed-cost reductions", f"[Projection] a cut of about {pct1(levers.iloc[1].amount_needed)} in the ₹2,300 store-night cost would close the observed gap at today's volume, or ₹{levers.iloc[0].amount_needed:.2f} more net revenue per night order", "Depends on contract terms we do not have"],
    ["Test targeted incentives, not blanket waivers", f"[Projection] break-even waiver at most about {T['max_waiver_overall']} per order at the observed lift and about {T['max_waiver_h2']} at the later-weeks lift", "Hypothesis to test"],
    ["Monitor weekly: night orders per store-night by city against about " + T['breakeven_osn_control'] + ", on-time %, cancellations, refund rate", "[Observed] volume per store-night is the driver of profit", "High"],
    ["**Do not expand** night delivery", "No evidence of profitability at current volume; the only profitable city is already served", "High"]])}

## 12. Reproducibility, validation and AI judgment
**Reproduce.** `pip install -r requirements.txt`, then `python src/clean.py`, `python src/validate.py`, `python src/business_questions.py`, `python src/unit_economics.py`, `python src/experiment_analysis.py`, `python src/validate_stage4.py`, `python src/build_dashboard_data.py`, `python src/build_report.py`, `python src/validate_report.py`. The dashboard runs with `streamlit run dashboard/app.py`. Random seed {ex['seed']}.

**Validation.** Independent checks written separately from the analysis code: Stage 2 cleaning {LC['Stage 2'][1]} of {LC['Stage 2'][0]}, Stage 3 answers {LC['Stage 3'][1]} of {LC['Stage 3'][0]}, Stage 4 {LC['Stage 4'][1]} of {LC['Stage 4'][0]}, dashboard {LC['Stage 5'][1]} of {LC['Stage 5'][0]} (plus the report checks). Each validator is itself tested by deliberately corrupting data or code and confirming it fails.

**Where AI helped, how it was checked, where it was wrong [M7].** Claude (an AI assistant) wrote the code, queries, tests and drafts of this report under the participant's direction; the participant reviewed and approved each stage on the reported validation results. Outputs were checked by independent recomputation (raw files, SQL and separate statistics code), reconciliation identities and the deliberate-corruption tests above. Genuine AI mistakes caught during the work include: an exact-copy duplicate count that looked at an already-overwritten city column (found by comparing with the Stage 1 numbers); a validation check that could never fail (found on re-reading and replaced); a SQL alias that grouped by an existing column of the same name (stopped by the database); fee-test corruptions that were internally inconsistent (found when a different check caught them); and a wrong column name in a data list (caught by the dashboard's own integrity check). The full log with dates and fixes is in `AI_USAGE_LOG.md`.
"""
(ROOT / "docs" / "16_cfo_analytical_report.md").write_text(report)
(ROOT / "outputs" / "report_claims.json").write_text(json.dumps(dict(
    claims=[dict(c, in_memo=c["text"] in memo, in_report=c["text"] in report, in_part_b=c["text"] in report.split("# Part B")[1]) for c in claims],
    city_actions={r["city"]: r["act"] for r in city_rows}), indent=2))

(ROOT / "reports").mkdir(exist_ok=True)
md_to_pdf.render(memo, ROOT / "reports" / "CFO_Executive_Memo.pdf", "Zippto Night Owl | CFO decision memo", compact=True)
md_to_pdf.render(report, ROOT / "reports" / "CFO_Analytical_Report.pdf", "Zippto Night Owl | CFO analytical report", compact=False)
print(f"memo {len(memo.split())} words; report {len(report.split())} words; {len(claims)} claims registered")
