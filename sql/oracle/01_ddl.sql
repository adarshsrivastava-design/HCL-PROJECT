-- =============================================================================
-- 01_ddl.sql — Oracle SQL Star Schema DDL for IPL Player Performance Analytics
-- Target: Oracle Database 19c / 21c / 23ai
-- =============================================================================

-- Idempotent teardown in child-to-parent dependency order
BEGIN
    FOR t IN (
        SELECT table_name FROM user_tables
        WHERE table_name IN (
            'FACT_PLAYER_MATCH_BOWLING',
            'FACT_PLAYER_MATCH_BATTING',
            'FACT_DELIVERY',
            'DIM_MATCH',
            'DIM_PLAYER',
            'DIM_VENUE',
            'DIM_TEAM',
            'DIM_SEASON'
        )
    ) LOOP
        EXECUTE IMMEDIATE 'DROP TABLE ' || t.table_name || ' CASCADE CONSTRAINTS PURGE';
    END LOOP;
END;
/

-- -----------------------------------------------------------------------------
-- Dimension 1: DIM_SEASON
-- -----------------------------------------------------------------------------
CREATE TABLE dim_season (
    season_year    NUMBER(4)     NOT NULL,
    season_label   VARCHAR2(20)  NOT NULL,
    total_matches  NUMBER(5)     NOT NULL,
    start_date     DATE          NOT NULL,
    end_date       DATE          NOT NULL,
    CONSTRAINT pk_dim_season PRIMARY KEY (season_year),
    CONSTRAINT chk_dim_season_year CHECK (season_year BETWEEN 2008 AND 2100),
    CONSTRAINT chk_dim_season_dates CHECK (end_date >= start_date)
);

COMMENT ON TABLE dim_season IS 'Conformed IPL season dimension (standardized integer year).';

-- -----------------------------------------------------------------------------
-- Dimension 2: DIM_TEAM
-- -----------------------------------------------------------------------------
CREATE TABLE dim_team (
    team_id              NUMBER(5)      NOT NULL,
    franchise_code       VARCHAR2(10)   NOT NULL,
    canonical_team_name  VARCHAR2(100)  NOT NULL,
    short_code           VARCHAR2(10)   NOT NULL,
    is_active            NUMBER(1)      DEFAULT 1 NOT NULL,
    CONSTRAINT pk_dim_team PRIMARY KEY (team_id),
    CONSTRAINT uq_dim_team_code UNIQUE (franchise_code),
    CONSTRAINT chk_dim_team_active CHECK (is_active IN (0, 1))
);

COMMENT ON TABLE dim_team IS 'Canonical IPL franchise dimension unifying rebranded teams.';

-- -----------------------------------------------------------------------------
-- Dimension 3: DIM_VENUE
-- -----------------------------------------------------------------------------
CREATE TABLE dim_venue (
    venue_id              NUMBER(5)      NOT NULL,
    canonical_venue_name  VARCHAR2(150)  NOT NULL,
    city                  VARCHAR2(80)   NOT NULL,
    country               VARCHAR2(60)   NOT NULL,
    CONSTRAINT pk_dim_venue PRIMARY KEY (venue_id),
    CONSTRAINT uq_dim_venue_name UNIQUE (canonical_venue_name)
);

COMMENT ON TABLE dim_venue IS 'Normalized stadium dimension mapping 60 raw names to canonical venues.';

-- -----------------------------------------------------------------------------
-- Dimension 4: DIM_PLAYER
-- -----------------------------------------------------------------------------
CREATE TABLE dim_player (
    player_id            NUMBER(8)      NOT NULL,
    cricsheet_person_id  VARCHAR2(32)   NOT NULL,
    player_name          VARCHAR2(120)  NOT NULL,
    primary_role         VARCHAR2(30)   NOT NULL,
    first_season         NUMBER(4),
    last_season          NUMBER(4),
    CONSTRAINT pk_dim_player PRIMARY KEY (player_id),
    CONSTRAINT uq_dim_player_name UNIQUE (player_name),
    CONSTRAINT chk_dim_player_role CHECK (
        primary_role IN ('Batter', 'Bowler', 'All-Rounder', 'Wicketkeeper-Batter')
    )
);

