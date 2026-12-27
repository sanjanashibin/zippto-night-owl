# VALIDATION LOG

| Date | Test | Result |
|---|---|---|
| 22 Dec | Raw files untouched (raw/ set read-only; scripts only read) | PASS |
| 22 Dec | orders rows = 340,249; unique ids 336,547 | PASS (matches README ~340k) |
| 22 Dec | Every raw city spelling maps to one of 4 cities (assert) | PASS |
| 22 Dec | Canonical city == store city == rider city == customer city (non-test) | PASS 100% |
| 22 Dec | All 1,547 app/legacy duplicate pairs differ by exactly 330 min | PASS |
| 22 Dec | Best half-hour offset for Z rows by order-curve shape | PASS: 330 min (TVD 0.012) |
| 22 Dec | H1 gives 0 pre-launch night orders and 0 night orders at disabled stores | PASS |
| 22 Dec | Duplicate groups all in categories A/B (no conflicts) | PASS |
| 22 Dec | Refund ids: 10,128 of 10,128 match an original; 0 exceed original GMV | PASS |
| 22 Dec | Waterfall components add up (assert in script) | PASS |
| 22 Dec | Experiment: ids unique, all in customers, SRM p=0.339 | PASS |
| 22 Dec | Baseline balance: any_pre_order p=0.0017, signup p=0.0088 | FLAG (see D8) |
| 22 Dec | Order-level store-night allocation reconciles to total fixed cost (overall) | PASS, difference 0.000000 (Rs2,060,800) |
| 22 Dec | Same reconciliation per city | PASS, Rs515,200 each, difference 0 |
| 22 Dec | Zero-order rule on synthetic empty store-night (SBEN01, 11 Nov) | PASS, difference 0.000000 |
| 22 Dec | Sum of order margins = net revenue - rider - packaging - fixed cost | PASS |
| 22 Dec | Night date grid: 56 nights, asserted vs data; no delivered/cancelled row after 22 Nov | PASS |
| 22 Dec | 23 Nov rows: 36, all REFUNDED, 0 delivered | PASS (explains why no 57th night) |
| 22 Dec | any_pre_order two-proportion z-test = chi-square p (z^2 = chi2) | PASS (0.0017 both) |
| 22 Dec | Holm over 6 baseline tests | FLAG: any_pre_order 0.010, signup 0.044 remain < 0.05 |

<!-- STAGE2:BEGIN -->
## Stage 2 validation (src/validate.py)

Checks run: 63; passed: 63; failed: 0

