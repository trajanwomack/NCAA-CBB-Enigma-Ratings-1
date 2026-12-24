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
