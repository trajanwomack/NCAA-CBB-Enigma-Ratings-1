"""Evaluate the Christmas ratings methods using daily pregame forecasts."""

import argparse
import csv
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from statistics import mean

from rate_teams import DEFAULT_CUTOFF, ROOT, fit, read_games

TRAIN_THROUGH = date(2026, 11, 30)
BENCHMARKS = {
    "Market spread": "line",
    "TeamRankings": "lineteamrnks",
    "ESPN BPI": "lineespn",
    "Massey": "linemassey",
}


def read_rows(path):
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def score_key(day, first, second):
    return day, *sorted((int(first), int(second)))


def match_benchmarks(schedule, tracker):
    snapshot = defaultdict(list)
    external = defaultdict(list)
    for row in schedule:
        snapshot[score_key(row["game_date_et"], row["home_points"], row["away_points"])].append(row)
    for row in tracker:
        if row["hscore"].isdigit() and row["rscore"].isdigit():
            day = datetime.strptime(row["date"], "%m/%d/%Y").date().isoformat()
            external[score_key(day, row["hscore"], row["rscore"])].append(row)

    # Confirm tracker team names against repeated, unambiguous date-and-score matches.
    aliases = defaultdict(Counter)
    candidates = []
    for key, games in snapshot.items():
        matches = external[key]
        if len(games) != 1 or len(matches) != 1:
            continue
        game, forecast = games[0], matches[0]
        same_home = int(game["home_points"]) == int(forecast["hscore"])
        home, away = forecast["home"], forecast["road"]
        if not same_home:
            home, away = away, home
        aliases[home][game["home_team_id"]] += 1
        aliases[away][game["away_team_id"]] += 1
        candidates.append((game, forecast, same_home, home, away))

    matched = {}
    for game, forecast, same_home, home, away in candidates:
        home_alias, away_alias = aliases[home], aliases[away]
        if len(home_alias) != 1 or home_alias[game["home_team_id"]] < 2:
            continue
        if len(away_alias) != 1 or away_alias[game["away_team_id"]] < 2:
            continue
        if all(forecast[column] for column in BENCHMARKS.values()):
            sign = 1 if same_home else -1
            matched[game["game_id"]] = {
                name: sign * float(forecast[column]) for name, column in BENCHMARKS.items()
            }
    return matched


def project(game, ratings, pace):
    home_net = ratings.offense[game.home] - ratings.defense[game.home]
    away_net = ratings.offense[game.away] - ratings.defense[game.away]
    venue = 0.0 if game.neutral else ratings.home_advantage
    return (home_net - away_net + venue) * pace / 100.0


def run_evaluation(games, team_count):
    training = [game for game in games if game.day <= TRAIN_THROUGH]
    test_days = defaultdict(list)
    for game in games:
        if game.day > TRAIN_THROUGH:
            test_days[game.day].append(game)
    fixed_pace = mean(game.possessions for game in training)
    frozen = fit(training, team_count, TRAIN_THROUGH, None)
    results = []
    for day, test_games in sorted(test_days.items()):
        cutoff = day - timedelta(days=1)
        pace = mean(game.possessions for game in training)
        daily = fit(training, team_count, cutoff, None)
        recency = fit(training, team_count, cutoff, 45.0)
        for game in test_games:
            results.append((game, {
                "Frozen, no recency": project(game, frozen, fixed_pace),
                "Daily, no recency": project(game, daily, pace),
                "Daily, 45-day recency": project(game, recency, pace),
            }))
        training.extend(test_games)
    return results


def report(results, schedule, benchmarks, team_indices):
    ids = {
        (date.fromisoformat(row["game_date_et"]), team_indices[row["home_team_id"]],
         team_indices[row["away_team_id"]]): row["game_id"]
        for row in schedule if row["box_score_status"] == "ok"
    }
    all_errors = defaultdict(list)
    common_errors = defaultdict(list)
    for game, predictions in results:
        actual = game.home_points - game.away_points
        common = benchmarks.get(ids[game.day, game.home, game.away])
        for name, prediction in predictions.items():
            error = abs(actual - prediction)
            all_errors[name].append(error)
            if common:
                common_errors[name].append(error)
        if common:
            for name, prediction in common.items():
                common_errors[name].append(abs(actual - prediction))

    for name, errors in all_errors.items():
        print(f"{name}: {mean(errors):.4f} points across {len(errors)} games")
    if common_errors:
        print("\nCommon games with all four public forecasts")
        for name, errors in common_errors.items():
            print(f"{name}: {mean(errors):.4f} points across {len(errors)} games")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tracker", type=Path, help="Optional Prediction Tracker season CSV")
    args = parser.parse_args()

    schedule_path = ROOT / "data/games_through_2026-12-23.csv"
    schedule = read_rows(schedule_path)
    teams = read_rows(ROOT / "data/teams_2026-27.csv")
    team_indices = {team["team_id"]: index for index, team in enumerate(teams)}
    games = read_games(schedule_path, team_indices, DEFAULT_CUTOFF)
    benchmarks = match_benchmarks(schedule, read_rows(args.tracker)) if args.tracker else {}
    report(run_evaluation(games, len(teams)), schedule, benchmarks, team_indices)


if __name__ == "__main__":
    main()
