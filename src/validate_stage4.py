"""
validate_stage4.py -- independent checks of the Stage 4 results.

INDEPENDENCE
    Everything is recomputed from the RAW csv files with separate code: own timestamp conversion, own dedup, own
    refund linking, city from the store table, own customer-level arrays. Statistics use different implementations
    than src/stage4_lib.py: a hand-written Welch formula, statsmodels' HC3 for the adjusted model (the analysis uses
    a numpy version) and a hand-written cluster-robust regression for the weekly fading slope (the analysis uses
    statsmodels). Bootstrap and permutation results are random, so they are checked for CONSISTENCY with the
    analytic results (tolerances scale with the number of repeats), not for equality.

RUN      python src/validate_stage4.py        (after unit_economics.py and experiment_analysis.py)
OUTPUT   a "Stage 4" block in VALIDATION_LOG.md (real run only). Exit code 1 if any check fails.
"""
import json
import os
import re
import sys

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

from config import ROOT, RAW, CLEAN, LAUNCH, NIGHT_DATES, STORE_NIGHT_COST, GROSS_MARGIN_RATE, PACKAGING_COST
from stage4_lib import OUT4, REAL_RUN

checks = []
LOG = ROOT / "VALIDATION_LOG.md"; BEGIN, END = "<!-- STAGE4:BEGIN -->", "<!-- STAGE4:END -->"

def write_log():
    if not REAL_RUN:
        return
    rows = ["| # | area | check | result | detail |", "|---|---|---|---|---|"]
    rows += [f"| {i} | {a} | {n} | **{s}** | {d.replace('|', '/')} |" for i, (a, n, s, d) in enumerate(checks, 1)]
    block = f"{BEGIN}\n## Stage 4 validation (src/validate_stage4.py)\n\nChecks: {len(checks)}; passed: {sum(c[2] == 'PASS' for c in checks)}\n\n" + "\n".join(rows) + f"\n{END}"
    text = LOG.read_text()
    text = re.sub(re.escape(BEGIN) + ".*?" + re.escape(END), lambda m: block, text, flags=re.S) if BEGIN in text else text.rstrip() + "\n\n" + block + "\n"
    LOG.write_text(text)

def check(area, name, ok, detail=""):
    checks.append((area, name, "PASS" if bool(ok) else "FAIL", str(detail)))
    print(("PASS " if ok else "FAIL ") + f"[{area}] {name} {detail}")
    if not ok:
        write_log(); sys.exit(f"STAGE 4 VALIDATION FAILED: [{area}] {name} {detail}")

def close(a, b, tol=1e-6, rtol=1e-9): return bool(np.isclose(a, b, rtol=rtol, atol=tol))

# ============================================================================ independent reference from RAW
cost = json.loads((RAW / "cost_sheet.json").read_text())
FIX = cost["night_store_cost_per_store_per_night_inr"]; PACK = cost["packaging_cost_per_order"]; GM = cost["gross_margin_on_goods"]
o = pd.read_csv(RAW / "orders.csv", dtype=str, keep_default_na=False)
stores = pd.read_csv(RAW / "stores.csv", dtype=str).set_index("store_id")
asg = pd.read_csv(RAW / "experiment_assignment.csv", dtype=str)
cus = pd.read_csv(RAW / "customers.csv", dtype=str).set_index("customer_id")
rider = pd.read_csv(RAW / "cost_rider_by_hour.csv").set_index("hour").rider_cost_per_order
z = o.created_at.str.endswith("Z")
o["ist"] = pd.to_datetime(o.created_at.str.replace("T", " ").str.rstrip("Z")) + pd.to_timedelta(z.astype(int) * 330, unit="m")
d0 = o.sort_values("order_id", kind="stable").drop_duplicates("order_id")
d0 = d0[d0.is_test == "False"].copy()
for c in ["gmv", "discount", "delivery_fee", "promised_minutes"]: d0[c] = pd.to_numeric(d0[c])
d0["delivered_minutes"] = pd.to_numeric(d0.delivered_minutes.replace("", np.nan))
d0["city"] = d0.store_id.map(stores.city)
deliv = d0[d0.status == "DELIVERED"].copy()
ref_amt = d0[d0.status == "REFUNDED"].assign(orig=lambda x: x.order_id.str[:-2], amt=lambda x: -x.gmv).set_index("orig").amt
deliv["refund"] = deliv.order_id.map(ref_amt).fillna(0.0)
deliv["hour"] = deliv.ist.dt.hour
deliv["vm"] = GM * (deliv.gmv - deliv.discount) + deliv.delivery_fee - deliv.hour.map(rider) - PACK
deliv["night"] = deliv.hour < 4
since = deliv[deliv.ist >= LAUNCH].copy()
night, day = since[since.night], since[~since.night]
since["expw"] = (since.ist.dt.normalize() - pd.Timestamp("2026-08-03")).dt.days // 7 + 1 - 8
night = since[since.night]
n_night_stores = int((stores.night_enabled == "True").sum()); NS = n_night_stores * len(NIGHT_DATES)
FIXED = NS * FIX
city_stores = stores[stores.night_enabled == "True"].groupby("city").size()

