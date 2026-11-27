"""
IPL Player Performance ETL & Cleaning Pipeline
=============================================
Transforms raw Cricsheet / Kaggle-compatible IPL ball-by-ball archive
(`data/raw/ipl_csv2.zip`) into a clean, Oracle-ready Star Schema under
`data/processed/`.

Handles key cricket analytics edge cases:
1. Excludes Super Overs (innings > 2) from career/season batting & bowling totals.
2. Counts non-striker-only appearances as batted innings (preserving 0-ball not-outs).
3. Treats 'retired hurt' as Not Out, while 'retired out' counts as a dismissal.
4. Distinguishes batting balls faced (excludes wides, includes no-balls) from
   legal bowling deliveries (excludes both wides and no-balls).
5. Excludes byes, leg-byes, and penalty runs from bowler runs conceded.
6. Standardizes mixed season labels, rebranded franchises, and duplicate venues.
"""

from __future__ import annotations

import csv
import io
import json
import zipfile
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_ZIP = BASE_DIR / "data" / "raw" / "ipl_csv2.zip"
OUT_DIR = BASE_DIR / "data" / "processed"

SEASON_MAP: Dict[str, int] = {
    "2007/08": 2008,
    "2009": 2009,
    "2009/10": 2010,
    "2011": 2011,
    "2012": 2012,
    "2013": 2013,
    "2014": 2014,
    "2015": 2015,
    "2016": 2016,
    "2017": 2017,
    "2018": 2018,
    "2019": 2019,
    "2020/21": 2020,
    "2021": 2021,
    "2022": 2022,
    "2023": 2023,
    "2024": 2024,
    "2025": 2025,
    "2026": 2026,
}

TEAM_CANONICAL_MAP: Dict[str, Tuple[str, str, str, int]] = {
    # raw_name: (franchise_code, canonical_name, short_code, is_active)
    "Chennai Super Kings": ("CSK", "Chennai Super Kings", "CSK", 1),
    "Mumbai Indians": ("MI", "Mumbai Indians", "MI", 1),
    "Kolkata Knight Riders": ("KKR", "Kolkata Knight Riders", "KKR", 1),
    "Royal Challengers Bangalore": ("RCB", "Royal Challengers Bengaluru", "RCB", 1),
    "Royal Challengers Bengaluru": ("RCB", "Royal Challengers Bengaluru", "RCB", 1),
    "Rajasthan Royals": ("RR", "Rajasthan Royals", "RR", 1),
    "Sunrisers Hyderabad": ("SRH", "Sunrisers Hyderabad", "SRH", 1),
    "Delhi Daredevils": ("DC", "Delhi Capitals", "DC", 1),
    "Delhi Capitals": ("DC", "Delhi Capitals", "DC", 1),
    "Kings XI Punjab": ("PBKS", "Punjab Kings", "PBKS", 1),
    "Punjab Kings": ("PBKS", "Punjab Kings", "PBKS", 1),
    "Gujarat Titans": ("GT", "Gujarat Titans", "GT", 1),
    "Lucknow Super Giants": ("LSG", "Lucknow Super Giants", "LSG", 1),
    "Deccan Chargers": ("DEC", "Deccan Chargers", "DEC", 0),
    "Pune Warriors": ("PW", "Pune Warriors India", "PWI", 0),
    "Kochi Tuskers Kerala": ("KTK", "Kochi Tuskers Kerala", "KTK", 0),
    "Gujarat Lions": ("GL", "Gujarat Lions", "GL", 0),
    "Rising Pune Supergiant": ("RPS", "Rising Pune Supergiant", "RPS", 0),
    "Rising Pune Supergiants": ("RPS", "Rising Pune Supergiant", "RPS", 0),
}

