# Star-Schema & Entity-Relationship Architecture

## 1. Design Philosophy

The analytical warehouse follows a **Kimball Star Schema** tailored for Oracle SQL and Power BI VertiPaq:
- **Conformed Dimensions** (`dim_season`, `dim_team`, `dim_venue`, `dim_player`, `dim_match`) hold standardized canonical names alongside raw source names for full auditability.
- **Granular Atomic Fact** (`fact_delivery`) preserves every ball bowled (`295,732` rows across regular + Super Over innings) with pre-computed boolean flags (`is_legal_ball_bat`, `is_legal_ball_bowl`, `is_bowler_wicket`, `is_batter_out`, `match_phase`) so SQL and DAX avoid repeated string parsing.
- **Aggregate Innings Facts** (`fact_player_match_batting`, `fact_player_match_bowling`) sit at `(match_id, innings, player_id)` grain to make **Not-Out counts**, **50s/100s**, **3W/4W/5W hauls**, **Highest Score**, and **Best Bowling Figures** instantaneous without scanning 295K delivery rows per slicer click.

---

## 2. Star-Schema ER Diagram

```mermaid
erDiagram
    DIM_SEASON ||--o{ DIM_MATCH : "hosts"
    DIM_VENUE ||--o{ DIM_MATCH : "played_at"
    DIM_TEAM ||--o{ DIM_MATCH : "team1 / team2 / winner"
    DIM_MATCH ||--o{ FACT_DELIVERY : "contains"
    DIM_MATCH ||--o{ FACT_PLAYER_MATCH_BATTING : "summarizes"
    DIM_MATCH ||--o{ FACT_PLAYER_MATCH_BOWLING : "summarizes"
    DIM_PLAYER ||--o{ FACT_DELIVERY : "striker / non_striker / bowler"
    DIM_PLAYER ||--o{ FACT_PLAYER_MATCH_BATTING : "bats_in"
    DIM_PLAYER ||--o{ FACT_PLAYER_MATCH_BOWLING : "bowls_in"
    DIM_TEAM ||--o{ FACT_DELIVERY : "batting_team / bowling_team"
    DIM_TEAM ||--o{ FACT_PLAYER_MATCH_BATTING : "represents"
    DIM_TEAM ||--o{ FACT_PLAYER_MATCH_BOWLING : "represents"

    DIM_SEASON {
        number season_year PK
        varchar2 season_label
        number total_matches
        date start_date
        date end_date
    }

    DIM_TEAM {
        number team_id PK
        varchar2 franchise_code
        varchar2 canonical_team_name
        varchar2 short_code
        number is_active
    }

    DIM_VENUE {
        number venue_id PK
        varchar2 canonical_venue_name
        varchar2 city
        varchar2 country
    }

    DIM_PLAYER {
        number player_id PK
        varchar2 cricsheet_person_id UK
        varchar2 player_name UK
        varchar2 primary_role
        number first_season
        number last_season
    }

    DIM_MATCH {
        number match_id PK
        number season_year FK
        date match_date
        number venue_id FK
        number team1_id FK
        number team2_id FK
        number toss_winner_id FK
        varchar2 toss_decision
        number winner_id FK
        varchar2 outcome_type
        number win_by_runs
        number win_by_wickets
        number player_of_match_id FK
        varchar2 match_stage
    }

    FACT_DELIVERY {
        number delivery_id PK
        number match_id FK
        number season_year FK
        number innings
        number is_super_over
        number over_num
        number ball_in_over
        varchar2 match_phase
        number batting_team_id FK
        number bowling_team_id FK
        number striker_id FK
        number non_striker_id FK
        number bowler_id FK
        number runs_off_bat
        number extras
        number wide_runs
        number noball_runs
        number bye_runs
        number legbye_runs
        number penalty_runs
        number bowler_runs_conceded
        number is_legal_ball_bat
        number is_legal_ball_bowl
        number is_four
        number is_six
        number is_dot_ball_bat
        number is_dot_ball_bowl
        varchar2 wicket_type
        number dismissed_player_id FK
        number is_batter_out
        number is_bowler_wicket
        number fielder1_id FK
    }

    FACT_PLAYER_MATCH_BATTING {
        number match_id PK
        number innings PK
        number player_id PK
        number season_year FK
        number team_id FK
        number vs_team_id FK
        number runs_scored
        number balls_faced
        number fours
        number sixes
        number dot_balls_faced
        number is_dismissed
        number is_not_out
        varchar2 dismissal_kind
        number batting_position
        number powerplay_runs
        number middle_runs
        number death_runs
    }

    FACT_PLAYER_MATCH_BOWLING {
        number match_id PK
        number innings PK
        number player_id PK
        number season_year FK
        number team_id FK
        number vs_team_id FK
        number legal_balls_bowled
        number runs_conceded
        number wickets
        number maidens
        number wides_conceded
        number noballs_conceded
        number fours_conceded
        number sixes_conceded
        number dot_balls_bowled
        number powerplay_wickets
        number death_wickets
    }
```

---

## 3. Table Grain & Join Cardinality

| Table | Role | Grain | Primary Key | Expected Rows (2008–2026) |
| :--- | :--- | :--- | :--- | :--- |
| `DIM_SEASON` | Dimension | 1 row per IPL season | `season_year` | 19 |
| `DIM_TEAM` | Dimension | 1 row per canonical franchise | `team_id` | ~15 |
| `DIM_VENUE` | Dimension | 1 row per canonical stadium | `venue_id` | ~35 |
| `DIM_PLAYER` | Dimension | 1 row per unique cricketer | `player_id` | ~800+ |
| `DIM_MATCH` | Dimension | 1 row per IPL match | `match_id` | 1,243 |
| `FACT_DELIVERY` | Atomic Fact | 1 row per ball delivered | `delivery_id` | 295,732 |
| `FACT_PLAYER_MATCH_BATTING` | Innings Fact | 1 row per `(match_id, innings, batter)` in regular innings | `(match_id, innings, player_id)` | ~18,500 |
| `FACT_PLAYER_MATCH_BOWLING` | Innings Fact | 1 row per `(match_id, innings, bowler)` in regular innings | `(match_id, innings, player_id)` | ~14,500 |

### Power BI Relationship Rules
- `DIM_SEASON[season_year]` `1 -> *` `DIM_MATCH[season_year]` (Single direction)
- `DIM_MATCH[match_id]` `1 -> *` `FACT_PLAYER_MATCH_BATTING[match_id]`, `FACT_PLAYER_MATCH_BOWLING[match_id]`, `FACT_DELIVERY[match_id]`
- `DIM_PLAYER[player_id]` `1 -> *` `FACT_PLAYER_MATCH_BATTING[player_id]` (Active), `FACT_PLAYER_MATCH_BOWLING[player_id]` (Active)
- In `FACT_DELIVERY`, `striker_id` is the **Active** relationship to `DIM_PLAYER[player_id]`; `bowler_id` and `dismissed_player_id` are **Inactive** relationships activated via `USERELATIONSHIP()` inside DAX bowling measures (or queried directly via `FACT_PLAYER_MATCH_BOWLING`!).
- `DIM_TEAM[team_id]` connects actively to `FACT_PLAYER_MATCH_BATTING[team_id]` and `FACT_PLAYER_MATCH_BOWLING[team_id]`, and via inactive `USERELATIONSHIP` to `vs_team_id` / `DIM_MATCH[winner_id]`.
