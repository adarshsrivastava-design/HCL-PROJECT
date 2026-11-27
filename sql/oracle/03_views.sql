-- =============================================================================
-- 03_views.sql — Oracle Analytical Views for Batting, Bowling, Phases & Compare
-- =============================================================================

-- -----------------------------------------------------------------------------
-- View 1: VW_PLAYER_BATTING_CAREER
-- Career batting aggregates with safe NULLIF guards, not-out counts,
-- highest score string (e.g. '113*'), and dual ranking (RANK & DENSE_RANK).
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_player_batting_career AS
WITH ranked_scores AS (
    SELECT
        b.player_id,
        b.runs_scored,
        b.is_not_out,
        ROW_NUMBER() OVER (
            PARTITION BY b.player_id
            ORDER BY b.runs_scored DESC, b.is_not_out DESC, b.balls_faced ASC
        ) AS rn_hs
    FROM fact_player_match_batting b
),
career_agg AS (
    SELECT
        p.player_id,
        p.player_name,
        p.primary_role,
        COUNT(DISTINCT b.match_id)                                            AS matches_batted,
        COUNT(*)                                                              AS innings_batted,
        SUM(b.is_not_out)                                                     AS not_outs,
        SUM(b.is_dismissed)                                                   AS dismissals,
        SUM(b.runs_scored)                                                    AS total_runs,
        SUM(b.balls_faced)                                                    AS balls_faced,
        ROUND(SUM(b.runs_scored) / NULLIF(SUM(b.is_dismissed), 0), 2)         AS batting_avg,
        ROUND(SUM(b.runs_scored) * 100.0 / NULLIF(SUM(b.balls_faced), 0), 2)  AS strike_rate,
        SUM(b.fours)                                                          AS total_fours,
        SUM(b.sixes)                                                          AS total_sixes,
        ROUND((SUM(b.fours) * 4 + SUM(b.sixes) * 6) * 100.0
              / NULLIF(SUM(b.runs_scored), 0), 2)                             AS boundary_pct,
        ROUND(SUM(b.dot_balls_faced) * 100.0
              / NULLIF(SUM(b.balls_faced), 0), 2)                             AS dot_ball_pct,
        SUM(CASE WHEN b.runs_scored >= 50 AND b.runs_scored < 100 THEN 1 ELSE 0 END) AS fifties,
        SUM(CASE WHEN b.runs_scored >= 100 THEN 1 ELSE 0 END)                 AS hundreds,
        SUM(b.powerplay_runs)                                                 AS powerplay_runs,
        SUM(b.middle_runs)                                                    AS middle_runs,
        SUM(b.death_runs)                                                     AS death_runs
    FROM dim_player p
    JOIN fact_player_match_batting b ON p.player_id = b.player_id
    GROUP BY p.player_id, p.player_name, p.primary_role
)
SELECT
    c.*,
    hs.runs_scored                                                           AS highest_score,
    hs.is_not_out                                                            AS highest_score_not_out,
    TO_CHAR(hs.runs_scored) || CASE WHEN hs.is_not_out = 1 THEN '*' ELSE '' END AS highest_score_label,
    RANK()       OVER (ORDER BY c.total_runs DESC)                           AS runs_comp_rank,
    DENSE_RANK() OVER (ORDER BY c.total_runs DESC)                           AS runs_dense_rank
FROM career_agg c
JOIN ranked_scores hs ON c.player_id = hs.player_id AND hs.rn_hs = 1;

-- -----------------------------------------------------------------------------
-- View 2: VW_PLAYER_BATTING_SEASON
-- Season-level batting performance with Orange Cap RANK / DENSE_RANK / ROW_NUMBER.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_player_batting_season AS
WITH season_agg AS (
    SELECT
        b.season_year,
        p.player_id,
        p.player_name,
        MAX(t.short_code)                                                     AS primary_team,
        COUNT(*)                                                              AS innings_batted,
        SUM(b.is_not_out)                                                     AS not_outs,
        SUM(b.is_dismissed)                                                   AS dismissals,
        SUM(b.runs_scored)                                                    AS season_runs,
        SUM(b.balls_faced)                                                    AS balls_faced,
        ROUND(SUM(b.runs_scored) / NULLIF(SUM(b.is_dismissed), 0), 2)         AS batting_avg,
        ROUND(SUM(b.runs_scored) * 100.0 / NULLIF(SUM(b.balls_faced), 0), 2)  AS strike_rate,
        SUM(b.fours)                                                          AS fours,
        SUM(b.sixes)                                                          AS sixes,
        MAX(b.runs_scored)                                                    AS highest_score,
        SUM(CASE WHEN b.runs_scored >= 50 AND b.runs_scored < 100 THEN 1 ELSE 0 END) AS fifties,
        SUM(CASE WHEN b.runs_scored >= 100 THEN 1 ELSE 0 END)                 AS hundreds
    FROM fact_player_match_batting b
    JOIN dim_player p ON b.player_id = p.player_id
    JOIN dim_team t   ON b.team_id = t.team_id
    GROUP BY b.season_year, p.player_id, p.player_name
)
SELECT
    s.*,
    RANK()       OVER (PARTITION BY s.season_year ORDER BY s.season_runs DESC) AS season_runs_rank,
    DENSE_RANK() OVER (PARTITION BY s.season_year ORDER BY s.season_runs DESC) AS season_runs_dense_rank,
    ROW_NUMBER() OVER (
        PARTITION BY s.season_year
        ORDER BY s.season_runs DESC, NVL(s.strike_rate, 0) DESC, s.player_name ASC
    ) AS season_runs_tiebreak_rn