VENUE_CANONICAL_MAP: Dict[str, Tuple[str, str, str]] = {
    "Arun Jaitley Stadium": ("Arun Jaitley Stadium, Delhi", "Delhi", "India"),
    "Arun Jaitley Stadium, Delhi": ("Arun Jaitley Stadium, Delhi", "Delhi", "India"),
    "Feroz Shah Kotla": ("Arun Jaitley Stadium, Delhi", "Delhi", "India"),
    "Barabati Stadium": ("Barabati Stadium, Cuttack", "Cuttack", "India"),
    "Barsapara Cricket Stadium, Guwahati": ("Barsapara Cricket Stadium, Guwahati", "Guwahati", "India"),
    "Bharat Ratna Shri Atal Bihari Vajpayee Ekana Cricket Stadium, Lucknow": (
        "Ekana Cricket Stadium, Lucknow",
        "Lucknow",
        "India",
    ),
    "Brabourne Stadium": ("Brabourne Stadium, Mumbai", "Mumbai", "India"),
    "Brabourne Stadium, Mumbai": ("Brabourne Stadium, Mumbai", "Mumbai", "India"),
    "Buffalo Park": ("Buffalo Park, East London", "East London", "South Africa"),
    "De Beers Diamond Oval": ("De Beers Diamond Oval, Kimberley", "Kimberley", "South Africa"),
    "Dr DY Patil Sports Academy": ("Dr DY Patil Sports Academy, Mumbai", "Mumbai", "India"),
    "Dr DY Patil Sports Academy, Mumbai": ("Dr DY Patil Sports Academy, Mumbai", "Mumbai", "India"),
    "Dr. Y.S. Rajasekhara Reddy ACA-VDCA Cricket Stadium": (
        "ACA-VDCA Cricket Stadium, Visakhapatnam",
        "Visakhapatnam",
        "India",
    ),
    "Dr. Y.S. Rajasekhara Reddy ACA-VDCA Cricket Stadium, Visakhapatnam": (
        "ACA-VDCA Cricket Stadium, Visakhapatnam",
        "Visakhapatnam",
        "India",
    ),
    "Dubai International Cricket Stadium": (
        "Dubai International Cricket Stadium, Dubai",
        "Dubai",
        "UAE",
    ),
    "Eden Gardens": ("Eden Gardens, Kolkata", "Kolkata", "India"),
    "Eden Gardens, Kolkata": ("Eden Gardens, Kolkata", "Kolkata", "India"),
    "Green Park": ("Green Park, Kanpur", "Kanpur", "India"),
    "Himachal Pradesh Cricket Association Stadium": (
        "HPCA Stadium, Dharamsala",
        "Dharamsala",
        "India",
    ),
    "Himachal Pradesh Cricket Association Stadium, Dharamsala": (
        "HPCA Stadium, Dharamsala",
        "Dharamsala",
        "India",
    ),
    "Holkar Cricket Stadium": ("Holkar Cricket Stadium, Indore", "Indore", "India"),
    "JSCA International Stadium Complex": ("JSCA International Stadium, Ranchi", "Ranchi", "India"),
    "Kingsmead": ("Kingsmead, Durban", "Durban", "South Africa"),
    "M Chinnaswamy Stadium": ("M Chinnaswamy Stadium, Bengaluru", "Bengaluru", "India"),
    "M Chinnaswamy Stadium, Bengaluru": ("M Chinnaswamy Stadium, Bengaluru", "Bengaluru", "India"),
    "M.Chinnaswamy Stadium": ("M Chinnaswamy Stadium, Bengaluru", "Bengaluru", "India"),
    "MA Chidambaram Stadium": ("MA Chidambaram Stadium, Chennai", "Chennai", "India"),
    "MA Chidambaram Stadium, Chepauk": ("MA Chidambaram Stadium, Chennai", "Chennai", "India"),
    "MA Chidambaram Stadium, Chepauk, Chennai": ("MA Chidambaram Stadium, Chennai", "Chennai", "India"),
    "Maharaja Yadavindra Singh International Cricket Stadium, Mullanpur": (
        "MYS International Stadium, New Chandigarh",
        "New Chandigarh",
        "India",
    ),
    "Maharaja Yadavindra Singh International Cricket Stadium, New Chandigarh": (
        "MYS International Stadium, New Chandigarh",
        "New Chandigarh",
        "India",
    ),
    "Maharashtra Cricket Association Stadium": ("MCA Stadium, Pune", "Pune", "India"),
    "Maharashtra Cricket Association Stadium, Pune": ("MCA Stadium, Pune", "Pune", "India"),
    "Subrata Roy Sahara Stadium": ("MCA Stadium, Pune", "Pune", "India"),
    "Narendra Modi Stadium, Ahmedabad": ("Narendra Modi Stadium, Ahmedabad", "Ahmedabad", "India"),
    "Sardar Patel Stadium, Motera": ("Narendra Modi Stadium, Ahmedabad", "Ahmedabad", "India"),
    "Nehru Stadium": ("Nehru Stadium, Kochi", "Kochi", "India"),
    "New Wanderers Stadium": ("New Wanderers Stadium, Johannesburg", "Johannesburg", "South Africa"),
    "Newlands": ("Newlands, Cape Town", "Cape Town", "South Africa"),
    "OUTsurance Oval": ("Mangaung Oval, Bloemfontein", "Bloemfontein", "South Africa"),
    "Punjab Cricket Association IS Bindra Stadium": ("PCA IS Bindra Stadium, Mohali", "Mohali", "India"),
    "Punjab Cricket Association IS Bindra Stadium, Mohali": (
        "PCA IS Bindra Stadium, Mohali",
        "Mohali",
        "India",
    ),
    "Punjab Cricket Association IS Bindra Stadium, Mohali, Chandigarh": (
        "PCA IS Bindra Stadium, Mohali",
        "Mohali",
        "India",
    ),
    "Punjab Cricket Association Stadium, Mohali": ("PCA IS Bindra Stadium, Mohali", "Mohali", "India"),
    "Rajiv Gandhi International Stadium": (
        "Rajiv Gandhi International Stadium, Hyderabad",
        "Hyderabad",
        "India",
    ),
    "Rajiv Gandhi International Stadium, Uppal": (
        "Rajiv Gandhi International Stadium, Hyderabad",
        "Hyderabad",
        "India",
    ),
    "Rajiv Gandhi International Stadium, Uppal, Hyderabad": (
        "Rajiv Gandhi International Stadium, Hyderabad",
        "Hyderabad",
        "India",
    ),
    "Saurashtra Cricket Association Stadium": (
        "Niranjan Shah Stadium, Rajkot",
        "Rajkot",
        "India",
    ),
    "Sawai Mansingh Stadium": ("Sawai Mansingh Stadium, Jaipur", "Jaipur", "India"),
    "Sawai Mansingh Stadium, Jaipur": ("Sawai Mansingh Stadium, Jaipur", "Jaipur", "India"),
    "Shaheed Veer Narayan Singh International Stadium": (
        "SVNS International Stadium, Raipur",
        "Raipur",
        "India",
    ),
    "Shaheed Veer Narayan Singh International Stadium, Raipur": (
        "SVNS International Stadium, Raipur",
        "Raipur",
        "India",
    ),
    "Sharjah Cricket Stadium": ("Sharjah Cricket Stadium, Sharjah", "Sharjah", "UAE"),
    "Sheikh Zayed Stadium": ("Zayed Cricket Stadium, Abu Dhabi", "Abu Dhabi", "UAE"),
    "Zayed Cricket Stadium, Abu Dhabi": ("Zayed Cricket Stadium, Abu Dhabi", "Abu Dhabi", "UAE"),
    "St George's Park": ("St George's Park, Gqeberha", "Gqeberha", "South Africa"),
    "SuperSport Park": ("SuperSport Park, Centurion", "Centurion", "South Africa"),
    "Vidarbha Cricket Association Stadium, Jamtha": ("VCA Stadium, Nagpur", "Nagpur", "India"),
    "Wankhede Stadium": ("Wankhede Stadium, Mumbai", "Mumbai", "India"),
    "Wankhede Stadium, Mumbai": ("Wankhede Stadium, Mumbai", "Mumbai", "India"),
}

