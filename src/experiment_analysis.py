"""
experiment_analysis.py -- Stage 4, part 2: the free-delivery experiment (intention-to-treat, customer level).

RUN      python src/experiment_analysis.py
INPUTS   data/clean/experiment_customers, delivered_orders, cancelled_orders (Stage 2 outputs, read only)
OUTPUTS  outputs/stage4/experiment_*.csv, outputs/stage4/experiment.json, docs/12_experiment_analysis.md

THE EXPERIMENT IN ONE PARAGRAPH
    On 28 Sep 2026 each customer was randomly put in `free_delivery` (night delivery fee Rs0) or `control`
    (night fee Rs25; day fee Rs15 for everyone). We follow people, not orders: every one of the 42,000 assigned
    customers is in the denominator whether or not they ever ordered (intention-to-treat, ITT).

STATISTICAL TOOLBOX (each explained where it is used)
    Welch t-test + CI ........ difference in average night orders per customer
    log-ratio delta CI ....... relative lift in %
    two-proportion test ...... share of customers with any night order (conversion)
    bootstrap ................ resample whole customers (no formula assumptions)
    permutation test ......... shuffle the free/control labels (the randomisation test)
    OLS with HC3 errors ...... adjusting for the baseline imbalance found in Stage 1
    cluster-robust regression  the weekly panel (a customer appears 8 times; errors clustered by customer)
PRE-SPECIFIED PRIMARY OUTCOME: night orders per assigned customer. Everything else is secondary/exploratory;
secondary p-values are Holm-adjusted for multiple comparisons.
"""
import json
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

from config import CLEAN, DOCS, GROSS_MARGIN_RATE, STORE_NIGHT_COST
from stage4_lib import (OUT4, REAL_RUN, N_BOOT, N_PERM, SEED, EXP_WEEKS, welch, ratio_ci, two_prop, bootstrap, pct_ci,
                        permutation_p, ols_hc3, holm, load_customers, save_csv, md_table, to_py)

cust, d, cancelled = load_customers()
T, C = cust[cust.treat == 1], cust[cust.treat == 0]
n1, n0 = len(T), len(C)
results = {"n_assigned": len(cust), "n_free_delivery": n1, "n_control": n0, "n_boot": N_BOOT, "n_perm": N_PERM, "seed": SEED}

# ============================================================================ 0. facts the analysis relies on
night_fee = d[d.is_night].groupby("experiment_group").delivery_fee.unique().apply(lambda a: sorted(a.tolist()))
assert night_fee["control"] == [25.0] and night_fee["free_delivery"] == [0.0], f"fee encoding changed: {night_fee.to_dict()}"
WAIVER = 25.0 - 0.0                                     # observed: control pays Rs25 at night, free_delivery pays Rs0
day_fee = d[~d.is_night].groupby("experiment_group").delivery_fee.unique().apply(lambda a: sorted(a.tolist()))
assert day_fee["control"] == day_fee["free_delivery"] == [15.0], "day fee should be identical in both groups"
results["night_fee_control"], results["night_fee_free"], results["fee_waived_per_night_order"] = 25.0, 0.0, WAIVER

# ============================================================================ 1. design + randomisation + baseline balance
srm = stats.chisquare([n1, n0], f_exp=[(n1 + n0) / 2] * 2)
rows = [("customers assigned", n1 + n0, ""), ("free_delivery", n1, f"{100 * n1 / (n1 + n0):.2f}%"), ("control", n0, f"{100 * n0 / (n1 + n0):.2f}%"),
        ("sample-ratio test vs 50/50 (chi-square p)", srm.pvalue, "no evidence of a broken split if p > 0.05")]
design = save_csv(pd.DataFrame(rows, columns=["item", "value", "note"]).astype({"value": object}), "experiment_design.csv")
results["srm_p"] = srm.pvalue

a1, a0 = int(T.any_pre_order_i.sum()), int(C.any_pre_order_i.sum())
tp = two_prop(a1, n1, a0, n0)
bal = [dict(variable="share with any pre-launch order", free_delivery=tp["p_treat"], control=tp["p_control"], diff=tp["diff"],
            ci_low=tp["ci_low"], ci_high=tp["ci_high"], test="two-proportion z", p=tp["p"],
            std_diff=tp["diff"] / np.sqrt((tp["p_treat"] * (1 - tp["p_treat"]) + tp["p_control"] * (1 - tp["p_control"])) / 2))]
for col, label, test in [("pre_orders", "pre-launch orders per customer", "mw"), ("pre_orders_last28d", "orders in last 28 days pre-launch", "mw"),
                         ("pre_gmv", "pre-launch GMV per customer (Rs)", "mw"), ("signup_days_before_launch", "signup tenure (days)", "welch")]:
    w_ = welch(T[col], C[col]); mw = stats.mannwhitneyu(T[col], C[col], alternative="two-sided")
    bal.append(dict(variable=label, free_delivery=w_["mean_treat"], control=w_["mean_control"], diff=w_["diff"], ci_low=w_["ci_low"], ci_high=w_["ci_high"],
                    test="Mann-Whitney (skewed)" if test == "mw" else "Welch t", p=mw.pvalue if test == "mw" else w_["p"],
                    std_diff=w_["diff"] / np.sqrt((T[col].var() + C[col].var()) / 2)))
