# Student Performance and Attendance Analytics Warehouse (v2.0)

End-to-end **Data Engineering, Oracle PL/SQL Warehouse, Statistical Analytics & Business Intelligence** capstone project covering **120 students**, **3 departments (CSE, ECE, IT)**, **2 sections (A, B)**, **5 core subjects (Internal 30 + External 70)**, and **2 academic terms (`2025-S3` & `2026-S4` — 1,200 verified exam records)**.

> **Verification Seal:** `1,207 → 1,200` Marks Reconciliation PASS • `243 → 240` Attendance Reconciliation PASS • `29` Anomalies Audited • **`120 / 120` Python↔SQL Exact Parity (0 Mismatches)** • **`18 / 18` Automated Unit Tests PASS**  
> **GitHub Repository:** https://github.com/ANURAGSINGHCHAUHAN6386/Hcl-project

## Repository Structure

```text
student-performance-attendance-dashboard/
├── README.md
├── Anurag_Singh_Chauhan_Final_Project_Report.pdf   # Executive PDF Report
├── config/
│   └── grading_policy.json                         # Parameterized grading & risk rules
├── data/
│   ├── raw/                                        # Raw dirty CSV inputs (1,207 marks / 243 att)
│   ├── processed/                                  # Clean star-schema CSVs, JSON audits & stats
│   └── warehouse.db                                # Live SQLite 3.50 mirror of Oracle Star Schema
├── python/
│   ├── generate_raw_data.py                        # Deterministic multi-term dirty data generator
│   ├── clean_and_merge.py                          # Production CLI ETL (logging + reconciliation)
│   ├── verify_sql_parity.py                        # SQL loader + 120/120 Python↔SQL parity check
│   ├── build_charts_and_dashboard.py               # 8 publication charts + interactive HTML BI
│   └── build_pdf_report.py                         # Publication-grade PDF generator
├── sql/
│   ├── 01_ddl_star_schema.sql                      # Oracle 19c/21c DDL (9 tables + 6 indexes)
│   ├── 02_seed_and_load.sql                        # Idempotent MERGE seeds & external table loads
│   ├── 03_pkg_student_grading.sql                  # PL/SQL Package + Autonomous Audit Logging
│   ├── 04_analytical_queries_and_views.sql         # 5 BI views + 5 executive window-function queries
│   └── loader/                                     # SQL*Loader control files (.ctl)
├── tests/
│   └── test_pipeline.py                            # 18 automated unittest checks
├── powerbi/
│   ├── dax_measures.dax                            # 20+ DAX measures (What-If + RANKX + ToT)
│   ├── theme_hcl_executive.json                    # Importable Power BI corporate JSON theme
│   └── MODEL_RELATIONSHIPS.md                      # Relationship matrix & 4-page build spec
├── dashboard/
│   └── index.html                                  # Standalone interactive offline BI dashboard
├── logs/
│   └── etl_run.log                                 # Real captured ETL run log
└── docs/
    ├── charts/                                     # 8 high-resolution 240-DPI PNG charts
    ├── execution_logs/                             # Real SQL parity & unit test stdout captures
    └── handcheck_25_students.csv                   # 25-student edge-case manual audit
```

## Quick Start (Reproducible End-to-End Run)

```bash
# 1. Generate raw dirty datasets (optional; raw CSVs are included)
python python/generate_raw_data.py --out-dir data/raw

# 2. Execute production ETL pipeline
python python/clean_and_merge.py --data-dir data/raw --out-dir data/processed --config config/grading_policy.json --log-dir logs

# 3. Build SQLite mirror warehouse & verify 120/120 Python <-> SQL parity
python python/verify_sql_parity.py

# 4. Run automated unit & integration test suite (18 tests)
python -m unittest discover -s tests -v

# 5. Generate charts & interactive browser dashboard
python python/build_charts_and_dashboard.py

# 6. Open dashboard/index.html in any browser (works fully offline!)
```

## Oracle 19c / 21c Deployment Order
1. `sql/01_ddl_star_schema.sql` — Creates 4 dimensions, 3 facts, 2 governance tables, and 6 indexes.
2. `sql/02_seed_and_load.sql` — Idempotent `MERGE INTO` seeds, external tables, and fact loads.
3. `sql/03_pkg_student_grading.sql` — Compiles `PKG_STUDENT_GRADING` and executes for `2025-S3` & `2026-S4`.
4. `sql/04_analytical_queries_and_views.sql` — Creates 5 reporting views and runs analytical queries.

## Power BI Setup
1. Open Power BI Desktop → **Get Data → Text/CSV** and load CSVs from `data/processed/`.
2. Configure relationships per `powerbi/MODEL_RELATIONSHIPS.md`.
3. Import `powerbi/theme_hcl_executive.json` (**View → Themes → Browse for themes**).
4. Paste measures from `powerbi/dax_measures.dax` and add the `ThresholdParam` What-If slider (`60–85`).

## License & Author
**Author:** Anurag Singh Chauhan  
**Domain:** HR & Education Analytics • End-to-End Data Engineering & BI Capstone (v2.0)
