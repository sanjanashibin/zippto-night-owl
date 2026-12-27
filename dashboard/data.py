"""
Loading and validating the dashboard data bundle (dashboard/data). No Streamlit imports: testable on its own.

validate_bundle() returns a list of human-readable problems (empty list = healthy). The app shows the problems
instead of crashing, and never runs on data that failed validation.
"""
import hashlib
import json
import os
import re
from pathlib import Path

import numpy as np
import pandas as pd

DEFAULT_DIR = Path(__file__).resolve().parent.parent / "data"
CITIES = {"Bengaluru", "Gurugram", "Hyderabad", "Mumbai"}
BANDS = {"Night 00-03", "Early 04-05", "Daytime 06-21", "Late 22-23"}
GROUPS = {"control", "free_delivery"}
FORBIDDEN_COLUMNS = {"customer_id", "order_id", "rider_id", "refund_id", "original_order_id", "raw_row_number", "created_at",
                     "ts_ist", "refund_created_at", "refund_ts_ist"}
# patterns of row-level identifiers (order O0306630, refund O0306630-R, customer C000123, rider RBEN012, test ids)
ID_PATTERN = re.compile(r"\bO\d{7}(?:-R)?\b|\bC\d{6}\b|\bC_TEST\w*|\bR[A-Z]{3}\d{3}\b|\bT\d{7}\b")

REQUIRED = {
    "dashboard_cube.csv": ["city", "week", "hour_band", "experiment_group", "orders", "gmv", "discount", "delivery_fee", "net_revenue",
                           "rider_cost", "packaging_cost", "store_cost_alloc", "on_time_orders", "refunded_gmv", "refunded_orders"],
    "dashboard_repeat.csv": ["week_option", "band_option", "city", "experiment_group", "customers_with_order", "repeat_customers"],
    "margin_buildup.csv": ["period", "orders", "net_revenue_per_order", "rider_cost_per_order", "packaging_per_order",
                           "variable_margin_per_order", "fixed_store_cost_per_order", "contribution_margin_per_order", "total_contribution_margin",
                           "gmv", "goods_margin", "delivery_fee", "net_revenue", "rider_cost", "packaging_cost", "variable_margin", "refunded_gmv",
                           "fixed_store_cost", "fixed_cost_pct_of_net_revenue"],
    "night_vs_day_gap.csv": ["line", "night_per_order", "day_per_order", "night_minus_day"],
    "city_economics.csv": ["city", "period", "orders", "gmv", "goods_margin", "delivery_fee", "net_revenue", "rider_cost", "packaging_cost",
                           "variable_margin", "refunded_gmv", "fixed_store_cost", "total_contribution_margin", "eligible_store_nights",
                           "orders_per_store_night", "contribution_margin_per_order", "variable_margin_per_order"],
    "break_even.csv": ["scope", "refund_scenario", "night_orders", "eligible_store_nights", "variable_margin_per_order", "fixed_cost",
                       "observed_orders_per_store_night", "break_even_orders_per_store_night", "break_even_night_orders",
                       "volume_uplift_needed_pct", "observed_total_margin"],
    "store_economics.csv": ["store_id", "city", "store_nights", "night_orders", "variable_margin", "fixed_cost", "total_contribution_margin",
                            "orders_per_store_night", "variable_margin_per_order", "break_even_orders_per_store_night", "share_store_nights_profitable_pct"],
    "store_night_profitability.csv": ["store_id", "city", "night_date", "week", "fixed_cost", "night_orders", "variable_margin",
                                      "margin_after_fixed_cost", "store_night_profitable"],
    "store_night_bins.csv": ["orders_per_store_night_band", "store_nights", "mean_orders", "mean_margin_after_fixed_cost", "share_profitable_pct"],
    "weekly_night_economics.csv": ["week", "night_orders", "orders_per_store_night", "variable_margin", "fixed_cost", "total_contribution_margin"],
    "refund_scenarios.csv": ["scope", "refund_scenario", "orders", "refunded_gmv", "total_contribution_margin", "margin_per_order"],
    "levers_to_break_even.csv": ["lever", "amount_needed", "unit", "basis"],
    "city_closure_projection.csv": ["city", "share_of_night_orders_that_move_to_day", "margin_change_if_night_closed", "fixed_cost_saved", "night_variable_margin_lost"],
    "experiment_design.csv": ["item", "value", "note"],
    "experiment_baseline_balance.csv": ["variable", "free_delivery", "control", "diff", "test", "p", "holm_adjusted_p"],
    "experiment_outcomes.csv": ["outcome", "label", "family", "mean_free", "mean_control", "diff", "ci_low", "ci_high", "p_welch", "lift_pct",
                                "lift_ci_low_pct", "lift_ci_high_pct"],
    "experiment_adjusted.csv": ["outcome", "label", "unadjusted_diff", "adjusted_diff", "adj_ci_low", "adj_ci_high", "adjusted_p", "change_vs_unadjusted_pct"],
    "experiment_decomposition.csv": ["component", "free_delivery", "control", "diff", "ci_low", "ci_high", "p", "relative_pct", "share_of_total_log_lift_pct", "note"],
    "experiment_night_order_distribution.csv": ["night_orders_capped_at_5", "free_delivery_pct_of_customers", "control_pct_of_customers"],
    "experiment_weekly.csv": ["experiment_week", "challenge_week", "free_rate", "control_rate", "diff", "ci_low", "ci_high", "p", "lift_pct",
                              "lift_ci_low_pct", "lift_ci_high_pct", "free_night_orders", "control_night_orders"],
    "experiment_fade_tests.csv": ["test", "estimate", "ci_low", "ci_high", "p", "note"],
    "experiment_subgroups.csv": ["dimension", "level", "n_free", "n_control", "free_rate", "control_rate", "diff", "ci_low", "ci_high", "p", "lift_pct",
                                 "night_vm_diff_per_customer", "heterogeneity_p_cochran_q"],
    "experiment_guardrails.csv": ["metric", "free_delivery", "control", "diff", "ci_low", "ci_high"],
    "experiment_financials.csv": ["item", "value", "basis"],
    "experiment_weekly_financials.csv": ["experiment_week", "challenge_week", "free_night_orders", "incremental_night_orders", "fee_waived_rs",
                                         "itt_night_variable_margin_effect_rs", "ci_low", "ci_high", "cumulative_effect_rs"],
    "experiment_scenarios.csv": ["scope", "scenario", "customers", "night_orders", "orders_per_store_night", "variable_margin_per_order", "fixed_cost",
                                 "total_night_margin", "margin_ci_low", "margin_ci_high", "break_even_orders_per_store_night", "volume_uplift_needed_pct"],
}
REQUIRED_JSON = ["unit_economics.json", "experiment.json", "business_questions.json", "manifest.json"]
NON_NEGATIVE = {"dashboard_cube.csv": ["orders", "gmv", "discount", "delivery_fee", "net_revenue", "rider_cost", "packaging_cost", "store_cost_alloc",
                                       "on_time_orders", "refunded_gmv", "refunded_orders"]}


