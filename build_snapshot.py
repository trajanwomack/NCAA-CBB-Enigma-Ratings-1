"""Build a Division I men's basketball game snapshot from the downloaded feeds."""

import csv
import json
from collections import Counter
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
SOURCE = DATA / "source"
CUTOFF = "2026-12-23"
SIDES = ("home", "away")
BOX_FIELDS = {
    "fgm": "field_goals_made",
    "fga": "field_goals_attempted",
    "three_pm": "three_point_field_goals_made",
    "three_pa": "three_point_field_goals_attempted",
    "ftm": "free_throws_made",
    "fta": "free_throws_attempted",
    "orb": "offensive_rebounds",
    "drb": "defensive_rebounds",
    "turnovers": "total_turnovers",
}


def read_csv(filename):
    with (SOURCE / filename).open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def write_csv(filename, rows):
    with (DATA / filename).open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def make_game(schedule, box_by_team):
    game_id = schedule["game_id"]
    game = {
        "game_id": game_id,
        "season_end_year": int(schedule["season"]),
        "game_date_et": schedule["game_date"],
        "scheduled_tip_utc": schedule["date"] if schedule["time_valid"] == "true" else "",
        "neutral_site": schedule["neutral_site"],
        "venue": schedule["venue_full_name"],
    }
    expected_sides = {side: (game_id, schedule[f"{side}_id"]) for side in SIDES}
    has_boxes = [key in box_by_team for key in expected_sides.values()]
    if any(has_boxes) and not all(has_boxes):
        raise ValueError(f"Only one team has a box score in game {game_id}")

    score_mismatch = False
    possession_estimates = []
    for side, key in expected_sides.items():
        game[f"{side}_team_id"] = key[1]
        game[f"{side}_team"] = schedule[f"{side}_display_name"]
        points = int(schedule[f"{side}_score"])
        game[f"{side}_points"] = points
        box = box_by_team.get(key)
        if box is None:
            game.update({f"{side}_{stat}": "" for stat in BOX_FIELDS})
            continue

        if int(box["team_score"]) != points or box["team_home_away"] != side:
            raise ValueError(f"Schedule and box score disagree on side or score for {key}")
        stats = {stat: int(box[source_key]) for stat, source_key in BOX_FIELDS.items()}
        game.update({f"{side}_{stat}": value for stat, value in stats.items()})
        shot_points = 2 * stats["fgm"] + stats["three_pm"] + stats["ftm"]
        score_mismatch |= shot_points != points
        possession_estimates.append(
            stats["fga"] - stats["orb"] + stats["turnovers"] + 0.475 * stats["fta"]
        )

    if not possession_estimates:
        game["box_score_status"] = "missing"
        game["estimated_possessions"] = ""
    else:
        game["box_score_status"] = "shooting_totals_mismatch" if score_mismatch else "ok"
        game["estimated_possessions"] = round(sum(possession_estimates) / 2, 4)
    return game


def main():
    directory = json.loads((SOURCE / "espn_d1_teams.json").read_text(encoding="utf-8"))
    teams = {
        entry["team"]["id"]: entry["team"]["displayName"]
        for entry in directory["sports"][0]["leagues"][0]["teams"]
    }
    box_rows = read_csv("team_box_2027.csv")
    box_by_team = {(row["game_id"], row["team_id"]): row for row in box_rows}
    if len(box_by_team) != len(box_rows):
        raise ValueError("Duplicate game and team IDs in the team box scores")

    games = [
        make_game(row, box_by_team)
        for row in read_csv("mbb_schedule_2027.csv")
        if row["status_type_name"] == "STATUS_FINAL"
        and row["game_date"] <= CUTOFF
        and row["home_id"] in teams
        and row["away_id"] in teams
    ]
    if len({game["game_id"] for game in games}) != len(games):
        raise ValueError("Duplicate game IDs in the completed schedule")

    games.sort(key=lambda game: (game["game_date_et"], game["scheduled_tip_utc"], game["game_id"]))
    team_counts = Counter(game[f"{side}_team_id"] for game in games for side in SIDES)
    write_csv("games_through_2026-12-23.csv", games)
    write_csv(
        "teams_2026-27.csv",
        [
            {"team_id": team_id, "team": name, "d1_games_through_cutoff": team_counts[team_id]}
            for team_id, name in sorted(teams.items(), key=lambda item: item[1])
        ],
    )
    print(f"{len(games):,} D-I games, {len(team_counts)} teams")
    print(dict(Counter(game["box_score_status"] for game in games)))


if __name__ == "__main__":
    main()
