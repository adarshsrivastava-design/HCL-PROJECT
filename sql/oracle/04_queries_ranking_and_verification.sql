-- =============================================================================
-- 04_queries_ranking_and_verification.sql
-- Production Validation, Tie-Handling & Analytical Ranking Queries (Oracle SQL)
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Q1: Official 5-Player Verification Query
-- Verifies Runs, Innings, Not-Outs, Dismissals, Batting Avg, Strike Rate,
-- Wickets, and Economy Rate against official IPL career statistics.
-- -----------------------------------------------------------------------------
SELECT
    player_name,
    innings_batted,
    not_outs,
    (innings_batted - not_outs) AS dismissals,
    career_runs,
    batting_avg,
    batting_strike_rate,
    highest_score_label,
    innings_bowled,
    career_wickets,
    economy_rate,
    best_bowling_figures
FROM vw_player_comparison
WHERE player_name IN ('V Kohli', 'RG Sharma', 'MS Dhoni', 'JJ Bumrah', 'YS Chahal')
ORDER BY career_runs DESC;

-- -----------------------------------------------------------------------------
-- Q2: Tie-Handling Comparison (RANK vs DENSE_RANK vs ROW_NUMBER)
-- Demonstrates genuine ties in top-10 season batting & bowling leaderboards.
-- -----------------------------------------------------------------------------
-- 2A. Seasons with tied run scorers in Top 10
WITH tied_bat AS (
    SELECT
        season_year,
        player_name,
        primary_team,
        season_runs,
        strike_rate,
        season_runs_rank,
        season_runs_dense_rank,
        season_runs_tiebreak_rn,
        COUNT(*) OVER (PARTITION BY season_year, season_runs) AS tied_player_count
    FROM vw_player_batting_season
    WHERE season_runs_rank <= 10
)
SELECT
    season_year,
    player_name,
    primary_team,
    season_runs,
    strike_rate,
    season_runs_rank       AS comp_rank,
    season_runs_dense_rank AS dense_rank,
    season_runs_tiebreak_rn AS row_num_tiebreak
FROM tied_bat
WHERE tied_player_count > 1
ORDER BY season_year DESC, season_runs DESC, strike_rate DESC;

-- 2B. Seasons with tied wicket takers in Top 5 (including tied Purple Caps!)
WITH tied_bowl AS (
    SELECT
        season_year,
        player_name,
        primary_team,
        season_wickets,
        economy_rate,
        season_wkts_rank,
        season_wkts_dense_rank,
        season_wkts_tiebreak_rn,
        COUNT(*) OVER (PARTITION BY season_year, season_wickets) AS tied_player_count
    FROM vw_player_bowling_season
    WHERE season_wkts_rank <= 5
)
SELECT
    season_year,
    player_name,
    primary_team,
    season_wickets,
    economy_rate,
    season_wkts_rank        AS comp_rank,
    season_wkts_dense_rank  AS dense_rank,
    season_wkts_tiebreak_rn AS row_num_tiebreak
FROM tied_bowl
WHERE tied_player_count > 1
ORDER BY season_year DESC, season_wickets DESC, economy_rate ASC;

-- -----------------------------------------------------------------------------
-- Q3: Not-Out Innings & Retired Hurt vs Retired Out Edge-Case Audit
-- Confirms retired hurt is NOT counted as a dismissal while retired out IS.
-- -----------------------------------------------------------------------------
SELECT
    p.player_name,
    b.match_id,
    b.season_year,
    b.innings,
    b.runs_scored,
    b.balls_faced,
    b.dismissal_kind,
    b.is_dismissed,
    b.is_not_out
FROM fact_player_match_batting b
JOIN dim_player p ON b.player_id = p.player_id
WHERE b.dismissal_kind IN ('retired hurt', 'retired out')
ORDER BY b.season_year DESC, b.match_id;

