# Power BI Dashboard Blueprint (`powerbi/`)

> **Note on `.pbix` Binary Packaging:** Power BI Desktop runs natively on Windows and stores `.pbix` files using Microsoft's proprietary XPress9-compressed VertiPaq `DataModel` binary. Rather than shipping a mock or invalid `.pbix` file, this directory contains the complete, production-ready Power BI build artifacts (`ipl_theme.json`, `power_query.m`, `measures.dax`) alongside a live interactive web replica in [`dashboard/index.html`](../dashboard/index.html) generated from the exact same cleaned dataset.

---

## 1. Data Model Setup in Power BI Desktop (10 Minutes)

1. Open Power BI Desktop -> **View -> Themes -> Browse for themes** -> select [`ipl_theme.json`](./ipl_theme.json).
2. **Home -> Get Data -> Blank Query -> Advanced Editor**:
   - Create parameter `pDataFolder` pointing to `<repo>/data/processed/`.
   - Paste each query block from [`power_query.m`](./power_query.m) (`dim_season`, `dim_team`, `dim_venue`, `dim_player`, `dim_match`, `fact_player_match_batting`, `fact_player_match_bowling`, and optionally `fact_delivery`).
   - Also duplicate `dim_player` twice as disconnected tables `dim_player_A` and `dim_player_B` (no relationships) for Page 4 Head-to-Head Comparison.
3. Configure Star Schema relationships:
   - `dim_season[season_year]` `1 -> *` `dim_match[season_year]`
   - `dim_match[match_id]` `1 -> *` `fact_player_match_batting[match_id]`, `fact_player_match_bowling[match_id]`
   - `dim_player[player_id]` `1 -> *` `fact_player_match_batting[player_id]`, `fact_player_match_bowling[player_id]`
   - `dim_team[team_id]` `1 -> *` `fact_player_match_batting[team_id]` (Active), `fact_player_match_bowling[team_id]` (Active)
4. Create calculated table `_Measures` and add every measure from [`measures.dax`](./measures.dax).

---

## 2. Dashboard Pages & Visual Architecture

### Page 1: Player Performance Cards & Drill-Down
- **Top Slicer Bar (Synced across Pages 1–3):**
  - `dim_player[player_name]` (Searchable dropdown)
  - `dim_season[season_year]` (Between / Dropdown)
  - `dim_team[canonical_team_name]`
  - `dim_player[primary_role]`
- **Row 1 — Batting & Bowling Player Cards (New Card Visual):**
  - Card 1: `[Bat Runs]` (Subtitle: Innings & Not Outs)
  - Card 2: `[Bat Average]` (Subtitle: Dismissals)
  - Card 3: `[Bat Strike Rate]` (Subtitle: Boundary % & Dot %)
  - Card 4: `[Bat Highest Score Label]` (Subtitle: 50s / 100s)
  - Card 5: `[Bowl Wickets]` (Subtitle: Overs & Maidens)
  - Card 6: `[Bowl Economy]` (Subtitle: Avg / SR / Best Figures)
- **Row 2 — Drill-Down Visuals:**
  - **Left:** Clustered Column + Line Combo Chart (`X = dim_season[season_year]`, `Y1 = [Bat Runs]`, `Y2 = [Bat Strike Rate]`) with drill-down hierarchy `season_year -> match_date -> innings`.
  - **Right:** Phase Split Stacked Bar (`Powerplay Runs`, `Middle Runs`, `Death Runs`) + Bowling Wickets by Season.
- **Row 3 — Match-by-Match Innings Log Table:**
  - Columns: `match_date`, `season_year`, `team`, `vs_team`, `runs_scored`, `balls_faced`, `strike_rate`, `fours`, `sixes`, `dismissal_kind`.

### Page 2: Top Performers by Season
- **Slicers:** `season_year`, `Min Balls Parameter` (What-If Numeric Range parameter `0..500`, default `100`), Rank Mode toggle (`Competition SKIP` vs `DENSE`).
- **Top Banner Cards:** Selected Season Orange Cap Leader & Purple Cap Leader.
- **Left Table:** Season Batting Leaderboard (`[Bat Runs Rank (Competition)]`, `[Bat Runs Rank (Dense)]`, `player_name`, `[Bat Runs]`, `[Bat Average]`, `[Bat Strike Rate]`, `[Bat 50s]`, `[Bat 100s]`).
- **Right Table:** Season Bowling Leaderboard (`[Bowl Wickets Rank (Competition)]`, `[Bowl Wickets Rank (Dense)]`, `player_name`, `[Bowl Wickets]`, `[Bowl Economy]`, `[Bowl Average]`, `[Bowl Best Figures]`).
- **Bottom Scatter Plot:** `X = [Bat Average]`, `Y = [Bat Strike Rate]`, `Size = [Bat Runs]` (Quadrant analysis: Anchors vs. Finishers vs. Elite).

### Page 3: Head-to-Head Player Comparison
- **Slicers:** `dim_player_A[player_name]` (left) vs `dim_player_B[player_name]` (right), plus `season_year` filter.
- **Side-by-Side KPI Cards:** `[Player A Runs]` vs `[Player B Runs]`, `[Player A Bat Avg]` vs `[Player B Bat Avg]`, Strike Rate, Not-Outs, Wickets, Economy.
- **Visual 1:** Season-by-season Runs / Wickets Dual Line Chart comparing Player A vs Player B trajectory.
- **Visual 2:** Phase Dominance Bar Chart (`Powerplay`, `Middle`, `Death` strike rate & runs share).
