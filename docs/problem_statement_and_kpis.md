# Problem Statement & KPI Definitions

## 1. Business Problem Statement

Franchise analysts, scouting teams, broadcasters, and fantasy/fan-engagement platforms in the **Indian Premier League (IPL)** rely on ball-by-ball telemetry to evaluate player impact across seasons (2008–2026). Raw ball-by-ball feeds (such as Cricsheet and Kaggle IPL CSV dumps) contain structural traps that routinely corrupt naïve BI dashboards and SQL aggregations:

1. **Super Over Contamination:** Super Over deliveries (`innings > 2`) appear in ball-by-ball tables; under official IPL/ICC statistical rules, Super Over runs and wickets do **not** count toward career batting or bowling totals.
2. **Not-Out & Non-Striker Edge Cases:**
   - Counting innings only by `striker` misses innings where a batter appeared solely at the non-striker's end (343 innings across IPL history).
   - Treating `wicket_type = 'retired hurt'` as a dismissal understates batting average (e.g., Rohit Sharma retired hurt once in 2026; including it drops his career average from the official `29.91` to `29.79`). Conversely, `retired out` *does* count as a dismissal.
   - Zero-dismissal seasons or careers (`dismissals = 0`) cause division-by-zero errors unless guarded.
3. **Missing / Non-Legal Balls Data:**
   - **Wides** (`wides > 0`) do **not** count as balls faced by the batter and do **not** count as legal balls bowled by the bowler.
   - **No-balls** (`noballs > 0`) **do** count as balls faced by the batter, but do **not** count as legal balls bowled by the bowler.
   - **Byes, leg-byes, and penalty runs** are team extras and must **not** be charged to the bowler's runs conceded or credited to the batter.
   - Zero balls faced (`balls_faced = 0`, e.g., non-striker only) or zero balls bowled (`balls_bowled = 0`) create divide-by-zero risks in Strike Rate and Economy.
4. **Entity Drift & Tie Handling:**
   - Seasons appear in mixed formats (`2007/08`, `2009/10`, `2020/21` vs. `2016`), teams underwent rebrands (e.g., `Delhi Daredevils` → `Delhi Capitals`, `Kings XI Punjab` → `Punjab Kings`, `Royal Challengers Bangalore` → `Royal Challengers Bengaluru`), and 60 raw venue names map to ~35 physical stadiums.
   - Naïve `ROW_NUMBER()` breaks ties arbitrarily on Orange/Purple Cap leaderboards instead of preserving genuine ties with `RANK()` / `DENSE_RANK()`.

**Objective:** Build an end-to-end, industry-grade analytical pipeline—Python cleaning & verification, Oracle SQL Star Schema with ranking views, and a Power BI / interactive dashboard—whose career totals reconcile 100% against official IPL records across 5 benchmark players (`V Kohli`, `RG Sharma`, `MS Dhoni`, `JJ Bumrah`, `YS Chahal`).

---

## 2. Official KPI Definitions

> **Global Scope Filter:** All career and season batting/bowling metrics filter to **regular innings** (`innings IN (1, 2)`), excluding Super Overs (`innings >= 3`).

### 2.1 Batting KPIs

| KPI | Definition / Formula | Edge-Case Handling |
| :--- | :--- | :--- |
| **Matches** (`matches_played`) | Distinct `match_id` where player appeared as `striker`, `non_striker`, `bowler`, or `fielder` (or in match playing XI roster). | Deduplicated at `(player_id, match_id)` grain. |
| **Innings Batted** (`innings_batted`) | Distinct `(match_id, innings)` where player appeared as `striker` OR `non_striker`. | Includes non-striker-only appearances (0 balls faced). |
| **Dismissals / Outs** (`dismissals`) | Count of balls where `player_dismissed = player` AND `wicket_type != 'retired hurt'`. | `retired hurt` = Not Out; `retired out` = Out. Includes non-striker run-outs. |
| **Not Outs** (`not_outs`) | `innings_batted - dismissals` | Never negative; equals `innings_batted` if never dismissed. |
| **Runs Scored** (`runs_scored`) | `SUM(runs_off_bat)` where `striker = player` | Excludes wides, noballs, byes, legbyes, penalty. |
| **Balls Faced** (`balls_faced`) | `COUNT(*)` where `striker = player` AND `NVL(wides, 0) = 0` | Wides excluded; no-balls **included**. |
| **Batting Average** (`batting_avg`) | `runs_scored / NULLIF(dismissals, 0)` | Returns `NULL` (displayed as `—` or `N/A`) when `dismissals = 0`. |
| **Batting Strike Rate** (`strike_rate`) | `(runs_scored * 100.0) / NULLIF(balls_faced, 0)` | Returns `NULL` when `balls_faced = 0` (missing/zero balls guard). |
| **Boundary Runs %** (`boundary_pct`) | `((fours * 4 + sixes * 6) * 100.0) / NULLIF(runs_scored, 0)` | Counts `runs_off_bat IN (4, 6)` excluding `non_boundary = 1`. |
| **Dot Ball % (Batting)** (`bat_dot_pct`) | `(dot_balls_faced * 100.0) / NULLIF(balls_faced, 0)` | Legal ball faced (`wides = 0`) with `runs_off_bat = 0`. |
| **50s / 100s** | Count of innings with `50 <= innings_runs < 100` / `innings_runs >= 100` | Evaluated at `(player_id, match_id, innings)` grain. |
| **Highest Score** (`highest_score`) | `MAX(innings_runs)` with `*` flag if `is_not_out = 1` | Tracks both numeric max and not-out indicator. |