ctab = pd.crosstab(cust.city, cust.treat); chi_city = stats.chi2_contingency(ctab)
bal.append(dict(variable="city mix", free_delivery=np.nan, control=np.nan, diff=np.nan, ci_low=np.nan, ci_high=np.nan, test="chi-square", p=chi_city[1], std_diff=np.nan))
bal = pd.DataFrame(bal); bal["holm_adjusted_p"] = holm(bal.p.values)
baseline = save_csv(bal, "experiment_baseline_balance.csv")
results["baseline"] = dict(any_pre_order_diff_pp=100 * tp["diff"], any_pre_order_p=tp["p"], holm_p=float(bal.holm_adjusted_p.iloc[0]))

# ============================================================================ 2. outcomes (customer level)
cust["total_variable_margin"] = cust.night_variable_margin + cust.day_variable_margin
cust["night_vm_B"] = cust.night_variable_margin - GROSS_MARGIN_RATE * cust.night_refund_gmv
cust["night_vm_C"] = cust.night_variable_margin - 1.0 * cust.night_refund_gmv
T, C = cust[cust.treat == 1], cust[cust.treat == 0]
OUTCOMES = [  # key, label, column, kind, family
    ("night_orders", "Night orders per assigned customer (PRIMARY)", "n_night_orders", "count", "primary"),
    ("conversion", "Share of customers with >= 1 night order", "has_night_order", "binary", "secondary"),
    ("day_orders", "Day orders per assigned customer", "n_day_orders", "count", "secondary"),
    ("all_orders", "All orders per assigned customer", "n_all_orders", "count", "exploratory"),
    ("night_gmv", "Night GMV per assigned customer (Rs)", "night_gmv", "money", "exploratory"),
    ("night_fee_revenue", "Night delivery-fee revenue per assigned customer (Rs)", "night_fee", "money", "exploratory"),
    ("night_net_revenue", "Night net revenue per assigned customer (Rs)", "night_net_revenue", "money", "exploratory"),
    ("night_variable_margin", "Night variable margin per assigned customer (Rs, before fixed store cost)", "night_variable_margin", "money", "secondary"),
    ("night_variable_margin_B", "  scenario B: minus 22% of refunded GMV", "night_vm_B", "money", "sensitivity"),
    ("night_variable_margin_C", "  scenario C: minus 100% of refunded GMV", "night_vm_C", "money", "sensitivity"),
    ("total_variable_margin", "Night + day variable margin per assigned customer (Rs)", "total_variable_margin", "money", "secondary"),
    ("cancelled_night_orders", "Cancelled night orders per assigned customer", "n_cancelled_night", "count", "secondary"),
]
boot_cols = ["n_night_orders", "night_variable_margin", "total_variable_margin", "n_day_orders", "n_all_orders", "night_fee", "has_night_order"]
cust["_z_fade"] = cust[[f"night_w{w}" for w in range(5, 9)]].sum(axis=1) - cust[[f"night_w{w}" for w in range(1, 5)]].sum(axis=1)
boot = bootstrap(cust.loc[cust.treat == 1, boot_cols + ["_z_fade"]].to_numpy(), cust.loc[cust.treat == 0, boot_cols + ["_z_fade"]].to_numpy())
bci = {c: (pct_ci(boot["diff"][:, i]), pct_ci(boot["lift_pct"][:, i])) for i, c in enumerate(boot_cols + ["_z_fade"])}
perm = {c: permutation_p(T[c].to_numpy(), C[c].to_numpy()) for c in ["n_night_orders", "night_variable_margin"]}

orows = []
for key, label, col, kind, fam in OUTCOMES:
    w_ = welch(T[col], C[col]); r_ = ratio_ci(T[col], C[col])
    row = dict(outcome=key, label=label, family=fam, mean_free=w_["mean_treat"], mean_control=w_["mean_control"], diff=w_["diff"],
               ci_low=w_["ci_low"], ci_high=w_["ci_high"], p_welch=w_["p"], lift_pct=r_["lift_pct"], lift_ci_low_pct=r_["lift_ci_low_pct"], lift_ci_high_pct=r_["lift_ci_high_pct"])
    if kind == "binary":
        tpb = two_prop(int(T[col].sum()), n1, int(C[col].sum()), n0); row.update(p_welch=tpb["p"], lift_pct=tpb["lift_pct"], lift_ci_low_pct=tpb["lift_ci_low_pct"], lift_ci_high_pct=tpb["lift_ci_high_pct"], ci_low=tpb["ci_low"], ci_high=tpb["ci_high"])
    if col in bci:
        row.update(boot_ci_low=bci[col][0][0], boot_ci_high=bci[col][0][1], boot_lift_ci_low_pct=bci[col][1][0], boot_lift_ci_high_pct=bci[col][1][1])
    row["p_permutation"] = perm.get(col, np.nan)
    orows.append(row)
