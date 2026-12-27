# PROJECT STATUS (25 Dec 2026)

## Current stage
Stage 5 (interactive dashboard) COMPLETE and validated locally. Not deployed, not published. Waiting for your review before the CFO memo (Stage 6).

## Done
- Stages 1-4 (approved): audit, cleaning pipeline, 12 business questions, unit economics and experiment analysis
- Stage 5: dashboard/ (app.py, lib/, data/ bundle, requirements, Streamlit config); src/build_dashboard_data.py; docs/14_dashboard_guide.md; docs/dashboard_preview.html
- Validation: src/validate_dashboard.py (66 checks); src/test_dashboard_checks.py (16 of 16 corruptions caught); Stage 2/3/4 validators re-run

## Dashboard in one line
7 pages (Executive overview, Unit economics, Experiment analysis, City & store performance with filters and drill-down, Scenario simulator, Recommendations, Data & definitions); reads only aggregated, checksummed data.

## Run
pip install -r dashboard/requirements.txt && streamlit run dashboard/app.py

## Not started (by design)
CFO memo (Stage 6), deployment, GitHub publishing, bonus analysis

## Waiting for you
- Review the dashboard and the recommendation wording
- Approve deployment (Streamlit Community Cloud settings in docs/14) and decide when to publish
- Git: still not a repository; create the GitHub repo yourself; commit dashboard/data (it is aggregated and safe)
- Confirm 26 vs 27 Dec deadline with support
- Write your own notes in AI_USAGE_LOG.md (TODO at the bottom)
