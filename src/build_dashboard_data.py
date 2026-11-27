"""
build_dashboard_data.py
=======================
Exports a compact, pre-aggregated JSON payload from `data/processed/` and
embeds it into `dashboard/index.html` so the interactive web dashboard runs
standalone via `file://` or any static server with zero backend dependencies.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
PROC_DIR = BASE_DIR / "data" / "processed"
DASH_DIR = BASE_DIR / "dashboard"


def build_payload() -> dict:
    dim_season = pd.read_csv(PROC_DIR / "dim_season.csv")
    dim_team = pd.read_csv(PROC_DIR / "dim_team.csv")
    dim_player = pd.read_csv(PROC_DIR / "dim_player.csv")
    dim_match = pd.read_csv(PROC_DIR / "dim_match.csv")
    fact_bat = pd.read_csv(PROC_DIR / "fact_player_match_batting.csv")
    fact_bowl = pd.read_csv(PROC_DIR / "fact_player_match_bowling.csv")
    verif = pd.read_csv(PROC_DIR / "official_stats_verification.csv")
    with open(PROC_DIR / "data_quality_summary.json", encoding="utf-8") as f:
        dq = json.load(f)

    team_map = dict(zip(dim_team["team_id"], dim_team["short_code"]))
    team_name_map = dict(zip(dim_team["team_id"], dim_team["canonical_team_name"]))
    player_map = dict(zip(dim_player["player_id"], dim_player["player_name"]))
    role_map = dict(zip(dim_player["player_id"], dim_player["primary_role"]))

    # Batting per (player, season, team)
    bat_st = (
        fact_bat.groupby(["player_id", "season_year", "team_id"], as_index=False)
        .agg(
            inns=("match_id", "count"),
            no=("is_not_out", "sum"),
            outs=("is_dismissed", "sum"),
            runs=("runs_scored", "sum"),
            bf=("balls_faced", "sum"),
            fours=("fours", "sum"),
            sixes=("sixes", "sum"),
            dots=("dot_balls_faced", "sum"),
            hs=("runs_scored", "max"),
            fifties=("runs_scored", lambda s: int(((s >= 50) & (s < 100)).sum())),
            hundreds=("runs_scored", lambda s: int((s >= 100).sum())),
            pp_runs=("powerplay_runs", "sum"),
            mid_runs=("middle_runs", "sum"),
            dth_runs=("death_runs", "sum"),
        )
    )
    bat_st["player"] = bat_st["player_id"].map(player_map)
    bat_st["role"] = bat_st["player_id"].map(role_map)
    bat_st["team"] = bat_st["team_id"].map(team_map)

    # Bowling per (player, season, team)
    bowl_st = (
        fact_bowl.groupby(["player_id", "season_year", "team_id"], as_index=False)
        .agg(
            bowl_inns=("match_id", "count"),
            balls=("legal_balls_bowled", "sum"),
            runs_conc=("runs_conceded", "sum"),
            wkts=("wickets", "sum"),
            maidens=("maidens", "sum"),
            dots_bowl=("dot_balls_bowled", "sum"),
            pp_wkts=("powerplay_wickets", "sum"),
            dth_wkts=("death_wickets", "sum"),
            hauls_3p=("wickets", lambda s: int((s >= 3).sum())),
        )
    )
    bowl_st["player"] = bowl_st["player_id"].map(player_map)
    bowl_st["role"] = bowl_st["player_id"].map(role_map)
    bowl_st["team"] = bowl_st["team_id"].map(team_map)

    # Recent / top innings sample per player for drill-down (top 200 players by runs+wkts*20)
    top_bat_ids = (
        fact_bat.groupby("player_id")["runs_scored"].sum().sort_values(ascending=False).head(120).index
    )
    top_bowl_ids = (
        fact_bowl.groupby("player_id")["wickets"].sum().sort_values(ascending=False).head(100).index
    )
    drill_ids = set(top_bat_ids) | set(top_bowl_ids)

    match_date_map = dict(zip(dim_match["match_id"], dim_match["match_date"]))

    bat_drill = fact_bat[fact_bat["player_id"].isin(drill_ids)].copy()
    bat_drill["date"] = bat_drill["match_id"].map(match_date_map)
    bat_drill["player"] = bat_drill["player_id"].map(player_map)
    bat_drill["team"] = bat_drill["team_id"].map(team_map)
    bat_drill["vs"] = bat_drill["vs_team_id"].map(team_map)
    bat_drill = bat_drill.sort_values(["date", "match_id"], ascending=[False, False])

    # Keep top 25 innings per player (by recency or runs) to keep HTML lightweight
    bat_drill_top = (
        bat_drill.groupby("player_id", group_keys=False)
        .head(20)
        [["player_id", "season_year", "date", "team", "vs", "runs_scored", "balls_faced", "fours", "sixes", "is_not_out", "dismissal_kind"]]
        .fillna("")
    )

    payload = {
        "dq": dq,
        "seasons": dim_season["season_year"].tolist(),
        "teams": dim_team[["short_code", "canonical_team_name", "is_active"]].to_dict(orient="records"),
        "players": dim_player[["player_id", "player_name", "primary_role", "first_season", "last_season"]]
        .fillna(0)
        .to_dict(orient="records"),
        "verification": verif.where(pd.notnull(verif), None).to_dict(orient="records"),
        "bat_season": bat_st[
            ["player_id", "player", "role", "season_year", "team", "inns", "no", "outs", "runs", "bf", "fours", "sixes", "dots", "hs", "fifties", "hundreds", "pp_runs", "mid_runs", "dth_runs"]
        ].to_dict(orient="records"),
        "bowl_season": bowl_st[
            ["player_id", "player", "role", "season_year", "team", "bowl_inns", "balls", "runs_conc", "wkts", "maidens", "dots_bowl", "pp_wkts", "dth_wkts", "hauls_3p"]
        ].to_dict(orient="records"),
        "bat_drill": bat_drill_top.to_dict(orient="records"),
    }
    return payload


if __name__ == "__main__":
    DASH_DIR.mkdir(parents=True, exist_ok=True)
    data = build_payload()
    out_js = DASH_DIR / "ipl_data.js"
    with open(out_js, "w", encoding="utf-8") as f:
        f.write("window.IPL_DATA = ")
        json.dump(data, f, separators=(",", ":"))
        f.write(";\n")
    print(f"Wrote {out_js} ({out_js.stat().st_size / 1024:.1f} KB)")
