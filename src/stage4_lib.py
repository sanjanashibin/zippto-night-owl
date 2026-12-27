"""
stage4_lib.py -- shared helpers for Stage 4 (unit economics + experiment analysis).

CONTENTS
    settings      output folder, random seed, number of bootstrap / permutation repeats
    welch()       difference in means with a Welch 95% confidence interval and p-value
    ratio_ci()    relative lift (mean_treat / mean_control - 1) with a log-ratio 95% confidence interval
    two_prop()    difference in proportions (Newcombe-Wilson CI), z-test, relative risk (Katz CI)
    bootstrap()   customer-level bootstrap (resample CUSTOMERS, never single orders)
    permutation_p() randomisation test: shuffle the group labels and see how unusual the real gap is
    ols_hc3()     linear regression with heteroskedasticity-robust (HC3) standard errors, written with numpy
    load_customers() the customer-level analysis table: ALL 42,000 assigned customers, zeros included

WHY CUSTOMER LEVEL?
    The experiment randomised customers. One customer's orders are not independent of each other (a heavy
    night user places many), so treating 30,000 orders as 30,000 independent observations would make us far too
    confident. Every test below uses ONE number per customer (or resamples whole customers).
"""
import os
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats

from config import ROOT, CLEAN, LAUNCH

# ---------------------------------------------------------------- settings
OUT4 = Path(os.environ.get("ZIPPTO_STAGE4_OUT", ROOT / "outputs" / "stage4"))
REAL_RUN = "ZIPPTO_STAGE4_OUT" not in os.environ          # only a real run may write into docs/
FAST = os.environ.get("ZIPPTO_FAST") == "1"                # used only by the mutation tests
SEED = 20260928
N_BOOT = 300 if FAST else 5000
N_PERM = 500 if FAST else 20000
EXP_WEEKS = list(range(1, 9))                              # experiment week 1 = challenge week 9 (launch week)
CHALLENGE_WEEK_OFFSET = 8                                  # challenge week = experiment week + 8


# ---------------------------------------------------------------- basic statistics
def welch(x, y):
    """Treatment (x) minus control (y): difference in means, Welch 95% CI, t, df, two-sided p.
    Welch = does not assume equal variances. Inputs: one value per customer."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    n1, n0, m1, m0 = len(x), len(y), x.mean(), y.mean()
    v1, v0 = x.var(ddof=1), y.var(ddof=1)
    se = np.sqrt(v1 / n1 + v0 / n0)
    if se == 0:
        return dict(n_treat=n1, n_control=n0, mean_treat=m1, mean_control=m0, diff=m1 - m0, se=0.0,
                    ci_low=m1 - m0, ci_high=m1 - m0, t=np.nan, df=np.nan, p=1.0 if m1 == m0 else 0.0)
    df = (v1 / n1 + v0 / n0) ** 2 / ((v1 / n1) ** 2 / (n1 - 1) + (v0 / n0) ** 2 / (n0 - 1))
    t = (m1 - m0) / se
    crit = stats.t.ppf(0.975, df)
    return dict(n_treat=n1, n_control=n0, mean_treat=m1, mean_control=m0, diff=m1 - m0, se=se,
                ci_low=m1 - m0 - crit * se, ci_high=m1 - m0 + crit * se, t=t, df=df, p=2 * stats.t.sf(abs(t), df))


def ratio_ci(x, y):
    """Relative lift = mean(x)/mean(y) - 1 with a 95% CI from the delta method on log(mean ratio).
    var(log(m1/m0)) ~ v1/(n1*m1^2) + v0/(n0*m0^2). Returns lift in PERCENT."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    m1, m0 = x.mean(), y.mean()
    if m1 <= 0 or m0 <= 0:
        return dict(lift_pct=np.nan, lift_ci_low_pct=np.nan, lift_ci_high_pct=np.nan)
    se = np.sqrt(x.var(ddof=1) / (len(x) * m1 ** 2) + y.var(ddof=1) / (len(y) * m0 ** 2))
    lr = np.log(m1 / m0)
    return dict(lift_pct=100 * (m1 / m0 - 1), lift_ci_low_pct=100 * (np.exp(lr - 1.96 * se) - 1),
                lift_ci_high_pct=100 * (np.exp(lr + 1.96 * se) - 1))


def wilson(x, n, z=1.96):
    p = x / n; den = 1 + z ** 2 / n
    ctr = (p + z ** 2 / (2 * n)) / den; half = z * np.sqrt(p * (1 - p) / n + z ** 2 / (4 * n ** 2)) / den
    return ctr - half, ctr + half