out = pd.DataFrame(orows)
sec = out.family == "secondary"
out["p_holm_secondary"] = np.nan
out.loc[sec, "p_holm_secondary"] = holm(out.loc[sec, "p_welch"].values)
out["significant_5pct_after_adjustment"] = np.where(out.family == "primary", out.p_welch < 0.05, np.where(sec, out.p_holm_secondary < 0.05, np.nan))
outcomes = save_csv(out, "experiment_outcomes.csv")
O = out.set_index("outcome")
results["primary"] = O.loc["night_orders"].to_dict()
results["nboot_effective"] = N_BOOT

# ============================================================================ 3. adjusted (baseline imbalance)
Zcols = ["any_pre_order_i", "pre_orders", "pre_orders_last28d", "log1p_pre_gmv", "signup_days_before_launch"]
Z = cust[Zcols].astype(float); Z = Z - Z.mean()
cityD = pd.get_dummies(cust.city, drop_first=True).astype(float); cityD = cityD - cityD.mean()
X = np.column_stack([np.ones(len(cust)), cust.treat.to_numpy(float), Z.to_numpy(), cityD.to_numpy()])
arows = []
for key, label in [("night_orders", "Night orders per assigned customer"), ("conversion", "Share with >= 1 night order (linear probability model)"),
                   ("night_variable_margin", "Night variable margin per customer (Rs)"), ("all_orders", "All orders per customer"),
                   ("total_variable_margin", "Night + day variable margin per customer (Rs)")]:
    col = [c for k, _, c, _, _ in OUTCOMES if k == key][0]
    beta, se = ols_hc3(X, cust[col].to_numpy(float))
    ci = (beta[1] - 1.96 * se[1], beta[1] + 1.96 * se[1]); un = O.loc[key]
    arows.append(dict(outcome=key, label=label, unadjusted_diff=un["diff"], adjusted_diff=beta[1], adjusted_se_hc3=se[1], adj_ci_low=ci[0], adj_ci_high=ci[1],
                      adjusted_p=2 * stats.norm.sf(abs(beta[1] / se[1])), change_vs_unadjusted_pct=100 * (beta[1] / un["diff"] - 1),
                      adjusted_lift_pct_of_control_mean=100 * beta[1] / un["mean_control"]))
adjusted = save_csv(pd.DataFrame(arows), "experiment_adjusted.csv")
results["adjusted_night_orders"] = adjusted.iloc[0].to_dict()

# ============================================================================ 4. conversion vs frequency
bT, bC = T[T.n_night_orders > 0], C[C.n_night_orders > 0]
w_buy = welch(bT.n_night_orders, bC.n_night_orders)
conv = two_prop(len(bT), n1, len(bC), n0)
ln_total = np.log(O.loc["night_orders", "mean_free"] / O.loc["night_orders", "mean_control"])
ln_conv = np.log(conv["p_treat"] / conv["p_control"]); ln_freq = np.log(w_buy["mean_treat"] / w_buy["mean_control"])
assert abs(ln_total - (ln_conv + ln_freq)) < 1e-9
dec = save_csv(pd.DataFrame([
    dict(component="Conversion: share of customers with a night order", free_delivery=conv["p_treat"], control=conv["p_control"], diff=conv["diff"], ci_low=conv["ci_low"], ci_high=conv["ci_high"], p=conv["p"], relative_pct=conv["lift_pct"], share_of_total_log_lift_pct=100 * ln_conv / ln_total, note="randomised comparison (all customers)"),
    dict(component="Frequency: night orders per night buyer", free_delivery=w_buy["mean_treat"], control=w_buy["mean_control"], diff=w_buy["diff"], ci_low=w_buy["ci_low"], ci_high=w_buy["ci_high"], p=w_buy["p"], relative_pct=100 * (w_buy["mean_treat"] / w_buy["mean_control"] - 1), share_of_total_log_lift_pct=100 * ln_freq / ln_total, note="CONDITIONAL on ordering: buyers are self-selected, so this is descriptive, not a randomised comparison"),
    dict(component="Total: night orders per assigned customer", free_delivery=O.loc["night_orders", "mean_free"], control=O.loc["night_orders", "mean_control"], diff=O.loc["night_orders", "diff"], ci_low=O.loc["night_orders", "ci_low"], ci_high=O.loc["night_orders", "ci_high"], p=O.loc["night_orders", "p_welch"], relative_pct=O.loc["night_orders", "lift_pct"], share_of_total_log_lift_pct=100.0, note="= conversion x frequency")]), "experiment_decomposition.csv")
