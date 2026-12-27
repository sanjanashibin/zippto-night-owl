"""
test_stage4_checks.py -- proves the Stage 4 checks can FAIL.
For each mutation: copy data/clean to a temp folder, corrupt ONE thing, run unit_economics.py, experiment_analysis.py
and validate_stage4.py on the copy (outputs go to a temp folder, FAST mode = fewer bootstrap/permutation repeats) and
require that the chain stops with a non-zero exit code at some step. The unbroken copy must pass.
RUN  python src/test_stage4_checks.py            (all)   or   python src/test_stage4_checks.py 0:5   (a slice)
"""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "clean"
STEPS = ["unit_economics.py", "experiment_analysis.py", "validate_stage4.py"]

def edit(table, fn):
    def run(d):
        p = d / f"{table}.parquet"; df = pd.read_parquet(p); df = fn(df); df.to_parquet(p, index=False)
    return run
def undo_waiver(df):
    df = df.copy(); m = df.is_night & df.is_since_launch & (df.experiment_group == "free_delivery")
    df.loc[m, "delivery_fee"] = 25.0; df.loc[m, "net_revenue"] += 25.0; df.loc[m, "contribution_margin"] += 25.0      # kept internally consistent
    return df
def inflate_night_revenue(df):
    df = df.copy(); idx = df.index[df.is_night & df.is_since_launch][:500]; df.loc[idx, "net_revenue"] += 10; return df
def wrong_rider(df):
    df = df.copy(); df["rider_cost"] = df.rider_cost + 5; return df
def shift_weeks(df):
    df = df.copy(); idx = df.index[df.is_night & df.is_since_launch & (df.experiment_group == "free_delivery") & (df.week == 9)][:300]; df.loc[idx, "week"] = 15; return df
def drop_refunds(df):
    df = df.copy(); df.loc[df.is_night, "refund_amount"] = 0.0; return df
def buyers_only(df): return df[df.orders_since_launch > 0]
def relabel(df):
    df = df.copy(); i = df.index[df.experiment_group == "control"][:500]; df.loc[i, "experiment_group"] = "free_delivery"; return df
def bump_orders(df):
    df = df.copy(); i = df.index[:300]; df.loc[i, "night_orders_since_launch"] += 1; return df
def zero_store_night(df):
    df = df.copy(); df.loc[df.index[7], "fixed_cost"] = 0.0; return df
def drop_cancelled(df): return df.iloc[: len(df) // 2]
def free_day_fee(df):
    df = df.copy(); m = (~df.is_night) & (df.experiment_group == "free_delivery") & df.is_since_launch
    df.loc[m, "delivery_fee"] = 0.0; df.loc[m, "net_revenue"] -= 15.0; df.loc[m, "contribution_margin"] -= 15.0       # kept internally consistent
    return df

MUTATIONS = [
    ("waiver undone: free-group night fee set to Rs25 (breaks the fee assumption)", edit("delivered_orders", undo_waiver)),
    ("night net revenue inflated by Rs10 on 500 orders", edit("delivered_orders", inflate_night_revenue)),
    ("rider cost wrong by Rs5 on every order", edit("delivered_orders", wrong_rider)),
    ("300 free-group night orders moved to another week", edit("delivered_orders", shift_weeks)),
    ("night refunds removed (scenarios B/C)", edit("delivered_orders", drop_refunds)),
    ("experiment table with buyers only", edit("experiment_customers", buyers_only)),
    ("500 control customers relabelled free_delivery", edit("experiment_customers", relabel)),
    ("night order counts bumped by 1 for 300 customers", edit("experiment_customers", bump_orders)),
    ("one store-night cost set to 0", edit("store_night_costs", zero_store_night)),
    ("half of the cancelled orders deleted", edit("cancelled_orders", drop_cancelled)),
    ("free group's day fee set to Rs0", edit("delivered_orders", free_day_fee)),
]

def run_chain(tmp):
    env = dict(os.environ, ZIPPTO_CLEAN_DIR=str(tmp / "clean"), ZIPPTO_STAGE4_OUT=str(tmp / "out"), ZIPPTO_FAST="1")
    for step in STEPS:
        r = subprocess.run([sys.executable, str(ROOT / "src" / step)], env=env, capture_output=True, text=True)
        if r.returncode != 0:
            msg = next((l for l in (r.stdout + r.stderr).splitlines() if "FAIL" in l or "Error" in l), "")[:110]
            return step, msg
    return None, ""

a, b = (0, len(MUTATIONS))
if len(sys.argv) > 1: a, b = [int(x) for x in sys.argv[1].split(":")]
if a == 0:
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp); shutil.copytree(SRC, tmp / "clean")
        step, msg = run_chain(tmp)
        print(("OK       " if step is None else "BROKEN   ") + "unmodified copy runs through all three steps and passes")
        assert step is None, f"clean run failed at {step}: {msg}"
missed = []
for name, mutation in MUTATIONS[a:b]:
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp); shutil.copytree(SRC, tmp / "clean"); mutation(tmp / "clean")
        step, msg = run_chain(tmp)
        print(("CAUGHT   " if step else "MISSED   ") + f"{name:78s} -> {step or ''} {msg}")
        if not step: missed.append(name)
assert not missed, f"missed: {missed}"
print(f"\nSlice {a}:{b}: all {len(MUTATIONS[a:b])} deliberate corruptions were caught.")