BOWLER_WICKET_KINDS = {
    "caught",
    "bowled",
    "lbw",
    "caught and bowled",
    "stumped",
    "hit wicket",
}

OFFICIAL_BENCHMARKS = [
    {
        "player_name": "V Kohli",
        "official_source": "IPL Official / CricTracker / MyKhel (through 2026)",
        "official_runs": 9336,
        "official_batting_avg": 40.42,
        "official_strike_rate": 134.80,
        "official_wickets": 4,
        "official_economy": 8.80,
    },
    {
        "player_name": "RG Sharma",
        "official_source": "IPL Official / CricTracker / MyKhel (through 2026)",
        "official_runs": 7329,
        "official_batting_avg": 29.91,
        "official_strike_rate": 132.92,
        "official_wickets": 15,
        "official_economy": 8.02,
    },
    {
        "player_name": "MS Dhoni",
        "official_source": "IPL Official / MyKhel (through 2026)",
        "official_runs": 5439,
        "official_batting_avg": 38.30,
        "official_strike_rate": 137.45,
        "official_wickets": 0,
        "official_economy": None,
    },
    {
        "player_name": "JJ Bumrah",
        "official_source": "IPL Official / MyKhel (through 2026)",
        "official_runs": 75,
        "official_batting_avg": 9.38,
        "official_strike_rate": 87.21,
        "official_wickets": 187,
        "official_economy": 7.34,
    },
    {
        "player_name": "YS Chahal",
        "official_source": "IPL Official / MyKhel (through 2026)",
        "official_runs": 37,
        "official_batting_avg": 5.29,
        "official_strike_rate": 43.02,
        "official_wickets": 233,
        "official_economy": 8.05,
    },
]