def bundle_dir():
    return Path(os.environ.get("ZIPPTO_DASHBOARD_DATA", DEFAULT_DIR))


def _sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def validate_bundle(d=None):
    """Return a list of problems (strings). Empty list means the bundle is complete, untampered and consistent."""
    d = Path(d or bundle_dir()); problems = []
    mf = d / "manifest.json"
    if not d.exists() or not mf.exists():
        return [f"Data bundle not found: {d.name}/manifest.json is missing. Rebuild it with `python src/build_dashboard_data.py`."]
    try:
        manifest = json.loads(mf.read_text())
    except Exception as e:
        return [f"manifest.json cannot be read ({e.__class__.__name__})."]
    files = manifest.get("files", {})
    for name in list(REQUIRED) + REQUIRED_JSON:
        if name != "manifest.json" and not (d / name).exists():
            problems.append(f"Required data file missing: {name}")
    if problems:
        return problems
    for name, meta in files.items():
        p = d / name
        if not p.exists():
            problems.append(f"File listed in the manifest is missing: {name}")
        elif _sha(p) != meta.get("sha256"):
            problems.append(f"File changed after the validated build (checksum mismatch): {name}")
    frames = {}
    for name, cols in REQUIRED.items():
        try:
            df = pd.read_csv(d / name)
        except Exception as e:
            problems.append(f"{name} cannot be read ({e.__class__.__name__})."); continue
        frames[name] = df
        miss = [c for c in cols if c not in df.columns]
        if miss:
            problems.append(f"{name} is missing column(s): {', '.join(miss)}")
        bad = FORBIDDEN_COLUMNS & set(df.columns)
        if bad:
            problems.append(f"{name} contains row-level column(s) that must never be published: {', '.join(sorted(bad))}")
        if df.empty:
            problems.append(f"{name} has no rows")
    for p in d.iterdir():
        if p.suffix in (".csv", ".json") and ID_PATTERN.search(p.read_text(errors="ignore")):
            problems.append(f"{p.name} contains something that looks like a customer, order or rider identifier")
    if problems:
        return problems
    cube, rep = frames["dashboard_cube.csv"], frames["dashboard_repeat.csv"]
    for col in NON_NEGATIVE["dashboard_cube.csv"]:
        if cube[col].isna().any():
            problems.append(f"dashboard_cube.csv has missing values in {col}")
        elif (cube[col] < 0).any():
            problems.append(f"dashboard_cube.csv has negative values in {col}")
    if not set(cube.city) <= CITIES: problems.append(f"Unknown city in dashboard_cube.csv: {sorted(set(cube.city) - CITIES)}")
    if not set(cube.hour_band) <= BANDS: problems.append(f"Unknown hour band in dashboard_cube.csv: {sorted(set(cube.hour_band) - BANDS)}")
    if not set(cube.experiment_group) <= GROUPS: problems.append("Unknown experiment group in dashboard_cube.csv")
    if not cube.week.between(1, 16).all(): problems.append("dashboard_cube.csv has weeks outside 1-16")
    if (cube.on_time_orders > cube.orders).any(): problems.append("dashboard_cube.csv has more on-time orders than orders")
    if (rep.repeat_customers > rep.customers_with_order).any(): problems.append("dashboard_repeat.csv has more repeat customers than customers")
    ue = json.loads((d / "unit_economics.json").read_text())
    night = cube[(cube.week >= 9) & (cube.hour_band == "Night 00-03")]
    if int(night.orders.sum()) != int(ue["night_orders"]):
        problems.append("Night orders in dashboard_cube.csv do not match the validated Stage 4 figure (unit_economics.json)")
    rec = manifest.get("reconciliation", {})
    if rec.get("all_orders_16_weeks") != int(cube.orders.sum()):
        problems.append("Total orders in dashboard_cube.csv do not match the manifest reconciliation")
    return problems


def load_bundle(d=None):
    d = Path(d or bundle_dir())
    out = {name[:-4]: pd.read_csv(d / name) for name in REQUIRED}
    for name in REQUIRED_JSON:
        out[name[:-5]] = json.loads((d / name).read_text())
    return out