bucket = lambda s: s.clip(upper=5)
dist = save_csv(pd.concat({g: bucket(df.n_night_orders).value_counts(normalize=True).sort_index() * 100 for g, df in [("free_delivery", T), ("control", C)]}, axis=1)
                .rename_axis("night_orders_capped_at_5").reset_index().rename(columns={"free_delivery": "free_delivery_pct_of_customers", "control": "control_pct_of_customers"}), "experiment_night_order_distribution.csv")
results["conversion"] = conv; results["orders_per_buyer"] = w_buy
results["share_log_lift_conversion_pct"], results["share_log_lift_frequency_pct"] = 100 * ln_conv / ln_total, 100 * ln_freq / ln_total

# ============================================================================ 5. weekly performance and fading
wrows = []
for w in EXP_WEEKS:
    c_ = f"night_w{w}"; w_ = welch(T[c_], C[c_]); r_ = ratio_ci(T[c_], C[c_]); tpw = two_prop(int((T[c_] > 0).sum()), n1, int((C[c_] > 0).sum()), n0)
    wrows.append(dict(experiment_week=w, challenge_week=w + 8, free_rate=w_["mean_treat"], control_rate=w_["mean_control"], diff=w_["diff"], ci_low=w_["ci_low"], ci_high=w_["ci_high"],
                      p=w_["p"], lift_pct=r_["lift_pct"], lift_ci_low_pct=r_["lift_ci_low_pct"], lift_ci_high_pct=r_["lift_ci_high_pct"],
                      free_night_orders=int(T[c_].sum()), control_night_orders=int(C[c_].sum()),
                      conversion_free=tpw["p_treat"], conversion_control=tpw["p_control"], conversion_diff=tpw["diff"], conversion_p=tpw["p"]))
weekly = save_csv(pd.DataFrame(wrows), "experiment_weekly.csv")

h1 = [f"night_w{w}" for w in range(1, 5)]; h2 = [f"night_w{w}" for w in range(5, 9)]
T["_h1"], T["_h2"], C["_h1"], C["_h2"] = T[h1].sum(axis=1), T[h2].sum(axis=1), C[h1].sum(axis=1), C[h2].sum(axis=1)
e1, e2 = welch(T._h1, C._h1), welch(T._h2, C._h2)
zT, zC = T[h2].sum(axis=1) - T[h1].sum(axis=1), C[h2].sum(axis=1) - C[h1].sum(axis=1)
fade = welch(zT, zC)                                         # difference between (effect in weeks 5-8) and (effect in weeks 1-4)
fade_boot = bci["_z_fade"][0]
# regression with a time trend, errors clustered by customer: y_it = a + b*T + c*w + d*(T*w)
long = pd.DataFrame({"y": cust[[f"night_w{w}" for w in EXP_WEEKS]].to_numpy().ravel(), "T": np.repeat(cust.treat.to_numpy(float), 8),
                     "w": np.tile(np.array(EXP_WEEKS) - 4.5, len(cust)), "cid": np.repeat(np.arange(len(cust)), 8)})
long["Tw"] = long["T"] * long["w"]
fit = sm.OLS(long.y, sm.add_constant(long[["T", "w", "Tw"]])).fit(cov_type="cluster", cov_kwds={"groups": long.cid})
slope, slope_se, slope_p = fit.params["Tw"], fit.bse["Tw"], fit.pvalues["Tw"]
ctrl_slope = fit.params["w"]
fade_tbl = save_csv(pd.DataFrame([
    dict(test="Effect in weeks 1-4 (free minus control, night orders per customer)", estimate=e1["diff"], ci_low=e1["ci_low"], ci_high=e1["ci_high"], p=e1["p"], note=f"lift {100 * e1['mean_treat'] / e1['mean_control'] - 100:.2f}%"),
    dict(test="Effect in weeks 5-8", estimate=e2["diff"], ci_low=e2["ci_low"], ci_high=e2["ci_high"], p=e2["p"], note=f"lift {100 * e2['mean_treat'] / e2['mean_control'] - 100:.2f}%"),
    dict(test="Change in effect, weeks 5-8 minus weeks 1-4 (customer-level Welch)", estimate=fade["diff"], ci_low=fade["ci_low"], ci_high=fade["ci_high"], p=fade["p"], note="negative = fading"),
    dict(test="  same, customer bootstrap percentile CI", estimate=fade["diff"], ci_low=fade_boot[0], ci_high=fade_boot[1], p=np.nan, note=f"{N_BOOT} resamples"),
    dict(test="Change in treatment effect per week (cluster-robust regression slope T x week)", estimate=slope, ci_low=fit.conf_int().loc["Tw", 0], ci_high=fit.conf_int().loc["Tw", 1], p=slope_p, note="negative = fading"),
    dict(test="  control group's own trend per week (reference)", estimate=ctrl_slope, ci_low=fit.conf_int().loc["w", 0], ci_high=fit.conf_int().loc["w", 1], p=fit.pvalues["w"], note="is overall night demand falling?")]), "experiment_fade_tests.csv")
