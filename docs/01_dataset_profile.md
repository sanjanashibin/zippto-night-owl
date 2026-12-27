## cost_rider_by_hour.csv
- rows: **24**, columns: **2**

| column | blank/missing | unique | numeric summary | top values |
|---|---:|---:|---|---|
| hour | 0 | 24 | {'min': np.int64(0), 'max': np.int64(23), 'mean': np.float64(11.5), 'non_numeric': 0} |  |
| rider_cost_per_order | 0 | 3 | {'min': np.float64(34.0), 'max': np.float64(58.0), 'mean': np.float64(39.333), 'non_numeric': 0} | `34.0`:16, `58.0`:4, `42.0`:4 |

- values with leading/trailing whitespace: none
- first column `hour`: unique 24 of 24 rows (duplicated rows by this key: 0)

## customers.csv
- rows: **42,000**, columns: **3**

| column | blank/missing | unique | numeric summary | top values |
|---|---:|---:|---|---|
| customer_id | 0 | 42,000 |  |  |
| city | 0 | 4 |  | `Bengaluru`:14374, `Mumbai`:12641, `Gurugram`:7527, `Hyderabad`:7458 |
| signup_date | 0 | 400 |  |  |

- values with leading/trailing whitespace: none
- first column `customer_id`: unique 42,000 of 42,000 rows (duplicated rows by this key: 0)
- `signup_date` raw-string min / max: 2025-06-30 / 2026-08-03

## experiment_assignment.csv
- rows: **42,000**, columns: **3**

| column | blank/missing | unique | numeric summary | top values |
|---|---:|---:|---|---|
| customer_id | 0 | 42,000 |  |  |
| experiment_group | 0 | 2 |  | `free_delivery`:21098, `control`:20902 |
| assigned_at | 0 | 1 |  | `2026-09-28`:42000 |

- values with leading/trailing whitespace: none
- first column `customer_id`: unique 42,000 of 42,000 rows (duplicated rows by this key: 0)
- `assigned_at` raw-string min / max: 2026-09-28 / 2026-09-28

## orders.csv
- rows: **340,249**, columns: **15**

| column | blank/missing | unique | numeric summary | top values |
|---|---:|---:|---|---|
| order_id | 0 | 336,547 |  |  |
| customer_id | 0 | 40,403 |  |  |
| store_id | 0 | 28 |  |  |
| rider_id | 0 | 240 |  |  |
| city | 0 | 13 |  | `Bengaluru`:80300, `Mumbai`:72839, `Gurugram`:42640, `Hyderabad`:42111, `Bombay`:15687, `mumbai`:15577, `bengaluru `:11624, `Bangalore`:11578, `BLR`:11501, `Gurgaon`:9228, `gurugram`:9088, `hyderabad `:9041, `Hyd`:9035 |
| created_at | 0 | 333,070 |  |  |
| source_system | 0 | 2 |  | `app`:238025, `legacy_pos`:102224 |
| status | 0 | 3 |  | `DELIVERED`:321328, `REFUNDED`:10128, `CANCELLED`:8793 |
| gmv | 0 | 105,242 | {'min': np.float64(-3166.67), 'max': np.float64(4088.4), 'mean': np.float64(538.103), 'non_numeric': 0} |  |
| discount | 0 | 5,120 | {'min': np.float64(0.0), 'max': np.float64(75.0), 'mean': np.float64(11.347), 'non_numeric': 0} |  |
| delivery_fee | 0 | 3 | {'min': np.float64(0.0), 'max': np.float64(25.0), 'mean': np.float64(14.24), 'non_numeric': 0} | `15.0`:299102, `0.0`:26806, `25.0`:14341 |
| promo_code | 280,899 | 3 |  | ``:280899, `SAVE15`:53726, `NIGHT15`:5624 |
| promised_minutes | 0 | 2 | {'min': np.int64(10), 'max': np.int64(15), 'mean': np.float64(10.476), 'non_numeric': 0} | `10`:307854, `15`:32395 |
| delivered_minutes | 18,921 | 25 | {'min': np.float64(4.0), 'max': np.float64(27.0), 'mean': np.float64(9.436), 'non_numeric': 0} |  |
| is_test | 0 | 2 |  | `False`:339332, `True`:917 |

- values with leading/trailing whitespace: {'city': 20665}
- first column `order_id`: unique 336,547 of 340,249 rows (duplicated rows by this key: 3,702)
- `created_at` raw-string min / max: 2026-08-03 06:00:31 / 2026-11-23 04:33:26

## riders.csv
- rows: **240**, columns: **2**

| column | blank/missing | unique | numeric summary | top values |
|---|---:|---:|---|---|
| rider_id | 0 | 240 |  |  |
| city | 0 | 4 |  | `Bengaluru`:60, `Mumbai`:60, `Gurugram`:60, `Hyderabad`:60 |

- values with leading/trailing whitespace: none
- first column `rider_id`: unique 240 of 240 rows (duplicated rows by this key: 0)

## stores.csv
- rows: **28**, columns: **3**

| column | blank/missing | unique | numeric summary | top values |
|---|---:|---:|---|---|
| store_id | 0 | 28 |  |  |
| city | 0 | 4 |  | `Bengaluru`:7, `Mumbai`:7, `Gurugram`:7, `Hyderabad`:7 |
| night_enabled | 0 | 2 |  | `True`:16, `False`:12 |

- values with leading/trailing whitespace: none
- first column `store_id`: unique 28 of 28 rows (duplicated rows by this key: 0)

## cost_sheet.json
```json
{
  "gross_margin_on_goods": 0.22,
  "packaging_cost_per_order": 7.0,
  "night_store_cost_per_store_per_night_inr": 2300.0,
  "notes": "Net revenue = 22% of (GMV - discount) + delivery fee. Night store cost applies to night-enabled stores for every night (00:00-04:00 IST) since launch, spread over that store-night's orders."
}
```

## README.md  (11 lines, 810 chars) - read in full, see raw/README.md

## questions.md  (22 lines, 1811 chars) - read in full, see raw/questions.md

## Keys, README/brief comparison, relationships

| table | candidate primary key | foreign keys |
|---|---|---|
| orders | order_id is NOT unique in raw (duplicates); unique after dedup. Refund rows use `<orig>-R` | customer_id, store_id, rider_id |
| customers | customer_id | - |
| experiment_assignment | customer_id (1:1 with customers) | customer_id -> customers |
| stores | store_id | - |
| riders | rider_id | - |
| cost_rider_by_hour | hour | - |

| claim | source | actual | match? |
|---|---|---|---|
| ~340,000 raw order rows | README | 340,249 | yes |
| ~300,000 orders | brief | 340,249 raw; far fewer after cleaning (see Output 2 waterfall) | consistent if brief means cleaned |
| 16 weeks from 3 Aug 2026 | README | 2026-08-03 .. 2026-11-22 (IST) | yes |
| 4 cities | brief | 4 canonical cities (13 raw spellings) | yes |
| random half free delivery | brief | 21,098 / 20,902 | yes (SRM test in Output 2) |
| data files unchanged from v1 | README | cannot verify (no v1 supplied) | n/a |

```mermaid
erDiagram
  CUSTOMERS ||--|| EXPERIMENT_ASSIGNMENT : has
  CUSTOMERS ||--o{ ORDERS : places
  STORES ||--o{ ORDERS : fulfils
  RIDERS ||--o{ ORDERS : delivers
  ORDERS ||--o| REFUND_ROWS : 'order_id-R'
```