def two_prop(x1, n1, x0, n0):
    """Share of customers with an outcome: treatment x1/n1 vs control x0/n0.
    Newcombe-Wilson CI for the difference, pooled z-test, relative risk with Katz log CI."""
    p1, p0 = x1 / n1, x0 / n0
    pp = (x1 + x0) / (n1 + n0)
    z = (p1 - p0) / np.sqrt(pp * (1 - pp) * (1 / n1 + 1 / n0))
    l1, u1 = wilson(x1, n1); l0, u0 = wilson(x0, n0)
    d = p1 - p0
    lo = d - np.sqrt((p1 - l1) ** 2 + (u0 - p0) ** 2); hi = d + np.sqrt((u1 - p1) ** 2 + (p0 - l0) ** 2)
    rr = p1 / p0; se_log = np.sqrt(1 / x1 - 1 / n1 + 1 / x0 - 1 / n0)
    return dict(p_treat=p1, p_control=p0, diff=d, ci_low=lo, ci_high=hi, z=z, p=2 * stats.norm.sf(abs(z)),
                rel_risk=rr, lift_pct=100 * (rr - 1), lift_ci_low_pct=100 * (rr * np.exp(-1.96 * se_log) - 1),
                lift_ci_high_pct=100 * (rr * np.exp(1.96 * se_log) - 1))


def bootstrap(Y1, Y0, B=None, seed=SEED):
    """Customer-level percentile bootstrap. Y1/Y0: arrays (customers x outcomes) for treatment / control.
    Each repeat resamples CUSTOMERS with replacement inside each group and recomputes mean differences and lifts.
    Returns dict with 'diff' and 'lift_pct' arrays of shape (B, outcomes)."""
    B = B or N_BOOT
    rng = np.random.default_rng(seed)
    Y1, Y0 = np.atleast_2d(np.asarray(Y1, float).T).T, np.atleast_2d(np.asarray(Y0, float).T).T
    n1, n0 = len(Y1), len(Y0)
    diffs, lifts = np.empty((B, Y1.shape[1])), np.empty((B, Y1.shape[1]))
    for b in range(B):
        a = Y1[rng.integers(0, n1, n1)].mean(axis=0); c = Y0[rng.integers(0, n0, n0)].mean(axis=0)
        with np.errstate(divide="ignore", invalid="ignore"):          # lift is only meaningful for positive-mean outcomes
            diffs[b], lifts[b] = a - c, 100 * (a / c - 1)
    return dict(diff=diffs, lift_pct=lifts)


def pct_ci(samples):
    return np.percentile(samples, [2.5, 97.5], axis=0)


def permutation_p(y_treat, y_control, B=None, seed=SEED + 1):
    """Randomisation test for the difference in means. If free delivery did nothing, the group labels are arbitrary:
    shuffle them B times and count how often a gap at least as large as the real one appears by luck."""
    B = B or N_PERM
    rng = np.random.default_rng(seed)
    y = np.concatenate([np.asarray(y_treat, float), np.asarray(y_control, float)])
    n1 = len(y_treat); obs = abs(np.mean(y[:n1]) - np.mean(y[n1:]))
    hits = 0
    for _ in range(B):
        perm = rng.permutation(len(y))
        hits += abs(y[perm[:n1]].mean() - y[perm[n1:]].mean()) >= obs - 1e-12
    return (hits + 1) / (B + 1)


def ols_hc3(X, y):
    """OLS with HC3 robust standard errors (written out so it can be explained):
         beta = (X'X)^-1 X'y ;  leverage h_i = x_i (X'X)^-1 x_i' ;
         Var(beta) = (X'X)^-1 [ X' diag( e_i^2 / (1-h_i)^2 ) X ] (X'X)^-1      (HC3)
    Returns beta, standard errors."""
    X, y = np.asarray(X, float), np.asarray(y, float)
    XtX_inv = np.linalg.inv(X.T @ X)
    beta = XtX_inv @ X.T @ y
    e = y - X @ beta
    h = np.einsum("ij,jk,ik->i", X, XtX_inv, X)
    meat = (X.T * (e / (1 - h)) ** 2) @ X            # X' diag(e^2/(1-h)^2) X
    cov = XtX_inv @ meat @ XtX_inv
    return beta, np.sqrt(np.diag(cov))


def holm(pvals):
    """Holm step-down adjustment for a family of p-values (returns adjusted p in the original order)."""
    p = np.asarray(pvals, float); order = np.argsort(p); m = len(p); adj = np.empty(m); run = 0.0
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (m - rank) * p[i])); adj[i] = run
    return adj


