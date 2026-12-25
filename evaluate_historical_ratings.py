"""Validate the no-recency ratings grid on four archived men's basketball seasons."""

import argparse
import csv
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import date, timedelta
from itertools import product
from statistics import mean

from build_snapshot import SOURCE, make_game
from evaluate_daily import read_rows
from evaluate_rating_variants import BASELINE, Setup, scores
from rate_teams import ROOT, Game

DEVELOPMENT_YEARS = (2023, 2024, 2025)
HOLDOUT_YEAR = 2026
YEARS = (*DEVELOPMENT_YEARS, HOLDOUT_YEAR)
SETUPS = [Setup(*parameters) for parameters in product(
    (None, 0.0, 5.0), (0.0, 1.0, 3.0, 8.0), (None, 15.0, 25.0)
)]
METRICS = ("holdout", "holdout_neutral", "holdout_site_0", "holdout_site_8")


def archive_team_games(year, cutoff, *, include_postseason=False):
    season_types = {"2", "3"} if include_postseason else {"2"}
    directory = json.loads((SOURCE / f"espn_d1_teams_{year}.json").read_text(encoding="utf-8"))
    team_ids = {
        entry["team"]["id"] for entry in directory["sports"][0]["leagues"][0]["teams"]
    }
    schedule = [
        row for row in read_rows(SOURCE / f"mbb_schedule_{year}.csv")
        if row["status_type_name"] == "STATUS_FINAL"
        and row["season_type"] in season_types
        and row["game_date"] <= cutoff
    ]
    # The directory omits some transitioning programs. Recover them when the
    # season's schedule identifies them as active members of a D-I conference.
    base_directory_ids = team_ids.copy()
    conference_ids = {
        row[f"{side}_conference_id"]
        for row in schedule for side in ("home", "away")
        if row[f"{side}_id"] in team_ids and row[f"{side}_conference_id"]
    }
    team_ids.update(
        row[f"{side}_id"]
        for row in schedule for side in ("home", "away")
        if row[f"{side}_is_active"].lower() == "true"
        and row[f"{side}_conference_id"] in conference_ids
    )
    schedule = [
        row for row in schedule if row["home_id"] in team_ids and row["away_id"] in team_ids
    ]
    game_ids = {row["game_id"] for row in schedule}
    if len(game_ids) != len(schedule):
        raise ValueError(f"{year}: duplicate schedule game IDs")
    box_by_team = {}
    for row in read_rows(SOURCE / f"team_box_{year}.csv"):
        if row["game_id"] in game_ids:
            key = row["game_id"], row["team_id"]
            if key in box_by_team:
                raise ValueError(f"{year}: duplicate team box {key}")
            box_by_team[key] = row

    excluded = Counter()
    games = []
    for row in schedule:
        if any((row["game_id"], row[f"{side}_id"]) not in box_by_team for side in ("home", "away")):
            excluded["missing box score"] += 1
            continue
        row["neutral_site"] = row["neutral_site"].lower()
        if row["neutral_site"] not in ("true", "false"):
            raise ValueError(f"{year}: unrecognized venue flag for {row['game_id']}")
        box = make_game(row, box_by_team)
        if box["box_score_status"] != "ok":
            excluded[box["box_score_status"]] += 1
            continue
        games.append(box)
    return games, sorted(team_ids), excluded, len(team_ids - base_directory_ids)


def archive_games(year):
    boxes, team_ids, excluded, added = archive_team_games(year, f"{year - 1}-12-23")
    indices = {team_id: index for index, team_id in enumerate(team_ids)}
    return [indexed_game(box, indices) for box in boxes], len(indices), excluded, added


def indexed_game(box, indices):
    return Game(
        day=date.fromisoformat(box["game_date_et"]),
        home=indices[box["home_team_id"]],
        away=indices[box["away_team_id"]],
        home_points=int(box["home_points"]),
        away_points=int(box["away_points"]),
        possessions=float(box["estimated_possessions"]),
        neutral=box["neutral_site"] == "true",
    )


def evaluate_season(year):
    games, team_count, excluded, added = archive_games(year)
    start = date(year - 1, 12, 1)
    errors = scores(
        games, team_count, SETUPS, selection_start=start, holdout_start=start,
        alternate_home_margins=(0.0, 8.0),
    )
    summary = {
        "teams": team_count,
        "conference_teams_added": added,
        "through_dec23": len(games),
        "excluded_missing": excluded["missing box score"],
        "excluded_shooting": excluded["shooting_totals_mismatch"],
        "december_games": len(errors[BASELINE]["holdout"]),
        "neutral_games": len(errors[BASELINE]["holdout_neutral"]),
    }
    november = [game for game in games if game.day < start]
    summary["november_home_by_ridge"] = {
        ridge: round(Setup(None, ridge, None).train(november, team_count, start - timedelta(days=1)).home_advantage, 2)
        for ridge in (0, 1, 3, 8)
    }
    print(f"{year - 1}–{str(year)[-2:]}: {summary}", flush=True)
    return year, errors


def pooled_error(by_year, years, setup, metric):
    return mean(error for year in years for error in by_year[year][setup][metric])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        completed = list(pool.map(evaluate_season, YEARS))

    by_year = dict(completed)
    ordered = sorted(SETUPS, key=lambda setup: pooled_error(by_year, DEVELOPMENT_YEARS, setup, "holdout"))
    selected = ordered[0]
    field_names = ["season_end_year", "sample", "venue_per_100", "ridge_games", "loss",
                   "games", "neutral_games", "mae_per_100", "neutral_mae_per_100",
                   "mae_common_venue_0", "mae_common_venue_8", "selected_on_development"]
    output = ROOT / "results/rating_variants_historical.csv"
    samples = [("development pooled", DEVELOPMENT_YEARS)] + [
        ("holdout" if year == HOLDOUT_YEAR else "development", (year,)) for year in YEARS
    ]
    with output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(field_names)
        for sample, years in samples:
            for setup in ordered:
                count = sum(len(by_year[year][setup]["holdout"]) for year in years)
                neutral_count = sum(len(by_year[year][setup]["holdout_neutral"]) for year in years)
                writer.writerow([
                    years[0] if len(years) == 1 else "", sample,
                    "fit" if setup.home_margin is None else setup.home_margin, setup.ridge,
                    "squared" if setup.huber is None else f"Huber {setup.huber:g}",
                    count, neutral_count,
                    *(f"{pooled_error(by_year, years, setup, metric):.4f}" for metric in METRICS),
                    str(setup == selected).lower(),
                ])
    for setup in (BASELINE, Setup(0.0, 3.0, None), Setup(0.0, 3.0, 25.0), selected):
        print(setup.describe())
        for name, years in (("development", DEVELOPMENT_YEARS), ("holdout", (HOLDOUT_YEAR,))):
            metrics = [f"{pooled_error(by_year, years, setup, metric):.4f}" for metric in METRICS]
            print(f"  {name}: {', '.join(metrics)}")
    print(f"Wrote {output}")


if __name__ == "__main__":
    main()