| # | area | check | result | detail |
|---|---|---|---|---|
| 1 | raw | every raw file is byte-identical to the file inside the original ZIP | **PASS** | 9/9 files |
| 2 | rows | SQL raw row count equals csv-module row count | **PASS** | 340,249 |
| 3 | rows | no unknown statuses | **PASS** |  |
| 4 | rows | duplicates removed = raw - unique order_ids (SQL) = duplicate log rows | **PASS** | 3,702 |
| 5 | rows | test orders excluded (unique) = SQL count = test log rows | **PASS** | 900 |
| 6 | rows | waterfall: raw - duplicates - tests = delivered + cancelled + refunds | **PASS** | 335,647 |
| 7 | rows | delivered / cancelled / refund counts equal the SQL counts | **PASS** | 316,981 / 8,661 / 10,005 |
| 8 | rows | Stage 1 audit numbers reconcile with the pipeline | **PASS** | 12 figures compared; differences: none |
| 9 | keys | one row per order_id in delivered, in cancelled, and in refund records | **PASS** |  |
| 10 | keys | delivered and cancelled order ids are disjoint | **PASS** |  |
| 11 | tests | no flagged test order id appears in any analytical table | **PASS** | 900 test ids checked |
| 12 | tests | no id starts with 'T' and no customer id contains TEST (all analytical tables) | **PASS** |  |
| 13 | refunds | no refund row (-R id) or negative GMV in delivered orders | **PASS** |  |
| 14 | refunds | delivered table has status DELIVERED only; cancelled table CANCELLED only | **PASS** |  |
| 15 | refunds | every refund links to a delivered original order | **PASS** |  |
| 16 | refunds | no duplicate original orders after aggregation | **PASS** |  |
| 17 | refunds | refund count, GMV and full/partial split agree with independent SQL | **PASS** | 10,005 refunds; full 66, partial 9939, GMV Rs3,374,553.45 |
| 18 | refunds | full + partial + unclassified + over = unique refunds | **PASS** |  |
| 19 | refunds | raw refund GMV - duplicate refund GMV = unique refund GMV | **PASS** | raw 10,128 rows |
| 20 | refunds | refunds preserved on delivered orders (sum matches) and delivered rows not multiplied | **PASS** |  |
| 21 | joins | delivered: no orphan customer/store/rider ids | **PASS** |  |
| 22 | joins | cancelled: no orphan customer/store/rider ids | **PASS** |  |
| 23 | joins | dimension keys are unique (customers, stores, riders, assignment) | **PASS** |  |
| 24 | cities | delivered: all cities canonical and equal to the store's city | **PASS** | ['Bengaluru', 'Gurugram', 'Hyderabad', 'Mumbai'] |
| 25 | cities | cancelled: all cities canonical and equal to the store's city | **PASS** | ['Bengaluru', 'Gurugram', 'Hyderabad', 'Mumbai'] |
| 26 | cities | every raw spelling is covered by the mapping (no fuzzy matching) | **PASS** |  |
| 27 | time | delivered: ts_ist equals the independent SQL conversion for every row | **PASS** | 316,981 rows |
| 28 | time | cancelled: ts_ist equals the independent SQL conversion for every row | **PASS** | 8,661 rows |
| 29 | time | refund rows: ts_ist equals the independent SQL conversion for every row | **PASS** | 10,005 rows |
| 30 | time | delivered: UTC rows moved by exactly +330 min once; IST rows by 0 (no double conversion) | **PASS** | 94,603 UTC-stamped rows |
| 31 | time | delivered: timestamps are tz-aware Asia/Kolkata and never null | **PASS** |  |
| 32 | time | delivered: hour/date/week/night/band derived from ts_ist and consistent | **PASS** |  |
| 33 | time | delivered: launch flag = ts_ist >= 28 Sep 00:00 IST, boundary clean | **PASS** |  |
| 34 | time | cancelled: UTC rows moved by exactly +330 min once; IST rows by 0 (no double conversion) | **PASS** | 2,583 UTC-stamped rows |
| 35 | time | cancelled: timestamps are tz-aware Asia/Kolkata and never null | **PASS** |  |
| 36 | time | cancelled: hour/date/week/night/band derived from ts_ist and consistent | **PASS** |  |
| 37 | time | cancelled: launch flag = ts_ist >= 28 Sep 00:00 IST, boundary clean | **PASS** |  |
| 38 | night | no night-window delivered orders before launch | **PASS** | 29,343 night orders |
| 39 | night | no night orders at night-disabled stores | **PASS** |  |
| 40 | night | no night orders outside 28 Sep-22 Nov; no delivered/cancelled order dated 23 Nov | **PASS** |  |
| 41 | night | raw_row_number points at the right line of orders.csv (delivered, cancelled, refunds) | **PASS** |  |
| 42 | money | SQL and pipeline have the same delivered orders | **PASS** | 316,981 |
| 43 | money | constants come from cost_sheet.json (0.22 / Rs7 / Rs2,300) | **PASS** |  |
| 44 | money | net revenue, rider cost, store-night allocation and margin reproduce independently | **PASS** | max abs diff net 0.0e+00, rider 0.0e+00, alloc 0.0e+00, margin 0.0e+00 |
| 45 | money | contribution margin keeps the primary (no refund adjustment) definition and refund amounts are kept separately | **PASS** |  |
| 46 | store-night | grid has every night-enabled store x every eligible date, once | **PASS** | 16 stores x 56 nights = 896 |
| 47 | store-night | total fixed cost = store-nights x Rs2,300 | **PASS** | Rs2,060,800 |
| 48 | store-night | allocated cost on orders = total fixed cost (overall) | **PASS** | allocated Rs2,060,800.00 |
| 49 | store-night | allocated cost = fixed cost in every city | **PASS** | {'Bengaluru': np.float64(515200.0), 'Gurugram': np.float64(515200.0), 'Hyderabad': np.float64(515200.0), 'Mumbai': np.float64(515200.0)} |
| 50 | store-night | each store-night with orders gives its orders exactly Rs2,300 in total | **PASS** |  |
| 51 | store-night | order-level allocation differs by store-night (not one flat average) | **PASS** | 55 distinct values |
| 52 | store-night | day orders carry no store cost | **PASS** |  |
| 53 | store-night | synthetic zero-order store-night: cost kept, spread over the same city's night orders, totals reconcile | **PASS** | emptied SGUR00 on 2026-10-24 (28 orders); share Rs0.4414 per Gurugram night order |
| 54 | experiment | one row per assigned customer, all assigned customers present | **PASS** | 42,000 |
| 55 | experiment | group sizes equal the raw assignment file | **PASS** | {'free_delivery': 21098, 'control': 20902} |
| 56 | experiment | customers with zero orders since launch stay in the table (count equals independent SQL) | **PASS** | 4,420 zero-order, 33,032 zero-night-order customers |
| 57 | experiment | customer-level order totals equal the delivered table | **PASS** |  |
| 58 | experiment | no missing values in experiment outcome columns | **PASS** |  |
| 59 | experiment | assignment date is the launch date for everyone | **PASS** |  |
| 60 | audit | duplicate log: every removed row has a different, existing retained row with the same order_id and identical business fields | **PASS** |  |
| 61 | audit | exact + re-stamped = removed duplicates; reasons recorded | **PASS** | 1,133 exact, 2,569 re-stamped |
| 62 | audit | test log: unique test ids, flagged is_test, none left in analytical tables | **PASS** | 917 raw test rows = 900 unique + 17 duplicate copies |
| 63 | audit | raw files (incl. the ZIP copy) have the same SHA-256 at the end of validation as at the start | **PASS** | 10 files |
<!-- STAGE2:END -->