# ============================================================================ unit economics
ue = json.loads((OUT4 / "unit_economics.json").read_text())
bu = pd.read_csv(OUT4 / "margin_buildup.csv").set_index("period")
check("unit economics", "margin build-up per period equals the independent raw-data calculation",
      all(close(bu.loc[p, "variable_margin_per_order"], df.vm.mean(), 1e-9) and int(bu.loc[p, "orders"]) == len(df) and close(bu.loc[p, "net_revenue_per_order"], (df.vm + df.hour.map(rider) + PACK).mean(), 1e-9)
          for p, df in [("Night", night), ("Day", day)]), f"night vm/order {night.vm.mean():.4f}, day {day.vm.mean():.4f}")
check("unit economics", "night contribution margin = variable margin - 896 store-nights x Rs2,300 (grid derived from stores.csv and the date range)",
      close(bu.loc["Night", "total_contribution_margin"], night.vm.sum() - FIXED) and close(bu.loc["Night", "fixed_store_cost"], FIXED) and ue["store_nights"] == NS,
      f"fixed Rs{FIXED:,.0f} over {NS}")
check("unit economics", "night and day margin per order match Stage 3 (cross-stage consistency)",
      all(close(bu.loc[p, "contribution_margin_per_order"], by, 1e-9) for p, by in [
          ("Night", next(r for r in json.loads((ROOT / 'outputs' / 'business_questions.json').read_text())['questions'] if r['question_no'] == 6)['results']['primary'][0]['margin_per_order']),
          ("Day", next(r for r in json.loads((ROOT / 'outputs' / 'business_questions.json').read_text())['questions'] if r['question_no'] == 6)['results']['primary'][1]['margin_per_order'])]), "")
gap = pd.read_csv(OUT4 / "night_vs_day_gap.csv")
check("unit economics", "gap table adds up: revenue gap + rider gap + fixed cost = contribution margin gap",
      close(gap.night_minus_day.iloc[2] + gap.night_minus_day.iloc[3] + gap.night_minus_day.iloc[4] + gap.night_minus_day.iloc[6], gap.night_minus_day.iloc[7], 1e-9), f"gap {gap.night_minus_day.iloc[7]:.2f}")
ce = pd.read_csv(OUT4 / "city_economics.csv")
ok = True
for c in city_stores.index:
    nc = night[night.city == c]; r = ce[(ce.city == c) & (ce.period == "Night")].iloc[0]
    ok &= int(r.orders) == len(nc) and close(r.total_contribution_margin, nc.vm.sum() - city_stores[c] * len(NIGHT_DATES) * FIX) and close(r.orders_per_store_night, len(nc) / (city_stores[c] * len(NIGHT_DATES)), 1e-9)
check("unit economics", "city night margins and orders per store-night equal the independent calculation; cities add up to the overall", ok and close(ce[ce.period == "Night"].total_contribution_margin.sum(), bu.loc["Night", "total_contribution_margin"]), "")
be = pd.read_csv(OUT4 / "break_even.csv")
ok = True
for scen, k in [("A", 0.0), ("B", GM), ("C", 1.0)]:
    for scope, df, fx, nstn in [("All cities", night, FIXED, NS)] + [(c, night[night.city == c], city_stores[c] * len(NIGHT_DATES) * FIX, city_stores[c] * len(NIGHT_DATES)) for c in city_stores.index]:
        vm_adj = (df.vm.sum() - k * df.refund.sum()) / len(df); r = be[(be.scope == scope) & be.refund_scenario.str.startswith(scen)].iloc[0]
        ok &= close(r.break_even_orders_per_store_night, FIX / vm_adj, 1e-9) and close(r.break_even_night_orders, fx / vm_adj, 1e-6)
