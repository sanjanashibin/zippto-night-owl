"""
test_validator.py -- proves the validator can actually FAIL (a check that never fails proves nothing).

For each mutation: copy data/clean to a temp folder, break ONE thing, run src/validate.py against
the broken copy, and require that it FAILS. The real data/clean and VALIDATION_LOG.md are never touched.
RUN  python src/test_validator.py
"""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "clean"

def mutate_delivered(fn):
    def run(d):
        p = d / "delivered_orders.parquet"; df = pd.read_parquet(p); fn(df); df.to_parquet(p, index=False)
    return run
def shift_ts(df):   df.loc[df.index[:100], "ts_ist"] += pd.Timedelta(hours=1)           # wrong timezone on 100 rows
def bump_cost(df):  i = df.index[df.is_night][0]; df.loc[i, "store_cost_alloc"] += 1.0     # allocation no longer reconciles
def fake_refund(df): df.loc[df.index[0], "order_id"] = df.order_id.iloc[0] + "-R"       # refund row inside delivered
def add_test(df):   df.loc[df.index[0], "customer_id"] = "C_TEST_QA"                    # test customer inside delivered
def drop_customer(d):
    p = d / "experiment_customers.parquet"; df = pd.read_parquet(p); df.iloc[1:].to_parquet(p, index=False)   # a customer vanished
def lose_zero_orders(d):
    p = d / "experiment_customers.parquet"; df = pd.read_parquet(p); df[df.orders_since_launch > 0].to_parquet(p, index=False)  # buyers-only table
def wrong_margin(df): df["rider_cost"] = df["rider_cost"] + 0.01                           # cost slightly off
def drop_store_night(d):
    p = d / "store_night_costs.parquet"; df = pd.read_parquet(p); df.iloc[1:].to_parquet(p, index=False)       # grid missing a row

MUTATIONS = {
    "timestamps shifted by 1h on 100 rows": mutate_delivered(shift_ts),
    "store-night allocation off by Rs1": mutate_delivered(bump_cost),
    "refund id inside delivered orders": mutate_delivered(fake_refund),
    "test customer inside delivered orders": mutate_delivered(add_test),
    "rider cost off by 1 paisa": mutate_delivered(wrong_margin),
    "one assigned customer missing": drop_customer,
    "experiment table with buyers only": lose_zero_orders,
    "store-night grid missing a row": drop_store_night,
}
failed_to_catch = []
for name, mutation in MUTATIONS.items():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp); shutil.copytree(SRC, tmp / "clean")
        mutation(tmp / "clean")
        env = dict(os.environ, ZIPPTO_CLEAN_DIR=str(tmp / "clean"), ZIPPTO_VALIDATION_LOG=str(tmp / "log.md"), ZIPPTO_RESULTS_JSON=str(tmp / "r.json"))
        r = subprocess.run([sys.executable, str(ROOT / "src" / "validate.py")], env=env, capture_output=True, text=True)
        caught = r.returncode != 0
        msg = next((l for l in (r.stdout + r.stderr).splitlines() if "FAIL" in l), "")[:140]
        print(("CAUGHT   " if caught else "MISSED   ") + f"{name:45s} -> {msg}")
        if not caught: failed_to_catch.append(name)
assert not failed_to_catch, f"validator missed: {failed_to_catch}"
print(f"\nAll {len(MUTATIONS)} deliberate corruptions were caught.")
