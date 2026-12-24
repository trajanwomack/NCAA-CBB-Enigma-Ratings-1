"""Rank teams with an unweighted Sagarin-style correction to efficiency margins."""

import argparse
import csv
from collections import defaultdict
from datetime import timedelta
from pathlib import Path
from statistics import mean

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import lsqr

from evaluate_daily import TRAIN_THROUGH, match_benchmarks, project, read_rows, report
from rate_teams import DEFAULT_CUTOFF, PSEUDO_GAMES, ROOT, fit, read_games


def fit_corrections(residuals, team_count):
    """Fit home correction minus away correction to prior pregame misses."""
    if not residuals:
        return np.zeros(team_count)

    pairs = [(game.home, game.away) for game, _ in residuals]
    design = coo_matrix(
        (np.tile([1.0, -1.0], len(pairs)),
         (np.repeat(np.arange(len(pairs)), 2), np.asarray(pairs).ravel())),
        shape=(len(pairs), team_count),
    ).tocsr()
    targets = [error for _, error in residuals]
    solution = lsqr(design, targets, damp=np.sqrt(PSEUDO_GAMES), atol=1e-11, btol=1e-11)
    if solution[1] not in (0, 1, 2):
        raise RuntimeError(f"Margin correction did not converge (LSQR status {solution[1]})")
    return solution[0]


def run_season(games, team_count):
    games_by_day = defaultdict(list)
    for game in games:
        games_by_day[game.day].append(game)
    dates = sorted(games_by_day)

    # Opening-day results seed the first fit. There is no in-season pregame
    # efficiency projection for those games, so they produce no residuals.
    training = list(games_by_day[dates[0]])
    residuals = []
    results = []
    for day in dates[1:]:
        cutoff = day - timedelta(days=1)
        pace = mean(game.possessions for game in training)
        baseline = fit(training, team_count, cutoff, None)
        corrections = fit_corrections(residuals, team_count)
        new_residuals = []
        for game in games_by_day[day]:
            prediction = project(game, baseline, pace)
            new_residuals.append((game, game.home_points - game.away_points - prediction))
            if day > TRAIN_THROUGH:
                results.append((game, {
                    "Daily efficiency, no recency": prediction,
                    "Daily efficiency with margin correction": (
                        prediction + corrections[game.home] - corrections[game.away]
                    ),
                }))
        residuals.extend(new_residuals)
        training.extend(games_by_day[day])
    return residuals, results


def write_rankings(path, teams, games, baseline, corrections, pace):
    net = baseline.offense - baseline.defense
    base_order = sorted(range(len(teams)), key=lambda i: (-net[i], teams[i]["team_id"]))
    base_ranks = {index: rank for rank, index in enumerate(base_order, start=1)}
    corrected = net + corrections * 100.0 / pace
    order = sorted(range(len(teams)), key=lambda i: (-corrected[i], teams[i]["team_id"]))
    counts = np.bincount(
        [index for game in games for index in (game.home, game.away)], minlength=len(teams)
    )
    fields = [
        "rank", "team_id", "team", "games_used", "baseline_rank", "baseline_adj_net",
        "margin_correction_points", "corrected_adj_net", "reference_possessions", "through",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for rank, index in enumerate(order, start=1):
            writer.writerow({
                "rank": rank,
                "team_id": teams[index]["team_id"],
                "team": teams[index]["team"],
                "games_used": counts[index],
                "baseline_rank": base_ranks[index],
                "baseline_adj_net": f"{net[index]:.3f}",
                "margin_correction_points": f"{corrections[index]:.3f}",
                "corrected_adj_net": f"{corrected[index]:.3f}",
                "reference_possessions": f"{pace:.3f}",
                "through": DEFAULT_CUTOFF,
            })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tracker", type=Path, help="Optional Prediction Tracker season CSV")
    parser.add_argument("--output", type=Path, default=ROOT / "results/team_ratings_sagarin_adjusted.csv")
    args = parser.parse_args()

    schedule_path = ROOT / "data/games_through_2026-12-23.csv"
    teams = read_rows(ROOT / "data/teams_2026-27.csv")
    team_indices = {team["team_id"]: index for index, team in enumerate(teams)}
    games = read_games(schedule_path, team_indices, DEFAULT_CUTOFF)
    team_count = len(teams)
    residuals, test_results = run_season(games, team_count)

    baseline = fit(games, team_count, DEFAULT_CUTOFF, None)
    corrections = fit_corrections(residuals, team_count)
    pace = mean(game.possessions for game in games)
    write_rankings(args.output, teams, games, baseline, corrections, pace)
    print(f"Rated {team_count} teams using {len(games):,} baseline games and {len(residuals):,} pregame misses")
    print(f"Wrote {args.output}")

    schedule = read_rows(schedule_path)
    benchmarks = match_benchmarks(schedule, read_rows(args.tracker)) if args.tracker else {}
    report(test_results, schedule, benchmarks, team_indices)


if __name__ == "__main__":
    main()
