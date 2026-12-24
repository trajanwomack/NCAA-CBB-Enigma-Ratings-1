# 2026–27 men's Division I snapshot

The snapshot includes final Division I vs. Division I games through December 23, 2026, inclusive, Eastern time. Division I membership uses ESPN's 365-team directory. Team and game IDs are ESPN IDs. At neutral games, the home and away columns give the schedule's team designations.

- [SportsDataverse team box scores](https://github.com/sportsdataverse/sportsdataverse-data/releases/tag/espn_mens_college_basketball_team_boxscores) → `source/team_box_2027.csv`
- [SportsDataverse schedules](https://github.com/sportsdataverse/sportsdataverse-data/releases/tag/espn_mens_college_basketball_schedules) → `source/mbb_schedule_2027.csv`
- [ESPN team directory](https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/teams?groups=50&limit=1000) → `source/espn_d1_teams.json`

Run `python build_snapshot.py` from the project directory to regenerate both CSVs. Estimated possessions are the average of the two teams' estimates using FGA − ORB + total turnovers + 0.475 × FTA.

The schedule contains 2,234 completed Division I matchups, all represented in the game CSV. Missouri State–Lindenwood on November 30 has a final score and lacks usable box-score stats in both the archive and ESPN's game summary. Four other games have a team whose shooting totals do not sum to its published final score. Their published values are kept and the rows are flagged. Filter to `box_score_status=ok` for the initial possession-based fit, leaving 2,229 games. Use all final scores for a standalone margin rating, or use the same games when directly comparing the two fits.


## Historical validation inputs

The four-season replay reads the same SportsDataverse releases for season-ending years 2023–2026 and ESPN's season-specific Division I lists. The lists omit three active transitioning programs in each season. The replay includes those programs when the same season's schedule places them in a Division I conference. Historical venue flags appear in both upper and lower case across files.

Run these commands from the repository root to retrieve the original feeds. The downloads are stored under the ignored `data/source/` directory.

```bash
mkdir -p data/source
archive=https://github.com/sportsdataverse/sportsdataverse-data/releases/download
for year in 2023 2024 2025 2026; do
  curl -fL "$archive/espn_mens_college_basketball_team_boxscores/team_box_${year}.csv" -o "data/source/team_box_${year}.csv"
  curl -fL "$archive/espn_mens_college_basketball_schedules/mbb_schedule_${year}.csv" -o "data/source/mbb_schedule_${year}.csv"
  curl -fL "https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/teams?groups=50&limit=1000&season=${year}" -o "data/source/espn_d1_teams_${year}.json"
done
python evaluate_historical_ratings.py
```

## Preseason roster inputs

The 2026–27 preseason evidence cutoff is October 31, 2026. The [Illinois pilot](illinois_preseason_roster_pilot_2026-27.csv) verifies known players against dated October exhibition reports from Illinois Athletics. It has 15 verified names and 14 ESPN athlete IDs. Lucas Morillo appears in the preseason evidence and has no matched ID in the December roster archive. His prior statistics are left blank.

The [national candidate table](roster_candidates_2026-27.csv) includes the Illinois evidence and the 5,615 players listed for the 365 modeled teams in ESPN's December 23 roster archive. Rows labeled `post_cutoff_archive_only` require dated preseason evidence before entering a frozen prior or its backtest. The December roster is used as an ESPN ID crosswalk for the Illinois evidence. The official exhibition reports establish membership for those players.

Prior games and minutes are positive-minute appearances recorded in the 2025–26 SportsDataverse ESPN player box-score archive and linked by ESPN athlete ID. `different_team` means prior minutes appear only for another team. `no_prior_minutes` means no positive-minute record in that archive and can include players beyond freshmen. The tables record observed prior minutes and have no estimated preseason rotation minutes or player value scores.

To reproduce, place [rosters_2027.csv](https://github.com/sportsdataverse/sportsdataverse-data/releases/download/espn_mens_college_basketball_rosters/rosters_2027.csv) and [player_box_2026.csv](https://github.com/sportsdataverse/sportsdataverse-data/releases/download/espn_mens_college_basketball_player_boxscores/player_box_2026.csv) in `data/source/`. Save the three official box scores listed in `EXHIBITIONS` in [build_roster_inputs.py](../build_roster_inputs.py) as `illinois_YYYY-MM-DD_exhibition.html`, and the October 17 recap as `illinois_2026-10-17_exhibition_recap.html`. Run `python build_roster_inputs.py` from the repository root.

### League-wide dated roster evidence

The [league roster evidence](roster_evidence_2026-27.csv) and [coverage by team](roster_evidence_coverage_2026-27.csv) provide dated player-team assignments for all 365 modeled teams. There are two evidence sources:

- October school exhibition box scores, exhibition recaps, and dated team releases verify 1,187 player-team assignments across 134 teams before the October 31 cutoff. The [official evidence manifest](official_preseason_evidence_2026-27.csv) retains the public school URLs. This coverage is partial and establishes documented membership by the cutoff for individual players, with no claim of a complete preseason roster for a school.
- ESPN's regular-season player box scores verify 5,604 player-team assignments across all 365 teams over the first seven calendar days of each team's season. These include players listed as DNP. Six jersey-less DNP duplicates were excluded when a different ESPN ID with the same name was listed with a jersey in the same team's box. Opening-week coverage becomes usable from November 8 to 13 by team, and individual players can become usable sooner.

The counts overlap. To use the true preseason evidence, filter `verified_preseason=true`. For a daily or midseason replay, require `first_usable_date <= forecast date`. The usable date is the day after the evidence date so a model can never use a day's box-score roster before that day's games. Later roster and box-score files can resolve ESPN athlete IDs for dated school evidence. They supply no preseason membership on their own. Prior-season minutes and games use 2025–26 box scores only.

Run `python build_league_roster.py` from the repository root to rebuild the evidence and coverage CSVs. It reads the committed school evidence manifest, pilot, and candidate table, plus `mbb_schedule_2027.csv`, `player_box_2026.csv`, and [player_box_2027.csv](https://github.com/sportsdataverse/sportsdataverse-data/releases/download/espn_mens_college_basketball_player_boxscores/player_box_2027.csv) under `data/source/`.
