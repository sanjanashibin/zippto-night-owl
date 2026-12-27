"""
test_business_checks.py -- proves the Stage 3 checks can FAIL.
For each mutation: copy data/clean to a temp folder, break ONE thing, run src/business_questions.py against the copy
(with ZIPPTO_NO_WRITE=1 so no real output is touched) and require a non-zero exit code.
Also runs the unbroken copy once and requires success.   RUN: python src/test_business_checks.py
"""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "clean"

def edit(table, fn):
    def run(d):
        p = d / f"{table}.parquet"; df = pd.read_parquet(p); df = fn(df); df.to_parquet(p, index=False)
    return run
def move_night_to_day(df):
    df = df.copy(); idx = df.index[df.is_night & df.is_since_launch][:200]; df.loc[idx, "ts_ist"] += pd.Timedelta(hours=6); return df
def inflate_gmv(df):
    df = df.copy(); df.loc[df.index[df.is_since_launch][:10], "gmv"] += 1000; return df      # must hit since-launch rows, the only rows Q2-Q4/Q9 use
def slow_delivery(df):
    df = df.copy(); idx = df.index[df.is_since_launch][:300]; df.loc[idx, "delivered_minutes"] += 30; return df
def swap_customers(df):
    df = df.copy(); idx = df.index[df.is_night & df.is_since_launch][:300]; df.loc[idx, "customer_id"] = "C999999"; return df
def drop_hyderabad_refunds(df): return df[df.city != "Hyderabad"]
def zero_a_store_night(df):
    df = df.copy(); df.loc[df.index[5], "fixed_cost"] = 0.0; return df
def buyers_only(df): return df[df.orders_since_launch > 0]
def swap_groups(df):
    df = df.copy(); i = df.index[df.experiment_group == "control"][:500]; df.loc[i, "experiment_group"] = "free_delivery"; return df

MUTATIONS = {
    "200 night orders moved to day by changing their timestamp": edit("delivered_orders", move_night_to_day),
    "GMV inflated on 10 orders": edit("delivered_orders", inflate_gmv),
    "300 deliveries made 30 minutes slower": edit("delivered_orders", slow_delivery),
    "300 night orders re-assigned to one customer (repeat rate)": edit("delivered_orders", swap_customers),
    "all Hyderabad refunds missing": edit("refunds_by_order", drop_hyderabad_refunds),
    "one store-night cost set to 0": edit("store_night_costs", zero_a_store_night),
    "experiment table with buyers only": edit("experiment_customers", buyers_only),
    "500 control customers relabelled free_delivery": edit("experiment_customers", swap_groups),
}
def run_once(tmp):
    env = dict(os.environ, ZIPPTO_CLEAN_DIR=str(tmp / "clean"), ZIPPTO_NO_WRITE="1")
    return subprocess.run([sys.executable, str(ROOT / "src" / "business_questions.py")], env=env, capture_output=True, text=True)

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp); shutil.copytree(SRC, tmp / "clean")
    r = run_once(tmp)
    print(("OK       " if r.returncode == 0 else "BROKEN   ") + "unmodified copy runs and passes")
    assert r.returncode == 0, r.stdout[-800:] + r.stderr[-800:]
missed = []
for name, mutation in MUTATIONS.items():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp); shutil.copytree(SRC, tmp / "clean"); mutation(tmp / "clean")
        r = run_once(tmp); caught = r.returncode != 0
        msg = next((l for l in r.stdout.splitlines() if l.startswith("FAIL")), (r.stderr.strip().splitlines() or [""])[-1])[:120]
        print(("CAUGHT   " if caught else "MISSED   ") + f"{name:62s} -> {msg}")
        if not caught: missed.append(name)
assert not missed, f"missed: {missed}"
print(f"\nAll {len(MUTATIONS)} deliberate corruptions were caught.")
