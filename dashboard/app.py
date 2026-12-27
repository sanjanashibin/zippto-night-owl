"""
Zippto Night Owl: are late-night orders making or losing money?  (Streamlit dashboard)

RUN       streamlit run dashboard/app.py          (from the project root; works from any folder)
DATA      only dashboard/data/ (aggregated, validated, checksummed). No raw data, no customer / order level rows, no credentials.
LAYOUT    sidebar navigation -> 7 pages: Executive overview, Unit economics, Experiment analysis, City & store performance,
          Scenario simulator, Recommendations, Data & definitions.

HOW NUMBERS ARE PRODUCED
    * Headline, unit-economics and experiment figures are READ from the validated Stage 3 / Stage 4 outputs (copied into the bundle).
    * The City & store explorer sums the additive cube (dashboard_cube.csv) for the selected filters and recomputes ratios.
    * The scenario simulator is a transparent projection model (dashboard/lib/sim.py); it is always labelled PROJECTION.
Every number on screen is either loaded from a validated file or computed by a small function that is tested independently
(src/validate_dashboard.py).
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import charts, data, fmt, kpi, sim   # noqa: E402

st.set_page_config(page_title="Zippto Night Owl | night delivery economics", page_icon="🌙", layout="wide", initial_sidebar_state="expanded")

CSS = """
<style>
.block-container {padding-top: 1.6rem; max-width: 1400px;}
div[data-testid="stMetric"] {background: #F6F7FB; border: 1px solid #E3E6EE; border-radius: 10px; padding: 12px 14px;}
div[data-testid="stMetricValue"] {font-size: 1.55rem;}
.badge {display:inline-block; padding: 2px 9px; border-radius: 999px; font-size: 0.72rem; font-weight: 700; letter-spacing: .04em; margin-right: 6px; color: white;}
.b-obs {background:#2563A8;} .b-stat {background:#6D4CC2;} .b-proj {background:#C2410C;} .b-act {background:#2E7D5B;}
.note {background:#FFF8EC; border-left: 4px solid #E8A33D; padding: 10px 14px; border-radius: 6px; margin: 6px 0 14px 0;}
.card {background:#FFFFFF; border:1px solid #E3E6EE; border-radius: 10px; padding: 14px 16px; height: 100%;}
@media (max-width: 800px) {div[data-testid="stMetricValue"] {font-size: 1.2rem;} .block-container {padding-left: 1rem; padding-right: 1rem;}}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

BADGES = {"observed": ("OBSERVED", "b-obs"), "stat": ("STATISTICAL ESTIMATE", "b-stat"), "proj": ("PROJECTION", "b-proj"), "act": ("PROPOSED ACTION", "b-act")}
def badge(kind):
    t, c = BADGES[kind]
    return f'<span class="badge {c}">{t}</span>'
def note(text):
    st.markdown(f'<div class="note">{text}</div>', unsafe_allow_html=True)
def plot(fig, key=None):
    st.plotly_chart(fig, width="stretch", key=key)
def table(df):
    st.dataframe(df, hide_index=True, width="stretch")
def fmt_p(p):
    return "–" if fmt.missing(p) else (f"{p:.1e}" if p < 0.001 else f"{p:.3f}")


# ============================================================================ data (validated before anything is shown)
@st.cache_data(show_spinner=False)
def _load(path: str, stamp: float):
    problems = data.validate_bundle(path)
    return problems, (None if problems else data.load_bundle(path))

def get_bundle():
    d = data.bundle_dir()
    stamp = max((p.stat().st_mtime for p in d.glob("*")), default=0.0) if d.exists() else 0.0
    return _load(str(d), stamp)

problems, B = get_bundle()
if problems:
    st.title("🌙 Zippto Night Owl dashboard")
    st.error("The dashboard data failed its integrity checks, so no numbers are shown.")
    for p in problems:
        st.write(f"- {p}")
    st.info("Fix: rebuild the bundle with `python src/build_dashboard_data.py` and restart the app.")
    st.stop()

# ---- frequently used validated tables / numbers
MB = B["margin_buildup"].set_index("period"); NIGHT_R, DAY_R, ALL_R = MB.loc["Night"], MB.loc["Day"], MB.loc["All orders"]
UE, EX = B["unit_economics"], B["experiment"]
OUT = B["experiment_outcomes"].set_index("outcome")
FIN = EX["financial"]
BE = B["break_even"]
BE_A = BE[BE.refund_scenario.str.startswith("A")].set_index("scope")
CE = B["city_economics"]; CITIES = sorted(CE.city.unique())
SC = B["experiment_scenarios"]
GROUP_LABEL = {"control": "Control (₹25 night fee)", "free_delivery": "Free delivery (₹0 night fee)"}

# ============================================================================ sidebar
PAGES = ["Executive overview", "Unit economics", "Experiment analysis", "City & store performance", "Scenario simulator", "Recommendations", "Data & definitions"]
with st.sidebar:
    st.markdown("## 🌙 Night Owl")
    st.caption("Zippto: are late-night orders (00:00-04:00 IST) making or losing money?")
    page = st.radio("Go to", PAGES, key="page")
    st.divider()
    st.caption("Since launch = 28 Sep 2026, 00:00 IST onwards (weeks 9-16). Delivered orders only, cleaned data.")
    with st.expander("Quick glossary"):
        st.markdown("**Net revenue** = 22% × (GMV − discount) + delivery fee  \n**Variable margin** = net revenue − rider cost − packaging  \n"
                    "**Contribution margin** = variable margin − store-night fixed cost share  \n**Break-even** = orders needed so variable margin pays the fixed cost  \n"
                    "**ITT** = comparing customers as randomised, whether or not they used the offer")
    st.markdown(f"{badge('observed')} measured  \n{badge('stat')} estimate with confidence interval  \n{badge('proj')} arithmetic on stated assumptions  \n{badge('act')} suggestion", unsafe_allow_html=True)

# ============================================================================ page: executive overview
def page_overview():
    st.title("Executive overview")
    st.markdown(f"{badge('observed')} Night delivery launched on 28 Sep 2026 in four cities with ₹2,300 of fixed cost per night-enabled store per night. "
                "The CFO says nights burn cash; Growth says they build a habit. This is what the data shows.", unsafe_allow_html=True)
    lift = OUT.loc["night_orders"]
    be_up = BE_A.loc["All cities"].volume_uplift_needed_pct
    c = st.columns(5)
    c[0].metric("Night margin per order", fmt.inr(NIGHT_R.contribution_margin_per_order, 2), delta=f"day orders: {fmt.inr(DAY_R.contribution_margin_per_order, 2)}", delta_color="off",
                help="Contribution margin per delivered night order since launch, after rider, packaging and the fixed store-night cost. No refund adjustment (primary definition).")
    c[1].metric("Total night result (8 weeks)", fmt.inr(NIGHT_R.total_contribution_margin), help=f"Exact: {fmt.inr(NIGHT_R.total_contribution_margin, 2)} over {int(NIGHT_R.orders):,} night orders; fixed store cost {fmt.inr(NIGHT_R.fixed_store_cost)}.")
    c[2].metric("Volume needed to break even", f"+{be_up:.1f}%", help="Projection: night orders needed at today's average variable margin per order, versus orders observed.")
    c[3].metric("Free-delivery lift in night orders", fmt.pct(lift.lift_pct, 2, True), delta=f"95% CI {fmt.pct(lift.lift_ci_low_pct, 1)} to {fmt.pct(lift.lift_ci_high_pct, 1)}", delta_color="off",
                help="Night orders per assigned customer, free delivery vs control, all 42,000 assigned customers (intention-to-treat).")
    c[4].metric("Free delivery: effect on night margin", fmt.inr(FIN["delta_total"]), delta=f"95% CI {fmt.inr_compact(FIN['delta_ci_welch'][0])} to {fmt.inr_compact(FIN['delta_ci_welch'][1])}", delta_color="off",
                help="Effect on night variable margin (before fixed cost) in the free-delivery group over 8 weeks, vs what they would have earned on control terms.")
    st.session_state["headline"] = dict(night_margin_per_order=float(NIGHT_R.contribution_margin_per_order), night_total=float(NIGHT_R.total_contribution_margin),
                                         break_even_uplift_pct=float(be_up), lift_pct=float(lift.lift_pct), free_delivery_effect=float(FIN["delta_total"]),
                                         day_margin_per_order=float(DAY_R.contribution_margin_per_order))

    a, b, c3 = st.columns(3)
    with a:
        st.markdown(f"#### What we observed  {badge('observed')}", unsafe_allow_html=True)
        st.markdown(f"- A night order earns **{fmt.inr(NIGHT_R.variable_margin_per_order, 2)}** after rider and packaging, versus **{fmt.inr(DAY_R.variable_margin_per_order, 2)}** for a day order.\n"
                    f"- The fixed store cost adds **{fmt.inr(NIGHT_R.fixed_store_cost_per_order, 2)}** per night order ({fmt.pct(NIGHT_R.fixed_cost_pct_of_net_revenue, 1)} of night net revenue), so the night margin is **{fmt.inr(NIGHT_R.contribution_margin_per_order, 2)}**.\n"
                    f"- Only {UE['profitable_store_nights']} of {UE['store_nights']} store-nights ({UE['share_profitable_store_nights_pct']:.1f}%) cover their own ₹2,300.")
    with b:
        st.markdown(f"#### What the experiment shows  {badge('stat')}", unsafe_allow_html=True)
        fade = EX["fade"]
        st.markdown(f"- Free delivery raised night orders per customer by **{fmt.pct(lift.lift_pct, 1)}** over 8 weeks.\n"
                    f"- The lift **fades**: weeks 1-4 vs 5-8 changes by {fade['change']:.3f} orders per customer (95% CI {fade['change_ci'][0]:.3f} to {fade['change_ci'][1]:.3f}).\n"
                    f"- ₹{FIN['waived_total']:,.0f} of fees were waived; the extra orders did not pay for them: net **{fmt.inr(FIN['delta_total'])}**.")
    with c3:
        st.markdown(f"#### What it implies  {badge('proj')}", unsafe_allow_html=True)
        ctl = SC[(SC.scope == "All cities") & SC.scenario.str.contains("control terms")].iloc[0]
        st.markdown(f"- Under the ₹25 night fee for everyone the night loss would have been about **{fmt.inr(-ctl.total_night_margin)}** instead of {fmt.inr(-NIGHT_R.total_contribution_margin)}.\n"
                    f"- Break-even then needs about **{ctl.break_even_orders_per_store_night:.1f}** orders per store-night against {ctl.orders_per_store_night:.1f}.\n"
                    "- Volume per store-night, not unit margin, separates the cities. See Recommendations.")

    l, r = st.columns([3, 2])
    with l:
        plot(charts.per_order_waterfall(NIGHT_R, DAY_R))
    with r:
        plot(charts.city_margin_bars(CE[CE.period == "Night"]))
    note("Use <b>City & store performance</b> for filters by city, week, hour band and experiment group, and <b>Scenario simulator</b> to test volume, fee and fixed-cost assumptions.")


# ============================================================================ page: unit economics
def page_unit():
    st.title("Unit economics")
    st.markdown(f"{badge('observed')} Delivered orders since launch. Variable costs rise with each order; fixed cost is paid per store-night whether or not orders come.", unsafe_allow_html=True)
    c = st.columns(4)
    c[0].metric("Variable margin / night order", fmt.inr(NIGHT_R.variable_margin_per_order, 2), help="Net revenue − rider cost − packaging, before the fixed store cost.")
    c[1].metric("Variable cost / night order", fmt.inr(NIGHT_R.rider_cost_per_order + NIGHT_R.packaging_per_order, 2), help="Rider ₹58 + packaging ₹7.")
    c[2].metric("Fixed store cost / night order", fmt.inr(NIGHT_R.fixed_store_cost_per_order, 2), help="₹2,300 per store-night × 896 store-nights ÷ night orders.")
    c[3].metric("Fixed share of night costs", fmt.pct(100 * NIGHT_R.fixed_cost_share_of_total_cost if "fixed_cost_share_of_total_cost" in NIGHT_R else np.nan, 1))
    l, r = st.columns(2)
    with l:
        plot(charts.cost_structure(B["margin_buildup"]))
    with r:
        plot(charts.per_order_waterfall(NIGHT_R, DAY_R))
    st.subheader("Why night is loss-making")
    g = B["night_vs_day_gap"].copy()
    for col in ["night_per_order", "day_per_order", "night_minus_day"]:
        g[col] = g[col].map(lambda v: fmt.inr(v, 2))
    table(g.rename(columns={"line": "per delivered order", "night_per_order": "night", "day_per_order": "day", "night_minus_day": "night minus day"}))
    st.markdown(f"Night orders bring in **{fmt.inr(DAY_R.net_revenue_per_order - NIGHT_R.net_revenue_per_order, 2)}** less revenue (lower order value), cost **{fmt.inr(NIGHT_R.rider_cost_per_order - DAY_R.rider_cost_per_order, 2)}** more in rider cost, "
                f"and carry **{fmt.inr(NIGHT_R.fixed_store_cost_per_order, 2)}** of store cost that day orders never carry. The gap is mostly a fixed-cost-over-volume problem.")

    st.subheader("City profitability")
    cn = CE[CE.period == "Night"].copy()
    t = cn[["city", "orders", "orders_per_store_night", "variable_margin_per_order", "fixed_store_cost_per_order", "contribution_margin_per_order", "total_contribution_margin"]].copy()
    t["orders"] = t.orders.map(lambda v: f"{int(v):,}"); t["orders_per_store_night"] = t.orders_per_store_night.map(lambda v: f"{v:.1f}")
    for col in ["variable_margin_per_order", "fixed_store_cost_per_order", "contribution_margin_per_order"]:
        t[col] = t[col].map(lambda v: fmt.inr(v, 2))
    t["total_contribution_margin"] = t.total_contribution_margin.map(fmt.inr)
    table(t.rename(columns={"orders": "night orders", "orders_per_store_night": "orders / store-night", "variable_margin_per_order": "variable margin / order",
                            "fixed_store_cost_per_order": "fixed cost / order", "contribution_margin_per_order": "margin / order", "total_contribution_margin": "total margin (8 wks)"}))

    st.subheader("Break-even volume")
    st.markdown(f"{badge('proj')} Break-even orders = fixed cost ÷ variable margin per order. It assumes extra orders earn today's average variable margin. Refund scenarios are sensitivities, not definitions.", unsafe_allow_html=True)
    scen = st.radio("Refund treatment", ["A: no refund adjustment (primary)", "B: minus 22% of refunded GMV", "C: minus 100% of refunded GMV"], horizontal=True, key="ue_refund")
    be = BE[BE.refund_scenario.str.startswith(scen[0])]
    plot(charts.break_even_chart(be))
    t = be[["scope", "night_orders", "observed_orders_per_store_night", "variable_margin_per_order", "break_even_orders_per_store_night", "break_even_night_orders", "volume_uplift_needed_pct", "observed_total_margin"]].copy()
    t = pd.DataFrame(dict(scope=t.scope, night_orders=t.night_orders.map(lambda v: f"{int(v):,}"), observed_per_store_night=t.observed_orders_per_store_night.map(lambda v: f"{v:.1f}"),
                          variable_margin_per_order=t.variable_margin_per_order.map(lambda v: fmt.inr(v, 2)), break_even_per_store_night=t.break_even_orders_per_store_night.map(lambda v: f"{v:.1f}"),
                          break_even_night_orders=t.break_even_night_orders.map(lambda v: f"{v:,.0f}"), volume_change_needed=t.volume_uplift_needed_pct.map(lambda v: fmt.pct(v, 1, True)),
                          observed_margin=t.observed_total_margin.map(fmt.inr)))
    table(t)
    st.subheader("Do store-nights pay for themselves? (observed)")
    bins = B["store_night_bins"].copy()
    bins_t = pd.DataFrame({"orders in the store-night": bins.orders_per_store_night_band, "store-nights": bins.store_nights.map(lambda v: f"{int(v):,}"),
                           "mean margin after fixed cost": bins.mean_margin_after_fixed_cost.map(fmt.inr), "share profitable": bins.share_profitable_pct.map(lambda v: fmt.pct(v, 1))})
    table(bins_t)
    st.subheader("Refund sensitivity")
    rs = B["refund_scenarios"]; rs = rs[rs.scope.isin(["Night", "Day"])]
    table(pd.DataFrame({"scope": rs.scope, "scenario": rs.refund_scenario.str.replace("_", " "), "refunded GMV": rs.refunded_gmv.map(fmt.inr), "margin per order": rs.margin_per_order.map(lambda v: fmt.inr(v, 2)),
                        "total margin": rs.total_contribution_margin.map(fmt.inr)}))
    st.markdown("Night stays negative and day positive in all three scenarios; the city ranking does not change.")
    st.subheader("What would close the gap?")
    lv = B["levers_to_break_even"]
    table(pd.DataFrame({"lever": lv.lever, "amount needed": [fmt.inr(a, 2) if u.startswith("Rs") else f"{a:.1f}" for a, u in zip(lv.amount_needed, lv.unit)], "unit": lv.unit, "basis": lv.basis}))
    note("Each lever is arithmetic on its own, with no demand response. They are not forecasts.")


# ============================================================================ page: experiment
def page_experiment():
    st.title("Experiment analysis: free night delivery")
    st.markdown(f"{badge('stat')} On 28 Sep 2026 customers were randomly assigned: <b>free delivery</b> (night fee ₹{EX['night_fee_free']:.0f}) or <b>control</b> (night fee ₹{EX['night_fee_control']:.0f}). "
                "Everything below compares all assigned customers as randomised (intention-to-treat), one number per customer, including customers who never ordered.", unsafe_allow_html=True)
    p = OUT.loc["night_orders"]
    c = st.columns(5)
    c[0].metric("Assigned customers", f"{EX['n_assigned']:,}", delta=f"{EX['n_free_delivery']:,} free / {EX['n_control']:,} control", delta_color="off", help="Sample-ratio test vs 50/50: p = " + fmt_p(EX["srm_p"]))
    c[1].metric("Night orders / customer: control", f"{p.mean_control:.4f}")
    c[2].metric("Night orders / customer: free", f"{p.mean_free:.4f}", delta=f"+{p['diff']:.4f}", help="Absolute difference; 95% CI " + f"{p.ci_low:.4f} to {p.ci_high:.4f}")
    c[3].metric("Relative lift", fmt.pct(p.lift_pct, 2, True), delta=f"95% CI {fmt.pct(p.lift_ci_low_pct, 1)} to {fmt.pct(p.lift_ci_high_pct, 1)}", delta_color="off")
    c[4].metric("p-value (primary)", fmt_p(p.p_welch), help=f"Welch t-test on customer-level data; permutation test p = {fmt_p(p.p_permutation)} ({EX['n_perm']:,} shuffles). Statistical significance does not mean the offer paid for itself; see 'Money'.")
    t1, t2, t3, t4 = st.tabs(["Result & robustness", "Weekly lift & fading", "Money: did extra orders pay for the fee?", "Subgroups, guardrails & limits"])
    with t1:
        st.markdown("#### All outcomes (customer level)")
        o = B["experiment_outcomes"]
        table(pd.DataFrame({"outcome": o.label, "role": o.family, "free": o.mean_free.map(lambda v: f"{v:,.4f}"), "control": o.mean_control.map(lambda v: f"{v:,.4f}"),
                            "difference": o["diff"].map(lambda v: f"{v:,.4f}"), "95% CI": [f"{a:,.4f} to {b:,.4f}" for a, b in zip(o.ci_low, o.ci_high)],
                            "lift": o.lift_pct.map(lambda v: fmt.pct(v, 1, True)), "p": o.p_welch.map(fmt_p), "p (Holm, secondary)": o.p_holm_secondary.map(fmt_p)}))
        st.caption("Primary outcome = night orders per assigned customer. Secondary p-values are Holm-adjusted for multiple comparisons; the rest is exploratory.")
        st.markdown("#### Baseline imbalance and the adjusted result")
        bb = B["experiment_baseline_balance"]
        st.markdown(f"Randomisation check: group sizes are consistent with 50/50 (p = {fmt_p(EX['srm_p'])}). The share with a pre-launch order differs by {EX['baseline']['any_pre_order_diff_pp']:.2f} percentage points "
                    f"(Holm-adjusted p = {fmt_p(EX['baseline']['holm_p'])}), so the groups are not perfectly balanced. Adjusting for pre-launch behaviour:")
        adj = B["experiment_adjusted"]
        plot(charts.dumbbell(adj))
        table(pd.DataFrame({"outcome": adj.label, "unadjusted": adj.unadjusted_diff.map(lambda v: f"{v:,.4f}"), "adjusted": adj.adjusted_diff.map(lambda v: f"{v:,.4f}"),
                            "adjusted 95% CI": [f"{a:,.4f} to {b:,.4f}" for a, b in zip(adj.adj_ci_low, adj.adj_ci_high)], "change": adj.change_vs_unadjusted_pct.map(lambda v: fmt.pct(v, 1, True))}))
        st.markdown(f"For night orders the adjusted and unadjusted differences differ by {adj.change_vs_unadjusted_pct.iloc[0]:+.1f}%: the imbalance does not drive the result.")
        with st.expander("Baseline balance table"):
            table(pd.DataFrame({"variable": bb.variable, "free": bb.free_delivery.map(lambda v: f"{v:,.4f}"), "control": bb.control.map(lambda v: f"{v:,.4f}"), "test": bb.test, "p": bb.p.map(fmt_p), "p (Holm)": bb.holm_adjusted_p.map(fmt_p)}))
        st.markdown("#### More orders, or more customers?")
        dec = B["experiment_decomposition"]
        table(pd.DataFrame({"component": dec.component, "free": dec.free_delivery.map(lambda v: f"{v:,.4f}"), "control": dec.control.map(lambda v: f"{v:,.4f}"), "difference": dec["diff"].map(lambda v: f"{v:,.4f}"),
                            "p": dec.p.map(fmt_p), "share of lift": dec.share_of_total_log_lift_pct.map(lambda v: fmt.pct(v, 0)), "note": dec.note}))
        st.markdown("Most of the lift is more orders from customers who order at night anyway; the share of customers placing any night order barely moved.")
    with t2:
        w = B["experiment_weekly"]
        plot(charts.exp_weekly(w))
        ft = B["experiment_fade_tests"]
        st.markdown("#### Does the effect fade?")
        table(pd.DataFrame({"test": ft.test, "estimate": ft.estimate.map(lambda v: f"{v:,.4f}"), "95% CI": [f"{a:,.4f} to {b:,.4f}" for a, b in zip(ft.ci_low, ft.ci_high)], "p": ft.p.map(fmt_p), "note": ft.note}))
        f = EX["fade"]
        st.markdown(f"{badge('stat')} The effect in weeks 5-8 is {f['effect_h2'] / f['effect_h1'] * 100:.0f}% of the effect in weeks 1-4 and the weekly lift is statistically indistinguishable from zero by week 8. "
                    "The control group's own weekly rate is flat, so the earlier decline in pooled night volume came from the free group fading. Whether this is a novelty effect or an offer-fatigue effect cannot be separated with these data.", unsafe_allow_html=True)
        table(pd.DataFrame({"challenge week": w.challenge_week, "free rate": w.free_rate.map(lambda v: f"{v:.4f}"), "control rate": w.control_rate.map(lambda v: f"{v:.4f}"),
                            "lift": w.lift_pct.map(lambda v: fmt.pct(v, 1, True)), "95% CI of lift": [f"{fmt.pct(a, 1)} to {fmt.pct(b, 1)}" for a, b in zip(w.lift_ci_low_pct, w.lift_ci_high_pct)], "p": w.p.map(fmt_p)}))
    with t3:
        st.markdown(f"{badge('stat')} Free-delivery group, 8 weeks, night variable margin (before the fixed store cost, which does not depend on the group).", unsafe_allow_html=True)
        c = st.columns(4)
        c[0].metric("Fees not collected", fmt.inr(FIN["waived_total"]), help="₹25 on each of the free group's night orders (control pays exactly ₹25, free pays ₹0 on every night order).")
        c[1].metric("Extra orders (estimate)", f"{FIN['incremental_orders']:,.0f}", help="Free group's rate minus control rate, times free-group customers.")
        c[2].metric("Net effect on night margin", fmt.inr(FIN["delta_total"]), delta=f"95% CI {fmt.inr_compact(FIN['delta_ci_welch'][0])} to {fmt.inr_compact(FIN['delta_ci_welch'][1])}", delta_color="off")
        c[3].metric("Lift needed to break even", fmt.pct(FIN["breakeven_lift_pct"], 1), delta=f"observed {fmt.pct(OUT.loc['night_orders'].lift_pct, 1)}", delta_color="off", help="Extra orders needed for volume to repay the waiver.")
        l, r = st.columns(2)
        with l: plot(charts.fin_waterfall(FIN["volume_effect"], FIN["fee_effect"], FIN["other_effect"], FIN["delta_total"]))
        with r: plot(charts.weekly_fin(B["experiment_weekly_financials"]))
        st.markdown(f"Under refund scenarios B and C the net effect is {fmt.inr(FIN['scenario_B'])} and {fmt.inr(FIN['scenario_C'])}. Night plus day variable margin per customer: {fmt.inr(FIN['total_vm_effect_per_customer'], 2)} "
                    f"(95% CI {fmt.inr(FIN['total_vm_ci'][0], 2)} to {fmt.inr(FIN['total_vm_ci'][1], 2)}); this wider measure is weaker evidence after multiple-comparison adjustment.")
        st.markdown(f"#### Whole-business scenarios  {badge('proj')}", unsafe_allow_html=True)
        sc = SC[SC.scope == "All cities"]
        table(pd.DataFrame({"if every customer were on": sc.scenario, "night orders": sc.night_orders.map(lambda v: f"{v:,.0f}"), "orders / store-night": sc.orders_per_store_night.map(lambda v: f"{v:.1f}"),
                            "margin per order": sc.variable_margin_per_order.map(lambda v: fmt.inr(v, 2)), "8-week night margin": sc.total_night_margin.map(fmt.inr),
                            "95% CI (sampling only)": [f"{fmt.inr_compact(a)} to {fmt.inr_compact(b)}" for a, b in zip(sc.margin_ci_low, sc.margin_ci_high)]}))
        st.caption("Projection: each randomised arm applied to every customer (the experiment covered everyone). Capacity, other fee levels and long-run behaviour are not modelled.")
    with t4:
        sg = B["experiment_subgroups"]
        l, r = st.columns(2)
        with l: plot(charts.subgroup_forest(sg, "city"))
        with r: plot(charts.subgroup_forest(sg, "any pre-launch order"))
        st.caption(f"Exploratory. Heterogeneity tests (Cochran Q): city p = {fmt_p(EX['heterogeneity_p']['city'])}; prior-activity p = {fmt_p(EX['heterogeneity_p']['any pre-launch order'])}.")
        st.markdown("#### Guardrails among night orders (customer-clustered bootstrap)")
        gd = B["experiment_guardrails"]
        table(pd.DataFrame({"metric": gd.metric, "free": gd.free_delivery.map(lambda v: f"{v:,.2f}"), "control": gd.control.map(lambda v: f"{v:,.2f}"), "difference": gd["diff"].map(lambda v: f"{v:,.2f}"),
                            "95% CI": [f"{a:,.2f} to {b:,.2f}" for a, b in zip(gd.ci_low, gd.ci_high)]}))
        canc = OUT.loc["cancelled_night_orders"]
        st.markdown(f"Cancelled night orders per customer: free {canc.mean_free:.4f} vs control {canc.mean_control:.4f} (Holm-adjusted p = {fmt_p(canc.p_holm_secondary)}). The cause is unknown.")
        st.markdown("#### Limitations")
        st.markdown("- One 8-week experiment with one contrast (₹0 vs ₹25); nothing is known about other fee levels, or behaviour after the offer ends.\n"
                    "- Customers share stores and riders, so the free group could affect the control group's service (not measured).\n- Frequency per buyer is conditional on ordering and is not a randomised comparison.\n"
                    "- Subgroup results are exploratory. No causal claim is made beyond this experiment.")


# ============================================================================ page: city & store
def page_city_store():
    st.title("City & store performance")
    tab1, tab2 = st.tabs(["Performance explorer (filters)", "Store & store-night drill-down"])
    cube, rep = B["dashboard_cube"], B["dashboard_repeat"]
    with tab1:
        wopts = kpi.week_options()
        c1, c2, c3, c4 = st.columns(4)
        cities = c1.multiselect("City", CITIES, default=CITIES, key="f_city")
        wlabel = c2.selectbox("Week", list(wopts), index=0, key="f_week")
        blabel = c3.selectbox("Hour band", list(kpi.BAND_OPTIONS), index=0, key="f_band")
        glabels = c4.multiselect("Experiment group", list(GROUP_LABEL.values()), default=list(GROUP_LABEL.values()), key="f_group")
        groups = [k for k, v in GROUP_LABEL.items() if v in glabels]
        wopt, bopt = wopts[wlabel], kpi.BAND_OPTIONS[blabel]
        df = kpi.filter_cube(cube, cities, wopt, bopt, groups)
        k = kpi.kpis(df); rk = kpi.repeat_kpi(rep, cities, wopt, bopt, groups)
        st.session_state["kpi_selected"] = dict(filters=dict(cities=list(cities), week=wopt, band=bopt, groups=list(groups)), repeat=rk, **{a: v for a, v in k.items()})
        if not cities or not groups:
            st.warning("Select at least one city and one experiment group."); return
        if k["orders"] == 0:
            st.warning("No delivered orders match these filters (for example, night orders do not exist before week 9). Change the week or hour band.")
            return
        r1 = st.columns(5)
        r1[0].metric("Delivered orders", f"{k['orders']:,}")
        r1[1].metric("GMV", fmt.inr_compact(k["gmv"]), help=f"Exact: {fmt.inr(k['gmv'], 2)}. Order value before discounts and refunds.")
        r1[2].metric("Average order value", fmt.inr(k["aov"], 2), help="GMV ÷ orders")
        r1[3].metric("Net revenue", fmt.inr_compact(k["net_revenue"]), help="22% × (GMV − discount) + delivery fee")
        r1[4].metric("Contribution margin", fmt.inr_compact(k["contribution_margin"]), help=f"Exact: {fmt.inr(k['contribution_margin'], 2)} = net revenue − rider − packaging − allocated store cost ({fmt.inr(k['store_cost'], 2)}).")
        r2 = st.columns(5)
        r2[0].metric("Margin per order", fmt.inr(k["margin_per_order"], 2))
        r2[1].metric("On-time %", fmt.pct(k["on_time_pct"], 2), help="Delivered within the promised minutes. Night promises 15 minutes, day 10.")
        r2[2].metric("Refund rate", fmt.pct(k["refund_rate_pct"], 2), help="Refunded GMV ÷ GMV, classified by the original order.")
        r2[3].metric("Repeat rate", fmt.pct(rk["repeat_rate_pct"], 2), help=f"Customers with 2+ orders in this scope ÷ customers with 1+ orders ({rk['repeat_customers']:,} of {rk['customers']:,}). Precomputed per filter scope because customers cannot be added across weeks or hour bands.")
        r2[4].metric("Variable margin per order", fmt.inr(k["variable_margin_per_order"], 2), help="Before the fixed store cost")
        if set(groups) != set(GROUP_LABEL):
            note("A single experiment group is selected. The fixed store cost is shared by both groups, so it is allocated to orders by the approved store-night method; compare groups on <b>variable margin</b> (as in the experiment analysis), not on allocated margin.")
        if wopt == "since_launch" and bopt == "night" and len(cities) == len(CITIES) and len(groups) == 2:
            st.caption("This default night view reproduces the validated Stage 3 answers (Q3 to Q9).")
        left, right = st.columns(2)
        with left:
            by_city = kpi.by_dimension(df, "city")
            fig = charts.city_margin_bars(by_city.rename(columns={"margin_per_order": "contribution_margin_per_order"}).assign(orders_per_store_night=np.nan))
            fig.update_layout(title="Margin per order by city (selected scope)")
            plot(fig)
        with right:
            metric = st.selectbox("Trend metric", ["Orders", "Margin per order (₹)", "On-time %", "Average order value (₹)", "Refund rate %"], key="f_trend_metric")
            mkey = {"Orders": "orders", "Margin per order (₹)": "margin_per_order", "On-time %": "on_time_pct", "Average order value (₹)": "aov", "Refund rate %": "refund_rate_pct"}[metric]
            trend_df = kpi.filter_cube(cube, cities, "all", bopt, groups)
            plot(charts.weekly_trend(trend_df, mkey, metric))
        st.markdown("#### Detail for the selected scope")
        d1, d2 = st.columns(2)
        def tbl(g, dim):
            t = kpi.by_dimension(g, dim)
            return pd.DataFrame({dim: t[dim], "orders": t.orders.map(lambda v: f"{int(v):,}"), "GMV": t.gmv.map(fmt.inr_compact), "AOV": t.aov.map(lambda v: fmt.inr(v, 2)),
                                 "margin / order": t.margin_per_order.map(lambda v: fmt.inr(v, 2)), "on-time": t.on_time_pct.map(lambda v: fmt.pct(v, 1)), "refund rate": t.refund_rate_pct.map(lambda v: fmt.pct(v, 2))})
        with d1: st.markdown("**By city**"); table(tbl(df, "city"))
        with d2: st.markdown("**By hour band**"); table(tbl(df, "hour_band"))
        st.caption("Ratios are recomputed from summed counts after filtering (never averaged). Weeks on the trend chart are not filtered so the launch effect stays visible.")

    with tab2:
        st.markdown(f"{badge('observed')} Night service only. A store-night is one night-enabled store on one night; its fixed cost is ₹2,300. Fixed cost cannot be split by experiment group, so this view ignores that filter.", unsafe_allow_html=True)
        c1, c2 = st.columns(2)
        dcity = c1.selectbox("City", ["All cities"] + CITIES, key="d_city")
        dweek = c2.selectbox("Week", ["Since launch (weeks 9-16)"] + [f"Week {w}" for w in range(9, 17)], key="d_week")
        sn = B["store_night_profitability"].copy()
        if dcity != "All cities": sn = sn[sn.city == dcity]
        if dweek.startswith("Week"): sn = sn[sn.week == int(dweek.split()[1])]
        if sn.empty:
            st.warning("No store-nights for this selection."); return
        agg = sn.groupby(["store_id", "city"]).agg(store_nights=("night_date", "size"), night_orders=("night_orders", "sum"), variable_margin=("variable_margin", "sum"),
                                                     fixed_cost=("fixed_cost", "sum"), profitable=("store_night_profitable", "sum")).reset_index()
        agg["margin"] = agg.variable_margin - agg.fixed_cost; agg["orders_per_store_night"] = agg.night_orders / agg.store_nights
        agg["vm_per_order"] = agg.variable_margin / agg.night_orders; agg["break_even"] = (agg.fixed_cost / agg.store_nights) / agg.vm_per_order
        agg = agg.sort_values("margin")
        st.session_state["drill_selected"] = dict(city=dcity, week=dweek, night_orders=int(agg.night_orders.sum()), margin=float(agg.margin.sum()), store_nights=int(agg.store_nights.sum()),
                                                  profitable_store_nights=int(agg.profitable.sum()))
        m = st.columns(4)
        m[0].metric("Night orders", f"{int(agg.night_orders.sum()):,}")
        m[1].metric("Margin after fixed cost", fmt.inr(agg.margin.sum()))
        m[2].metric("Orders per store-night", f"{agg.night_orders.sum() / agg.store_nights.sum():.1f}", help="Observed average")
        m[3].metric("Profitable store-nights", f"{int(agg.profitable.sum()):,} of {int(agg.store_nights.sum()):,}", delta=fmt.pct(100 * agg.profitable.sum() / agg.store_nights.sum(), 1), delta_color="off")
        l, r = st.columns(2)
        with l: plot(charts.store_scatter(agg.rename(columns={"break_even": "break_even_orders_per_store_night"})))
        with r: plot(charts.orders_hist(sn, agg.fixed_cost.sum() / agg.store_nights.sum() / (agg.variable_margin.sum() / agg.night_orders.sum())))
        table(pd.DataFrame({"store": agg.store_id, "city": agg.city, "night orders": agg.night_orders.map(lambda v: f"{int(v):,}"), "orders / store-night": agg.orders_per_store_night.map(lambda v: f"{v:.1f}"),
                            "break-even / store-night (projection)": agg.break_even.map(lambda v: f"{v:.1f}"), "margin / order": ((agg.margin) / agg.night_orders).map(lambda v: fmt.inr(v, 2)),
                            "total margin": agg.margin.map(fmt.inr), "profitable store-nights": [f"{int(a)} of {int(b)}" for a, b in zip(agg.profitable, agg.store_nights)]}))
        store = st.selectbox("Drill down: choose a store", list(agg.store_id), key="d_store")
        be_store = float(agg.loc[agg.store_id == store, "break_even"].iloc[0])
        plot(charts.store_night_series(sn, store, be_store))
        note("Break-even orders per store-night = fixed cost ÷ variable margin per order (projection: assumes each extra order earns this store's average).")


# ============================================================================ page: scenario simulator
def page_simulator():
    st.title("Scenario simulator")
    st.markdown(f"{badge('proj')} Change volume, fee and fixed cost and see the projected night result. This is a transparent arithmetic model, not a forecast.", unsafe_allow_html=True)
    base = sim.build_base(CE)
    all_cities = list(base.index)
    obs_fee_label = "Keep observed fees (mix of ₹0 and ₹25)"; single_label = "Charge one fee to every night order"
    sc_all = SC[SC.scope == "All cities"].set_index("scenario")
    obs_orders = float(base.orders.sum())
    ctl_o = float(sc_all.loc["All customers on control terms (night fee Rs25)", "night_orders"]); free_o = float(sc_all.loc["All customers on free night delivery (fee Rs0)", "night_orders"])
    defaults = dict(sim_cities=all_cities, sim_vol=0.0, sim_feemode=obs_fee_label, sim_fee=25, sim_fixed=2300, sim_refund="A: no refund adjustment", sim_sub=0, sim_rider=float(round(base.rider_pu.mean(), 2)))
    for k_, v_ in defaults.items():
        st.session_state.setdefault(k_, v_)

    def preset(vol, mode, fee):
        def _f():
            st.session_state.update(sim_cities=all_cities, sim_vol=float(round(vol, 1)), sim_feemode=mode, sim_fee=int(fee), sim_fixed=2300, sim_refund=defaults["sim_refund"], sim_sub=0, sim_rider=defaults["sim_rider"])
        return _f
    def be25():
        _, s0 = sim.simulate(base, all_cities, 0.0, "single", 25.0, 2300.0)
        preset(s0["volume_change_needed_to_break_even_pct"], single_label, 25)()
    st.markdown("**Presets** (volumes come from the randomised experiment where a fee level was actually tested):")
    pc = st.columns(4)
    pc[0].button("Observed (as run)", on_click=preset(0.0, obs_fee_label, 25), key="p_obs", help="Half the customers paid ₹25, half ₹0")
    pc[1].button("Everyone pays ₹25", on_click=preset(100 * (ctl_o / obs_orders - 1), single_label, 25), key="p_ctl", help="Volume of the control arm applied to every customer")
    pc[2].button("Everyone free (₹0)", on_click=preset(100 * (free_o / obs_orders - 1), single_label, 0), key="p_free", help="Volume of the free-delivery arm applied to every customer")
    pc[3].button("Break-even volume at ₹25", on_click=be25, key="p_be", help="Uniform volume change at which the night margin is exactly zero")

    l, r = st.columns([1, 2])
    with l:
        cities_on = st.multiselect("Cities that keep night service", all_cities, key="sim_cities")
        vol = st.slider("Night order volume vs observed (%)", -60.0, 150.0, step=0.1, key="sim_vol", help="Applied to every city that keeps night service.")
        mode = st.radio("Delivery fee at night", [obs_fee_label, single_label], key="sim_feemode")
        fee = st.slider("Night delivery fee (₹)", 0, 60, key="sim_fee", disabled=(mode == obs_fee_label), help="Only the fee changes revenue; demand response is NOT modelled, so set volume yourself.")
        fixed = st.slider("Fixed cost per store-night (₹)", 500, 4000, step=50, key="sim_fixed", help="Observed: ₹2,300 per night-enabled store per night.")
        with st.expander("Advanced assumptions"):
            rider = st.number_input("Rider cost per night order (₹)", 20.0, 90.0, step=0.5, key="sim_rider", help="Observed ₹58 for every night hour.")
            refund = st.radio("Refund treatment", ["A: no refund adjustment", "B: minus 22% of refunded GMV", "C: minus 100% of refunded GMV"], key="sim_refund")
            sub = st.slider("Share of lost night orders that reappear as day orders (%)", 0, 50, key="sim_sub", help="Only used for cities that stop night service. Illustrative, not estimated from data.")
    if not cities_on:
        r.warning("Choose at least one city that keeps night service."); st.session_state["sim_result"] = None; return
    rider_ov = None if abs(rider - defaults["sim_rider"]) < 1e-9 else rider
    t, s = sim.simulate(base, cities_on, vol, "observed" if mode == obs_fee_label else "single", float(fee), float(fixed), rider_ov, refund[0], float(sub))
    st.session_state["sim_result"] = dict(summary={a: (None if fmt.missing(float(v)) else float(v)) for a, v in s.items()},
                                          inputs=dict(cities=list(cities_on), volume=vol, fee_mode=mode, fee=fee, fixed=fixed, rider=rider, refund=refund[0], substitution=sub))
    with r:
        m = st.columns(4)
        m[0].metric("Projected night orders", f"{s['night_orders']:,.0f}", delta=f"{s['orders_per_store_night']:.1f} per store-night" if s["store_nights"] else None, delta_color="off")
        m[1].metric("Variable margin / order", fmt.inr(s["variable_margin_per_order"], 2))
        m[2].metric("Projected night margin", fmt.inr(s["night_margin"]), delta=f"observed {fmt.inr(UE['night']['total_contribution_margin'])}", delta_color="off", help="8 weeks, selected cities. Night contribution margin after fixed store cost.")
        m[3].metric("Break-even orders / store-night", f"{s['break_even_orders_per_store_night']:.1f}" if not fmt.missing(s["break_even_orders_per_store_night"]) else "–")
        m2 = st.columns(3)
        m2[0].metric("Margin per night order", fmt.inr(s["night_margin_per_order"], 2))
        m2[1].metric("Volume change needed to break even", fmt.pct(s["volume_change_needed_to_break_even_pct"], 1, True) if not fmt.missing(s["volume_change_needed_to_break_even_pct"]) else "not reachable", help="Uniform change from the CURRENT inputs.")
        m2[2].metric("Whole business (night + day), 8 weeks", fmt.inr_compact(s["whole_business_margin"]), help="Adds the observed day variable margin (unchanged) and any shifted day orders.")
        curve = sim.margin_curve(base, cities_on, np.arange(-60, 151, 5), fee_mode="observed" if mode == obs_fee_label else "single", fee=float(fee), fixed_per_store_night=float(fixed),
                                 rider_override=rider_ov, refund_scenario=refund[0], substitution_pct=float(sub))
        plot(charts.sim_curve(curve, vol, s["night_margin"]))
    tt = t.copy()
    table(pd.DataFrame({"city": tt.city, "night service": tt.night_service.map({True: "yes", False: "stopped"}), "night orders": tt.night_orders.map(lambda v: f"{v:,.0f}"),
                        "orders / store-night": tt.orders_per_store_night.map(lambda v: "–" if fmt.missing(v) else f"{v:.1f}"), "margin / order before fixed": tt.variable_margin_per_order.map(lambda v: "–" if fmt.missing(v) else fmt.inr(v, 2)),
                        "fixed cost": tt.fixed_cost.map(fmt.inr), "night margin": tt.night_margin.map(fmt.inr), "break-even / store-night": tt.break_even_orders_per_store_night.map(lambda v: "–" if fmt.missing(v) else f"{v:.1f}")}))
    ref = SC[SC.scope == "All cities"]
    with st.expander("Assumptions and how to read this"):
        st.markdown("- Night margin = orders × (goods margin per order + fee − rider − packaging − refund drag) − store-nights × fixed cost per store-night.\n"
                    "- Goods margin per order, packaging, refund drag and rider cost are each city's observed night averages. At default inputs the model reproduces the validated observed night result exactly.\n"
                    "- Volume and fee are independent inputs: the dashboard does **not** estimate demand elasticity. The experiment measured volume only at ₹0 and ₹25, which is what the presets use.\n"
                    "- A city that stops night service saves its whole fixed cost (assumed fully avoidable) and loses its night orders; a chosen share reappears as day orders.\n"
                    "- Not modelled: capacity limits, rider-cost changes by hour, cancelled-order costs, customer habits after changes.")
        st.markdown("**Stage 4 reference points (randomised arms applied to all customers):**")
        table(pd.DataFrame({"policy": ref.scenario, "night orders": ref.night_orders.map(lambda v: f"{v:,.0f}"), "8-week night margin": ref.total_night_margin.map(fmt.inr)}))
        st.caption("The 'Everyone pays ₹25' preset can differ from the Stage 4 figure by a few thousand rupees because the simulator uses the average goods margin of all night orders, while the experiment arm uses its own.")


# ============================================================================ page: recommendations
def page_reco():
    st.title("Recommendations")
    st.markdown("Each decision separates what was **observed**, what is **statistical evidence**, what is a **projection** and what is **proposed**. This is preliminary input to the CFO memo, not the memo.")
    lift, conv = OUT.loc["night_orders"], OUT.loc["conversion"]
    f, fade = FIN, EX["fade"]
    wfin = B["experiment_weekly_financials"]
    st.markdown("### 1. Free night delivery (fee ₹0 vs ₹25)")
    a, b = st.columns(2)
    with a:
        st.markdown(f"{badge('observed')} Control customers paid ₹25 on every night order and free-delivery customers ₹0. The free group's fee not collected: **{fmt.inr(f['waived_total'])}** over 8 weeks.", unsafe_allow_html=True)
        st.markdown(f"{badge('stat')} Night orders per customer **{fmt.pct(lift.lift_pct, 1, True)}** (95% CI {fmt.pct(lift.lift_ci_low_pct, 1)} to {fmt.pct(lift.lift_ci_high_pct, 1)}, p {fmt_p(lift.p_welch)}). "
                    f"Share of customers with any night order: {fmt.pct(conv.lift_pct, 1, True)} (CI {fmt.pct(conv.lift_ci_low_pct, 1)} to {fmt.pct(conv.lift_ci_high_pct, 1)}, p {fmt_p(conv.p_welch)}). "
                    f"The lift fades: week 8 extra orders ≈ {wfin.incremental_night_orders.iloc[-1]:.0f}. Net effect on night variable margin **{fmt.inr(f['delta_total'])}** (95% CI {fmt.inr(f['delta_ci_welch'][0])} to {fmt.inr(f['delta_ci_welch'][1])}).", unsafe_allow_html=True)
    with b:
        st.markdown(f"{badge('proj')} Extra orders would need to rise by **{fmt.pct(f['breakeven_lift_pct'], 1)}** to repay the waiver (observed {fmt.pct(lift.lift_pct, 1)}). "
                    f"The largest waiver the observed lift could repay is about **{fmt.inr(f['max_waiver_at_observed_lift'], 2)}** per order (assumes the same lift at a smaller waiver, so an upper bound).", unsafe_allow_html=True)
        st.markdown(f"{badge('act')} **Discontinue the full ₹0 night fee.** If Growth wants an incentive, test small, time-boxed offers sized by the break-even bound, and keep a post-offer holdout to test whether habits persist (this experiment cannot).", unsafe_allow_html=True)
    st.markdown("### 2. Night operations by city (under the ₹25 night fee)")
    ctl = SC[SC.scenario.str.contains("control terms") & (SC.scope != "All cities")].set_index("scope")
    rows = []
    for city in CITIES:
        r = ctl.loc[city]
        action = "Continue and optimise" if r.margin_ci_low > 0 else ("Restrict or pause pending a pilot" if r.margin_ci_high < 0 else "Continue and monitor (about break-even)")
        rows.append({"city": city, "orders / store-night": f"{r.orders_per_store_night:.1f}", "needed to break even": f"{r.break_even_orders_per_store_night:.1f}", "8-week night margin": fmt.inr(r.total_night_margin),
                     "95% CI": f"{fmt.inr_compact(r.margin_ci_low)} to {fmt.inr_compact(r.margin_ci_high)}", "proposed action": action})
    st.markdown(f"{badge('proj')} Each city's margin if every customer paid ₹25 (control-arm economics applied to the city). CIs reflect sampling uncertainty only.", unsafe_allow_html=True)
    table(pd.DataFrame(rows))
    st.markdown(f"{badge('observed')} Store-nights with 50+ orders were profitable most of the time; below 30 never. In Gurugram and Hyderabad almost no store-night covers its ₹2,300. "
                f"{badge('act')} Pilot fewer night stores there before deciding; the data cannot say whether fewer stores would concentrate orders.", unsafe_allow_html=True)
    st.markdown("### 3. What profitability requires")
    lv = B["levers_to_break_even"]
    allc = SC[(SC.scope == "All cities") & SC.scenario.str.contains("control terms")].iloc[0]
    st.markdown(f"{badge('proj')} Under ₹25 terms a night order earns about {fmt.inr(allc.variable_margin_per_order, 2)} before fixed cost, so break-even needs **{allc.break_even_orders_per_store_night:.1f}** orders per store-night "
                f"(currently {allc.orders_per_store_night:.1f}, i.e. {fmt.pct(allc.volume_uplift_needed_pct, 1, True)} volume). Any one of these closes the observed gap, alone and with no demand response:", unsafe_allow_html=True)
    table(pd.DataFrame({"lever": lv.lever, "amount": [fmt.inr(a, 2) if u.startswith("Rs") else f"{a:.1f}" for a, u in zip(lv.amount_needed, lv.unit)], "unit": lv.unit}))
    st.markdown("### 4. Next experiments and operational changes")
    st.markdown(f"{badge('act')}", unsafe_allow_html=True)
    st.markdown("1. Switch the waiver off, keeping it for a random share of former free-group customers for two more weeks, to test lasting habits.\n2. Test small or first-orders-only incentives against ₹25.\n"
                "3. Pilot fewer night stores in Gurugram and Hyderabad and measure orders per store-night, on-time and cancellations.\n4. Test a night minimum order value or bundles (night order value is lower).\n"
                "5. Review night rider cost (₹58 vs about ₹35 by day).\n6. Investigate the higher night cancellation rate in the free group.\n7. Track weekly night orders per store-night by city against the break-even level.")
    note("<b>Confidence.</b> High that the full waiver reduced night variable margin during the 8 weeks; moderate beyond 8 weeks. City and subgroup results are exploratory. Nothing here is a forecast.")


# ============================================================================ page: data & definitions
def page_about():
    st.title("Data & definitions")
    mf = B["manifest"]
    st.markdown("**Source.** Zippto Night Owl challenge dataset (16 weeks, ~340,000 raw order rows), cleaned and validated in Stages 1-4. This dashboard reads only an aggregated bundle with checksums; it contains no customer, order or rider level data.")
    c = st.columns(4)
    rec = mf["reconciliation"]
    c[0].metric("Orders, all 16 weeks", f"{rec['all_orders_16_weeks']:,}")
    c[1].metric("Night orders since launch", f"{rec['since_launch_night_orders']:,}")
    c[2].metric("Fixed store cost", fmt.inr(rec["fixed_store_cost_total"]))
    c[3].metric("Refunded GMV since launch", fmt.inr_compact(rec["refunded_gmv_since_launch"]))
    st.markdown("#### Definitions")
    st.markdown("- **Night**: orders placed 00:00-03:59 IST. **Day**: all other hours. **Since launch**: from 28 Sep 2026 00:00 IST (weeks 9-16).\n"
                "- **Delivered orders** exclude duplicates, test orders, cancelled orders and refund rows. Timestamps stamped UTC were converted to IST.\n"
                "- **GMV**: order value before discounts and refunds. **Net revenue** = 22% × (GMV − discount) + delivery fee.\n"
                "- **Variable margin** = net revenue − rider cost (by hour) − ₹7 packaging. **Contribution margin** = variable margin − the order's share of the ₹2,300 store-night cost (night orders only; every eligible store-night is in the total, including empty ones).\n"
                "- **Refunds** are separate negative records linked to the original order; refund rate = refunded GMV ÷ GMV by original order. The primary margin has no refund adjustment; scenarios B (−22%) and C (−100%) are sensitivities.\n"
                "- **On time**: delivered minutes ≤ promised minutes (night promises 15, day 10). **Repeat rate**: customers with 2+ orders in the selected scope ÷ customers with 1+.\n"
                "- **Intention-to-treat (ITT)**: customers are compared as randomised, all 42,000 included. **Lift** = (free rate ÷ control rate − 1) × 100.\n"
                "- **Break-even** orders = fixed cost ÷ variable margin per order. A **projection**, not a forecast.")
    st.markdown("#### Limitations")
    st.markdown("One 8-week experiment, one contrast; projections assume the stated inputs; cancelled-order costs are not modelled; city and subgroup experiment results are exploratory.")
    st.markdown("#### Data bundle (checksummed)")
    files = pd.DataFrame([dict(file=k, rows=f"{v['rows']:,}" if "rows" in v else "", kilobytes=round(v["bytes"] / 1024, 1), sha256=v["sha256"][:12] + "…") for k, v in mf["files"].items()])
    table(files)
    st.caption("The app verifies every file against these checksums and cross-checks the cube against the validated Stage 4 figures on startup. Independent tests: `python src/validate_dashboard.py`.")


{"Executive overview": page_overview, "Unit economics": page_unit, "Experiment analysis": page_experiment, "City & store performance": page_city_store,
 "Scenario simulator": page_simulator, "Recommendations": page_reco, "Data & definitions": page_about}[page]()