-- -----------------------------------------------------------------------------
-- Q4: Missing / Zero-Ball Data & Divide-by-Zero Safety Audit
-- 1) Non-striker-only batting innings (balls_faced = 0)
-- 2) Zero legal ball bowling innings (wides/no-balls only)
-- Verifies NULLIF prevents ORA-01476 (divisor is equal to zero).
-- -----------------------------------------------------------------------------
SELECT
    'ZERO_BALL_BATTING_INNINGS' AS audit_type,
    COUNT(*)                    AS affected_innings,
    SUM(runs_scored)            AS runs_in_affected,
    SUM(is_not_out)             AS not_outs_in_affected,
    SUM(is_dismissed)           AS run_outs_without_facing_ball
FROM fact_player_match_batting
WHERE balls_faced = 0;

SELECT
    p.player_name,
    bw.match_id,
    bw.season_year,
    bw.innings,
    bw.legal_balls_bowled,
    bw.wides_conceded,
    bw.noballs_conceded,
    bw.runs_conceded,
    ROUND(bw.runs_conceded / NULLIF(bw.legal_balls_bowled / 6.0, 0), 2) AS guarded_economy
FROM fact_player_match_bowling bw
JOIN dim_player p ON bw.player_id = p.player_id
WHERE bw.legal_balls_bowled = 0;

-- -----------------------------------------------------------------------------
-- Q5: Season Top Performers (Orange Cap & Purple Cap History 2008-2026)
-- -----------------------------------------------------------------------------
SELECT
    season_year,
    award_category,
    player_name,
    primary_team,
    primary_metric_value   AS runs_or_wickets,
    secondary_metric_value AS average,
    rate_metric_value      AS sr_or_economy
FROM vw_season_top_performers
ORDER BY season_year DESC, award_category ASC;

-- -----------------------------------------------------------------------------
-- Q6: Career Top 15 Batters (Qualified: >= 500 Balls Faced) & Top 15 Bowlers
-- -----------------------------------------------------------------------------
SELECT
    runs_comp_rank,
    player_name,
    innings_batted,
    not_outs,
    total_runs,
    batting_avg,
    strike_rate,
    fifties,
    hundreds,
    highest_score_label
FROM vw_player_batting_career
WHERE balls_faced >= 500
ORDER BY total_runs DESC
FETCH FIRST 15 ROWS ONLY;

SELECT
    wickets_comp_rank,
    player_name,
    innings_bowled,
    overs_bowled_label,
    total_wickets,
    economy_rate,
    bowling_avg,
    bowling_sr,
    best_bowling_figures
FROM vw_player_bowling_career
WHERE balls_bowled >= 300
ORDER BY total_wickets DESC
FETCH FIRST 15 ROWS ONLY;

-- -----------------------------------------------------------------------------
-- Q7: Death-Overs Specialists (Minimum 300 Legal Balls in Death Overs 16-20)
-- -----------------------------------------------------------------------------
SELECT
    p.player_name,
    SUM(CASE WHEN d.is_super_over = 0 AND d.match_phase = 'Death' THEN d.runs_off_bat ELSE 0 END) AS death_runs,
    SUM(CASE WHEN d.is_super_over = 0 AND d.match_phase = 'Death' THEN d.is_legal_ball_bat ELSE 0 END) AS death_balls,
    ROUND(
        SUM(CASE WHEN d.is_super_over = 0 AND d.match_phase = 'Death' THEN d.runs_off_bat ELSE 0 END) * 100.0
        / NULLIF(SUM(CASE WHEN d.is_super_over = 0 AND d.match_phase = 'Death' THEN d.is_legal_ball_bat ELSE 0 END), 0),
        2
    ) AS death_strike_rate,
    SUM(CASE WHEN d.is_super_over = 0 AND d.match_phase = 'Death' THEN d.is_six ELSE 0 END) AS death_sixes
FROM fact_delivery d
JOIN dim_player p ON d.striker_id = p.player_id
GROUP BY p.player_id, p.player_name
HAVING SUM(CASE WHEN d.is_super_over = 0 AND d.match_phase = 'Death' THEN d.is_legal_ball_bat ELSE 0 END) >= 300
ORDER BY death_strike_rate DESC
FETCH FIRST 15 ROWS ONLY;