COMMENT ON TABLE dim_player IS 'Unique cricketer dimension with Cricsheet person registry ID and primary role.';

-- -----------------------------------------------------------------------------
-- Dimension 5: DIM_MATCH
-- -----------------------------------------------------------------------------
CREATE TABLE dim_match (
    match_id           NUMBER(10)     NOT NULL,
    season_year        NUMBER(4)      NOT NULL,
    match_date         DATE           NOT NULL,
    venue_id           NUMBER(5)      NOT NULL,
    team1_id           NUMBER(5)      NOT NULL,
    team2_id           NUMBER(5)      NOT NULL,
    toss_winner_id     NUMBER(5),
    toss_decision      VARCHAR2(10),
    winner_id          NUMBER(5),
    outcome_type       VARCHAR2(20)   DEFAULT 'normal' NOT NULL,
    win_by_runs        NUMBER(4)      DEFAULT 0 NOT NULL,
    win_by_wickets     NUMBER(2)      DEFAULT 0 NOT NULL,
    player_of_match_id NUMBER(8),
    match_stage        VARCHAR2(40)   DEFAULT 'League' NOT NULL,
    CONSTRAINT pk_dim_match PRIMARY KEY (match_id),
    CONSTRAINT fk_match_season FOREIGN KEY (season_year) REFERENCES dim_season(season_year),
    CONSTRAINT fk_match_venue  FOREIGN KEY (venue_id)    REFERENCES dim_venue(venue_id),
    CONSTRAINT fk_match_team1  FOREIGN KEY (team1_id)    REFERENCES dim_team(team_id),
    CONSTRAINT fk_match_team2  FOREIGN KEY (team2_id)    REFERENCES dim_team(team_id),
    CONSTRAINT fk_match_toss   FOREIGN KEY (toss_winner_id) REFERENCES dim_team(team_id),
    CONSTRAINT fk_match_winner FOREIGN KEY (winner_id)      REFERENCES dim_team(team_id),
    CONSTRAINT fk_match_pom    FOREIGN KEY (player_of_match_id) REFERENCES dim_player(player_id),
    CONSTRAINT chk_match_outcome CHECK (outcome_type IN ('normal', 'tie', 'no result'))
);

CREATE INDEX idx_match_season ON dim_match (season_year);
CREATE INDEX idx_match_winner ON dim_match (winner_id);