check("unit economics", "break-even orders and orders per store-night (3 refund scenarios x 5 scopes) equal fixed / variable margin per order", ok, "")
a = be[(be.scope == "All cities") & be.refund_scenario.str.startswith("A")].iloc[0]
check("unit economics", "identity: at the break-even volume total margin is exactly zero", close(a.break_even_night_orders * a.variable_margin_per_order - FIXED, 0.0, 1e-6), f"{a.break_even_night_orders:,.1f} orders")
sn = night.groupby(["store_id", night.ist.dt.normalize()]).agg(n=("vm", "size"), vm=("vm", "sum")).reset_index()
profitable = int((sn.vm > FIX).sum()); sp = pd.read_csv(OUT4 / "store_night_profitability.csv")
check("unit economics", "store-night profitability: count of profitable store-nights, total orders and store-night rows equal the independent calculation",
      len(sp) == NS and int(sp.store_night_profitable.sum()) == profitable == ue["profitable_store_nights"] and int(sp.night_orders.sum()) == len(night), f"{profitable} of {NS}")
st = pd.read_csv(OUT4 / "store_economics.csv").set_index("store_id")
ref_store = night.groupby("store_id").vm.sum() - len(NIGHT_DATES) * FIX
check("unit economics", "store-level total margins equal the independent calculation (16 stores)", np.allclose(st.total_contribution_margin.sort_index().values, ref_store.sort_index().values, atol=1e-6), "")
wk = pd.read_csv(OUT4 / "weekly_night_economics.csv")
rw = night.assign(w=night.expw + 8).groupby("w").agg(n=("vm", "size"), vm=("vm", "sum"))
check("unit economics", "weekly night orders and variable margin equal the independent calculation and add up to the totals",
      np.allclose(wk.night_orders.values, rw.n.values) and np.allclose(wk.variable_margin.values, rw.vm.values, atol=1e-6) and int(wk.night_orders.sum()) == len(night), "")
rs = pd.read_csv(OUT4 / "refund_scenarios.csv")
ok = all(close(rs[(rs.scope == "Night") & rs.refund_scenario.str.startswith(s)].margin_per_order.iloc[0], (night.vm.sum() - k * night.refund.sum() - FIXED) / len(night), 1e-9) for s, k in [("A", 0), ("B", GM), ("C", 1.0)])
check("unit economics", "refund scenarios A/B/C night margin per order equal the independent calculation; A equals the primary", ok and close(rs[(rs.scope == "Night") & rs.refund_scenario.str.startswith("A")].margin_per_order.iloc[0], bu.loc["Night", "contribution_margin_per_order"]), "")
cl = pd.read_csv(OUT4 / "city_closure_projection.csv"); ok = True
for c in city_stores.index:
    nc = night[night.city == c]; dayvm = day[day.city == c].vm.mean()
    for s in [0.0, 0.25, 0.5]:
        ok &= close(cl[(cl.city == c) & (cl.share_of_night_orders_that_move_to_day == s)].margin_change_if_night_closed.iloc[0], city_stores[c] * len(NIGHT_DATES) * FIX - nc.vm.sum() + s * len(nc) * dayvm, 1e-6)
check("unit economics", "city closure projection (3 substitution shares x 4 cities) equals the arithmetic from observed inputs", ok, "")

# ============================================================================ experiment: customer-level reference
ex = json.loads((OUT4 / "experiment.json").read_text())
cid = asg.customer_id.tolist(); grp = asg.set_index("customer_id").experiment_group
tr = (grp.loc[cid] == "free_delivery").to_numpy()
def per_cust(df, col, how="sum"):
    return (df.groupby("customer_id")[col].sum() if how == "sum" else df.groupby("customer_id")[col].size()).reindex(cid).fillna(0).to_numpy(float)
