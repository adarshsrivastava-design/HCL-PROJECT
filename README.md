# IPL Player Performance Analytics Dashboard (2008–2026)

An industry-grade, end-to-end **Sports & Entertainment BI Engineering** project covering **1,243 IPL matches** and **295,732 ball-by-ball deliveries** (`2008–2026`). Built with a Python Star-Schema ETL pipeline, Oracle SQL DDL/views/ranking queries, Power BI modeling & DAX assets, and an interactive HTML dashboard replica, reconciled **100%** against official IPL statistics.

---

## Measurable Acceptance Criteria — Verified Status

| Criterion | Implementation & Verification | Status |
| :--- | :--- | :--- |
| **Runs, Average & SR accurate for 5 players** | Automated assertions in [`src/clean_ipl_data.py`](src/clean_ipl_data.py) & [`src/verify_stats_and_sql.py`](src/verify_stats_and_sql.py) for `V Kohli`, `RG Sharma`, `MS Dhoni`, `JJ Bumrah`, `YS Chahal` | **PASSED (100%)** |
| **Not-out innings edge cases** | Includes non-striker-only appearances (`348` zero-ball innings) & excludes `retired hurt` (`19` rows) from dismissals while counting `retired out` (`6` rows) | **PASSED** |
| **Ties in rank** | Dual window ranking (`RANK()` vs `DENSE_RANK()` + `ROW_NUMBER()` tiebreakers) verified on tied Orange/Purple Cap races (`2015`, `2016`, `2023`, `2024`, `2026`) | **PASSED** |
| **Missing / non-legal balls data** | Separates wides (`9,876`) vs no-balls (`1,226`) for batter balls faced vs bowler legal balls; `NULLIF` guards prevent divide-by-zero on `348` zero-ball batting & `1` zero-ball bowling innings | **PASSED** |
| **Top Performers by Season** | Season Orange Cap & Purple Cap views (`vw_season_top_performers`), DAX rank measures, and Season Leaderboard page | **PASSED** |
| **Player Comparison Page** | `vw_player_comparison` Oracle view, disconnected slicer DAX (`TREATAS`), and Head-to-Head Comparison page in [`dashboard/index.html`](dashboard/index.html) | **PASSED** |

---

## Project Architecture & Deliverables

```text
ipl-player-performance-dashboard/
├── docs/
│   ├── problem_statement_and_kpis.md       # Business problem, exact KPI math & cricket edge-case specs
│   ├── star_schema_erd.md                  # Kimball Star-Schema Mermaid ERD & grain/relationship rules
│   ├── data_quality_report.md              # Full raw-to-clean audit & 5-player official verification
│   └── insights_summary.md                 # Season caps, death-over specialists & toss insights
├── data/
│   ├── raw/ipl_csv2.zip                    # Official Cricsheet IPL ball-by-ball archive (2008–2026)
│   └── processed/                          # 8 Star-Schema CSVs + DQ JSON + verification CSV
├── src/
│   ├── clean_ipl_data.py                   # Python ETL: standardization, edge-case logic & star-schema export
│   ├── verify_stats_and_sql.py             # SQLite SQL parity runner & automated assertion suite
│   └── build_dashboard_data.py             # Generates dashboard/ipl_data.js from processed Star Schema
├── notebooks/
│   └── ipl_cleaning_and_eda.ipynb          # Reproducible Jupyter notebook for cleaning & EDA
├── sql/oracle/
│   ├── 01_ddl.sql                          # Oracle 19c/21c/23ai DDL (PKs, FKs, checks, indexes)
│   ├── 02_load_instructions_and_ctl.sql    # SQL*Loader .ctl templates & post-load stats/audit
│   ├── 03_views.sql                        # 7 analytical views (career, season, phases, comparison)
│   └── 04_queries_ranking_and_verification.sql # 5-player check, RANK/DENSE_RANK ties, phase queries
├── powerbi/
│   ├── ipl_theme.json                      # Custom IPL Dark & Gold Power BI theme
│   ├── power_query.m                       # Power Query M scripts for Star Schema ingestion
│   ├── measures.dax                        # Complete DAX measure suite (Cards, RANKX, TREATAS Compare)
│   └── powerbi_build_guide.md              # Step-by-step Power BI Desktop assembly & layout spec
└── dashboard/
    ├── index.html                          # Standalone interactive web dashboard (mirrors Power BI pages)
    └── ipl_data.js                         # Pre-aggregated JSON bundle powering the dashboard
```

> **Note on `.pbix` Packaging:** Power BI Desktop is Windows-only and `.pbix` files embed a proprietary compressed VertiPaq `DataModel` binary. This repository ships the complete Power BI implementation kit (`powerbi/ipl_theme.json`, `power_query.m`, `measures.dax`, `powerbi_build_guide.md`) alongside a zero-dependency interactive HTML dashboard ([`dashboard/index.html`](dashboard/index.html)) built directly from the verified Star Schema.

---

## 5-Player Official Reconciliation

| Player | Inns | NO | Outs | Runs | Bat Avg | Strike Rate | Wickets | Economy |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **V Kohli** | 275 | 44 | 231 | 9,336 | 40.42 | 134.80 | 4 | 8.80 |
| **RG Sharma** | 276 | 31 | 245 | 7,329 | 29.91 | 132.92 | 15 | 8.02 |
| **MS Dhoni** | 242 | 100 | 142 | 5,439 | 38.30 | 137.45 | 0 | — |
| **JJ Bumrah** | 33 | 25 | 8 | 75 | 9.38 | 87.21 | 187 | 7.34 |
| **YS Chahal** | 20 | 13 | 7 | 37 | 5.29 | 43.02 | 233 | 8.05 |

---

## Quickstart

```bash
# 1. Install Python dependencies (pandas, numpy, jupyter)
pip install -r requirements.txt

# 2. Run the Python Star-Schema ETL & 5-player verification
python3 src/clean_ipl_data.py

# 3. Run SQL parity & edge-case assertions (Not-Out, Ties, Zero-Ball guards)
python3 src/verify_stats_and_sql.py

# 4. Rebuild dashboard data bundle & open the interactive dashboard
python3 src/build_dashboard_data.py
open dashboard/index.html
```

### Oracle Database Execution Order
1. Execute [`sql/oracle/01_ddl.sql`](sql/oracle/01_ddl.sql) to create all 5 dimensions and 3 fact tables.
2. Bulk load `data/processed/*.csv` using the `sqlldr` control specs in [`sql/oracle/02_load_instructions_and_ctl.sql`](sql/oracle/02_load_instructions_and_ctl.sql).
3. Create analytical views via [`sql/oracle/03_views.sql`](sql/oracle/03_views.sql).
4. Run [`sql/oracle/04_queries_ranking_and_verification.sql`](sql/oracle/04_queries_ranking_and_verification.sql) to validate official player stats, ties, and phase metrics.