results["fade"] = dict(effect_h1=e1["diff"], effect_h2=e2["diff"], change=fade["diff"], change_ci=[fade["ci_low"], fade["ci_high"]], change_p=fade["p"],
                       slope=slope, slope_ci=[fit.conf_int().loc["Tw", 0], fit.conf_int().loc["Tw", 1]], slope_p=slope_p, weeks_with_ci_above_zero=int((weekly.ci_low > 0).sum()))

# ============================================================================ 6. heterogeneity (exploratory)
srows = []
for dim, col in [("city", "city"), ("any pre-launch order", "any_pre_order_i")]:
    for lvl, g in cust.groupby(col):
        gt, gc = g[g.treat == 1], g[g.treat == 0]
        w_ = welch(gt.n_night_orders, gc.n_night_orders); r_ = ratio_ci(gt.n_night_orders, gc.n_night_orders); v_ = welch(gt.night_variable_margin, gc.night_variable_margin)
        srows.append(dict(dimension=dim, level=str(lvl), n_free=len(gt), n_control=len(gc), free_rate=w_["mean_treat"], control_rate=w_["mean_control"], diff=w_["diff"], se=w_["se"],
                          ci_low=w_["ci_low"], ci_high=w_["ci_high"], p=w_["p"], lift_pct=r_["lift_pct"], lift_ci_low_pct=r_["lift_ci_low_pct"], lift_ci_high_pct=r_["lift_ci_high_pct"],
                          night_vm_diff_per_customer=v_["diff"], night_vm_ci_low=v_["ci_low"], night_vm_ci_high=v_["ci_high"]))
sub = pd.DataFrame(srows)
for dim in sub.dimension.unique():
    m = sub.dimension == dim; wgt = 1 / sub.loc[m, "se"] ** 2; dbar = (wgt * sub.loc[m, "diff"]).sum() / wgt.sum()
    q = (wgt * (sub.loc[m, "diff"] - dbar) ** 2).sum(); pq = stats.chi2.sf(q, m.sum() - 1)
    sub.loc[m, "heterogeneity_p_cochran_q"] = pq
subgroups = save_csv(sub, "experiment_subgroups.csv")
results["heterogeneity_p"] = {dim: float(sub[sub.dimension == dim].heterogeneity_p_cochran_q.iloc[0]) for dim in sub.dimension.unique()}

# ============================================================================ 7. guardrails among night orders (cluster bootstrap on ratios)
def ratio_boot(numT, denT, numC, denC, B=N_BOOT, seed=SEED + 2):
    rng = np.random.default_rng(seed); numT, denT, numC, denC = map(lambda a: np.asarray(a, float), (numT, denT, numC, denC))
    est = numT.sum() / denT.sum() - numC.sum() / denC.sum(); s = np.empty(B)
    for b in range(B):
        i, j = rng.integers(0, len(numT), len(numT)), rng.integers(0, len(numC), len(numC))
        s[b] = numT[i].sum() / denT[i].sum() - numC[j].sum() / denC[j].sum()
    return est, np.percentile(s, [2.5, 97.5])
grows = []
for label, num, den, scale in [("Night AOV (Rs, gross GMV per order)", "night_gmv", "n_night_orders", 1), ("Night on-time % (delivered <= promised)", "night_on_time", "n_night_orders", 100),
                               ("Night refund rate % (refunded GMV / GMV)", "night_refund_gmv", "night_gmv", 100)]:
    est, ci = ratio_boot(T[num], T[den], C[num], C[den])
    grows.append(dict(metric=label, free_delivery=scale * T[num].sum() / T[den].sum(), control=scale * C[num].sum() / C[den].sum(), diff=scale * est, ci_low=scale * ci[0], ci_high=scale * ci[1],
                      note="ratio of sums, customers resampled (orders are not independent); among customers who ordered, so descriptive"))
guard = save_csv(pd.DataFrame(grows), "experiment_guardrails.csv")

