# Cleaning methodology - FINAL (implemented in `src/clean.py`, checked by `src/validate.py`)

Status: Stage 2 implemented and validated (63 checks pass; 8 deliberate corruptions caught). Evidence: `docs/06_pipeline_run_report.md`, `VALIDATION_LOG.md`, `data/audit/`.

## 1. Approved decisions (all implemented)
| # | Decision | Where in code |
|---|---|---|
| 1 | Dedup by `order_id`; app row preferred, else first in file; every removal logged with its kept twin | `clean.py` section D, `data/audit/duplicate_removal_log.csv` |
| 2 | `...Z` timestamps are UTC -> +5:30 to IST; timestamps without zone are IST; original `created_at` kept, separate `ts_ist` | section B |
| 3 | City: trim + lowercase + explicit dictionary (13 spellings -> 4 cities), no fuzzy matching; order city must equal store city | section C, `config.CITY_MAP` |
| 4 | Exclude `is_test=True`; assert no `T` ids / TEST customers remain | section E, `data/audit/test_orders_excluded.csv` |
| 5 | Refunds separate; link by id minus `-R`; classified by the ORIGINAL order's IST time | section H |
| 6 | Cancelled orders excluded from delivered metrics | section F |
| 7 | Night = IST hour 0-3 (hour 4 is day) | section G |
| 8 | Launch = `ts_ist >= 2026-09-28 00:00 IST` | section G |
| 9 | Store-night cost Rs2,300 x 16 stores x 56 nights (28 Sep - 22 Nov) = 896 store-nights; each store-night's cost split over its own delivered night orders; empty store-nights keep their cost, spread over the same city's night orders | `store_night.py`, section I |
| 10 | Net revenue = 0.22 x (GMV - discount) + delivery fee | section G |
| 11 | Packaging Rs7 per delivered order | section G |
| 12 | Rider cost by IST order hour | section G |
| 13 | Contribution margin primary definition has NO refund adjustment; `refund_amount` is kept on every order so Stage 3 can run sensitivities | section H/I |
| 14 | Hour bands: Night 00-03, Early 04-05, Daytime 06-21, Late 22-23 | `config.HOUR_BANDS` |

## 2. Execution order
A load as text + check files/columns + keep CSV line number -> B timestamps -> C cities -> D dedup -> E tests -> F split delivered / cancelled / refunds -> G joins + derived fields -> H refunds -> I store-night costs -> J experiment table -> guards -> write outputs -> raw files re-hashed.

## 3. Refund classification (resolved)
Full = refund within Rs0.01 of the original GMV; partial = smaller by more than Rs0.01; over-refund = larger by more than Rs0.01; unclassified = no amount or no matching original.

| basis | rows | full | partial | over | unclassified |
|---|---:|---:|---:|---:|---:|
| raw refund rows (duplicates included) | 10,128 | 66 | 10,062 | 0 | 0 |
| duplicate refund rows removed | 123 | 0 | 123 | 0 | 0 |
| unique refund records | 10,005 | 66 | 9,939 | 0 | 0 |

Refunded GMV: raw Rs3,414,789.14; duplicates Rs40,235.69; unique Rs3,374,553.45. The two Stage 1 numbers (10,062 and 9,939) were both right but on different bases (raw vs unique) and the base was not labelled. See `docs/05_refund_reconciliation.md`.

## 4. Row waterfall (from the actual run)
| step | rows |
|---|---:|
| raw rows | 340,249 |
| duplicate rows removed (1,133 exact copies + 2,569 re-stamped copies) | -3,702 |
| unique order_ids | 336,547 |
| test orders excluded (917 raw test rows = 17 removed as duplicates + 900 here) | -900 |
| real rows | 335,647 |
| refund records | 10,005 |
| cancelled orders | 8,661 |
| delivered orders | 316,981 |

These equal the Stage 1 reconciliation targets; the validator compares 12 of them and reports differences (none).

## 5. Store-night reconciliation
896 store-nights; 0 with zero orders; total fixed cost Rs2,060,800; allocated Rs2,060,800.00; difference 0. Each city: Rs515,200 allocated vs Rs515,200 fixed. The zero-order rule is proven on a synthetic empty store-night (validation check "synthetic zero-order store-night").

## 6. Issues found while building Stage 2
1. Timestamp format: naive app timestamps use a space (`2026-11-10 18:02:19`) not `T`. My first parser assumption was wrong; the format assertion stopped the run. The check now accepts exactly the two real formats.
2. Duplicate classification bug in my first draft: `city` had already been overwritten with the canonical city, so spelling-only duplicates looked like exact copies (2,155 instead of 1,133). Caught because the numbers disagreed with Stage 1; fixed by comparing `city_raw`.
3. One validation check was vacuous (it only tested that a hash string was non-empty). Replaced with a real before/after hash comparison, and a mutation test now proves the checks can fail.

## 7. Known limits
- Absolute timezone anchor: the +5:30 offset between systems is proven on all 1,547 paired orders; that `Z` is UTC and naive is IST rests on the literal `Z` and the business-rule checks (no night orders before launch or at disabled stores), all of which pass.
- Margin is computed on delivered orders only; costs of cancelled orders (if any) are not modelled.
- The Stage 3 definitions (Q5 on-time `<=`, Q8 repeat, Q10 count) are decided in Stage 3; Stage 2 only stores the fields they need.