### 2.2 Bowling KPIs

| KPI | Definition / Formula | Edge-Case Handling |
| :--- | :--- | :--- |
| **Legal Balls Bowled** (`balls_bowled`) | `COUNT(*)` where `bowler = player` AND `NVL(wides, 0) = 0` AND `NVL(noballs, 0) = 0` | Neither wides nor no-balls count toward over completion. |
| **Overs Bowled** (`overs_bowled`) | `FLOOR(balls_bowled / 6) + (MOD(balls_bowled, 6) / 10.0)` (display) or `balls_bowled / 6.0` (math) | Calculations always use exact `balls_bowled / 6.0` to avoid base-6 rounding error. |
| **Runs Conceded** (`runs_conceded`) | `SUM(runs_off_bat + NVL(wides, 0) + NVL(noballs, 0))` | Excludes byes, leg-byes, and penalty runs. |
| **Wickets** (`wickets`) | `COUNT(*)` where `wicket_type IN ('caught', 'bowled', 'lbw', 'caught and bowled', 'stumped', 'hit wicket')` | Excludes `run out`, `retired hurt`, `retired out`, `obstructing the field`. |
| **Bowling Economy** (`economy_rate`) | `runs_conceded / NULLIF(balls_bowled / 6.0, 0)` | Guarded against zero legal balls bowled (e.g., over consisting only of wides/no-balls). |
| **Bowling Average** (`bowling_avg`) | `runs_conceded / NULLIF(wickets, 0)` | Returns `NULL` when `wickets = 0`. |
| **Bowling Strike Rate** (`bowling_sr`) | `balls_bowled / NULLIF(wickets, 0)` | Legal balls per wicket; `NULL` when `wickets = 0`. |
| **Bowling Dot Ball %** (`bowl_dot_pct`) | `(dot_balls_bowled * 100.0) / NULLIF(balls_bowled, 0)` | Legal delivery (`wides = 0 AND noballs = 0`) with `runs_off_bat = 0` (byes/legbyes still count as bowler dot balls). |

### 2.3 Match Phase Definitions (T20 Tactical Splits)

| Phase | Over Range (`0`-indexed in raw Cricsheet) | Human Over Range |
| :--- | :--- | :--- |
| **Powerplay** | `over_num BETWEEN 0 AND 5` | Overs 1–6 |
| **Middle Overs** | `over_num BETWEEN 6 AND 14` | Overs 7–15 |
| **Death Overs** | `over_num BETWEEN 15 AND 19` | Overs 16–20 |

### 2.4 Ranking & Qualification Thresholds

- **Competition Rank (`RANK()`) vs. Dense Rank (`DENSE_RANK()`):** All season leaderboards expose both `RANK()` (standard sports tie gap: `1, 2, 2, 4`) and `DENSE_RANK()` (`1, 2, 2, 3`) alongside `ROW_NUMBER()` tie-breaker order (`runs DESC, strike_rate DESC` or `wickets DESC, economy ASC`).
- **Minimum Qualification Filters for Rate Stats:**
  - Career Strike Rate / Batting Average leaderboards: `balls_faced >= 250` (configurable in slicer).
  - Season Strike Rate / Batting Average leaderboards: `balls_faced >= 100`.
  - Career Economy / Bowling Average leaderboards: `balls_bowled >= 240` (40 overs).
  - Season Economy / Bowling Average leaderboards: `balls_bowled >= 72` (12 overs).