# ============================================================================ 8. financial impact: do incremental orders pay for the waived fee?
N_f, N_c = int(T.n_night_orders.sum()), int(C.n_night_orders.sum())
r_f, r_c = N_f / n1, N_c / n0
vm_f, vm_c = T.night_variable_margin.sum(), C.night_variable_margin.sum()
v_f, v_c = vm_f / N_f, vm_c / N_c                                   # variable margin per night order (free pays no fee)
w_vm = welch(T.night_variable_margin, C.night_variable_margin)
delta_total = w_vm["diff"] * n1                                      # ITT effect on night variable margin, free group, 8 weeks
volume_eff = n1 * (r_f - r_c) * v_c                                  # extra orders valued at the CONTROL margin per order
fee_eff = -WAIVER * N_f                                              # Rs25 not collected on every free-group night order
other_eff = n1 * r_f * (v_f - v_c) + WAIVER * N_f                    # everything else that differs in margin per order (mix)
assert abs((volume_eff + fee_eff + other_eff) - delta_total) < 1e-6, "financial decomposition does not add up"
be_lift = 100 * (v_c / v_f - 1)                                       # lift needed for extra orders to repay the waiver
max_waiver_at_observed_lift = v_c * (O.loc["night_orders", "lift_pct"] / 100) / (1 + O.loc["night_orders", "lift_pct"] / 100)
inc_orders = n1 * (r_f - r_c)
w_pr = welch(T.n_night_orders, C.n_night_orders)
tvm = welch(T.total_variable_margin, C.total_variable_margin)
b_vm = bci["night_variable_margin"][0]
fin = pd.DataFrame([
    ("Free-delivery customers (n)", n1, "observed"), ("Control customers (n)", n0, "observed"),
    ("Night orders, free delivery", N_f, "observed"), ("Night orders, control", N_c, "observed"),
    ("Night orders per assigned customer, free / control", f"{r_f:.4f} / {r_c:.4f}", "observed"),
    ("Incremental night orders in free group vs control rate (ITT)", inc_orders, "estimate (CI in experiment_outcomes.csv)"),
    ("  95% CI low", n1 * w_pr["ci_low"], "estimate"), ("  95% CI high", n1 * w_pr["ci_high"], "estimate"),
    ("Delivery fee waived per night order (Rs)", WAIVER, "observed: control Rs25, free Rs0, every night order"),
    ("Delivery fee NOT collected on free-group night orders (Rs, 8 weeks)", WAIVER * N_f, "observed x observed"),
    ("Night variable margin per night order, control (Rs)", v_c, "observed"), ("Night variable margin per night order, free (Rs)", v_f, "observed"),
    ("ITT effect on night variable margin, free group, 8 weeks (Rs)", delta_total, "estimate"),
    ("  95% CI low (Welch)", w_vm["ci_low"] * n1, "estimate"), ("  95% CI high (Welch)", w_vm["ci_high"] * n1, "estimate"),
    ("  95% CI low (bootstrap)", b_vm[0] * n1, "estimate"), ("  95% CI high (bootstrap)", b_vm[1] * n1, "estimate"),
    ("  p-value (Welch) / permutation", f"{w_vm['p']:.3g} / {perm['night_variable_margin']:.3g}", "test"),
    ("  per assigned customer (Rs)", w_vm["diff"], "estimate"),
    ("Decomposition: volume effect (extra orders x control margin per order)", volume_eff, "estimate"),
    ("Decomposition: fee waiver (-Rs25 x free night orders)", fee_eff, "observed"),
    ("Decomposition: other margin-per-order differences (mix)", other_eff, "estimate"),
    ("Break-even lift: extra orders needed for volume to repay the waiver (%)", be_lift, "arithmetic"),
    ("Observed lift (%)", O.loc["night_orders", "lift_pct"], "estimate"),
    ("Largest waiver per order that the observed lift would repay (Rs)", max_waiver_at_observed_lift, "PROJECTION: assumes the same lift at a smaller waiver"),
    ("Night + day variable margin effect per assigned customer (Rs)", tvm["diff"], "estimate (cannibalisation check)"),
    ("  95% CI", f"{tvm['ci_low']:.3f} to {tvm['ci_high']:.3f}", "estimate"),
    ("Scenario B: ITT effect on night variable margin (Rs, 8 weeks)", O.loc["night_variable_margin_B", "diff"] * n1, "estimate"),
    ("Scenario C: ITT effect on night variable margin (Rs, 8 weeks)", O.loc["night_variable_margin_C", "diff"] * n1, "estimate"),
], columns=["item", "value", "basis"])
fin["value"] = fin.value.astype(object)
financials = save_csv(fin, "experiment_financials.csv")
results["financial"] = dict(N_f=N_f, N_c=N_c, r_f=r_f, r_c=r_c, v_f=v_f, v_c=v_c, delta_total=delta_total, delta_ci_welch=[w_vm["ci_low"] * n1, w_vm["ci_high"] * n1],
                            delta_ci_boot=[b_vm[0] * n1, b_vm[1] * n1], delta_p=w_vm["p"], delta_p_perm=perm["night_variable_margin"], volume_effect=volume_eff, fee_effect=fee_eff,
                            other_effect=other_eff, waived_total=WAIVER * N_f, incremental_orders=inc_orders, breakeven_lift_pct=be_lift,
                            max_waiver_at_observed_lift=max_waiver_at_observed_lift, total_vm_effect_per_customer=tvm["diff"], total_vm_ci=[tvm["ci_low"], tvm["ci_high"]],
                            per_customer=w_vm["diff"], scenario_B=O.loc["night_variable_margin_B", "diff"] * n1, scenario_C=O.loc["night_variable_margin_C", "diff"] * n1)