-- -----------------------------------------------------------------------------
-- Fact 1: FACT_DELIVERY (Atomic Ball-by-Ball Grain)
-- -----------------------------------------------------------------------------
CREATE TABLE fact_delivery (
    delivery_id           NUMBER(10)    NOT NULL,
    match_id              NUMBER(10)    NOT NULL,
    season_year           NUMBER(4)     NOT NULL,
    innings               NUMBER(2)     NOT NULL,
    is_super_over         NUMBER(1)     NOT NULL,
    over_num              NUMBER(2)     NOT NULL,
    ball_in_over          NUMBER(2)     NOT NULL,
    match_phase           VARCHAR2(20)  NOT NULL,
    batting_team_id       NUMBER(5)     NOT NULL,
    bowling_team_id       NUMBER(5)     NOT NULL,
    striker_id            NUMBER(8)     NOT NULL,
    non_striker_id        NUMBER(8)     NOT NULL,
    bowler_id             NUMBER(8)     NOT NULL,
    runs_off_bat          NUMBER(2)     DEFAULT 0 NOT NULL,
    extras                NUMBER(2)     DEFAULT 0 NOT NULL,
    wide_runs             NUMBER(2)     DEFAULT 0 NOT NULL,
    noball_runs           NUMBER(2)     DEFAULT 0 NOT NULL,
    bye_runs              NUMBER(2)     DEFAULT 0 NOT NULL,
    legbye_runs           NUMBER(2)     DEFAULT 0 NOT NULL,
    penalty_runs          NUMBER(2)     DEFAULT 0 NOT NULL,
    bowler_runs_conceded  NUMBER(2)     DEFAULT 0 NOT NULL,
    is_legal_ball_bat     NUMBER(1)     NOT NULL,
    is_legal_ball_bowl    NUMBER(1)     NOT NULL,
    is_four               NUMBER(1)     NOT NULL,
    is_six                NUMBER(1)     NOT NULL,
    is_dot_ball_bat       NUMBER(1)     NOT NULL,
    is_dot_ball_bowl      NUMBER(1)     NOT NULL,
    wicket_type           VARCHAR2(40),
    dismissed_player_id   NUMBER(8),
    is_batter_out         NUMBER(1)     DEFAULT 0 NOT NULL,
    is_bowler_wicket      NUMBER(1)     DEFAULT 0 NOT NULL,
    fielder1_id           NUMBER(8),
    CONSTRAINT pk_fact_delivery PRIMARY KEY (delivery_id),
    CONSTRAINT fk_del_match       FOREIGN KEY (match_id)            REFERENCES dim_match(match_id),
    CONSTRAINT fk_del_season      FOREIGN KEY (season_year)         REFERENCES dim_season(season_year),
    CONSTRAINT fk_del_bat_team    FOREIGN KEY (batting_team_id)     REFERENCES dim_team(team_id),
    CONSTRAINT fk_del_bowl_team   FOREIGN KEY (bowling_team_id)     REFERENCES dim_team(team_id),
    CONSTRAINT fk_del_striker     FOREIGN KEY (striker_id)          REFERENCES dim_player(player_id),
    CONSTRAINT fk_del_non_striker FOREIGN KEY (non_striker_id)      REFERENCES dim_player(player_id),
    CONSTRAINT fk_del_bowler      FOREIGN KEY (bowler_id)           REFERENCES dim_player(player_id),
    CONSTRAINT fk_del_dismissed   FOREIGN KEY (dismissed_player_id) REFERENCES dim_player(player_id),
    CONSTRAINT fk_del_fielder1    FOREIGN KEY (fielder1_id)         REFERENCES dim_player(player_id),
    CONSTRAINT chk_del_super_over CHECK (is_super_over IN (0, 1)),
    CONSTRAINT chk_del_phase      CHECK (match_phase IN ('Powerplay', 'Middle', 'Death', 'Super Over'))
);

CREATE INDEX idx_del_match_inn ON fact_delivery (match_id, innings);
CREATE INDEX idx_del_striker   ON fact_delivery (striker_id, season_year);
CREATE INDEX idx_del_bowler    ON fact_delivery (bowler_id, season_year);
CREATE INDEX idx_del_phase     ON fact_delivery (is_super_over, match_phase);