## Stage 2 mutation test (src/test_validator.py), run 23 Dec
Eight deliberate corruptions of a COPY of data/clean were all caught by src/validate.py: timestamps shifted 1h on 100 rows; store-night allocation off by Rs1; refund id inside delivered orders; test customer inside delivered orders; rider cost off by 1 paisa; one assigned customer missing; experiment table with buyers only; store-night grid missing a row. Some were caught by a different check than I expected (for example the Rs1 allocation error was caught by the margin-consistency check), which is acceptable because the run still fails.

## Stage 3 validation (src/business_questions.py), run 23 Dec
31 of 31 checks pass; the full auto-generated list is in docs/09_business_metrics_validation.md. Each SQL answer is compared with an independent pandas calculation from the raw CSVs, plus reconciliation identities (night+day = total; city net GMV = overall; AOV x orders = GMV; margin = revenue - costs; fixed cost = 896 x Rs2,300 = allocated + empty-night cost; city margins add to the overall; refunds reconcile to Stage 2; Q10/Q11 equal the audit logs; Q12 has all 42,000 assigned customers).

Mutation test (src/test_business_checks.py): the unmodified copy passes, and 8 of 8 deliberate corruptions were caught (200 night orders moved to day; GMV inflated; deliveries slowed; customer ids merged; Hyderabad refunds missing; one store-night cost zeroed; buyers-only experiment table; groups relabelled). One run initially missed the GMV mutation because the test corrupted pre-launch rows that no answer uses; the mutation was retargeted and re-run.

<!-- STAGE4:BEGIN -->
## Stage 4 validation (src/validate_stage4.py)

Checks: 44; passed: 44

