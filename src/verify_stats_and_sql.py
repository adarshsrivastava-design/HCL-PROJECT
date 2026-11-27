"""
verify_stats_and_sql.py
=======================
Loads the cleaned Star Schema CSVs into SQLite and executes SQL parity checks
for Oracle SQL logic, 5-player official reconciliation, not-out innings,
ties in rank (RANK vs DENSE_RANK vs ROW_NUMBER), and zero/missing-ball guards.
Also prints verified season winners and insights for documentation.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
PROC_DIR = BASE_DIR / "data" / "processed"


def load_sqlite_star_schema(conn: sqlite3.Connection) -> None:
    tables = [
        "dim_season",
        "dim_team",
        "dim_venue",
        "dim_player",
        "dim_match",
        "fact_delivery",
        "fact_player_match_batting",
        "fact_player_match_bowling",
    ]
    for t in tables:
        df = pd.read_csv(PROC_DIR / f"{t}.csv", low_memory=False)
        df.to_sql(t, conn, if_exists="replace", index=False)


def main() -> None:
    conn = sqlite3.connect(":memory:")
    load_sqlite_star_schema(conn)

    # 1. SQL Verification of 5 Sample Players
    q_5players = """
    WITH bat AS (
        SELECT
            p.player_id,
            p.player_name,
            COUNT(*) AS innings_batted,
            SUM(b.is_not_out) AS not_outs,
            SUM(b.is_dismissed) AS dismissals,
            SUM(b.runs_scored) AS runs,
            SUM(b.balls_faced) AS balls_faced,
            ROUND(SUM(b.runs_scored) * 1.0 / NULLIF(SUM(b.is_dismissed), 0), 2) AS bat_avg,
            ROUND(SUM(b.runs_scored) * 100.0 / NULLIF(SUM(b.balls_faced), 0), 2) AS strike_rate,
            SUM(CASE WHEN b.runs_scored >= 50 AND b.runs_scored < 100 THEN 1 ELSE 0 END) AS fifties,
            SUM(CASE WHEN b.runs_scored >= 100 THEN 1 ELSE 0 END) AS hundreds,
            MAX(b.runs_scored) AS hs
        FROM dim_player p
        JOIN fact_player_match_batting b ON p.player_id = b.player_id
        GROUP BY p.player_id, p.player_name
    ),
    bowl AS (
        SELECT
            p.player_id,
            COUNT(*) AS innings_bowled,
            SUM(bw.legal_balls_bowled) AS balls_bowled,
            SUM(bw.runs_conceded) AS runs_conceded,
            SUM(bw.wickets) AS wickets,
            ROUND(SUM(bw.runs_conceded) * 1.0 / NULLIF(SUM(bw.legal_balls_bowled) / 6.0, 0), 2) AS economy
        FROM dim_player p
        JOIN fact_player_match_bowling bw ON p.player_id = bw.player_id
        GROUP BY p.player_id
    )
    SELECT
        p.player_name,
        COALESCE(bat.innings_batted, 0) AS innings_batted,
        COALESCE(bat.not_outs, 0) AS not_outs,
        COALESCE(bat.dismissals, 0) AS dismissals,
        COALESCE(bat.runs, 0) AS runs,
        COALESCE(bat.balls_faced, 0) AS balls_faced,
        bat.bat_avg,
        bat.strike_rate,
        COALESCE(bowl.wickets, 0) AS wickets,
        bowl.economy
    FROM dim_player p
    LEFT JOIN bat ON p.player_id = bat.player_id
    LEFT JOIN bowl ON p.player_id = bowl.player_id
    WHERE p.player_name IN ('V Kohli', 'RG Sharma', 'MS Dhoni', 'JJ Bumrah', 'YS Chahal')
    ORDER BY runs DESC;
    """
    res_5 = pd.read_sql_query(q_5players, conn)
    print("=== SQL 5-PLAYER VERIFICATION ===")
    print(res_5.to_string(index=False))

    # Assertions against official benchmarks
    verif_csv = pd.read_csv(PROC_DIR / "official_stats_verification.csv")
    merged = res_5.merge(verif_csv, on="player_name", suffixes=("_sql", "_csv"))
    assert (merged["runs"] == merged["official_runs"]).all(), "Runs mismatch!"
    assert (merged["wickets"] == merged["official_wickets"]).all(), "Wickets mismatch!"
    assert (res_5["innings_batted"] == res_5["not_outs"] + res_5["dismissals"]).all(), "Innings != NO + Outs"
    assert (merged["bat_avg"].round(2) == merged["official_bat_avg"].round(2)).all(), "Bat Avg mismatch!"

    # 2. Ties in Rank Demonstration (RANK vs DENSE_RANK vs ROW_NUMBER)
    q_ties_bat = """
    WITH season_bat AS (
        SELECT
            b.season_year,
            p.player_name,
            SUM(b.runs_scored) AS season_runs,
            ROUND(SUM(b.runs_scored) * 100.0 / NULLIF(SUM(b.balls_faced), 0), 2) AS sr
        FROM fact_player_match_batting b
        JOIN dim_player p ON b.player_id = p.player_id
        GROUP BY b.season_year, p.player_id, p.player_name
    ),
    ranked AS (
        SELECT
            season_year,
            player_name,
            season_runs,
            sr,
            RANK() OVER (PARTITION BY season_year ORDER BY season_runs DESC) AS comp_rank,
            DENSE_RANK() OVER (PARTITION BY season_year ORDER BY season_runs DESC) AS dense_rank,
            ROW_NUMBER() OVER (PARTITION BY season_year ORDER BY season_runs DESC, COALESCE(sr, 0) DESC, player_name ASC) AS tiebreak_rn
        FROM season_bat
    ),
    top_ties AS (
        SELECT *, COUNT(*) OVER (PARTITION BY season_year, season_runs) AS tie_cnt
        FROM ranked
        WHERE comp_rank <= 10
    )
    SELECT season_year, player_name, season_runs, sr, comp_rank, dense_rank, tiebreak_rn
    FROM top_ties
    WHERE tie_cnt > 1
    ORDER BY season_year DESC, season_runs DESC, sr DESC
    LIMIT 15;
    """
    ties_bat = pd.read_sql_query(q_ties_bat, conn)
    print("\n=== TIES IN TOP-10 SEASON RUNS (RANK vs DENSE_RANK vs ROW_NUMBER) ===")
    print(ties_bat.to_string(index=False))
    assert len(ties_bat) > 0, "Expected at least one tie in top-10 season batting!"

    q_ties_bowl = """
    WITH season_bowl AS (
        SELECT
            bw.season_year,
            p.player_name,
            SUM(bw.wickets) AS season_wickets,
            ROUND(SUM(bw.runs_conceded) * 1.0 / NULLIF(SUM(bw.legal_balls_bowled) / 6.0, 0), 2) AS econ
        FROM fact_player_match_bowling bw
        JOIN dim_player p ON bw.player_id = p.player_id
        GROUP BY bw.season_year, p.player_id, p.player_name
    ),
    ranked AS (
        SELECT
            season_year,
            player_name,
            season_wickets,
            econ,
            RANK() OVER (PARTITION BY season_year ORDER BY season_wickets DESC) AS comp_rank,
            DENSE_RANK() OVER (PARTITION BY season_year ORDER BY season_wickets DESC) AS dense_rank,
            ROW_NUMBER() OVER (PARTITION BY season_year ORDER BY season_wickets DESC, COALESCE(econ, 999) ASC, player_name ASC) AS tiebreak_rn
        FROM season_bowl
    ),
    top_ties AS (
        SELECT *, COUNT(*) OVER (PARTITION BY season_year, season_wickets) AS tie_cnt
        FROM ranked
        WHERE comp_rank <= 5
    )
    SELECT season_year, player_name, season_wickets, econ, comp_rank, dense_rank, tiebreak_rn
    FROM top_ties
    WHERE tie_cnt > 1
    ORDER BY season_year DESC, season_wickets DESC, econ ASC
    LIMIT 15;
    """
    ties_bowl = pd.read_sql_query(q_ties_bowl, conn)
    print("\n=== TIES IN TOP-5 SEASON WICKETS ===")
    print(ties_bowl.to_string(index=False))
    assert len(ties_bowl) > 0, "Expected at least one tie in top-5 season bowling!"

    # 3. Missing / Zero-Ball Innings NULLIF Safety Check
    q_zero_balls = """
    SELECT
        COUNT(*) AS zero_ball_bat_innings,
        SUM(is_not_out) AS zero_ball_not_outs,
        SUM(is_dismissed) AS zero_ball_runouts,
        MAX(ROUND(runs_scored * 100.0 / NULLIF(balls_faced, 0), 2)) AS guarded_sr_must_be_null
    FROM fact_player_match_batting
    WHERE balls_faced = 0;
    """
    zb = pd.read_sql_query(q_zero_balls, conn)
    print("\n=== ZERO-BALL BATTING EDGE CASE CHECK ===")
    print(zb.to_string(index=False))
    assert pd.isna(zb.loc[0, "guarded_sr_must_be_null"]), "Expected NULL SR when balls_faced = 0!"

    # 4. Orange Cap & Purple Cap History
    q_caps = """
    WITH sb AS (
        SELECT b.season_year, p.player_name, MAX(t.short_code) AS team,
               SUM(b.runs_scored) AS runs,
               ROUND(SUM(b.runs_scored) * 100.0 / NULLIF(SUM(b.balls_faced), 0), 2) AS sr,
               RANK() OVER (PARTITION BY b.season_year ORDER BY SUM(b.runs_scored) DESC) AS rk
        FROM fact_player_match_batting b
        JOIN dim_player p ON b.player_id = p.player_id
        JOIN dim_team t ON b.team_id = t.team_id
        GROUP BY b.season_year, p.player_id, p.player_name
    ),
    sw AS (
        SELECT bw.season_year, p.player_name, MAX(t.short_code) AS team,
               SUM(bw.wickets) AS wkts,
               ROUND(SUM(bw.runs_conceded) * 1.0 / NULLIF(SUM(bw.legal_balls_bowled) / 6.0, 0), 2) AS econ,
               RANK() OVER (PARTITION BY bw.season_year ORDER BY SUM(bw.wickets) DESC) AS rk
        FROM fact_player_match_bowling bw
        JOIN dim_player p ON bw.player_id = p.player_id
        JOIN dim_team t ON bw.team_id = t.team_id
        GROUP BY bw.season_year, p.player_id, p.player_name
    )
    SELECT
        sb.season_year,
        sb.player_name AS orange_cap_player, sb.team AS oc_team, sb.runs AS oc_runs, sb.sr AS oc_sr,
        sw.player_name AS purple_cap_player, sw.team AS pc_team, sw.wkts AS pc_wkts, sw.econ AS pc_econ
    FROM sb
    JOIN sw ON sb.season_year = sw.season_year
    WHERE sb.rk = 1 AND sw.rk = 1
    ORDER BY sb.season_year;
    """
    caps = pd.read_sql_query(q_caps, conn)
    print("\n=== ORANGE CAP & PURPLE CAP WINNERS (2008-2026) ===")
    print(caps.to_string(index=False))

    # 5. Top Career Batters, Bowlers, Death-Over Strikers & Toss Insights
    q_top_bat = """
    SELECT p.player_name, COUNT(*) AS inns, SUM(b.is_not_out) AS no,
           SUM(b.runs_scored) AS runs,
           ROUND(SUM(b.runs_scored) * 1.0 / NULLIF(SUM(b.is_dismissed), 0), 2) AS avg,
           ROUND(SUM(b.runs_scored) * 100.0 / NULLIF(SUM(b.balls_faced), 0), 2) AS sr,
           SUM(b.sixes) AS sixes
    FROM fact_player_match_batting b
    JOIN dim_player p ON b.player_id = p.player_id
    GROUP BY p.player_id, p.player_name
    ORDER BY runs DESC LIMIT 10;
    """
    print("\n=== TOP 10 CAREER RUN SCORERS ===")
    print(pd.read_sql_query(q_top_bat, conn).to_string(index=False))

    q_top_bowl = """
    SELECT p.player_name, COUNT(*) AS inns, SUM(bw.wickets) AS wkts,
           ROUND(SUM(bw.runs_conceded) * 1.0 / NULLIF(SUM(bw.legal_balls_bowled) / 6.0, 0), 2) AS econ,
           ROUND(SUM(bw.runs_conceded) * 1.0 / NULLIF(SUM(bw.wickets), 0), 2) AS bowl_avg,
           ROUND(SUM(bw.legal_balls_bowled) * 1.0 / NULLIF(SUM(bw.wickets), 0), 2) AS bowl_sr
    FROM fact_player_match_bowling bw
    JOIN dim_player p ON bw.player_id = p.player_id
    GROUP BY p.player_id, p.player_name
    ORDER BY wkts DESC LIMIT 10;
    """
    print("\n=== TOP 10 CAREER WICKET TAKERS ===")
    print(pd.read_sql_query(q_top_bowl, conn).to_string(index=False))

    q_death = """
    SELECT p.player_name,
           SUM(d.runs_off_bat) AS death_runs,
           SUM(d.is_legal_ball_bat) AS death_balls,
           ROUND(SUM(d.runs_off_bat) * 100.0 / NULLIF(SUM(d.is_legal_ball_bat), 0), 2) AS death_sr,
           SUM(d.is_six) AS death_sixes
    FROM fact_delivery d
    JOIN dim_player p ON d.striker_id = p.player_id
    WHERE d.is_super_over = 0 AND d.match_phase = 'Death'
    GROUP BY p.player_id, p.player_name
    HAVING SUM(d.is_legal_ball_bat) >= 400
    ORDER BY death_sr DESC LIMIT 8;
    """
    print("\n=== TOP DEATH-OVERS STRIKERS (>=400 BALLS) ===")
    print(pd.read_sql_query(q_death, conn).to_string(index=False))

    q_toss = """
    SELECT
        COUNT(*) AS normal_matches,
        SUM(CASE WHEN toss_winner_id = winner_id THEN 1 ELSE 0 END) AS toss_winner_won_match,
        ROUND(SUM(CASE WHEN toss_winner_id = winner_id THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 2) AS toss_win_pct,
        SUM(CASE WHEN toss_decision = 'field' THEN 1 ELSE 0 END) AS chose_field_cnt,
        ROUND(SUM(CASE WHEN toss_decision = 'field' THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 2) AS chose_field_pct
    FROM dim_match
    WHERE outcome_type = 'normal';
    """
    print("\n=== TOSS & CHASE INSIGHTS ===")
    print(pd.read_sql_query(q_toss, conn).to_string(index=False))

    print("\nALL SQL PARITY & EDGE-CASE ASSERTIONS PASSED!")


if __name__ == "__main__":
    main()
