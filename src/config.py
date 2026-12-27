"""
config.py -- the single place for paths, business definitions and constants.

Why a config file?  If a definition (e.g. the launch date) is typed in five places,
one of them will eventually be wrong. Every other script imports from here.
Money constants (22% margin, Rs7 packaging, Rs2,300 store-night cost) are READ from
raw/cost_sheet.json, not typed in, so they cannot drift from the supplied file.
"""
import json
import os
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "raw"
CLEAN = Path(os.environ.get("ZIPPTO_CLEAN_DIR", ROOT / "data" / "clean"))   # override only used by src/test_validator.py
AUDIT = ROOT / "data" / "audit"
DOCS = ROOT / "docs"

IST = "Asia/Kolkata"

# ---- approved business definitions (decision log D1-D14)
LAUNCH = pd.Timestamp("2026-09-28")            # since launch = on/after this, IST midnight
WEEK1_START = pd.Timestamp("2026-08-03")       # Monday; week n = days since this // 7 + 1
CHALLENGE_WEEKS = 16
FIRST_NIGHT = pd.Timestamp("2026-09-28")       # first eligible night date (inclusive)
LAST_NIGHT = pd.Timestamp("2026-11-22")        # last eligible night date (inclusive)
NIGHT_END_HOUR = 4                             # night = IST hour 0,1,2,3 (00:00-03:59)

# ---- required raw files and columns (checked by clean.py before any processing)
REQUIRED_COLUMNS = {
    "orders.csv": ["order_id", "customer_id", "store_id", "rider_id", "city", "created_at", "source_system", "status",
                   "gmv", "discount", "delivery_fee", "promo_code", "promised_minutes", "delivered_minutes", "is_test"],
    "customers.csv": ["customer_id", "city", "signup_date"],
    "stores.csv": ["store_id", "city", "night_enabled"],
    "riders.csv": ["rider_id", "city"],
    "experiment_assignment.csv": ["customer_id", "experiment_group", "assigned_at"],
    "cost_rider_by_hour.csv": ["hour", "rider_cost_per_order"],
}
if not (RAW / "cost_sheet.json").exists():
    raise FileNotFoundError(f"Missing required file {RAW / 'cost_sheet.json'}. Put the unzipped Zippto dataset in raw/.")

# ---- money, read from the supplied cost sheet
_cost = json.loads((RAW / "cost_sheet.json").read_text())
for _k in ("gross_margin_on_goods", "packaging_cost_per_order", "night_store_cost_per_store_per_night_inr"):
    if _k not in _cost:
        raise KeyError(f"cost_sheet.json is missing the key '{_k}'")
GROSS_MARGIN_RATE = float(_cost["gross_margin_on_goods"])
PACKAGING_COST = float(_cost["packaging_cost_per_order"])
STORE_NIGHT_COST = float(_cost["night_store_cost_per_store_per_night_inr"])

# ---- city spellings seen in raw/orders.csv (after trim + lowercase) -> canonical city
CITY_MAP = {
    "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru",
    "mumbai": "Mumbai", "bombay": "Mumbai",
    "gurugram": "Gurugram", "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad", "hyd": "Hyderabad",
}

HOUR_BANDS = [  # (first_hour, last_hour, label) - same as the rider-cost bands
    (0, 3, "Night 00-03"), (4, 5, "Early 04-05"), (6, 21, "Daytime 06-21"), (22, 23, "Late 22-23"),
]
HOUR_BAND_BY_HOUR = {h: lab for lo, hi, lab in HOUR_BANDS for h in range(lo, hi + 1)}
assert sorted(HOUR_BAND_BY_HOUR) == list(range(24))

NIGHT_DATES = pd.date_range(FIRST_NIGHT, LAST_NIGHT)
