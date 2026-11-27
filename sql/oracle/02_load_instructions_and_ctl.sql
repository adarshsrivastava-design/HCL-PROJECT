-- =============================================================================
-- 02_load_instructions_and_ctl.sql — Bulk Load Guide & Post-Load Validation
-- =============================================================================
-- Run 01_ddl.sql first, then load the processed CSVs produced by
-- `python3 src/clean_ipl_data.py` in dependency order using Oracle SQL*Loader
-- (`sqlldr`) or Oracle SQL Developer Import Wizard.
--
-- Example SQL*Loader commands (execute from repository root):
--
--   sqlldr userid=ipl_user/password@service control=sql/oracle/ctl/dim_season.ctl
--   ...
--
-- Below are the exact SQL*Loader control specifications for each table, followed
-- by post-load statistics gathering and integrity checks.
-- =============================================================================

/*
--------------------------------------------------------------------------------
1) dim_season.ctl
--------------------------------------------------------------------------------
OPTIONS (SKIP=1, DIRECT=TRUE)
LOAD DATA
INFILE 'data/processed/dim_season.csv'
BADFILE 'dim_season.bad'
TRUNCATE INTO TABLE dim_season
FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"' TRAILING NULLCOLS
(
    season_year,
    season_label,
    total_matches,
    start_date DATE "YYYY-MM-DD",
    end_date   DATE "YYYY-MM-DD"
)

--------------------------------------------------------------------------------
2) dim_team.ctl
--------------------------------------------------------------------------------
OPTIONS (SKIP=1, DIRECT=TRUE)
LOAD DATA
INFILE 'data/processed/dim_team.csv'
TRUNCATE INTO TABLE dim_team
FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"' TRAILING NULLCOLS
(
    team_id,
    franchise_code,
    canonical_team_name,
    short_code,
    is_active
)

--------------------------------------------------------------------------------
3) dim_venue.ctl
--------------------------------------------------------------------------------
OPTIONS (SKIP=1, DIRECT=TRUE)
LOAD DATA
INFILE 'data/processed/dim_venue.csv'
TRUNCATE INTO TABLE dim_venue
FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"' TRAILING NULLCOLS
(
    venue_id,
    canonical_venue_name,
    city,
    country
)

--------------------------------------------------------------------------------
4) dim_player.ctl
--------------------------------------------------------------------------------
OPTIONS (SKIP=1, DIRECT=TRUE)
LOAD DATA
INFILE 'data/processed/dim_player.csv'
TRUNCATE INTO TABLE dim_player
FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"' TRAILING NULLCOLS
(
    player_id,
    cricsheet_person_id,
    player_name,
    primary_role,
    first_season,
    last_season
)

--------------------------------------------------------------------------------
5) dim_match.ctl
--------------------------------------------------------------------------------
OPTIONS (SKIP=1, DIRECT=TRUE)
LOAD DATA
INFILE 'data/processed/dim_match.csv'
TRUNCATE INTO TABLE dim_match
FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"' TRAILING NULLCOLS
(
    match_id,
    season_year,
    match_date DATE "YYYY-MM-DD",
    venue_id,
    team1_id,
    team2_id,
    toss_winner_id,
    toss_decision,
    winner_id,
    outcome_type,
    win_by_runs,
    win_by_wickets,
    player_of_match_id,
    match_stage
)

--------------------------------------------------------------------------------
6) fact_delivery.ctl
--------------------------------------------------------------------------------
OPTIONS (SKIP=1, DIRECT=TRUE)
LOAD DATA
INFILE 'data/processed/fact_delivery.csv'
TRUNCATE INTO TABLE fact_delivery
FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"' TRAILING NULLCOLS
(
    delivery_id, match_id, season_year, innings, is_super_over,
    over_num, ball_in_over, match_phase, batting_team_id, bowling_team_id,
    striker_id, non_striker_id, bowler_id, runs_off_bat, extras,
    wide_runs, noball_runs, bye_runs, legbye_runs, penalty_runs,
    bowler_runs_conceded, is_legal_ball_bat, is_legal_ball_bowl,
    is_four, is_six, is_dot_ball_bat, is_dot_ball_bowl,
    wicket_type, dismissed_player_id, is_batter_out, is_bowler_wicket,
    fielder1_id
)

--------------------------------------------------------------------------------
7) fact_player_match_batting.ctl
--------------------------------------------------------------------------------
OPTIONS (SKIP=1, DIRECT=TRUE)
LOAD DATA
INFILE 'data/processed/fact_player_match_batting.csv'
TRUNCATE INTO TABLE fact_player_match_batting
FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"' TRAILING NULLCOLS
(
    match_id, innings, player_id, season_year, team_id, vs_team_id,
    runs_scored, balls_faced, fours, sixes, dot_balls_faced,
    is_dismissed, is_not_out, dismissal_kind, batting_position,
    powerplay_runs, middle_runs, death_runs
)

--------------------------------------------------------------------------------
8) fact_player_match_bowling.ctl
--------------------------------------------------------------------------------
OPTIONS (SKIP=1, DIRECT=TRUE)
LOAD DATA
INFILE 'data/processed/fact_player_match_bowling.csv'
TRUNCATE INTO TABLE fact_player_match_bowling
FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"' TRAILING NULLCOLS
(
    match_id, innings, player_id, season_year, team_id, vs_team_id,
    legal_balls_bowled, runs_conceded, wickets, maidens,
    wides_conceded, noballs_conceded, fours_conceded, sixes_conceded,
    dot_balls_bowled, powerplay_wickets, death_wickets
)
*/

-- -----------------------------------------------------------------------------
-- Post-Load Optimizer Statistics & Row Count Audit
-- -----------------------------------------------------------------------------
BEGIN
    DBMS_STATS.GATHER_SCHEMA_STATS(ownname => USER, cascade => TRUE);
END;
/

SELECT 'DIM_SEASON' AS table_name, COUNT(*) AS row_count FROM dim_season
UNION ALL
SELECT 'DIM_TEAM',                  COUNT(*) FROM dim_team
UNION ALL
SELECT 'DIM_VENUE',                 COUNT(*) FROM dim_venue
UNION ALL
SELECT 'DIM_PLAYER',                COUNT(*) FROM dim_player
UNION ALL
SELECT 'DIM_MATCH',                 COUNT(*) FROM dim_match
UNION ALL
SELECT 'FACT_DELIVERY',             COUNT(*) FROM fact_delivery
UNION ALL
SELECT 'FACT_PLAYER_MATCH_BATTING', COUNT(*) FROM fact_player_match_batting
UNION ALL
SELECT 'FACT_PLAYER_MATCH_BOWLING', COUNT(*) FROM fact_player_match_bowling;
