"""Fit opponent-adjusted Division I basketball ratings from team box scores."""

import argparse
import csv
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix, csr_matrix, diags, vstack
from scipy.sparse.linalg import lsqr

ROOT = Path(__file__).resolve().parent
DEFAULT_CUTOFF = date(2026, 12, 23)
PSEUDO_GAMES = 3.0


@dataclass(frozen=True)
class Game:
    day: date
    home: int
    away: int
    home_points: int
    away_points: int
    possessions: float
    neutral: bool


@dataclass(frozen=True)
class Ratings:
    average: float
    offense: np.ndarray
    defense: np.ndarray
    home_advantage: float


def read_games(path, team_indices, cutoff):
    with path.open(newline="", encoding="utf-8") as handle:
        games = []
        for row in csv.DictReader(handle):
            day = date.fromisoformat(row["game_date_et"])
            if day <= cutoff and row["box_score_status"] == "ok":
                games.append(Game(
                    day=day,
                    home=team_indices[row["home_team_id"]],
                    away=team_indices[row["away_team_id"]],
                    home_points=int(row["home_points"]),
                    away_points=int(row["away_points"]),
                    possessions=float(row["estimated_possessions"]),
                    neutral=row["neutral_site"] == "true",
                ))
    return games


def fit(
    games, team_count, cutoff, half_life_days=45.0, *, possession_weighting=True,
    ridge_games=PSEUDO_GAMES, fixed_home_advantage=None, huber_delta=None, prior_effects=None,
):
    if not games:
        raise ValueError("No eligible games through the requested cutoff")

    # One observation per offense per game: intercept + offense + opposing
    # defense's points allowed + half the home margin (with a signed venue).
    rows, columns, values, rates, weights = [], [], [], [], []
    mean_possessions = np.mean([game.possessions for game in games])
    home_column = 2 * team_count + 1
    for game in games:
        weight = game.possessions / mean_possessions if possession_weighting else 1.0
        if half_life_days is not None:
            age_days = (cutoff - game.day).days
            weight *= 2 ** (-age_days / half_life_days)
        venue = 0.0 if game.neutral else 0.5

        for offense, defense, points, site in (
            (game.home, game.away, game.home_points, venue),
            (game.away, game.home, game.away_points, -venue),
        ):
            rows.extend([len(rates)] * 4)
            columns.extend([0, 1 + offense, 1 + team_count + defense, home_column])
            values.extend([1.0, 1.0, 1.0, site if fixed_home_advantage is None else 0.0])
            adjustment = 0.0 if fixed_home_advantage is None else site * fixed_home_advantage
            rates.append(100.0 * points / game.possessions - adjustment)
            weights.append(weight)

    design = coo_matrix(
        (values, (rows, columns)), shape=(len(rates), home_column + 1)
    ).tocsr()
    coefficients = solve_coefficients(
        design, rates, weights, team_count, ridge_games, huber_delta, prior_effects=prior_effects,
    )
    average = coefficients[0]
    offense_effects = coefficients[1:team_count + 1]
    defense_effects = coefficients[team_count + 1:home_column]
    if ridge_games == 0:
        # Center the unpenalized effects separately and leave unobserved teams at average.
        active = np.unique([index for game in games for index in (game.home, game.away)])
        offense_center = offense_effects[active].mean()
        defense_center = defense_effects[active].mean()
        average += offense_center + defense_center
        offense_effects[active] -= offense_center
        defense_effects[active] -= defense_center

    return Ratings(
        average=average,
        offense=average + offense_effects,
        defense=average + defense_effects,
        home_advantage=coefficients[home_column] if fixed_home_advantage is None else fixed_home_advantage,
    )


