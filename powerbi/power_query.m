// =============================================================================
// power_query.m — Power Query M Scripts for IPL Star Schema
// Configure parameter `pDataFolder` to your local `data/processed` path
// (or swap Csv.Document(...) with Oracle.Database(...) for live Oracle mode).
// =============================================================================

// Parameter: pDataFolder (Text)
// Example: "C:\\Projects\\ipl-player-performance-dashboard\\data\\processed\\"

// --- 1. dim_season ---
let
    Source = Csv.Document(File.Contents(pDataFolder & "dim_season.csv"), [Delimiter=",", Columns=5, Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(PromotedHeaders, {
        {"season_year", Int64.Type},
        {"season_label", type text},
        {"total_matches", Int64.Type},
        {"start_date", type date},
        {"end_date", type date}
    })
in
    Typed

// --- 2. dim_team ---
let
    Source = Csv.Document(File.Contents(pDataFolder & "dim_team.csv"), [Delimiter=",", Columns=5, Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(PromotedHeaders, {
        {"team_id", Int64.Type},
        {"franchise_code", type text},
        {"canonical_team_name", type text},
        {"short_code", type text},
        {"is_active", Int64.Type}
    })
in
    Typed

// --- 3. dim_venue ---
let
    Source = Csv.Document(File.Contents(pDataFolder & "dim_venue.csv"), [Delimiter=",", Columns=4, Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(PromotedHeaders, {
        {"venue_id", Int64.Type},
        {"canonical_venue_name", type text},
        {"city", type text},
        {"country", type text}
    })
in
    Typed

// --- 4. dim_player ---
let
    Source = Csv.Document(File.Contents(pDataFolder & "dim_player.csv"), [Delimiter=",", Columns=6, Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(PromotedHeaders, {
        {"player_id", Int64.Type},
        {"cricsheet_person_id", type text},
        {"player_name", type text},
        {"primary_role", type text},
        {"first_season", Int64.Type},
        {"last_season", Int64.Type}
    })
in
    Typed

// --- 5. dim_match ---
let
    Source = Csv.Document(File.Contents(pDataFolder & "dim_match.csv"), [Delimiter=",", Columns=14, Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(PromotedHeaders, {
        {"match_id", Int64.Type},
        {"season_year", Int64.Type},
        {"match_date", type date},
        {"venue_id", Int64.Type},
        {"team1_id", Int64.Type},
        {"team2_id", Int64.Type},
        {"toss_winner_id", Int64.Type},
        {"toss_decision", type text},
        {"winner_id", Int64.Type},
        {"outcome_type", type text},
        {"win_by_runs", Int64.Type},
        {"win_by_wickets", Int64.Type},
        {"player_of_match_id", Int64.Type},
        {"match_stage", type text}
    })
in
    Typed

// --- 6. fact_player_match_batting ---
let
    Source = Csv.Document(File.Contents(pDataFolder & "fact_player_match_batting.csv"), [Delimiter=",", Columns=18, Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(PromotedHeaders, {
        {"match_id", Int64.Type},
        {"innings", Int64.Type},
        {"player_id", Int64.Type},
        {"season_year", Int64.Type},
        {"team_id", Int64.Type},
        {"vs_team_id", Int64.Type},
        {"runs_scored", Int64.Type},
        {"balls_faced", Int64.Type},
        {"fours", Int64.Type},
        {"sixes", Int64.Type},
        {"dot_balls_faced", Int64.Type},
        {"is_dismissed", Int64.Type},
        {"is_not_out", Int64.Type},
        {"dismissal_kind", type text},
        {"batting_position", Int64.Type},
        {"powerplay_runs", Int64.Type},
        {"middle_runs", Int64.Type},
        {"death_runs", Int64.Type}
    })
in
    Typed

// --- 7. fact_player_match_bowling ---
let
    Source = Csv.Document(File.Contents(pDataFolder & "fact_player_match_bowling.csv"), [Delimiter=",", Columns=17, Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(PromotedHeaders, {
        {"match_id", Int64.Type},
        {"innings", Int64.Type},
        {"player_id", Int64.Type},
        {"season_year", Int64.Type},
        {"team_id", Int64.Type},
        {"vs_team_id", Int64.Type},
        {"legal_balls_bowled", Int64.Type},
        {"runs_conceded", Int64.Type},
        {"wickets", Int64.Type},
        {"maidens", Int64.Type},
        {"wides_conceded", Int64.Type},
        {"noballs_conceded", Int64.Type},
        {"fours_conceded", Int64.Type},
        {"sixes_conceded", Int64.Type},
        {"dot_balls_bowled", Int64.Type},
        {"powerplay_wickets", Int64.Type},
        {"death_wickets", Int64.Type}
    })
in
    Typed