# ---------------------------------------------------------------- customer-level analysis table
def load_customers():
    """One row per ASSIGNED customer (42,000), zero-order customers kept with zeros.
    Night order outcomes since launch are rebuilt from delivered_orders and must agree with the Stage 2 table."""
    exp = pd.read_parquet(CLEAN / "experiment_customers.parquet")
    delivered = pd.read_parquet(CLEAN / "delivered_orders.parquet")
    cancelled = pd.read_parquet(CLEAN / "cancelled_orders.parquet")
    d = delivered[delivered.is_since_launch].copy()
    d["variable_margin"] = d.net_revenue - d.rider_cost - d.packaging_cost            # before the FIXED store cost
    d["on_time_i"] = (d.delivered_minutes <= d.promised_minutes).astype(int)
    d["exp_week"] = d.week - CHALLENGE_WEEK_OFFSET
    night, day = d[d.is_night], d[~d.is_night]
    idx = pd.Index(exp.customer_id)
    agg = lambda df, **kw: df.groupby("customer_id").agg(**kw).reindex(idx).fillna(0).reset_index(drop=True)
    cust = exp.reset_index(drop=True).copy()
    cust["treat"] = (cust.experiment_group == "free_delivery").astype(int)
    parts = [
        agg(night, n_night_orders=("order_id", "size"), night_gmv=("gmv", "sum"), night_net_revenue=("net_revenue", "sum"),
            night_fee=("delivery_fee", "sum"), night_rider=("rider_cost", "sum"), night_packaging=("packaging_cost", "sum"),
            night_variable_margin=("variable_margin", "sum"), night_refund_gmv=("refund_amount", "sum"),
            night_on_time=("on_time_i", "sum")),
        agg(day, n_day_orders=("order_id", "size"), day_variable_margin=("variable_margin", "sum")),
    ]
    cust = pd.concat([cust] + parts, axis=1)
    wk = night.groupby(["customer_id", "exp_week"]).size().unstack(fill_value=0).reindex(index=idx, columns=EXP_WEEKS, fill_value=0)
    for w in EXP_WEEKS:
        cust[f"night_w{w}"] = wk[w].to_numpy()
    wvm = night.groupby(["customer_id", "exp_week"]).variable_margin.sum().unstack(fill_value=0.0).reindex(index=idx, columns=EXP_WEEKS, fill_value=0.0)
    for w in EXP_WEEKS:
        cust[f"night_vm_w{w}"] = wvm[w].to_numpy()
    nc = cancelled[cancelled.is_since_launch & cancelled.is_night].groupby("customer_id").size().reindex(idx).fillna(0)
    cust["n_cancelled_night"] = nc.to_numpy()
    cust["n_all_orders"] = cust.n_night_orders + cust.n_day_orders
    cust["has_night_order"] = (cust.n_night_orders > 0).astype(int)
    cust["log1p_pre_gmv"] = np.log1p(cust.pre_gmv)
    cust["any_pre_order_i"] = cust.any_pre_order.astype(int)
    # ---- consistency with the Stage 2 table (fails loudly if anything is out of step)
    assert len(cust) == len(exp) == len(pd.read_csv(ROOT / "raw" / "experiment_assignment.csv")), "all assigned customers must be kept"
    assert (cust.n_night_orders.astype(int).to_numpy() == exp.night_orders_since_launch.to_numpy()).all(), \
        "night orders rebuilt from delivered_orders disagree with experiment_customers"
    assert (cust.n_all_orders.astype(int).to_numpy() == exp.orders_since_launch.to_numpy()).all(), "total orders disagree"
    assert (cust[[f"night_w{w}" for w in EXP_WEEKS]].sum(axis=1) == cust.n_night_orders).all(), "weekly night orders do not add up"
    assert np.allclose(cust[[f"night_vm_w{w}" for w in EXP_WEEKS]].sum(axis=1), cust.night_variable_margin), "weekly margin does not add up"
    assert cust.customer_id.is_unique
    return cust, d, cancelled


# ---------------------------------------------------------------- output helpers
def fmt_cell(x):
    if isinstance(x, (bool, np.bool_)): return str(bool(x))
    if isinstance(x, (int, np.integer)): return f"{int(x):,}"
    if isinstance(x, (float, np.floating)):
        if np.isnan(x): return ""
        if abs(x) >= 1000: return f"{x:,.2f}"
        if abs(x) >= 0.001 or x == 0: return f"{x:,.4f}".rstrip("0").rstrip(".")
        return f"{x:.2e}"
    return str(x)


def md_table(df):
    out = ["| " + " | ".join(map(str, df.columns)) + " |", "|" + "|".join(["---"] * len(df.columns)) + "|"]
    out += ["| " + " | ".join(fmt_cell(v) for v in row) + " |" for row in df.itertuples(index=False)]
    return "\n".join(out)


def save_csv(df, name):
    OUT4.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT4 / name, index=False)
    return df


def to_py(o):
    """make numpy values JSON-friendly"""
    if isinstance(o, dict): return {k: to_py(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)): return [to_py(v) for v in o]
    if isinstance(o, (np.integer,)): return int(o)
    if isinstance(o, (np.floating,)): return None if np.isnan(o) else float(o)
    if isinstance(o, (np.bool_,)): return bool(o)
    if isinstance(o, float) and np.isnan(o): return None
    return o