def solve_coefficients(
    design, rates, weights, team_count, ridge_games, huber_delta, *, prior_effects=None,
):
    rates = np.asarray(rates)
    weights = np.asarray(weights)
    # Huber reweights game residuals while keeping the ridge penalty quadratic.
    penalty = [0.0] + [np.sqrt(ridge_games)] * (2 * team_count) + [0.0]
    penalty_rows = csr_matrix(diags(penalty))
    penalty_targets = np.zeros(design.shape[1])
    if prior_effects is not None:
        prior = np.asarray(prior_effects, dtype=float)
        if prior.shape != (2, team_count) or not np.isfinite(prior).all():
            raise ValueError("Provide one finite offensive and defensive prior per team")
        penalty_targets[1:-1] = np.sqrt(ridge_games) * prior.ravel()
    effective_weights = weights
    previous = None
    for _ in range(150):
        scales = np.sqrt(effective_weights)
        weighted_design = vstack([design.multiply(scales[:, None]), penalty_rows], format="csr")
        targets = np.concatenate((rates * scales, penalty_targets))
        solution = lsqr(weighted_design, targets, atol=1e-11, btol=1e-11)
        if solution[1] not in (0, 1, 2):
            raise RuntimeError(f"Rating fit did not converge (LSQR status {solution[1]})")
        if huber_delta is None:
            return solution[0]
        fitted = design @ solution[0]
        if previous is not None and np.max(np.abs(fitted - previous)) < 1e-6:
            return solution[0]
        previous = fitted
        residuals = np.abs(rates - fitted)
        effective_weights = weights * (huber_delta / np.maximum(huber_delta, residuals))
    raise RuntimeError("Huber rating fit did not converge")


def write_ratings(path, teams, games, ratings, cutoff):
    counts = np.bincount(
        [index for game in games for index in (game.home, game.away)], minlength=len(teams)
    )
    net = ratings.offense - ratings.defense
    order = sorted(range(len(teams)), key=lambda index: (-net[index], teams[index]["team_id"]))
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = ["rank", "team_id", "team", "games_used", "adj_offense", "adj_defense", "adj_net", "through"]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for rank, index in enumerate(order, start=1):
            writer.writerow({
                "rank": rank,
                "team_id": teams[index]["team_id"],
                "team": teams[index]["team"],
                "games_used": counts[index],
                "adj_offense": f"{ratings.offense[index]:.3f}",
                "adj_defense": f"{ratings.defense[index]:.3f}",
                "adj_net": f"{net[index]:.3f}",
                "through": cutoff,
            })


def margin_mae(games, ratings, projected_possessions):
    net = ratings.offense - ratings.defense
    errors = []
    for game in games:
        home_edge = 0.0 if game.neutral else ratings.home_advantage
        prediction = (net[game.home] - net[game.away] + home_edge) * projected_possessions / 100.0
        errors.append(abs(game.home_points - game.away_points - prediction))
    return float(np.mean(errors))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--games", type=Path, default=ROOT / "data/games_through_2026-12-23.csv")
    parser.add_argument("--teams", type=Path, default=ROOT / "data/teams_2026-27.csv")
    parser.add_argument("--through", type=date.fromisoformat, default=DEFAULT_CUTOFF)
    recency = parser.add_mutually_exclusive_group()
    recency.add_argument("--half-life-days", type=float, default=45.0)
    recency.add_argument("--no-recency", action="store_true", help="Give every date the same weight")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--evaluate-after", type=date.fromisoformat)
    args = parser.parse_args()
    if not np.isfinite(args.half_life_days) or args.half_life_days <= 0:
        parser.error("--half-life-days must be finite and positive")

    with args.teams.open(newline="", encoding="utf-8") as handle:
        teams = list(csv.DictReader(handle))
    team_indices = {team["team_id"]: index for index, team in enumerate(teams)}
    games = read_games(args.games, team_indices, args.through)
    half_life = None if args.no_recency else args.half_life_days
    ratings = fit(games, len(teams), args.through, half_life)
    if args.evaluate_after:
        train = [game for game in games if game.day <= args.evaluate_after]
        test = [game for game in games if game.day > args.evaluate_after]
        if not train or not test:
            parser.error("--evaluate-after must leave games on both sides of the split")
        projected_possessions = np.mean([game.possessions for game in train])
        print(f"Holdout: {len(train)} training games, {len(test)} later games")
        comparisons = (
            ("Possessions and recency", args.half_life_days, True),
            ("Possessions only", None, True),
            ("Equal game weights", None, False),
        )
        for label, comparison_half_life, possession_weighting in comparisons:
            trained = fit(
                train, len(teams), args.evaluate_after, comparison_half_life,
                possession_weighting=possession_weighting,
            )
            print(f"{label} margin MAE: {margin_mae(test, trained, projected_possessions):.2f} points")

    filename = "team_ratings_no_recency.csv" if args.no_recency else "team_ratings.csv"
    output = args.output or ROOT / "results" / filename
    write_ratings(output, teams, games, ratings, args.through)
    print(f"Rated {len(teams)} teams using {len(games):,} games through {args.through}")
    print(f"Baseline: {ratings.average:.2f}, home-court margin: {ratings.home_advantage:+.2f} per 100")
    print(f"Wrote {output}")


if __name__ == "__main__":
    main()