# ---- weekly financial effect: does the waiver keep costing money after the lift fades?
wf = []
for w in EXP_WEEKS:
    wv = welch(T[f"night_vm_w{w}"], C[f"night_vm_w{w}"]); no = welch(T[f"night_w{w}"], C[f"night_w{w}"]); fw = int(T[f"night_w{w}"].sum())
    wf.append(dict(experiment_week=w, challenge_week=w + 8, free_night_orders=fw, incremental_night_orders=n1 * no["diff"], fee_waived_rs=WAIVER * fw,
                   itt_night_variable_margin_effect_rs=n1 * wv["diff"], ci_low=n1 * wv["ci_low"], ci_high=n1 * wv["ci_high"], p=wv["p"]))
wf = pd.DataFrame(wf); wf["cumulative_effect_rs"] = wf.itt_night_variable_margin_effect_rs.cumsum()
assert abs(wf.itt_night_variable_margin_effect_rs.sum() - delta_total) < 1e-6, "weekly effects must add to the total"
weekly_fin = save_csv(wf, "experiment_weekly_financials.csv")

# ---- whole-business scenarios (PROJECTION): the experiment covered EVERY customer, so each arm can be read as a policy
grid = pd.read_parquet(CLEAN / "store_night_costs.parquet")
FIXED_TOTAL = float(grid.fixed_cost.sum()); fixed_city = grid.groupby("city").fixed_cost.sum(); sn_city = grid.groupby("city").size()
def scenario(label, scope, mask, fixed, store_nights):
    g, gt, gc = cust[mask], cust[mask & (cust.treat == 1)], cust[mask & (cust.treat == 0)]
    rows_ = []
    for name, orders_pc, vm_pc, w_o, w_v in [("All customers on control terms (night fee Rs25)", gc.n_night_orders.mean(), gc.night_variable_margin.mean(), welch(gc.n_night_orders, gc.n_night_orders), welch(gc.night_variable_margin, gc.night_variable_margin)),
                                              ("All customers on free night delivery (fee Rs0)", gt.n_night_orders.mean(), gt.night_variable_margin.mean(), None, None),
                                              ("As observed (about half and half)", g.n_night_orders.mean(), g.night_variable_margin.mean(), None, None)]:
        arm = gc if name.startswith("All customers on control") else gt if "free" in name else g
        se = arm.night_variable_margin.std(ddof=1) / np.sqrt(len(arm)); N = len(g)
        vm_tot, orders_tot = vm_pc * N, orders_pc * N
        rows_.append(dict(scope=scope, scenario=name, customers=N, night_orders=orders_tot, orders_per_store_night=orders_tot / store_nights,
                          night_variable_margin=vm_tot, vm_ci_low=(vm_pc - 1.96 * se) * N, vm_ci_high=(vm_pc + 1.96 * se) * N,
                          variable_margin_per_order=vm_tot / orders_tot, fixed_cost=fixed, total_night_margin=vm_tot - fixed,
                          margin_ci_low=(vm_pc - 1.96 * se) * N - fixed, margin_ci_high=(vm_pc + 1.96 * se) * N - fixed,
                          break_even_orders_per_store_night=STORE_NIGHT_COST / (vm_tot / orders_tot),
                          volume_uplift_needed_pct=100 * (STORE_NIGHT_COST / (vm_tot / orders_tot) / (orders_tot / store_nights) - 1),
                          basis="PROJECTION: randomised arm applied to every customer in scope; no capacity change; fixed cost unchanged"))
    return rows_
scen_rows = scenario("all", "All cities", cust.treat >= 0, FIXED_TOTAL, len(grid))
for c_ in sorted(cust.city.unique()):
    scen_rows += scenario(c_, c_, cust.city == c_, float(fixed_city[c_]), int(sn_city[c_]))
scenarios = save_csv(pd.DataFrame(scen_rows), "experiment_scenarios.csv")
SC = scenarios[scenarios.scope == "All cities"].set_index("scenario")
results["scenarios_all_cities"] = {k: v for k, v in SC.to_dict("index").items()}
results["scenarios_by_city_control_terms"] = {r.scope: dict(total_night_margin=r.total_night_margin, ci=[r.margin_ci_low, r.margin_ci_high]) for r in scenarios[scenarios.scenario.str.contains("control terms") & (scenarios.scope != "All cities")].itertuples()}

OUT4.mkdir(parents=True, exist_ok=True)
(OUT4 / "experiment.json").write_text(json.dumps(to_py(results), indent=2, default=str))