def parse_info_files(zf: zipfile.ZipFile) -> Tuple[pd.DataFrame, Dict[str, str]]:
    """Parse all *_info.csv files for match-level metadata and player registry IDs."""
    info_files = sorted(n for n in zf.namelist() if n.endswith("_info.csv"))
    match_rows: List[dict] = []
    person_registry: Dict[str, str] = {}
    registry_conflicts = 0

    for fn in info_files:
        match_id = int(fn.replace("_info.csv", ""))
        teams: List[str] = []
        meta = {
            "match_id": match_id,
            "season_raw": None,
            "match_date": None,
            "venue_raw": None,
            "city": None,
            "toss_winner_raw": None,
            "toss_decision": None,
            "winner_raw": None,
            "outcome_type": "normal",
            "win_by_runs": 0,
            "win_by_wickets": 0,
            "player_of_match": None,
            "match_stage": "League",
        }
        raw_text = zf.read(fn).decode("utf-8")
        for row in csv.reader(io.StringIO(raw_text)):
            if len(row) < 3 or row[0] != "info":
                continue
            key, val = row[1], row[2]
            if key == "team":
                teams.append(val)
            elif key == "season":
                meta["season_raw"] = val
            elif key == "date" and meta["match_date"] is None:
                meta["match_date"] = val.replace("/", "-")
            elif key == "venue":
                meta["venue_raw"] = val
            elif key == "city":
                meta["city"] = val
            elif key == "toss_winner":
                meta["toss_winner_raw"] = val
            elif key == "toss_decision":
                meta["toss_decision"] = val
            elif key == "winner":
                meta["winner_raw"] = val
            elif key == "outcome":
                meta["outcome_type"] = val
            elif key == "winner_runs":
                meta["win_by_runs"] = int(val)
            elif key == "winner_wickets":
                meta["win_by_wickets"] = int(val)
            elif key == "player_of_match":
                meta["player_of_match"] = val
            elif key == "stage":
                meta["match_stage"] = val
            elif key == "registry" and len(row) >= 5 and row[2] == "people":
                pname, pid = row[3], row[4]
                if pname in person_registry and person_registry[pname] != pid:
                    registry_conflicts += 1
                person_registry[pname] = pid

        meta["team1_raw"] = teams[0] if len(teams) >= 1 else None
        meta["team2_raw"] = teams[1] if len(teams) >= 2 else None
        match_rows.append(meta)

    matches_df = pd.DataFrame(match_rows)
    matches_df.attrs["registry_conflicts"] = registry_conflicts
    return matches_df, person_registry