y_night = per_cust(night, "vm", "count"); y_vm = per_cust(night, "vm"); y_day = per_cust(day, "vm", "count"); y_dayvm = per_cust(day, "vm")
y_conv = (y_night > 0).astype(float); y_all = y_night + y_day; y_refund = per_cust(night, "refund")
wk_mat = np.column_stack([night[night.expw == w].groupby("customer_id").size().reindex(cid).fillna(0).to_numpy(float) for w in range(1, 9)])
wkvm_mat = np.column_stack([night[night.expw == w].groupby("customer_id").vm.sum().reindex(cid).fillna(0).to_numpy(float) for w in range(1, 9)])

def welch_manual(x, y):
    n1, n0 = len(x), len(y); v1, v0 = x.var(ddof=1) / n1, y.var(ddof=1) / n0
    se = (v1 + v0) ** 0.5; df = (v1 + v0) ** 2 / (v1 ** 2 / (n1 - 1) + v0 ** 2 / (n0 - 1)); t = (x.mean() - y.mean()) / se
    h = stats.t.ppf(0.975, df) * se
    return x.mean() - y.mean(), x.mean() - y.mean() - h, x.mean() - y.mean() + h, 2 * stats.t.sf(abs(t), df)

check("experiment", "all assigned customers kept; group sizes equal the assignment file; zero-night-order customers are in the denominator",
      ex["n_assigned"] == len(asg) == len(cid) and ex["n_free_delivery"] == int(tr.sum()) and ex["n_control"] == int((~tr).sum()) and (y_night == 0).sum() > 0, f"{len(asg):,}; {(y_night == 0).sum():,} with no night order")
out = pd.read_csv(OUT4 / "experiment_outcomes.csv").set_index("outcome")
dif, lo, hi, p = welch_manual(y_night[tr], y_night[~tr])
r_ = out.loc["night_orders"]
check("experiment", "PRIMARY: night orders per assigned customer, difference, 95% CI and p equal the hand-written Welch calculation",
      close(r_["mean_free"], y_night[tr].mean(), 1e-12) and close(r_["mean_control"], y_night[~tr].mean(), 1e-12) and close(r_["diff"], dif, 1e-12) and close(r_["ci_low"], lo, 1e-10) and close(r_["ci_high"], hi, 1e-10) and close(r_["p_welch"], p, 1e-12, 1e-6),
      f"{y_night[tr].mean():.4f} vs {y_night[~tr].mean():.4f}, diff {dif:.4f} [{lo:.4f}, {hi:.4f}]")
rel = 100 * (y_night[tr].mean() / y_night[~tr].mean() - 1)
se_log = np.sqrt(y_night[tr].var(ddof=1) / (tr.sum() * y_night[tr].mean() ** 2) + y_night[~tr].var(ddof=1) / ((~tr).sum() * y_night[~tr].mean() ** 2))
check("experiment", "relative lift and its log-ratio CI equal the independent calculation; lift is (free/control - 1) x 100 and matches Stage 3 Q12",
      close(r_["lift_pct"], rel, 1e-9) and close(r_["lift_ci_low_pct"], 100 * (np.exp(np.log(1 + rel / 100) - 1.96 * se_log) - 1), 1e-8)
      and close(r_["lift_pct"], next(q for q in json.loads((ROOT / 'outputs' / 'business_questions.json').read_text())['questions'] if q['question_no'] == 12)['results']['primary'][0]['lift_pct'], 1e-9), f"{rel:.2f}%")
# bootstrap and permutation consistency
nb, npm = ex["n_boot"], ex["n_perm"]; width = hi - lo; tol_w = (0.12 if nb >= 3000 else 0.5) * width
check("experiment", "bootstrap CI (customers resampled) is consistent with the analytic CI", abs(r_["boot_ci_low"] - lo) < tol_w and abs(r_["boot_ci_high"] - hi) < tol_w, f"{nb} resamples: [{r_['boot_ci_low']:.4f}, {r_['boot_ci_high']:.4f}] vs [{lo:.4f}, {hi:.4f}]")
perm_ok = (r_["p_permutation"] < 10.0 / (npm + 1) * 20) if p < 1e-3 else abs(r_["p_permutation"] - p) < 4 * np.sqrt(p * (1 - p) / npm) + 0.01
check("experiment", "permutation p-value is consistent with the Welch p-value", perm_ok, f"permutation {r_['p_permutation']:.3g} vs Welch {p:.3g} ({npm} shuffles)")
x1, x0 = int(y_conv[tr].sum()), int(y_conv[~tr].sum()); pp = (x1 + x0) / len(cid); zst = (x1 / tr.sum() - x0 / (~tr).sum()) / np.sqrt(pp * (1 - pp) * (1 / tr.sum() + 1 / (~tr).sum()))
rc = out.loc["conversion"]
check("experiment", "conversion (share with a night order): proportions, difference and z-test p equal the independent calculation",
      close(rc["mean_free"], x1 / tr.sum(), 1e-12) and close(rc["mean_control"], x0 / (~tr).sum(), 1e-12) and close(rc["p_welch"], 2 * stats.norm.sf(abs(zst)), 1e-12, 1e-6), f"{x1 / tr.sum():.4f} vs {x0 / (~tr).sum():.4f}")