FROM season_agg s;

-- -----------------------------------------------------------------------------
-- View 3: VW_PLAYER_BOWLING_CAREER
-- Career bowling aggregates with legal-ball economy, SR, haul counts, and ranks.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_player_bowling_career AS
WITH best_fig AS (
    SELECT
        bw.player_id,
        bw.wickets,
        bw.runs_conceded,
        ROW_NUMBER() OVER (
            PARTITION BY bw.player_id
            ORDER BY bw.wickets DESC, bw.runs_conceded ASC
        ) AS rn_bb
    FROM fact_player_match_bowling bw
),
career_bowl AS (
    SELECT
        p.player_id,
        p.player_name,
        p.primary_role,
        COUNT(DISTINCT bw.match_id)                                            AS matches_bowled,
        COUNT(*)                                                               AS innings_bowled,
        SUM(bw.legal_balls_bowled)                                             AS balls_bowled,
        TRUNC(SUM(bw.legal_balls_bowled) / 6)
            || '.' || MOD(SUM(bw.legal_balls_bowled), 6)                       AS overs_bowled_label,
        SUM(bw.runs_conceded)                                                  AS runs_conceded,
        SUM(bw.wickets)                                                        AS total_wickets,
        SUM(bw.maidens)                                                        AS maidens,
        ROUND(SUM(bw.runs_conceded)
              / NULLIF(SUM(bw.legal_balls_bowled) / 6.0, 0), 2)                AS economy_rate,
        ROUND(SUM(bw.runs_conceded) / NULLIF(SUM(bw.wickets), 0), 2)           AS bowling_avg,
        ROUND(SUM(bw.legal_balls_bowled) / NULLIF(SUM(bw.wickets), 0), 2)      AS bowling_sr,
        ROUND(SUM(bw.dot_balls_bowled) * 100.0
              / NULLIF(SUM(bw.legal_balls_bowled), 0), 2)                      AS dot_ball_pct,
        SUM(CASE WHEN bw.wickets >= 3 AND bw.wickets < 4 THEN 1 ELSE 0 END)    AS three_wickets,
        SUM(CASE WHEN bw.wickets >= 4 AND bw.wickets < 5 THEN 1 ELSE 0 END)    AS four_wickets,
        SUM(CASE WHEN bw.wickets >= 5 THEN 1 ELSE 0 END)                       AS five_wickets,
        SUM(bw.powerplay_wickets)                                              AS powerplay_wickets,
        SUM(bw.death_wickets)                                                  AS death_wickets
    FROM dim_player p
    JOIN fact_player_match_bowling bw ON p.player_id = bw.player_id
    GROUP BY p.player_id, p.player_name, p.primary_role
)
SELECT
    cb.*,
    bf.wickets || '/' || bf.runs_conceded                                      AS best_bowling_figures,
    RANK()       OVER (ORDER BY cb.total_wickets DESC)                         AS wickets_comp_rank,
    DENSE_RANK() OVER (ORDER BY cb.total_wickets DESC)                         AS wickets_dense_rank
FROM career_bowl cb
JOIN best_fig bf ON cb.player_id = bf.player_id AND bf.rn_bb = 1;

-- -----------------------------------------------------------------------------
-- View 4: VW_PLAYER_BOWLING_SEASON
-- Season-level bowling performance with Purple Cap RANK / DENSE_RANK / ROW_NUMBER.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_player_bowling_season AS
WITH season_bowl AS (
    SELECT
        bw.season_year,
        p.player_id,
        p.player_name,
        MAX(t.short_code)                                                      AS primary_team,
        COUNT(*)                                                               AS innings_bowled,
        SUM(bw.legal_balls_bowled)                                             AS balls_bowled,
        SUM(bw.runs_conceded)                                                  AS runs_conceded,
        SUM(bw.wickets)                                                        AS season_wickets,
        ROUND(SUM(bw.runs_conceded)
              / NULLIF(SUM(bw.legal_balls_bowled) / 6.0, 0), 2)                AS economy_rate,
        ROUND(SUM(bw.runs_conceded) / NULLIF(SUM(bw.wickets), 0), 2)           AS bowling_avg,
        ROUND(SUM(bw.legal_balls_bowled) / NULLIF(SUM(bw.wickets), 0), 2)      AS bowling_sr
    FROM fact_player_match_bowling bw
    JOIN dim_player p ON bw.player_id = p.player_id
    JOIN dim_team t   ON bw.team_id = t.team_id
    GROUP BY bw.season_year, p.player_id, p.player_name
)
SELECT
    sb.*,
    RANK()       OVER (PARTITION BY sb.season_year ORDER BY sb.season_wickets DESC) AS season_wkts_rank,
    DENSE_RANK() OVER (PARTITION BY sb.season_year ORDER BY sb.season_wickets DESC) AS season_wkts_dense_rank,
    ROW_NUMBER() OVER (
        PARTITION BY sb.season_year
        ORDER BY sb.season_wickets DESC, NVL(sb.economy_rate, 999) ASC, sb.player_name ASC
    ) AS season_wkts_tiebreak_rn
