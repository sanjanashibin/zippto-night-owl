# Zippto Night Owl: are late-night orders making or losing money?
AccioJob India AI Open Challenge, Round 2 (Data Analyst, Build). Python, pandas, DuckDB SQL.

The dataset is not in this repository (row-level data). Put the unzipped dataset in `raw/` first.

```bash
pip install -r requirements.txt
python src/clean.py               # raw/ -> data/clean (Parquet) + data/audit
python src/validate.py            # 63 independent checks on the cleaned data
python src/business_questions.py  # the 12 answers: queries/*.sql -> outputs/ and docs/07, docs/09 (31 checks)
python src/unit_economics.py       # Stage 4: night vs day, cities, break-even  -> outputs/stage4, docs/11
python src/experiment_analysis.py  # Stage 4: free-delivery experiment (about 1 minute) -> outputs/stage4, docs/12
python src/validate_stage4.py      # 44 independent checks
python src/test_validator.py && python src/test_business_checks.py && python src/test_stage4_checks.py   # prove the checks can fail (the last one takes about 2 minutes)
```
Answers: `docs/07_business_questions.md`, `outputs/business_questions.csv`. Method: `docs/03_cleaning_methodology.md`.

Stage 4 results: `docs/11_unit_economics.md`, `docs/12_experiment_analysis.md`, `docs/13_stage4_recommendation.md`; dashboard-ready tables in `outputs/stage4/`.

## Dashboard (Stage 5)
```bash
pip install -r dashboard/requirements.txt
streamlit run dashboard/app.py                        # needs only the dashboard/ folder
python src/build_dashboard_data.py                    # rebuild dashboard/data after Stages 2-4
python src/validate_dashboard.py                      # 66 independent checks (~30 s)
python src/test_dashboard_checks.py                   # 16 deliberate corruptions must be caught (~4 min; slices: 0:5 5:11 11:16)
```
Guide: `docs/14_dashboard_guide.md`. Static preview: `docs/dashboard_preview.html`.