| # | area | check | result | detail |
|---|---|---|---|---|
| 1 | unit economics | margin build-up per period equals the independent raw-data calculation | **PASS** | night vm/order 48.7096, day 97.1743 |
| 2 | unit economics | night contribution margin = variable margin - 896 store-nights x Rs2,300 (grid derived from stores.csv and the date range) | **PASS** | fixed Rs2,060,800 over 896 |
| 3 | unit economics | night and day margin per order match Stage 3 (cross-stage consistency) | **PASS** |  |
| 4 | unit economics | gap table adds up: revenue gap + rider gap + fixed cost = contribution margin gap | **PASS** | gap -118.70 |
| 5 | unit economics | city night margins and orders per store-night equal the independent calculation; cities add up to the overall | **PASS** |  |
| 6 | unit economics | break-even orders and orders per store-night (3 refund scenarios x 5 scopes) equal fixed / variable margin per order | **PASS** |  |
| 7 | unit economics | identity: at the break-even volume total margin is exactly zero | **PASS** | 42,307.9 orders |
| 8 | unit economics | store-night profitability: count of profitable store-nights, total orders and store-night rows equal the independent calculation | **PASS** | 141 of 896 |
| 9 | unit economics | store-level total margins equal the independent calculation (16 stores) | **PASS** |  |
| 10 | unit economics | weekly night orders and variable margin equal the independent calculation and add up to the totals | **PASS** |  |
| 11 | unit economics | refund scenarios A/B/C night margin per order equal the independent calculation; A equals the primary | **PASS** |  |
| 12 | unit economics | city closure projection (3 substitution shares x 4 cities) equals the arithmetic from observed inputs | **PASS** |  |
| 13 | experiment | all assigned customers kept; group sizes equal the assignment file; zero-night-order customers are in the denominator | **PASS** | 42,000; 33,032 with no night order |
| 14 | experiment | PRIMARY: night orders per assigned customer, difference, 95% CI and p equal the hand-written Welch calculation | **PASS** | 0.7467 vs 0.6501, diff 0.0966 [0.0670, 0.1262] |
| 15 | experiment | relative lift and its log-ratio CI equal the independent calculation; lift is (free/control - 1) x 100 and matches Stage 3 Q12 | **PASS** | 14.85% |
| 16 | experiment | bootstrap CI (customers resampled) is consistent with the analytic CI | **PASS** | 5000 resamples: [0.0674, 0.1252] vs [0.0670, 0.1262] |
| 17 | experiment | permutation p-value is consistent with the Welch p-value | **PASS** | permutation 5e-05 vs Welch 1.66e-10 (20000 shuffles) |
| 18 | experiment | conversion (share with a night order): proportions, difference and z-test p equal the independent calculation | **PASS** | 0.2153 vs 0.2118 |
| 19 | experiment | day orders: difference, CI and p equal the hand-written Welch calculation | **PASS** | diff 0.0326 |
| 20 | experiment | all orders: difference, CI and p equal the hand-written Welch calculation | **PASS** | diff 0.1292 |
| 21 | experiment | night variable margin: difference, CI and p equal the hand-written Welch calculation | **PASS** | diff -12.4774 |
| 22 | experiment | night+day variable margin: difference, CI and p equal the hand-written Welch calculation | **PASS** | diff -7.4650 |
| 23 | experiment | night margin scenario B: difference, CI and p equal the hand-written Welch calculation | **PASS** | diff -12.7341 |
| 24 | experiment | night margin scenario C: difference, CI and p equal the hand-written Welch calculation | **PASS** | diff -13.6443 |
| 25 | experiment | cancelled night orders per assigned customer (guardrail) equal the independent calculation from the raw file | **PASS** | 0.0330 vs 0.0266 |
| 26 | experiment | Holm-adjusted p-values for the secondary family equal an independent Holm implementation | **PASS** | 5 secondary outcomes |
| 27 | experiment | adjusted effects and HC3 standard errors equal statsmodels' HC3 (independent implementation), 5 outcomes | **PASS** |  |
| 28 | experiment | the baseline imbalance does not drive the primary result (adjusted and unadjusted differ by < 5%) | **PASS** | +0.38% |
| 29 | experiment | baseline imbalance (share with a pre-launch order): proportions and two-proportion p equal the independent calculation; sample-ratio test | **PASS** | 1.05 pp |
| 30 | experiment | conversion x frequency decomposition: night orders per buyer and the log-lift shares add up to 100% | **PASS** |  |
| 31 | experiment | weekly effects (8 weeks): rates, differences, CIs, p-values and order counts equal the independent calculation | **PASS** |  |
| 32 | experiment | fading test: first-half effect, second-half effect and their change (customer-level Welch) equal the independent calculation; the change equals e2 - e1 | **PASS** | change -0.0477 [-0.0637, -0.0317] |
| 33 | experiment | fading slope (treatment x week) and its cluster-robust SE equal a hand-written cluster-robust regression | **PASS** | slope -0.00337/week, SE 0.00045 |
| 34 | experiment | subgroup effects (4 cities, 2 pre-launch activity groups) equal the independent calculation and each dimension partitions all customers | **PASS** |  |
| 35 | experiment | guardrails (night AOV, on-time %, refund rate) by group equal the independent calculation and the CIs bracket the estimate | **PASS** |  |
| 36 | financial | observed night fees: control pays exactly Rs25 and free_delivery exactly Rs0 on every night order (the Rs25 waiver is observed, not assumed) | **PASS** |  |
| 37 | financial | waived fee = Rs25 x free-group night orders; incremental orders = n_free x (rate_free - rate_control) | **PASS** | Rs393,850; 2,038 extra orders |
| 38 | financial | ITT effect on night variable margin (Rs, 8 weeks) equals n_free x difference in customer means; Welch CI equals the hand-written one | **PASS** | Rs-263,248 |
| 39 | financial | three-part decomposition (volume + fee waiver + mix) is recomputed independently and adds up to the total effect | **PASS** | 126,300 -393,850 4,302 |
| 40 | financial | break-even lift = control margin per order / free margin per order - 1; at that lift the effect is zero | **PASS** | 66.4% |
| 41 | financial | weekly financial effect equals the independent calculation and the 8 weeks add up to the total | **PASS** |  |
| 42 | financial | whole-business scenarios: all-control and all-free night margin equal arm mean x all customers - fixed cost; 'as observed' equals the observed night margin | **PASS** | control -368,266; free -892,316 |
| 43 | financial | scenario identity: all-control margin minus observed margin equals minus the free-group ITT effect on night variable margin | **PASS** | Rs263,248 |
| 44 | reproducibility | random seed, bootstrap and permutation counts recorded; outputs exist for the dashboard (CSV + JSON) | **PASS** | 5000 bootstrap / 20000 permutations |
<!-- STAGE4:END -->