for key, arr, nm in [("day_orders", y_day, "day orders"), ("all_orders", y_all, "all orders"), ("night_variable_margin", y_vm, "night variable margin"),
                     ("total_variable_margin", y_vm + y_dayvm, "night+day variable margin"), ("night_variable_margin_B", y_vm - GM * y_refund, "night margin scenario B"),
                     ("night_variable_margin_C", y_vm - y_refund, "night margin scenario C")]:
    dd, l_, h_, pv = welch_manual(arr[tr], arr[~tr]); rr = out.loc[key]
    check("experiment", f"{nm}: difference, CI and p equal the hand-written Welch calculation", close(rr["diff"], dd, 1e-9) and close(rr["ci_low"], l_, 1e-8) and close(rr["ci_high"], h_, 1e-8) and close(rr["p_welch"], pv, 1e-12, 1e-6), f"diff {dd:.4f}")
canc = d0[(d0.status == "CANCELLED") & (d0.ist >= LAUNCH) & (d0.ist.dt.hour < 4)]
y_canc = canc.groupby("customer_id").size().reindex(cid).fillna(0).to_numpy(float); dd, l_, h_, pv = welch_manual(y_canc[tr], y_canc[~tr]); rr = out.loc["cancelled_night_orders"]
check("experiment", "cancelled night orders per assigned customer (guardrail) equal the independent calculation from the raw file", close(rr["diff"], dd, 1e-10) and close(rr["p_welch"], pv, 1e-12, 1e-6) and close(rr["mean_free"], y_canc[tr].mean(), 1e-12), f"{y_canc[tr].mean():.4f} vs {y_canc[~tr].mean():.4f}")
# Holm
sec = out[out.family == "secondary"]
m = len(sec); order = np.argsort(sec.p_welch.values); adj = np.empty(m); run = 0
for rank, i in enumerate(order): run = max(run, min(1, (m - rank) * sec.p_welch.values[i])); adj[i] = run
check("experiment", "Holm-adjusted p-values for the secondary family equal an independent Holm implementation", np.allclose(sec.p_holm_secondary.values, adj), f"{m} secondary outcomes")
# adjusted model via statsmodels HC3 (different implementation than the numpy one used in the analysis)
pre = deliv[deliv.ist < LAUNCH]
cv = pd.DataFrame(index=cid)
cv["any_pre"] = (pre.groupby("customer_id").size().reindex(cid).fillna(0) > 0).astype(float)
cv["pre_orders"] = pre.groupby("customer_id").size().reindex(cid).fillna(0)
cv["pre28"] = pre[pre.ist >= LAUNCH - pd.Timedelta(days=28)].groupby("customer_id").size().reindex(cid).fillna(0)
cv["lgmv"] = np.log1p(pre.groupby("customer_id").gmv.sum().reindex(cid).fillna(0))
cv["tenure"] = (LAUNCH - pd.to_datetime(cus.signup_date.reindex(cid))).dt.days.to_numpy()
cd = pd.get_dummies(cus.city.reindex(cid), drop_first=True).astype(float)
Xs = sm.add_constant(pd.concat([pd.Series(tr.astype(float), index=cid, name="T"), cv - cv.mean(), cd - cd.mean()], axis=1))
ad = pd.read_csv(OUT4 / "experiment_adjusted.csv").set_index("outcome")
ok = True
for key, arr in [("night_orders", y_night), ("conversion", y_conv), ("night_variable_margin", y_vm), ("all_orders", y_all), ("total_variable_margin", y_vm + y_dayvm)]:
    f = sm.OLS(arr, Xs.to_numpy()).fit(cov_type="HC3"); ok &= close(ad.loc[key, "adjusted_diff"], f.params[1], 1e-8) and close(ad.loc[key, "adjusted_se_hc3"], f.bse[1], 1e-8)