def build_dimensions(
    raw_df: pd.DataFrame,
    matches_meta: pd.DataFrame,
    person_registry: Dict[str, str],
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Construct dim_season, dim_team, dim_venue, dim_player, dim_match."""
    # 1. dim_team
    unique_franchises = {}
    for raw_name, (fcode, cname, scode, active) in TEAM_CANONICAL_MAP.items():
        if fcode not in unique_franchises:
            unique_franchises[fcode] = {
                "franchise_code": fcode,
                "canonical_team_name": cname,
                "short_code": scode,
                "is_active": active,
            }
    dim_team = pd.DataFrame(sorted(unique_franchises.values(), key=lambda x: x["franchise_code"]))
    dim_team.insert(0, "team_id", range(1, len(dim_team) + 1))
    team_name_to_id = {}
    fcode_to_id = dict(zip(dim_team["franchise_code"], dim_team["team_id"]))
    for raw_name, (fcode, _, _, _) in TEAM_CANONICAL_MAP.items():
        team_name_to_id[raw_name] = fcode_to_id[fcode]

    # 2. dim_venue
    unique_venues = {}
    for raw_v, (cv, city, country) in VENUE_CANONICAL_MAP.items():
        if cv not in unique_venues:
            unique_venues[cv] = {
                "canonical_venue_name": cv,
                "city": city,
                "country": country,
            }
    dim_venue = pd.DataFrame(sorted(unique_venues.values(), key=lambda x: x["canonical_venue_name"]))
    dim_venue.insert(0, "venue_id", range(1, len(dim_venue) + 1))
    venue_raw_to_id = {}
    cv_to_id = dict(zip(dim_venue["canonical_venue_name"], dim_venue["venue_id"]))
    for raw_v, (cv, _, _) in VENUE_CANONICAL_MAP.items():
        venue_raw_to_id[raw_v] = cv_to_id[cv]

    # 3. dim_player
    reg = raw_df[raw_df["innings"].isin([1, 2])].copy()
    reg["season_year"] = reg["season"].astype(str).map(SEASON_MAP)

    # Collect all player appearances
    all_names = sorted(
        set(raw_df["striker"].dropna())
        | set(raw_df["non_striker"].dropna())
        | set(raw_df["bowler"].dropna())
        | set(raw_df["player_dismissed"].dropna())
        | set(raw_df["fielder_1"].dropna())
        | set(raw_df["fielder_2"].dropna())
        | set(raw_df["fielder_3"].dropna())
        | set(matches_meta["player_of_match"].dropna())
    )

    bat_balls = reg[reg["wides"].isna()].groupby("striker").size().to_dict()
    bowl_balls = reg[reg["wides"].isna() & reg["noballs"].isna()].groupby("bowler").size().to_dict()
    stumpings = set(reg[reg["wicket_type"] == "stumped"]["fielder_1"].dropna().unique())

    # First/last season per player
    p_seasons: Dict[str, List[int]] = {}
    for col in ["striker", "non_striker", "bowler"]:
        grp = reg.groupby(col)["season_year"].agg(["min", "max"])
        for pname, row in grp.iterrows():
            p_seasons.setdefault(pname, []).extend([int(row["min"]), int(row["max"])])

    player_rows = []
    for idx, pname in enumerate(all_names, start=1):
        bf = bat_balls.get(pname, 0)
        bb = bowl_balls.get(pname, 0)
        if pname in stumpings:
            role = "Wicketkeeper-Batter"
        elif bf >= 150 and bb >= 150:
            role = "All-Rounder"
        elif bb > bf:
            role = "Bowler"
        else:
            role = "Batter"
        seasons_list = p_seasons.get(pname, [None])
        player_rows.append(
            {
                "player_id": idx,
                "cricsheet_person_id": person_registry.get(pname, f"UNREG_{idx:04d}"),
                "player_name": pname,
                "primary_role": role,
                "first_season": min(seasons_list) if seasons_list[0] is not None else None,
                "last_season": max(seasons_list) if seasons_list[0] is not None else None,
            }
        )
    dim_player = pd.DataFrame(player_rows)
    player_to_id = dict(zip(dim_player["player_name"], dim_player["player_id"]))

    # 4. dim_match
    m = matches_meta.copy()
    m["season_year"] = m["season_raw"].astype(str).map(SEASON_MAP)
    m["venue_id"] = m["venue_raw"].map(venue_raw_to_id)
    m["team1_id"] = m["team1_raw"].map(team_name_to_id)
    m["team2_id"] = m["team2_raw"].map(team_name_to_id)
    m["toss_winner_id"] = m["toss_winner_raw"].map(team_name_to_id)
    m["winner_id"] = m["winner_raw"].map(team_name_to_id)
    m["player_of_match_id"] = m["player_of_match"].map(player_to_id)

    dim_match = m[
        [
            "match_id",
            "season_year",
            "match_date",
            "venue_id",
            "team1_id",
            "team2_id",
            "toss_winner_id",
            "toss_decision",
            "winner_id",
            "outcome_type",
            "win_by_runs",
            "win_by_wickets",
            "player_of_match_id",
            "match_stage",
        ]
    ].sort_values(["season_year", "match_date", "match_id"]).reset_index(drop=True)

    # 5. dim_season
    season_agg = (
        dim_match.groupby("season_year")
        .agg(
            total_matches=("match_id", "count"),
            start_date=("match_date", "min"),
            end_date=("match_date", "max"),
        )
        .reset_index()
    )
    season_agg["season_label"] = season_agg["season_year"].astype(str)
    dim_season = season_agg[
        ["season_year", "season_label", "total_matches", "start_date", "end_date"]
    ].sort_values("season_year")

    dim_team.attrs["name_to_id"] = team_name_to_id
    dim_player.attrs["name_to_id"] = player_to_id
    return dim_season, dim_team, dim_venue, dim_player, dim_match


def build_facts(
    raw_df: pd.DataFrame,
    team_name_to_id: Dict[str, int],
    player_to_id: Dict[str, int],
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Construct fact_delivery, fact_player_match_batting, fact_player_match_bowling."""
    df = raw_df.copy()
    df["season_year"] = df["season"].astype(str).map(SEASON_MAP)
    df["is_super_over"] = (df["innings"] > 2).astype(int)
    df["over_num"] = df["ball"].astype(int)
    df["ball_in_over"] = np.round((df["ball"] - df["over_num"]) * 10).astype(int)

    df["match_phase"] = np.where(
        df["innings"] > 2,
        "Super Over",
        np.where(
            df["over_num"] <= 5,
            "Powerplay",
            np.where(df["over_num"] <= 14, "Middle", "Death"),
        ),
    )

    for col in ["wides", "noballs", "byes", "legbyes", "penalty", "non_boundary"]:
        df[col] = df[col].fillna(0).astype(int)

    df["wide_runs"] = df["wides"]
    df["noball_runs"] = df["noballs"]
    df["bye_runs"] = df["byes"]
    df["legbye_runs"] = df["legbyes"]
    df["penalty_runs"] = df["penalty"]

    df["bowler_runs_conceded"] = df["runs_off_bat"] + df["wide_runs"] + df["noball_runs"]
    df["is_legal_ball_bat"] = (df["wide_runs"] == 0).astype(int)
    df["is_legal_ball_bowl"] = ((df["wide_runs"] == 0) & (df["noball_runs"] == 0)).astype(int)
    df["is_four"] = ((df["runs_off_bat"] == 4) & (df["non_boundary"] == 0)).astype(int)
    df["is_six"] = ((df["runs_off_bat"] == 6) & (df["non_boundary"] == 0)).astype(int)
    df["is_dot_ball_bat"] = ((df["is_legal_ball_bat"] == 1) & (df["runs_off_bat"] == 0)).astype(int)
    df["is_dot_ball_bowl"] = ((df["is_legal_ball_bowl"] == 1) & (df["runs_off_bat"] == 0)).astype(int)

    df["is_batter_out"] = (
        df["player_dismissed"].notna() & (df["wicket_type"] != "retired hurt")
    ).astype(int)
    df["is_bowler_wicket"] = df["wicket_type"].isin(BOWLER_WICKET_KINDS).astype(int)

    df["batting_team_id"] = df["batting_team"].map(team_name_to_id)
    df["bowling_team_id"] = df["bowling_team"].map(team_name_to_id)
    df["striker_id"] = df["striker"].map(player_to_id)
    df["non_striker_id"] = df["non_striker"].map(player_to_id)
    df["bowler_id"] = df["bowler"].map(player_to_id)
    df["dismissed_player_id"] = df["player_dismissed"].map(player_to_id)
    df["fielder1_id"] = df["fielder_1"].map(player_to_id)

    df.insert(0, "delivery_id", range(1, len(df) + 1))

    fact_delivery = df[
        [
            "delivery_id",
            "match_id",
            "season_year",
            "innings",
            "is_super_over",
            "over_num",
            "ball_in_over",
            "match_phase",
            "batting_team_id",
            "bowling_team_id",
            "striker_id",
            "non_striker_id",
            "bowler_id",
            "runs_off_bat",
            "extras",
            "wide_runs",
            "noball_runs",
            "bye_runs",
            "legbye_runs",
            "penalty_runs",
            "bowler_runs_conceded",
            "is_legal_ball_bat",
            "is_legal_ball_bowl",
            "is_four",
            "is_six",
            "is_dot_ball_bat",
            "is_dot_ball_bowl",
            "wicket_type",
            "dismissed_player_id",
            "is_batter_out",
            "is_bowler_wicket",
            "fielder1_id",
        ]
    ].copy()

    # Build regular-innings batting fact (including non-striker-only appearances)
    reg = df[df["is_super_over"] == 0].copy()

    # Track batting position & team mapping across both striker and non_striker
    striker_app = reg[
        ["match_id", "innings", "season_year", "batting_team_id", "bowling_team_id", "striker_id", "delivery_id"]
    ].rename(columns={"striker_id": "player_id"})
    ns_app = reg[
        ["match_id", "innings", "season_year", "batting_team_id", "bowling_team_id", "non_striker_id", "delivery_id"]
    ].rename(columns={"non_striker_id": "player_id"})
    all_app = pd.concat([striker_app, ns_app], ignore_index=True)
    first_app = (
        all_app.groupby(["match_id", "innings", "player_id"], as_index=False)
        .agg(
            season_year=("season_year", "first"),
            team_id=("batting_team_id", "first"),
            vs_team_id=("bowling_team_id", "first"),
            first_delivery_id=("delivery_id", "min"),
        )
        .sort_values(["match_id", "innings", "first_delivery_id", "player_id"])
    )
    first_app["batting_position"] = (
        first_app.groupby(["match_id", "innings"]).cumcount() + 1
    )

    reg["pp_runs"] = np.where(reg["match_phase"] == "Powerplay", reg["runs_off_bat"], 0)
    reg["mid_runs"] = np.where(reg["match_phase"] == "Middle", reg["runs_off_bat"], 0)
    reg["dth_runs"] = np.where(reg["match_phase"] == "Death", reg["runs_off_bat"], 0)

    bat_agg = reg.groupby(["match_id", "innings", "striker_id"], as_index=False).agg(
        runs_scored=("runs_off_bat", "sum"),
        balls_faced=("is_legal_ball_bat", "sum"),
        fours=("is_four", "sum"),
        sixes=("is_six", "sum"),
        dot_balls_faced=("is_dot_ball_bat", "sum"),
        powerplay_runs=("pp_runs", "sum"),
        middle_runs=("mid_runs", "sum"),
        death_runs=("dth_runs", "sum"),
    ).rename(columns={"striker_id": "player_id"})

    dismissals_df = (
        reg[reg["player_dismissed"].notna()]
        .groupby(["match_id", "innings", "dismissed_player_id"], as_index=False)
        .agg(
            is_dismissed=("is_batter_out", "max"),
            dismissal_kind=("wicket_type", "last"),
        )
        .rename(columns={"dismissed_player_id": "player_id"})
    )
    dismissals_df["player_id"] = dismissals_df["player_id"].astype(int)

    fact_bat = first_app.merge(bat_agg, on=["match_id", "innings", "player_id"], how="left")
    fact_bat = fact_bat.merge(dismissals_df, on=["match_id", "innings", "player_id"], how="left")

    int_cols = [
        "runs_scored",
        "balls_faced",
        "fours",
        "sixes",
        "dot_balls_faced",
        "is_dismissed",
        "powerplay_runs",
        "middle_runs",
        "death_runs",
    ]
    for c in int_cols:
        fact_bat[c] = fact_bat[c].fillna(0).astype(int)
    fact_bat["is_not_out"] = (1 - fact_bat["is_dismissed"]).astype(int)
    fact_bat = fact_bat[
        [
            "match_id",
            "innings",
            "player_id",
            "season_year",
            "team_id",
            "vs_team_id",
            "runs_scored",
            "balls_faced",
            "fours",
            "sixes",
            "dot_balls_faced",
            "is_dismissed",
            "is_not_out",
            "dismissal_kind",
            "batting_position",
            "powerplay_runs",
            "middle_runs",
            "death_runs",
        ]
    ].sort_values(["season_year", "match_id", "innings", "batting_position"])

    # Build regular-innings bowling fact
    reg["pp_wkts"] = np.where(reg["match_phase"] == "Powerplay", reg["is_bowler_wicket"], 0)
    reg["dth_wkts"] = np.where(reg["match_phase"] == "Death", reg["is_bowler_wicket"], 0)
    reg["is_wide_ball"] = (reg["wide_runs"] > 0).astype(int)
    reg["is_noball_ball"] = (reg["noball_runs"] > 0).astype(int)

    # Maiden overs: 6 legal balls in same (match_id, innings, bowler_id, over_num) and 0 bowler_runs_conceded
    over_agg = reg.groupby(
        ["match_id", "innings", "bowler_id", "over_num"], as_index=False
    ).agg(
        legal_balls=("is_legal_ball_bowl", "sum"),
        conceded=("bowler_runs_conceded", "sum"),
    )
    over_agg["is_maiden"] = ((over_agg["legal_balls"] >= 6) & (over_agg["conceded"] == 0)).astype(int)
    maidens_agg = over_agg.groupby(["match_id", "innings", "bowler_id"], as_index=False).agg(
        maidens=("is_maiden", "sum")
    )

    fact_bowl = reg.groupby(["match_id", "innings", "bowler_id"], as_index=False).agg(
        season_year=("season_year", "first"),
        team_id=("bowling_team_id", "first"),
        vs_team_id=("batting_team_id", "first"),
        legal_balls_bowled=("is_legal_ball_bowl", "sum"),
        runs_conceded=("bowler_runs_conceded", "sum"),
        wickets=("is_bowler_wicket", "sum"),
        wides_conceded=("is_wide_ball", "sum"),
        noballs_conceded=("is_noball_ball", "sum"),
        fours_conceded=("is_four", "sum"),
        sixes_conceded=("is_six", "sum"),
        dot_balls_bowled=("is_dot_ball_bowl", "sum"),
        powerplay_wickets=("pp_wkts", "sum"),
        death_wickets=("dth_wkts", "sum"),
    )
    fact_bowl = fact_bowl.merge(maidens_agg, on=["match_id", "innings", "bowler_id"], how="left")
    fact_bowl["maidens"] = fact_bowl["maidens"].fillna(0).astype(int)
    fact_bowl = fact_bowl.rename(columns={"bowler_id": "player_id"})[
        [
            "match_id",
            "innings",
            "player_id",
            "season_year",
            "team_id",
            "vs_team_id",
            "legal_balls_bowled",
            "runs_conceded",
            "wickets",
            "maidens",
            "wides_conceded",
            "noballs_conceded",
            "fours_conceded",
            "sixes_conceded",
            "dot_balls_bowled",
            "powerplay_wickets",
            "death_wickets",
        ]
    ].sort_values(["season_year", "match_id", "innings", "player_id"])

    return fact_delivery, fact_bat, fact_bowl


def verify_sample_players(
    dim_player: pd.DataFrame,
    fact_bat: pd.DataFrame,
    fact_bowl: pd.DataFrame,
) -> pd.DataFrame:
    """Reconcile 5 benchmark players against official IPL career statistics."""
    bat = fact_bat.merge(dim_player[["player_id", "player_name"]], on="player_id")
    bowl = fact_bowl.merge(dim_player[["player_id", "player_name"]], on="player_id")

    rows = []
    for ref in OFFICIAL_BENCHMARKS:
        pname = ref["player_name"]
        pb = bat[bat["player_name"] == pname]
        pw = bowl[bowl["player_name"] == pname]

        inns_bat = len(pb)
        not_outs = int(pb["is_not_out"].sum())
        outs = int(pb["is_dismissed"].sum())
        runs = int(pb["runs_scored"].sum())
        bf = int(pb["balls_faced"].sum())
        bat_avg = round(runs / outs, 2) if outs > 0 else None
        bat_sr = round(runs * 100.0 / bf, 2) if bf > 0 else None

        balls_bowled = int(pw["legal_balls_bowled"].sum())
        runs_conc = int(pw["runs_conceded"].sum())
        wkts = int(pw["wickets"].sum())
        econ = round(runs_conc / (balls_bowled / 6.0), 2) if balls_bowled > 0 else None

        runs_match = runs == ref["official_runs"]
        avg_match = abs((bat_avg or 0) - ref["official_batting_avg"]) <= 0.02
        sr_match = abs((bat_sr or 0) - ref["official_strike_rate"]) <= 0.05
        wkts_match = wkts == ref["official_wickets"]
        econ_match = (
            True
            if ref["official_economy"] is None and econ is None
            else abs((econ or 0) - (ref["official_economy"] or 0)) <= 0.02
        )

        rows.append(
            {
                "player_name": pname,
                "innings_batted": inns_bat,
                "not_outs": not_outs,
                "dismissals": outs,
                "computed_runs": runs,
                "official_runs": ref["official_runs"],
                "balls_faced": bf,
                "computed_bat_avg": bat_avg,
                "official_bat_avg": ref["official_batting_avg"],
                "computed_strike_rate": bat_sr,
                "official_strike_rate": ref["official_strike_rate"],
                "balls_bowled": balls_bowled,
                "computed_wickets": wkts,
                "official_wickets": ref["official_wickets"],
                "computed_economy": econ,
                "official_economy": ref["official_economy"],
                "all_checks_passed": bool(runs_match and avg_match and sr_match and wkts_match and econ_match),
            }
        )
    return pd.DataFrame(rows)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(RAW_ZIP, "r") as zf:
        with zf.open("all_matches.csv") as f:
            raw_df = pd.read_csv(f, low_memory=False)
        matches_meta, person_registry = parse_info_files(zf)

    # Check coverage of mappings
    unmapped_seasons = set(raw_df["season"].astype(str).unique()) - set(SEASON_MAP.keys())
    unmapped_teams = (
        set(raw_df["batting_team"].unique()) | set(raw_df["bowling_team"].unique())
    ) - set(TEAM_CANONICAL_MAP.keys())
    unmapped_venues = set(raw_df["venue"].unique()) - set(VENUE_CANONICAL_MAP.keys())
    if unmapped_seasons or unmapped_teams or unmapped_venues:
        raise ValueError(
            f"Unmapped entities! seasons={unmapped_seasons}, teams={unmapped_teams}, venues={unmapped_venues}"
        )

    dim_season, dim_team, dim_venue, dim_player, dim_match = build_dimensions(
        raw_df, matches_meta, person_registry
    )
    fact_delivery, fact_bat, fact_bowl = build_facts(
        raw_df, dim_team.attrs["name_to_id"], dim_player.attrs["name_to_id"]
    )
    verification_df = verify_sample_players(dim_player, fact_bat, fact_bowl)

    # Save CSVs
    tables = {
        "dim_season.csv": dim_season,
        "dim_team.csv": dim_team,
        "dim_venue.csv": dim_venue,
        "dim_player.csv": dim_player,
        "dim_match.csv": dim_match,
        "fact_delivery.csv": fact_delivery,
        "fact_player_match_batting.csv": fact_bat,
        "fact_player_match_bowling.csv": fact_bowl,
        "official_stats_verification.csv": verification_df,
    }
    for fname, tbl in tables.items():
        tbl.to_csv(OUT_DIR / fname, index=False)

    # Build data quality summary JSON
    reg = raw_df[raw_df["innings"].isin([1, 2])]
    dq_summary = {
        "raw_deliveries": int(len(raw_df)),
        "regular_innings_deliveries": int(len(reg)),
        "super_over_deliveries": int((raw_df["innings"] > 2).sum()),
        "super_over_matches": int(raw_df[raw_df["innings"] > 2]["match_id"].nunique()),
        "total_matches": int(len(dim_match)),
        "seasons_count": int(len(dim_season)),
        "season_range": f"{int(dim_season['season_year'].min())}-{int(dim_season['season_year'].max())}",
        "raw_team_names": int(len(TEAM_CANONICAL_MAP)),
        "canonical_teams": int(len(dim_team)),
        "raw_venue_names": int(len(VENUE_CANONICAL_MAP)),
        "canonical_venues": int(len(dim_venue)),
        "total_players": int(len(dim_player)),
        "unregistered_players": int(dim_player["cricsheet_person_id"].str.startswith("UNREG_").sum()),
        "registry_id_conflicts": int(matches_meta.attrs.get("registry_conflicts", 0)),
        "tied_matches": int((dim_match["outcome_type"] == "tie").sum()),
        "no_result_matches": int((dim_match["outcome_type"] == "no result").sum()),
        "wides_rows": int((fact_delivery["wide_runs"] > 0).sum()),
        "noballs_rows": int((fact_delivery["noball_runs"] > 0).sum()),
        "retired_hurt_rows": int((raw_df["wicket_type"] == "retired hurt").sum()),
        "retired_out_rows": int((raw_df["wicket_type"] == "retired out").sum()),
        "non_striker_zero_ball_innings": int((fact_bat["balls_faced"] == 0).sum()),
        "bowling_zero_legal_ball_innings": int((fact_bowl["legal_balls_bowled"] == 0).sum()),
        "batting_innings_rows": int(len(fact_bat)),
        "bowling_innings_rows": int(len(fact_bowl)),
        "all_5_player_verifications_passed": bool(verification_df["all_checks_passed"].all()),
    }
    with open(OUT_DIR / "data_quality_summary.json", "w", encoding="utf-8") as f:
        json.dump(dq_summary, f, indent=2)

    print("ETL completed successfully.")
    print(json.dumps(dq_summary, indent=2))
    print("\n5-Player Official Stats Verification:")
    print(verification_df.to_string(index=False))


if __name__ == "__main__":
    main()