## Stage 4 mutation test (src/test_stage4_checks.py), run 24 Dec
The unmodified copy passes unit_economics.py, experiment_analysis.py and validate_stage4.py in FAST mode. 11 of 11 deliberate corruptions of a COPY of data/clean were caught: free-group night fee set to Rs25 (consistent change; stopped by the fee-encoding assertion); night net revenue inflated; rider cost wrong; free-group night orders moved to another week; night refunds removed; experiment table with buyers only; 500 control customers relabelled; night order counts bumped for 300 customers; one store-night cost set to 0; half of the cancelled orders deleted; free group's day fee set to Rs0 (consistent change; stopped by the day-fee assertion). Some corruptions were stopped by the analysis scripts' own assertions and others only by the independent validator, which is the intended defence in depth. Two early fee corruptions were inconsistent (fee changed without net revenue) and were caught by the net-revenue identity; they were rewritten as noted in AI_USAGE_LOG.md.
Regression: after Stage 4 the Stage 2 validator (63 checks) and the Stage 3 runner (31 checks) were re-run and still pass.

<!-- STAGE5:BEGIN -->
## Stage 5 validation (src/validate_dashboard.py)

Checks: 66; passed: 66

| # | area | check | result | detail |
|---|---|---|---|---|
| 1 | A bundle | bundle passes the app's own integrity validation (checksums, columns, ranges, cross-file consistency) | **PASS** | [] |
| 2 | A bundle | every file in the bundle is listed in the manifest with a matching independent SHA-256, and nothing else is in the folder | **PASS** | 32 files |
| 3 | A bundle | every Stage 3 / Stage 4 file in the bundle is byte-identical to the validated original in outputs/ | **PASS** | 30 files compared |
| 4 | A bundle | the cube equals an independent DuckDB aggregation of the row-level data in every one of its cells | **PASS** | 320 cells |
| 5 | A bundle | repeat-customer counts equal an independent SQL count for EVERY (week, hour-band) scope and city x group cell the app offers | **PASS** | 82 scopes |
| 6 | B reconciliation | app starts with no exception and no error message | **PASS** | [] |
| 7 | B reconciliation | Executive overview KPIs equal the Stage 4 files (night/day margin, total night result, break-even, lift, free-delivery effect) | **PASS** | -21.52 / -631,513.43 |
| 8 | B reconciliation | displayed overview metric text equals the formatted validated values | **PASS** | −₹6,31,513 |
| 9 | B reconciliation | default night filter view equals the validated Stage 3 answers (Q3 orders, Q4 AOV, Q5 on-time, Q6 margin, Q8 repeat, Q9 refund rate) | **PASS** | 29,343 orders, margin/order -21.5218 |
| 10 | C filters | app KPIs equal the independent SQL calculation: default (all, since launch, all hours, both groups) | **PASS** | 173,726 orders; repeat 31,717/37,580 |
| 11 | C filters |   displayed metric text matches (default (all, since launch, all hours, both groups)) | **PASS** |  |
| 12 | C filters | app KPIs equal the independent SQL calculation: Hyderabad only, night, since launch | **PASS** | 5,061 orders; repeat 1,321/1,560 |
| 13 | C filters |   displayed metric text matches (Hyderabad only, night, since launch) | **PASS** |  |
| 14 | C filters | app KPIs equal the independent SQL calculation: Mumbai + Gurugram, day, week 13 | **PASS** | 8,693 orders; repeat 1,719/6,476 |
| 15 | C filters |   displayed metric text matches (Mumbai + Gurugram, day, week 13) | **PASS** |  |
| 16 | C filters | app KPIs equal the independent SQL calculation: all cities, week 12, night, free delivery only | **PASS** | 1,908 orders; repeat 286/1,579 |
| 17 | C filters |   displayed metric text matches (all cities, week 12, night, free delivery only) | **PASS** |  |
| 18 | C filters | app KPIs equal the independent SQL calculation: all cities, all 16 weeks, all hours | **PASS** | 316,981 orders; repeat 37,611/40,334 |
| 19 | C filters |   displayed metric text matches (all cities, all 16 weeks, all hours) | **PASS** |  |
| 20 | C filters | app KPIs equal the independent SQL calculation: pre-launch week 3, daytime | **PASS** | 16,127 orders; repeat 2,898/12,476 |
| 21 | C filters |   displayed metric text matches (pre-launch week 3, daytime) | **PASS** |  |
| 22 | C filters | app KPIs equal the independent SQL calculation: Bengaluru, late evening, control only, since launch | **PASS** | 2,397 orders; repeat 416/1,882 |
| 23 | C filters |   displayed metric text matches (Bengaluru, late evening, control only, since launch) | **PASS** |  |
| 24 | C filters | app KPIs equal the independent SQL calculation: Bengaluru + Hyderabad, week 16, late evening | **PASS** | 952 orders; repeat 30/920 |
| 25 | C filters |   displayed metric text matches (Bengaluru + Hyderabad, week 16, late evening) | **PASS** |  |
| 26 | C filters | app KPIs equal the independent SQL calculation: Gurugram, week 9 (launch week), night, control | **PASS** | 251 orders; repeat 30/215 |
| 27 | C filters |   displayed metric text matches (Gurugram, week 9 (launch week), night, control) | **PASS** |  |
| 28 | C filters | app KPIs equal the independent SQL calculation: week 1, all hours, free delivery only, Mumbai | **PASS** | 2,756 orders; repeat 518/2,082 |
| 29 | C filters |   displayed metric text matches (week 1, all hours, free delivery only, Mumbai) | **PASS** |  |
| 30 | C filters | empty scope (night orders before launch): no exception, a clear warning, zero orders, no KPI tiles | **PASS** | No delivered orders match these filters (for example, night orders do  |
| 31 | C filters | no city selected: no exception and a clear warning | **PASS** |  |
| 32 | C filters | changing one filter at a time changes the result in the expected direction (all > night > night in one city) | **PASS** | 173,726 > 29,343 > 8,973 |
| 33 | C filters | store-night drill-down equals independent calculation: All cities, Since launch (weeks 9-16) | **PASS** | 29,343 orders over 896 store-nights |
| 34 | C filters | store-night drill-down equals independent calculation: Gurugram, Week 14 | **PASS** | 654 orders over 28 store-nights |
| 35 | C filters | store-night drill-down equals independent calculation: Mumbai, Since launch (weeks 9-16) | **PASS** | 8,973 orders over 224 store-nights |
| 36 | C filters | store drill-down (select a store) renders without error | **PASS** |  |
| 37 | D simulator | simulator function equals an independent re-implementation on 12 random input sets (cities, volume, fee mode, fee, fixed cost, rider cost, refund scenario, substitution) | **PASS** |  |
| 38 | D simulator | default inputs reproduce the validated observed night result exactly (orders, fixed cost, margin) | **PASS** | -631,513.43 |
| 39 | D simulator | property: at the reported break-even volume change the projected night margin is zero | **PASS** | 44.18% |
| 40 | D simulator | properties: margin rises with volume; a Rs10 higher fee adds exactly orders x Rs10; doubling fixed cost lowers margin by the fixed cost | **PASS** |  |
| 41 | D simulator | stopping night service in a city removes its orders and fixed cost; shifted orders earn the city's day margin | **PASS** |  |
| 42 | D simulator | app simulator page at its defaults shows the validated observed night result | **PASS** |  |
| 43 | D simulator | preset 'Everyone pays ₹25' lands within 1.5% of fixed cost of the Stage 4 randomised-arm projection | **PASS** | -363,460 vs -368,266 |
| 44 | D simulator | preset 'Everyone free (₹0)' lands within 1.5% of fixed cost of the Stage 4 randomised-arm projection | **PASS** | -896,059 vs -892,316 |
| 45 | D simulator | preset 'Break-even volume at ₹25' gives a night margin within ₹5,000 of zero | **PASS** | -656 |
| 46 | D simulator | driving the real widgets (cities, volume, fixed cost) gives the independent result | **PASS** | 148,183.03 |
| 47 | D simulator | no city selected in the simulator: warning, no exception | **PASS** |  |
| 48 | E invalid data | app refuses broken data gracefully: a required file is missing | **PASS** | The dashboard data failed its integrity checks, so no numbers are shown. - Required data f |
| 49 | E invalid data | app refuses broken data gracefully: the manifest is missing | **PASS** | The dashboard data failed its integrity checks, so no numbers are shown. - Data bundle not |
| 50 | E invalid data | app refuses broken data gracefully: a required column is missing | **PASS** | The dashboard data failed its integrity checks, so no numbers are shown. - dashboard_cube. |
| 51 | E invalid data | app refuses broken data gracefully: missing values in a measure | **PASS** | The dashboard data failed its integrity checks, so no numbers are shown. - dashboard_cube. |
| 52 | E invalid data | app refuses broken data gracefully: negative values in a measure | **PASS** | The dashboard data failed its integrity checks, so no numbers are shown. - dashboard_cube. |
| 53 | E invalid data | app refuses broken data gracefully: a file changed after the validated build (checksum) | **PASS** | The dashboard data failed its integrity checks, so no numbers are shown. - File changed af |
| 54 | E invalid data | app refuses broken data gracefully: an unknown city | **PASS** | The dashboard data failed its integrity checks, so no numbers are shown. - Unknown city in |
| 55 | E invalid data | app refuses broken data gracefully: a customer id column sneaks in | **PASS** | The dashboard data failed its integrity checks, so no numbers are shown. - dashboard_repea |
| 56 | E invalid data | app refuses broken data gracefully: an order id appears in a text field | **PASS** | The dashboard data failed its integrity checks, so no numbers are shown. - experiment_desi |
| 57 | E invalid data | app refuses broken data gracefully: cube disagrees with the validated Stage 4 figure | **PASS** | The dashboard data failed its integrity checks, so no numbers are shown. - Night orders in |
| 58 | F privacy | no customer, order, rider or refund identifiers and no row-level columns anywhere in the data bundle (independent scan) | **PASS** | [] |
| 59 | F privacy | bundle contains only CSV/JSON (no Parquet, pickle or raw files); smallest cube cell shows aggregates only | **PASS** | 229 KB in total; smallest cube cell 140 orders |
| 60 | F privacy | dashboard code never reads raw, Stage 2 or row-level data (no references to data/clean, raw/, parquet, customer_id, order_id) | **PASS** |  |
| 61 | F privacy | every page renders without exception and no identifier appears in any rendered text or table (7 pages) | **PASS** | 81 distinct table columns inspected |
| 62 | F privacy | the app runs all pages from a copy containing ONLY the dashboard folder (no raw data, no Stage 2 outputs, no outputs/ folder) | **PASS** |  |
| 63 | G startup | `streamlit run dashboard/app.py` starts headless from an isolated copy, health endpoint says ok, page is served, no traceback in the server log | **PASS** | port 41381, health='ok' |
| 64 | H deployment | deployment files: dashboard/requirements.txt (streamlit, pandas, numpy, plotly), .streamlit/config.toml (headless, no usage stats), no secrets, data bundle not git-ignored | **PASS** |  |
| 65 | H formatting | Indian rupee formatting: 9 test vectors (lakh/crore grouping, negatives, zero) | **PASS** |  |
| 66 | H formatting | compact and percent formatting; parser round-trips the formatted text | **PASS** |  |
<!-- STAGE5:END -->

## Stage 5 mutation test (src/test_dashboard_checks.py), run 25 Dec
The unmodified copy of dashboard/ passes the full 66-check validation. 16 of 16 deliberate corruptions were caught: on-time denominator off by one; experiment-group filter ignored; repeat rate fixed to the all-weeks scope; simulator fixed cost 10% low; refund drag halved; Indian rupee grouping broken; drill-down ignoring the week filter; overview showing the day margin as the night margin; wrong fee in a preset; checksum verification disabled; row-level deny-list weakened; a syntax error; one cube cell changed by 5 orders; one repeat-customer count changed; a Stage 4 CSV value changed by 0.1%; a whole city dropped from the cube. (Data corruptions were re-signed in the manifest so only content checks could catch them.) One run of my own test script initially crashed because it tried to scale an integer column; it was fixed and re-run.
Regression after Stage 5 (final run, 25 Dec): Stage 2 validator 63 of 63, Stage 3 runner 31 of 31, Stage 4 validator 44 of 44 and the Stage 5 validator 66 of 66 all pass.

<!-- STAGE6:BEGIN -->
## Stage 6 validation (src/validate_report.py)

Checks: 19; passed: 18

| # | area | check | result | detail |
|---|---|---|---|---|
| 1 | A structure | all five deliverable files exist (memo md/pdf, report md/pdf, claims registry) | **PASS** | [] |
| 2 | A structure | memo PDF is exactly one page | **PASS** | 1 page(s) |
| 3 | A structure | report PDF has a realistic length (5 to 14 pages) and starts with the memo | **PASS** | 7 pages |
| 4 | A structure | memo contains every required element (recommendation, performance, free delivery, cities, uncertainty, risks, 30/60/90, decision) | **PASS** | [] |
| 5 | A structure | report contains all 13 required sections | **PASS** | [] |
| 6 | A structure | report answers all 12 business questions (rows 1 to 12 in order) | **PASS** | ['1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11', '12'] |
| 7 | A structure | the memo text is embedded verbatim in the report (Part A) | **PASS** |  |
| 8 | A structure | break-even section keeps four distinct measures with their denominators | **PASS** |  |
| 9 | B numbers | the registry covers every independently recomputed figure (70 of them) and nothing registered is unchecked or missing | **PASS** | [] |
| 10 | B numbers | every registered figure equals the raw-data recomputation AND its printed text equals the independently formatted value (incl. rounding) | **PASS** | [] |
| 11 | B numbers | figures outside the recomputation list are only per-city uplift cells (checked next) | **PASS** | [] |
| 12 | B numbers | per-city volume change needed equals the independent calculation | **PASS** |  |
| 13 | D consistency | the registry's in-memo / in-report flags agree with the documents (a figure cannot silently disappear or change) | **PASS** |  |
| 14 | D consistency | every figure that was printed in Part B (the detailed analysis) at build time is still printed there | **PASS** | [] |
| 15 | D consistency | memo PDF contains every figure the memo markdown uses, in the same text | **PASS** | [] |
| 16 | D consistency | report PDF contains every registered figure the report markdown uses | **PASS** | [] |
| 17 | D consistency | memo PDF text matches the memo markdown (numbers and headings) | **PASS** |  |
| 18 | D consistency | the memo PDF and the memo markdown contain exactly the same money, percentage and decimal numbers (counted occurrence by occurrence) | **PASS** | {} |
| 19 | D consistency | the report PDF and the report markdown contain exactly the same money, percentage and decimal numbers (counted occurrence by occurrence) | **FAIL** | {'₹17,816': 1, '₹2,65,380': 1, '₹2,63,896': 1, '₹84,422': 1} |
<!-- STAGE6:END -->