check("experiment", "adjusted effects and HC3 standard errors equal statsmodels' HC3 (independent implementation), 5 outcomes", ok, "")
check("experiment", "the baseline imbalance does not drive the primary result (adjusted and unadjusted differ by < 5%)", abs(ad.loc["night_orders", "adjusted_diff"] / out.loc["night_orders", "diff"] - 1) < 0.05, f"{100 * (ad.loc['night_orders', 'adjusted_diff'] / out.loc['night_orders', 'diff'] - 1):+.2f}%")
bb = pd.read_csv(OUT4 / "experiment_baseline_balance.csv")
anyp = (cv.any_pre.to_numpy() == 1)
xa1, xa0 = int(anyp[tr].sum()), int(anyp[~tr].sum()); ppb = (xa1 + xa0) / len(cid)
zb = (xa1 / tr.sum() - xa0 / (~tr).sum()) / np.sqrt(ppb * (1 - ppb) * (1 / tr.sum() + 1 / (~tr).sum()))
check("experiment", "baseline imbalance (share with a pre-launch order): proportions and two-proportion p equal the independent calculation; sample-ratio test",
      close(bb.iloc[0].free_delivery, xa1 / tr.sum(), 1e-12) and close(bb.iloc[0].p, 2 * stats.norm.sf(abs(zb)), 1e-12, 1e-6)
      and close(ex["srm_p"], stats.chisquare([tr.sum(), (~tr).sum()]).pvalue, 1e-12), f"{100 * (xa1 / tr.sum() - xa0 / (~tr).sum()):.2f} pp")
# decomposition
dc = pd.read_csv(OUT4 / "experiment_decomposition.csv")
buy = y_night > 0
check("experiment", "conversion x frequency decomposition: night orders per buyer and the log-lift shares add up to 100%",
      close(dc.iloc[1].free_delivery, y_night[tr & buy].mean(), 1e-12) and close(dc.iloc[1].control, y_night[~tr & buy].mean(), 1e-12) and close(dc.share_of_total_log_lift_pct.iloc[0] + dc.share_of_total_log_lift_pct.iloc[1], 100.0, 1e-9), "")
# weekly
wkx = pd.read_csv(OUT4 / "experiment_weekly.csv"); ok = True
for w in range(8):
    dd, l_, h_, pv = welch_manual(wk_mat[tr, w], wk_mat[~tr, w]); r = wkx.iloc[w]
    ok &= close(r["diff"], dd, 1e-10) and close(r.ci_low, l_, 1e-9) and close(r.p, pv, 1e-12, 1e-6) and int(r.free_night_orders) == int(wk_mat[tr, w].sum()) and int(r.control_night_orders) == int(wk_mat[~tr, w].sum())
check("experiment", "weekly effects (8 weeks): rates, differences, CIs, p-values and order counts equal the independent calculation", ok and int(wkx.free_night_orders.sum() + wkx.control_night_orders.sum()) == len(night), "")
h1, h2 = wk_mat[:, :4].sum(axis=1), wk_mat[:, 4:].sum(axis=1); zz = h2 - h1
fd, fl, fh, fp = welch_manual(zz[tr], zz[~tr]); ft = pd.read_csv(OUT4 / "experiment_fade_tests.csv")
e1 = welch_manual(h1[tr], h1[~tr]); e2 = welch_manual(h2[tr], h2[~tr])
check("experiment", "fading test: first-half effect, second-half effect and their change (customer-level Welch) equal the independent calculation; the change equals e2 - e1",
      close(ft.iloc[0].estimate, e1[0], 1e-10) and close(ft.iloc[1].estimate, e2[0], 1e-10) and close(ft.iloc[2].estimate, fd, 1e-10) and close(ft.iloc[2].estimate, e2[0] - e1[0], 1e-10) and close(ft.iloc[2].p, fp, 1e-12, 1e-6), f"change {fd:.4f} [{fl:.4f}, {fh:.4f}]")