FROM season_bowl sb;

-- -----------------------------------------------------------------------------
-- View 5: VW_PLAYER_VS_PHASE
-- Phase-wise (Powerplay, Middle, Death) batting & bowling splits (no Super Overs).
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_player_vs_phase AS
SELECT
    'BATTING'                                                          AS discipline,
    d.season_year,
    d.match_phase,
    p.player_id,
    p.player_name,
    SUM(d.runs_off_bat)                                                AS runs,
    SUM(d.is_legal_ball_bat)                                           AS legal_balls,
    SUM(d.is_batter_out)                                               AS wickets_or_outs,
    ROUND(SUM(d.runs_off_bat) * 100.0 / NULLIF(SUM(d.is_legal_ball_bat), 0), 2) AS strike_rate,
    CAST(NULL AS NUMBER(6,2))                                          AS economy_rate
FROM fact_delivery d
JOIN dim_player p ON d.striker_id = p.player_id
WHERE d.is_super_over = 0
GROUP BY d.season_year, d.match_phase, p.player_id, p.player_name
UNION ALL
SELECT
    'BOWLING'                                                          AS discipline,
    d.season_year,
    d.match_phase,
    p.player_id,
    p.player_name,
    SUM(d.bowler_runs_conceded)                                        AS runs,
    SUM(d.is_legal_ball_bowl)                                          AS legal_balls,
    SUM(d.is_bowler_wicket)                                            AS wickets_or_outs,
    ROUND(SUM(d.is_legal_ball_bowl) / NULLIF(SUM(d.is_bowler_wicket), 0), 2) AS strike_rate,
    ROUND(SUM(d.bowler_runs_conceded) / NULLIF(SUM(d.is_legal_ball_bowl) / 6.0, 0), 2) AS economy_rate
FROM fact_delivery d
JOIN dim_player p ON d.bowler_id = p.player_id
WHERE d.is_super_over = 0
GROUP BY d.season_year, d.match_phase, p.player_id, p.player_name;

-- -----------------------------------------------------------------------------
-- View 6: VW_SEASON_TOP_PERFORMERS
-- Orange Cap & Purple Cap winners by season (preserving ties via RANK = 1).
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_season_top_performers AS
SELECT
    'ORANGE_CAP' AS award_category,
    season_year,
    player_id,
    player_name,
    primary_team,
    season_runs  AS primary_metric_value,
    batting_avg  AS secondary_metric_value,
    strike_rate  AS rate_metric_value,
    season_runs_rank AS comp_rank
FROM vw_player_batting_season
WHERE season_runs_rank = 1
UNION ALL
SELECT
    'PURPLE_CAP' AS award_category,
    season_year,
    player_id,
    player_name,
    primary_team,
    season_wickets AS primary_metric_value,
    bowling_avg    AS secondary_metric_value,
    economy_rate   AS rate_metric_value,
    season_wkts_rank AS comp_rank
FROM vw_player_bowling_season
WHERE season_wkts_rank = 1;

-- -----------------------------------------------------------------------------
-- View 7: VW_PLAYER_COMPARISON
-- Unified career profile combining Batting, Bowling, and POM awards.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_player_comparison AS
WITH pom AS (
    SELECT player_of_match_id AS player_id, COUNT(*) AS pom_awards
    FROM dim_match
    WHERE player_of_match_id IS NOT NULL
    GROUP BY player_of_match_id
)
SELECT
    p.player_id,
    p.player_name,
    p.primary_role,
    p.first_season,
    p.last_season,
    NVL(pm.pom_awards, 0)             AS pom_awards,
    NVL(bc.innings_batted, 0)         AS innings_batted,
    NVL(bc.not_outs, 0)               AS not_outs,
    NVL(bc.total_runs, 0)             AS career_runs,
    bc.batting_avg,
    bc.strike_rate                    AS batting_strike_rate,
    NVL(bc.fifties, 0)                AS fifties,
    NVL(bc.hundreds, 0)               AS hundreds,
    bc.highest_score_label,
    NVL(bw.innings_bowled, 0)         AS innings_bowled,
    NVL(bw.total_wickets, 0)          AS career_wickets,
    bw.economy_rate,
    bw.bowling_avg,
    bw.bowling_sr,
    bw.best_bowling_figures
FROM dim_player p
LEFT JOIN vw_player_batting_career bc ON p.player_id = bc.player_id
LEFT JOIN vw_player_bowling_career bw ON p.player_id = bw.player_id
LEFT JOIN pom pm                      ON p.player_id = pm.player_id;