# ============================================================================ 9. documentation
if REAL_RUN:
    P_ = O.loc["night_orders"]
    doc = f"""# Experiment analysis (generated by src/experiment_analysis.py)

Design: {n1:,} free_delivery and {n0:,} control customers (all assigned customers, zero-order customers included). Intention-to-treat. One number per customer; orders are never treated as independent. Night fee observed: control Rs25, free_delivery Rs0 on every night order; day fee Rs15 in both groups. Random seed {SEED}; {N_BOOT:,} bootstrap resamples; {N_PERM:,} permutations.

Plain-language method: (1) ITT = compare the groups as randomised, whether or not people used the offer. (2) Welch t-test = compares two averages without assuming equal spread; its CI is the range of differences consistent with the data. (3) Permutation test = shuffle the labels and see how often luck alone produces a gap this big. (4) Bootstrap = re-draw customers with replacement to see how much the answer wobbles. (5) Adjusted model = same comparison after accounting for pre-launch behaviour, because Stage 1 found a small imbalance. (6) Holm = a stricter p-value bar when many secondary outcomes are tested.

## 1. Randomisation and baseline balance
{md_table(baseline)}

The split is consistent with 50/50 (p = {srm.pvalue:.3f}). The share with any pre-launch order differs by {100 * tp['diff']:.2f} percentage points (Holm-adjusted p = {bal.holm_adjusted_p.iloc[0]:.3f}), so the groups are not perfectly balanced; see the adjusted results.

## 2. Primary result and secondary outcomes
{md_table(outcomes[['label','family','mean_free','mean_control','diff','ci_low','ci_high','p_welch','p_holm_secondary','lift_pct','lift_ci_low_pct','lift_ci_high_pct']])}

Bootstrap and permutation cross-checks for the primary outcome: bootstrap 95% CI of the difference {P_.boot_ci_low:.4f} to {P_.boot_ci_high:.4f}; bootstrap CI of the lift {P_.boot_lift_ci_low_pct:.2f}% to {P_.boot_lift_ci_high_pct:.2f}%; permutation p = {P_.p_permutation:.4g}.

## 3. Adjusted for baseline behaviour (covariates: any pre-launch order, pre-launch orders, orders in last 28 days, log pre-launch GMV, signup tenure, city; HC3 robust SE)
{md_table(adjusted)}

## 4. Conversion vs frequency
{md_table(dec)}

{md_table(dist)}

## 5. Weekly performance and fading
{md_table(weekly[['experiment_week','challenge_week','free_rate','control_rate','diff','ci_low','ci_high','p','lift_pct','conversion_free','conversion_control','free_night_orders','control_night_orders']])}

{md_table(fade_tbl)}

## 6. Heterogeneity (exploratory: many subgroups, interpret with care)
{md_table(subgroups[['dimension','level','n_free','n_control','free_rate','control_rate','diff','ci_low','ci_high','p','lift_pct','night_vm_diff_per_customer','heterogeneity_p_cochran_q']])}

## 7. Guardrails among night orders
{md_table(guard)}

## 8. Financial impact of the waived fee
{md_table(financials)}

### Weekly financial effect (night variable margin, free group, Rs)
{md_table(weekly_fin)}

## 9. Whole-business scenarios (PROJECTION: each randomised arm applied to every customer; the experiment covered all customers)
{md_table(scenarios[scenarios.scope == 'All cities'].drop(columns=['basis', 'scope']))}

By city, all customers on control terms vs free delivery:

{md_table(scenarios[scenarios.scope != 'All cities'][['scope', 'scenario', 'night_orders', 'orders_per_store_night', 'variable_margin_per_order', 'fixed_cost', 'total_night_margin', 'margin_ci_low', 'margin_ci_high']])}

## 10. Limitations and sources of bias
- One experiment, 8 weeks, a single contrast (fee Rs0 vs Rs25). It says nothing about other fee levels, longer horizons or customer habits after the offer ends.
- Baseline imbalance on prior activity (small, see section 1); the adjusted analysis is the check. Assignment mechanics beyond what the data show are unknown.
- Interference: customers share stores, riders and capacity; the free group could change on-time or availability for the control group (not measured).
- Outcomes use delivered orders; cancellations are checked separately (secondary table).
- Frequency per night buyer is conditional on ordering and is not a randomised comparison.
- Fixed store cost does not depend on the group, so the financial comparison uses variable margin (before fixed cost). Refund treatment is a stated scenario (A primary, B, C).
- Many outcomes and subgroups were examined; only the primary outcome is confirmatory, secondary p-values are Holm-adjusted, subgroup results are exploratory.
"""
    (DOCS / "12_experiment_analysis.md").write_text(doc)
print(f"night orders/customer free {r_f:.4f} control {r_c:.4f} lift {O.loc['night_orders','lift_pct']:.2f}% p={O.loc['night_orders','p_welch']:.2e} | fee waived Rs{WAIVER*N_f:,.0f} | night VM effect Rs{delta_total:,.0f} | outputs in {OUT4}")