-- -----------------------------------------------------------------------------
-- Fact 2: FACT_PLAYER_MATCH_BATTING (Regular-Innings Batter Grain)
-- -----------------------------------------------------------------------------
CREATE TABLE fact_player_match_batting (
    match_id          NUMBER(10)    NOT NULL,
    innings           NUMBER(2)     NOT NULL,
    player_id         NUMBER(8)     NOT NULL,
    season_year       NUMBER(4)     NOT NULL,
    team_id           NUMBER(5)     NOT NULL,
    vs_team_id        NUMBER(5)     NOT NULL,
    runs_scored       NUMBER(4)     DEFAULT 0 NOT NULL,
    balls_faced       NUMBER(4)     DEFAULT 0 NOT NULL,
    fours             NUMBER(3)     DEFAULT 0 NOT NULL,
    sixes             NUMBER(3)     DEFAULT 0 NOT NULL,
    dot_balls_faced   NUMBER(4)     DEFAULT 0 NOT NULL,
    is_dismissed      NUMBER(1)     DEFAULT 0 NOT NULL,
    is_not_out        NUMBER(1)     DEFAULT 1 NOT NULL,
    dismissal_kind    VARCHAR2(40),
    batting_position  NUMBER(2)     NOT NULL,
    powerplay_runs    NUMBER(4)     DEFAULT 0 NOT NULL,
    middle_runs       NUMBER(4)     DEFAULT 0 NOT NULL,
    death_runs        NUMBER(4)     DEFAULT 0 NOT NULL,
    CONSTRAINT pk_fact_bat PRIMARY KEY (match_id, innings, player_id),
    CONSTRAINT fk_bat_match   FOREIGN KEY (match_id)    REFERENCES dim_match(match_id),
    CONSTRAINT fk_bat_player  FOREIGN KEY (player_id)   REFERENCES dim_player(player_id),
    CONSTRAINT fk_bat_season  FOREIGN KEY (season_year) REFERENCES dim_season(season_year),
    CONSTRAINT fk_bat_team    FOREIGN KEY (team_id)     REFERENCES dim_team(team_id),
    CONSTRAINT fk_bat_vs_team FOREIGN KEY (vs_team_id)  REFERENCES dim_team(team_id),
    CONSTRAINT chk_bat_inn    CHECK (innings IN (1, 2)),
    CONSTRAINT chk_bat_out    CHECK (is_dismissed + is_not_out = 1)
);

CREATE INDEX idx_bat_player_season ON fact_player_match_batting (player_id, season_year);
CREATE INDEX idx_bat_season_runs   ON fact_player_match_batting (season_year, runs_scored);

-- -----------------------------------------------------------------------------
-- Fact 3: FACT_PLAYER_MATCH_BOWLING (Regular-Innings Bowler Grain)
-- -----------------------------------------------------------------------------
CREATE TABLE fact_player_match_bowling (
    match_id            NUMBER(10)  NOT NULL,
    innings             NUMBER(2)   NOT NULL,
    player_id           NUMBER(8)   NOT NULL,
    season_year         NUMBER(4)   NOT NULL,
    team_id             NUMBER(5)   NOT NULL,
    vs_team_id          NUMBER(5)   NOT NULL,
    legal_balls_bowled  NUMBER(3)   DEFAULT 0 NOT NULL,
    runs_conceded       NUMBER(4)   DEFAULT 0 NOT NULL,
    wickets             NUMBER(2)   DEFAULT 0 NOT NULL,
    maidens             NUMBER(2)   DEFAULT 0 NOT NULL,
    wides_conceded      NUMBER(3)   DEFAULT 0 NOT NULL,
    noballs_conceded    NUMBER(3)   DEFAULT 0 NOT NULL,
    fours_conceded      NUMBER(3)   DEFAULT 0 NOT NULL,
    sixes_conceded      NUMBER(3)   DEFAULT 0 NOT NULL,
    dot_balls_bowled    NUMBER(3)   DEFAULT 0 NOT NULL,
    powerplay_wickets   NUMBER(2)   DEFAULT 0 NOT NULL,
    death_wickets       NUMBER(2)   DEFAULT 0 NOT NULL,
    CONSTRAINT pk_fact_bowl PRIMARY KEY (match_id, innings, player_id),
    CONSTRAINT fk_bowl_match   FOREIGN KEY (match_id)    REFERENCES dim_match(match_id),
    CONSTRAINT fk_bowl_player  FOREIGN KEY (player_id)   REFERENCES dim_player(player_id),
    CONSTRAINT fk_bowl_season  FOREIGN KEY (season_year) REFERENCES dim_season(season_year),
    CONSTRAINT fk_bowl_team    FOREIGN KEY (team_id)     REFERENCES dim_team(team_id),
    CONSTRAINT fk_bowl_vs_team FOREIGN KEY (vs_team_id)  REFERENCES dim_team(team_id),
    CONSTRAINT chk_bowl_inn    CHECK (innings IN (1, 2))
);

CREATE INDEX idx_bowl_player_season ON fact_player_match_bowling (player_id, season_year);
CREATE INDEX idx_bowl_season_wkts   ON fact_player_match_bowling (season_year, wickets);
