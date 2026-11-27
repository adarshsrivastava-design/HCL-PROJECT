# Data Quality & Reconciliation Report

**Dataset Scope:** IPL Ball-by-Ball Archive (`ipl_csv2.zip`, Cricsheet / Kaggle-compatible schema)  
**Coverage:** Seasons `2008–2026` (`19` seasons, `1,243` matches, `295,732` raw deliveries, `818` unique players)  
**Pipeline:** [`src/clean_ipl_data.py`](../src/clean_ipl_data.py) | **Verification Suite:** [`src/verify_stats_and_sql.py`](../src/verify_stats_and_sql.py)

---

## 1. Executive Audit Summary

| Audit Dimension | Raw Observation | Remediation Applied | Post-Clean Result |
| :--- | :--- | :--- | :--- |
| **Season Format Drift** | Mixed labels (`2007/08`, `2009/10`, `2020/21` vs. `2016`) | Mapped to canonical integer `season_year` (`2008–2026`) | `19` uniform seasons |
| **Franchise Rebrands** | `19` raw team names (`Delhi Daredevils`, `Kings XI Punjab`, `Royal Challengers Bangalore`, `Rising Pune Supergiants`) | Consolidated via `TEAM_CANONICAL_MAP` into canonical `DIM_TEAM` | `15` canonical franchises |
| **Venue Duplication** | `60` raw venue strings (e.g., `M.Chinnaswamy Stadium` vs `M Chinnaswamy Stadium, Bengaluru`, `Feroz Shah Kotla` vs `Arun Jaitley Stadium`) | Mapped via `VENUE_CANONICAL_MAP` with `city` and `country` | `36` canonical stadiums |
| **Super Over Leakage** | `175` Super Over deliveries (`innings IN (3,4,5,6)`) across `16` tied matches | Flagged `is_super_over = 1` in `FACT_DELIVERY`; excluded from `FACT_PLAYER_MATCH_BATTING` & `FACT_PLAYER_MATCH_BOWLING` | `295,557` regular deliveries |
| **Retired Hurt Misclassification** | `19` `retired hurt` and `6` `retired out` rows | `retired hurt` treated as **Not Out** (`is_dismissed = 0`); `retired out` counted as dismissal (`is_dismissed = 1`) | Rohit Sharma avg matches official `29.91` (vs `29.79` uncleaned) |
| **Non-Striker / Zero-Ball Innings** | `348` innings where batter appeared solely as `non_striker` (`balls_faced = 0`: `293` not-outs, `55` run-outs) | Unioned `striker` & `non_striker` per `(match_id, innings)` and guarded Strike Rate with `NULLIF(balls_faced, 0)` | `0` missing not-outs, `0` divide-by-zero errors |
| **Wides vs. No-Balls Semantics** | `9,876` wide deliveries & `1,226` no-ball deliveries | `is_legal_ball_bat` excludes wides only; `is_legal_ball_bowl` excludes both wides and no-balls | Exact match on balls faced & overs bowled |
| **Zero-Legal-Ball Bowling Spell** | `1` bowling innings with `0` legal balls (`JP Duminy`, match `548335`, innings `2`) | Guarded Economy with `NULLIF(legal_balls_bowled / 6.0, 0)` | Safe `NULL` economy |
| **Player Registry Gaps** | `1` player (`NK Patel`, `player_id = 486`) lacked a Cricsheet `registry,people` ID; `0` ID conflicts | Assigned deterministic surrogate `UNREG_0486` while maintaining FK integrity | `818` players (`0` orphan FKs) |
| **No-Result / Tied Matches** | `25` matches lacked a standard winner (`16` ties, `9` no results) | Preserved `outcome_type` (`normal`, `tie`, `no result`) and nullable `winner_id` / `player_of_match_id` | `100%` match coverage |

---

## 2. Official 5-Player Reconciliation Results

All 5 benchmark players reconciled automatically in both Python (`clean_ipl_data.py`) and SQL (`verify_stats_and_sql.py`) against official IPL career records through 2026:

| Player | Inns | NO | Outs | Runs (Calc / Official) | Balls | Bat Avg (Calc / Official) | Strike Rate (Calc / Official) | Wkts (Calc / Official) | Econ (Calc / Official) | Status |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| **V Kohli** | 275 | 44 | 231 | 9,336 / 9,336 | 6,926 | 40.42 / 40.42 | 134.80 / 134.80 | 4 / 4 | 8.80 / 8.80 | PASS |
| **RG Sharma** | 276 | 31 | 245 | 7,329 / 7,329 | 5,514 | 29.91 / 29.91 | 132.92 / 132.92 | 15 / 15 | 8.02 / 8.02 | PASS |
| **MS Dhoni** | 242 | 100 | 142 | 5,439 / 5,439 | 3,957 | 38.30 / 38.30 | 137.45 / 137.45 | 0 / 0 | — / — | PASS |
| **JJ Bumrah** | 33 | 25 | 8 | 75 / 75 | 86 | 9.38 / 9.38 | 87.21 / 87.21 | 187 / 187 | 7.34 / 7.34 | PASS |
| **YS Chahal** | 20 | 13 | 7 | 37 / 37 | 86 | 5.29 / 5.29 | 43.02 / 43.02 | 233 / 233 | 8.05 / 8.05 | PASS |

---

## 3. Tie-Handling & Ranking Integrity Checks

SQL window functions were verified across seasons with exact metric ties (`sql/oracle/03_views.sql` and `04_queries_ranking_and_verification.sql`):
- **Batting Ties (`RANK()` vs `DENSE_RANK()`):**
  - **2026:** `Abhishek Sharma` (563 runs, SR `204.73`) and `MR Marsh` (563 runs, SR `163.19`) tie at Rank `#8`.
  - **2016:** `G Gambhir` (501 runs, SR `121.90`) and `S Dhawan` (501 runs, SR `116.78`) tie at Rank `#4`.
  - **2015:** `AM Rahane` (540 runs) and `LMP Simmons` (540 runs) tie at Rank `#2`.
- **Bowling Ties (`RANK()` vs `DENSE_RANK()`):**
  - **Career Wickets:** `JJ Bumrah` (`187` wkts, econ `7.34`) and `R Ashwin` (`187` wkts, econ `7.20`) tie in the all-time Top 5.
  - **2023 Season:** `MM Sharma` (`27`, econ `8.17`) and `Rashid Khan` (`27`, econ `8.24`) tie at `comp_rank = 2` (`dense_rank = 2`), causing `YS Chahal` (`21`) and `TU Deshpande` (`21`) to sit at `comp_rank = 5` vs `dense_rank = 4`.
  - **2024 Season:** Five bowlers (`T Natarajan`, `Harshit Rana`, `Avesh Khan`, `Arshdeep Singh`, `AD Russell`) tie at `19` wickets (`comp_rank = 4`).
