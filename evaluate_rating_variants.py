"""Compare no-recency rating fits on realized efficiency, without forecasting pace."""

import csv
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import product

import numpy as np

from evaluate_daily import read_rows
from rate_teams import DEFAULT_CUTOFF, PSEUDO_GAMES, ROOT, fit, read_games, write_ratings

SELECTION_START = date(2026, 11, 16)
HOLDOUT_START = date(2026, 12, 1)
COMMON_HOME_MARGIN = 5.0


@dataclass(frozen=True)
class Setup:
    home_margin: float | None
    ridge: float
    huber: float | None

    def train(self, games, team_count, cutoff):
        return fit(
            games, team_count, cutoff, None, ridge_games=self.ridge,
            fixed_home_advantage=self.home_margin, huber_delta=self.huber,
        )

    def describe(self):
        venue = "fit" if self.home_margin is None else f"fixed {self.home_margin:g}"
        loss = "squared" if self.huber is None else f"Huber {self.huber:g}"
        return f"{venue}, ridge {self.ridge:g}, {loss}"


BASELINE = Setup(None, PSEUDO_GAMES, None)


def scores(
    games, team_count, setups, *, selection_start=SELECTION_START,
    holdout_start=HOLDOUT_START, alternate_home_margins=(),
):
    by_day = {}
    for game in games:
        by_day.setdefault(game.day, []).append(game)

    training = []
    errors = {setup: {"selection": [], "holdout": [], "holdout_neutral": []} for setup in setups}
    for setup_errors in errors.values():
        for margin in alternate_home_margins:
            setup_errors[f"holdout_site_{margin:g}"] = []
    for day, slate in sorted(by_day.items()):
        if day >= selection_start:
            split = "holdout" if day >= holdout_start else "selection"
            home = np.array([game.home for game in slate])
            away = np.array([game.away for game in slate])
            neutral = np.array([game.neutral for game in slate])
            observed = np.array([(game.home_points-game.away_points) * 100 / game.possessions
                                 for game in slate])
            common_venue = np.where(neutral, 0.0, COMMON_HOME_MARGIN)
            for setup in setups:
                ratings = setup.train(training, team_count, day - timedelta(days=1))
                net = ratings.offense - ratings.defense
                neutral_residual = observed - (net[home] - net[away])
                misses = np.abs(neutral_residual - common_venue)
                errors[setup][split].extend(misses)
                if split == "holdout":
                    errors[setup]["holdout_neutral"].extend(misses[neutral])
                    for margin in alternate_home_margins:
                        key = f"holdout_site_{margin:g}"
                        errors[setup][key].extend(np.abs(neutral_residual - np.where(neutral, 0.0, margin)))
        training.extend(slate)
    return errors


def write_comparison(path, errors, selected):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow([
            "home_court_per_100", "ridge_game_equivalents", "huber_cutoff_per_100",
            "selection_mae_per_100", "holdout_mae_per_100", "holdout_neutral_mae_per_100",
            "selected_by_november",
        ])
        for setup in sorted(errors, key=lambda candidate: np.mean(errors[candidate]["selection"])):
            writer.writerow([
                "fit" if setup.home_margin is None else setup.home_margin,
                setup.ridge,
                "squared" if setup.huber is None else setup.huber,
                *(f"{np.mean(errors[setup][split]):.4f}" for split in errors[setup]),
                str(setup == selected).lower(),
            ])


def main():
    teams = read_rows(ROOT / "data/teams_2026-27.csv")
    indices = {team["team_id"]: index for index, team in enumerate(teams)}
    games = read_games(ROOT / "data/games_through_2026-12-23.csv", indices, DEFAULT_CUTOFF)
    setups = [Setup(*values) for values in product((None, 0.0, 5.0), (0.0, 1.0, 3.0, 8.0),
                                                   (None, 15.0, 25.0))]
    errors = scores(games, len(teams), setups)
    selected = min(setups, key=lambda setup: np.mean(errors[setup]["selection"]))
    output = ROOT / "results"
    output.mkdir(exist_ok=True)
    write_comparison(output / "rating_variant_comparison.csv", errors, selected)
    selected_ratings = selected.train(games, len(teams), DEFAULT_CUTOFF)
    write_ratings(output / "team_ratings_selected_variant.csv", teams, games, selected_ratings,
                  DEFAULT_CUTOFF)

    print({name: len(values) for name, values in errors[BASELINE].items()})
    print("MAE per 100 possessions: selection, December, December neutral")
    for label, setup in (
        ("Baseline", BASELINE),
        ("Home court only (none)", Setup(0.0, 3.0, None)),
        ("Home court only (fixed 5)", Setup(5.0, 3.0, None)),
        ("Ridge only (none)", Setup(None, 0.0, None)),
        ("Ridge only (1)", Setup(None, 1.0, None)),
        ("Ridge only (8)", Setup(None, 8.0, None)),
        ("Huber only (15)", Setup(None, 3.0, 15.0)),
        ("Huber only (25)", Setup(None, 3.0, 25.0)),
        ("November-selected combination", selected),
    ):
        measures = ", ".join(f"{np.mean(values):.4f}" for values in errors[setup].values())
        print(f"{label} ({setup.describe()}): {measures}")
    print(f"Christmas home-court estimate: {selected_ratings.home_advantage:.3f} per 100")


if __name__ == "__main__":
    main()
