# Pipeline guide (beginner-friendly)

## Re-run everything from scratch
```bash
pip install -r requirements.txt          # pandas, numpy, scipy, pyarrow, duckdb
python src/clean.py                      # raw/ -> data/clean/ + data/audit/   (about 10 seconds)
python src/validate.py                   # 63 independent checks; stops on the first failure
python src/test_validator.py             # proves the checks can fail (8 deliberate corruptions)
```
Stage 1 audit scripts (read-only evidence): `python scripts/01_profile.py`, `python scripts/02_audit_issues.py`, `python scripts/03_stage1_revisions.py`, `python scripts/refund_reconciliation.py`.

## What each script does
| file | job |
|---|---|
| `src/config.py` | one place for dates, city dictionary, hour bands and the money constants (read from `cost_sheet.json`) |
| `src/store_night.py` | the function that splits each store-night's Rs2,300 over its orders and reconciles to the total |
| `src/clean.py` | the pipeline: reads raw, cleans, writes outputs, asserts as it goes |
| `src/validate.py` | rechecks the outputs a different way (SQL straight on the raw CSVs) |
| `src/test_validator.py` | breaks a copy of the data on purpose and checks that `validate.py` complains |

## What each output contains
| file | one row is | key columns |
|---|---|---|
| `delivered_orders.parquet` | a genuine delivered order (316,981) | ids, `city`, `created_at` (original), `ts_ist`, `ist_date`, `ist_hour`, `week`, `is_night`, `hour_band`, `is_since_launch`, `gmv`, `discount`, `delivery_fee`, `on_time`, `experiment_group`, `rider_cost`, `net_revenue`, `store_cost_alloc`, `contribution_margin`, `refund_amount` |
| `cancelled_orders.parquet` | a cancelled order | same identity and time columns, no cost columns |
| `refunds_unique.parquet` | a unique refund record | `refund_id`, `original_order_id`, `refund_amount`, `refund_type`, the ORIGINAL order's `original_ts_ist`, `original_is_night`, `original_is_since_launch` |
| `refunds_by_order.parquet` | an original order that was refunded | `refund_amount_total`, `n_refund_records`, `refund_type` |
| `store_night_costs.parquet` | one store on one night (896) | `n_orders`, `fixed_cost`, `is_zero_order`, `cost_allocated_to_own_orders` |
| `experiment_customers.parquet` | an ASSIGNED customer (42,000) | `experiment_group`, pre-launch activity, `orders_since_launch`, `night_orders_since_launch` (0 for non-buyers) |
| `data/audit/duplicate_removal_log.csv` | a removed duplicate row | removed row, kept row, reason |
| `data/audit/test_orders_excluded.csv` | an excluded test order | |
| `data/audit/cleaning_summary.json` | | every count of the run |

## Plain-language explanations
1. **Why keep raw data untouched?** So anyone can re-run the whole thing and get the same answers, and so a mistake in cleaning can never destroy the original. The pipeline fingerprints (SHA-256) every raw file before and after, and the validator also compares them with the original ZIP.
2. **UTC to IST.** A timestamp ending in `Z` means "UTC". India is 5 hours 30 minutes ahead, so `2026-09-27T20:00:00Z` becomes `2026-09-28 01:30:00` IST: a different day, a night hour, and after launch. Timestamps with no `Z` are already IST and only get an IST label. We never convert twice (checked). We keep the original text in `created_at` and put the converted time in `ts_ist`.
3. **Why dedup by `order_id`?** The same order was recorded by two systems, or twice by one. All 3,702 pairs agree on every business field, so which row we keep does not change any number; we keep the app row for consistency and log every removal.
4. **Refunds.** A refund is a separate row with a negative amount and an id like `O0306630-R`. Remove `-R` and you get the order it refunds. We build one row per refunded order and attach the amount to that order, and we classify night/day and launch period by the original order's time, never the refund's (a refund is always stamped exactly 6 hours later).
5. **Why the experiment table has customers with zero orders.** The experiment gave free delivery to customers, not to orders. If we kept only buyers we would compare "people who ordered" in each group, which can hide the very effect we want to measure (e.g. free delivery tempting someone to order for the first time). 4,420 assigned customers placed no order since launch and 33,032 placed no night order; they stay with zeros.
6. **Store-night cost.** Each of the 16 night-enabled stores costs Rs2,300 every night for 56 nights (896 store-nights). For each store and night we count its delivered night orders and each order carries 2,300 / that count. If a store-night had no orders, its cost would be spread over that city's night orders so the total never shrinks. Totals reconcile to Rs2,060,800 overall and Rs515,200 per city.

## Likely evaluator questions
**Why not just `drop_duplicates()`?** It only removes rows identical in every column. 2,569 duplicates differ in timestamp format, source system or city spelling, so they would survive. We key on `order_id` after proving the duplicate rows agree on all business fields.

**How do you know naive timestamps are IST and `Z` ones are UTC?** In all 1,547 orders recorded by both systems the app clock is exactly 5h30m ahead of the legacy clock. Taking `Z` literally gives UTC, so the app must be IST. Cross-check: after conversion no night-window orders exist before launch or at night-disabled stores; ignoring the `Z` creates thousands of such impossible orders.

**What would change if the refund were classified by its own timestamp?** About 4,357 refund rows would flip between night and day, and 34 refunds of pre-launch orders would count as post-launch.

**Why does the order-level allocation matter if the average is Rs70.23?** Headline totals are the same, but a store-night with 10 orders gives Rs230 per order and one with 66 gives about Rs35; store, date and group-level views differ.

**How do you know the validation is not just rubber-stamping?** `validate.py` re-derives the facts independently in SQL, and `test_validator.py` corrupts the data in 8 ways and confirms every corruption is caught. It also found and fixed a vacuous check of my own.