# hand-written cluster-robust regression for the slope
Nn = len(cid); w_c = np.tile(np.arange(1, 9) - 4.5, Nn); T_l = np.repeat(tr.astype(float), 8); y_l = wk_mat.ravel()
Xl = np.column_stack([np.ones(Nn * 8), T_l, w_c, T_l * w_c]); XtXi = np.linalg.inv(Xl.T @ Xl); b = XtXi @ Xl.T @ y_l; e = y_l - Xl @ b
sc = (Xl * e[:, None]).reshape(Nn, 8, 4).sum(axis=1); meat = sc.T @ sc; G, Nr, K = Nn, Nn * 8, 4
cov = XtXi @ meat @ XtXi * (G / (G - 1)) * ((Nr - 1) / (Nr - K)); se_s = np.sqrt(np.diag(cov))[3]
check("experiment", "fading slope (treatment x week) and its cluster-robust SE equal a hand-written cluster-robust regression",
      close(ft.iloc[4].estimate, b[3], 1e-9) and close(ex["fade"]["slope"], b[3], 1e-9) and close((ft.iloc[4].ci_high - ft.iloc[4].ci_low) / (2 * 1.959963984540054), se_s, 1e-8), f"slope {b[3]:.5f}/week, SE {se_s:.5f}")
# subgroups
sg = pd.read_csv(OUT4 / "experiment_subgroups.csv"); ok = True
cty = cus.city.reindex(cid).to_numpy()
for r in sg[sg.dimension == "city"].itertuples():
    mk = cty == r.level; dd, l_, h_, pv = welch_manual(y_night[mk & tr], y_night[mk & ~tr]); ok &= close(r.diff, dd, 1e-10) and close(r.p, pv, 1e-12, 1e-6) and r.n_free == int((mk & tr).sum())
for r in sg[sg.dimension == "any pre-launch order"].itertuples():
    mk = anyp == bool(int(r.level)); dd, l_, h_, pv = welch_manual(y_night[mk & tr], y_night[mk & ~tr]); ok &= close(r.diff, dd, 1e-10) and r.n_free + r.n_control == int(mk.sum())
check("experiment", "subgroup effects (4 cities, 2 pre-launch activity groups) equal the independent calculation and each dimension partitions all customers", ok and int(sg[sg.dimension == "city"].n_free.sum() + sg[sg.dimension == "city"].n_control.sum()) == len(cid), "")
# guardrails
gd = pd.read_csv(OUT4 / "experiment_guardrails.csv")
night_i = night.assign(tr=night.customer_id.map(grp) == "free_delivery", ontime=(night.delivered_minutes <= night.promised_minutes).astype(int))
aov_f, aov_c = night_i[night_i.tr].gmv.mean(), night_i[~night_i.tr].gmv.mean()
ot_f, ot_c = 100 * night_i[night_i.tr].ontime.mean(), 100 * night_i[~night_i.tr].ontime.mean()
rf_f, rf_c = 100 * night_i[night_i.tr].refund.sum() / night_i[night_i.tr].gmv.sum(), 100 * night_i[~night_i.tr].refund.sum() / night_i[~night_i.tr].gmv.sum()
check("experiment", "guardrails (night AOV, on-time %, refund rate) by group equal the independent calculation and the CIs bracket the estimate",
      close(gd.iloc[0].free_delivery, aov_f, 1e-9) and close(gd.iloc[0].control, aov_c, 1e-9) and close(gd.iloc[1].free_delivery, ot_f, 1e-9) and close(gd.iloc[1].control, ot_c, 1e-9)
      and close(gd.iloc[2].free_delivery, rf_f, 1e-9) and close(gd.iloc[2].control, rf_c, 1e-9) and ((gd.ci_low <= gd["diff"]) & (gd["diff"] <= gd.ci_high)).all(), "")
# fees and financials
fees = night.assign(tr=night.customer_id.map(grp) == "free_delivery").groupby("tr").delivery_fee.unique().apply(sorted)
check("financial", "observed night fees: control pays exactly Rs25 and free_delivery exactly Rs0 on every night order (the Rs25 waiver is observed, not assumed)", fees[False] == [25.0] and fees[True] == [0.0] and ex["fee_waived_per_night_order"] == 25.0, "")
F = ex["financial"]; Nf, Nc = int(y_night[tr].sum()), int(y_night[~tr].sum())
check("financial", "waived fee = Rs25 x free-group night orders; incremental orders = n_free x (rate_free - rate_control)",
      F["N_f"] == Nf and F["N_c"] == Nc and close(F["waived_total"], 25.0 * Nf) and close(F["incremental_orders"], tr.sum() * (Nf / tr.sum() - Nc / (~tr).sum()), 1e-8), f"Rs{25.0 * Nf:,.0f}; {F['incremental_orders']:,.0f} extra orders")
dvm = tr.sum() * (y_vm[tr].mean() - y_vm[~tr].mean())
check("financial", "ITT effect on night variable margin (Rs, 8 weeks) equals n_free x difference in customer means; Welch CI equals the hand-written one",
      close(F["delta_total"], dvm, 1e-6) and close(F["delta_ci_welch"][0], tr.sum() * welch_manual(y_vm[tr], y_vm[~tr])[1], 1e-5), f"Rs{dvm:,.0f}")
vc, vf = y_vm[~tr].sum() / Nc, y_vm[tr].sum() / Nf
vol = tr.sum() * (Nf / tr.sum() - Nc / (~tr).sum()) * vc; fee = -25.0 * Nf; oth = tr.sum() * (Nf / tr.sum()) * (vf - vc) + 25.0 * Nf
check("financial", "three-part decomposition (volume + fee waiver + mix) is recomputed independently and adds up to the total effect",
      close(F["volume_effect"], vol, 1e-6) and close(F["fee_effect"], fee, 1e-6) and close(F["other_effect"], oth, 1e-6) and close(vol + fee + oth, dvm, 1e-5), f"{vol:,.0f} {fee:,.0f} {oth:,.0f}")
check("financial", "break-even lift = control margin per order / free margin per order - 1; at that lift the effect is zero",
      close(F["breakeven_lift_pct"], 100 * (vc / vf - 1), 1e-8) and close((1 + F["breakeven_lift_pct"] / 100) * (Nc / (~tr).sum()) * vf, (Nc / (~tr).sum()) * vc, 1e-8), f"{F['breakeven_lift_pct']:.1f}%")
wf = pd.read_csv(OUT4 / "experiment_weekly_financials.csv")
ok = all(close(wf.itt_night_variable_margin_effect_rs.iloc[w], tr.sum() * (wkvm_mat[tr, w].mean() - wkvm_mat[~tr, w].mean()), 1e-6) and close(wf.fee_waived_rs.iloc[w], 25.0 * wk_mat[tr, w].sum()) for w in range(8))
check("financial", "weekly financial effect equals the independent calculation and the 8 weeks add up to the total", ok and close(wf.itt_night_variable_margin_effect_rs.sum(), dvm, 1e-5), "")
sc = pd.read_csv(OUT4 / "experiment_scenarios.csv"); s0 = sc[sc.scope == "All cities"].set_index("scenario")
N_all = len(cid); ctl_vm = y_vm[~tr].mean() * N_all; frv_vm = y_vm[tr].mean() * N_all
check("financial", "whole-business scenarios: all-control and all-free night margin equal arm mean x all customers - fixed cost; 'as observed' equals the observed night margin",
      close(s0.loc["All customers on control terms (night fee Rs25)", "total_night_margin"], ctl_vm - FIXED, 1e-5) and close(s0.loc["All customers on free night delivery (fee Rs0)", "total_night_margin"], frv_vm - FIXED, 1e-5)
      and close(s0.loc["As observed (about half and half)", "total_night_margin"], night.vm.sum() - FIXED, 1e-5), f"control {ctl_vm - FIXED:,.0f}; free {frv_vm - FIXED:,.0f}")
check("financial", "scenario identity: all-control margin minus observed margin equals minus the free-group ITT effect on night variable margin", close(s0.loc["All customers on control terms (night fee Rs25)", "total_night_margin"] - s0.loc["As observed (about half and half)", "total_night_margin"], -dvm, 1e-5), f"Rs{-dvm:,.0f}")
check("reproducibility", "random seed, bootstrap and permutation counts recorded; outputs exist for the dashboard (CSV + JSON)", ex["seed"] == 20260928 and all((OUT4 / f).exists() for f in ["experiment_outcomes.csv", "experiment_weekly.csv", "experiment_financials.csv", "margin_buildup.csv", "break_even.csv", "store_economics.csv", "unit_economics.json", "experiment.json"]), f"{nb} bootstrap / {npm} permutations")
write_log()
print(f"\nALL {len(checks)} STAGE 4 CHECKS PASSED")
