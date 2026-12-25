"""Replay modest player-informed changes to the validated team ratings."""

import csv
from collections import defaultdict
from dataclasses import replace
from datetime import date, timedelta
from statistics import mean

import numpy as np

from build_roster_inputs import write_rows
from evaluate_daily import project, read_rows
from evaluate_historical_ratings import archive_team_games, indexed_game
from evaluate_rating_variants import COMMON_HOME_MARGIN
from evaluate_roster_priors import YEARS, player_contributions, prior_player_boxes
from rate_teams import DEFAULT_CUTOFF, ROOT, fit

WEIGHTS = (0.0, 0.10, 0.25, 0.50)
GAP_SCALES = (1.0, 1.05, 1.10, 1.15)
BOX_SHRINK_MINUTES = 160


def add_box_statistics(totals, rows):
    for player, stats in rows:
        if player in totals:
            totals[player] += stats
        else:
            totals[player] = stats.copy()


def box_rate(stats):
    return stats[1:] * (40.0 / stats[0])


def learn_box_weights(totals, player_values):
    ids = [athlete for athlete in player_values if totals[athlete][0] >= 100]
    observations = np.array([box_rate(totals[athlete]) for athlete in ids])
    targets = np.array([player_values[athlete] for athlete in ids])
    weights = np.array([totals[athlete][0] for athlete in ids])
    weights /= weights.sum()
    centers = np.average(observations, axis=0, weights=weights)
    scales = np.sqrt(np.average((observations - centers) ** 2, axis=0, weights=weights))
    standardized = (observations - centers) / scales
    cross = standardized.T * weights
    slopes = np.linalg.solve(
        cross @ standardized + 0.1 * np.eye(standardized.shape[1]), cross @ targets,
    )
    return centers, scales, slopes


def player_priors(totals, previous_values, box_weights):
    center, scale, slopes = box_weights
    priors = {}
    for athlete, stats in totals.items():
        rate = (box_rate(stats) - center) / scale
        box = (rate @ slopes) * stats[0] / (stats[0] + BOX_SHRINK_MINUTES)
        previous = previous_values.get(athlete)
        priors[athlete] = box if previous is None else (box + previous) / 2
    return priors


def roster_effects(team_ids, roster_minutes, player_values, baseline):
    rates = np.array([baseline.offense, baseline.defense]) - baseline.average
    for i, team in enumerate(team_ids):
        rotation = roster_minutes[team]
        total = sum(rotation.values())
        if not total:
            continue
        rates[:, i] = sum(minutes * player_values[player] for player, minutes in rotation.items()) / total
    return rates


def current_inputs(year):
    if year == 2027:
        boxes = [row for row in read_rows(ROOT / "data/games_through_2026-12-23.csv")
                 if row["box_score_status"] == "ok"]
        teams = read_rows(ROOT / "data/teams_2026-27.csv")
        team_ids = [team["team_id"] for team in teams]
        for box in boxes:
            for key in ("home_points", "away_points", "estimated_possessions"):
                box[key] = float(box[key])
        return boxes, team_ids
    boxes, team_ids, _, _ = archive_team_games(year, f"{year - 1}-12-23")
    return boxes, team_ids


def replay(year):
    prior_year = year - 1
    old_boxes, _, _, _ = archive_team_games(
        prior_year, f"{prior_year}-04-30", include_postseason=True,
    )
    old_box_rows = defaultdict(list)
    old_rotations, _ = prior_player_boxes(prior_year, old_boxes, box_statistics=old_box_rows)
    old_values, _, _, _ = player_contributions(old_boxes, old_rotations)
    old_totals = {}
    for game_rows in old_box_rows.values():
        add_box_statistics(old_totals, game_rows)
    box_weights = learn_box_weights(old_totals, old_values)

    boxes, team_ids = current_inputs(year)
    team_indices = {team: i for i, team in enumerate(team_ids)}
    observed_box_rows = defaultdict(list)
    rotations, _ = prior_player_boxes(year, boxes, box_statistics=observed_box_rows)
    by_day = defaultdict(list)
    for box in boxes:
        day = date.fromisoformat(box["game_date_et"])
        by_day[day].append((box, indexed_game(box, team_indices)))

    slate_errors = defaultdict(list)
    training_boxes, training_games = [], []
    observed_totals = {}
    for day, slate in sorted(by_day.items()):
        if day.month == 12:
            cutoff = day - timedelta(days=1)
            n = len(team_ids)
            baseline = fit(training_games, n, cutoff, None, fixed_home_advantage=0.0)
            projection_venue = fit(training_games, n, cutoff, None).home_advantage
            values, minutes, _, _ = player_contributions(
                training_boxes, rotations, prior_values=player_priors(observed_totals, old_values, box_weights),
            )
            roster = roster_effects(team_ids, minutes, values, baseline) + baseline.average
            pace = mean(game.possessions for game in training_games)
            variants = {
                ("player blend", weight): ((1 - weight) * baseline.offense + weight * roster[0],
                                           (1 - weight) * baseline.defense + weight * roster[1])
                for weight in WEIGHTS
            }
            variants.update({
                ("team gap scaling", scale): (baseline.average + scale * (baseline.offense - baseline.average),
                                              baseline.average + scale * (baseline.defense - baseline.average))
                for scale in GAP_SCALES
            })
            for variant, (offense, defense) in variants.items():
                adjusted = replace(baseline, offense=offense, defense=defense, home_advantage=projection_venue)
                net = adjusted.offense - adjusted.defense
                for _, game in slate:
                    margin = game.home_points - game.away_points
                    expected_net = net[game.home] - net[game.away]
                    site = 0.0 if game.neutral else COMMON_HOME_MARGIN
                    slate_errors[variant].append((
                        abs(margin * 100 / game.possessions - (expected_net + site)),
                        abs(margin - project(game, adjusted, pace)),
                    ))
        for box, game in slate:
            add_box_statistics(observed_totals, observed_box_rows[box["game_id"]])
            training_boxes.append(box)
            training_games.append(game)
    return slate_errors, team_ids, training_games, training_boxes, rotations, observed_totals, old_values, box_weights


def write_support_snapshot(state, weight):
    _, ids, games, boxes, rotations, totals, previous, box_weights = state
    baseline = fit(games, len(ids), DEFAULT_CUTOFF, None, fixed_home_advantage=0.0)
    values, minutes, _, _ = player_contributions(
        boxes, rotations, prior_values=player_priors(totals, previous, box_weights),
    )
    roster = roster_effects(ids, minutes, values, baseline)
    raw_net = baseline.offense - baseline.defense
    player_net = roster[0] - roster[1]
    offense = (1 - weight) * baseline.offense + weight * (roster[0] + baseline.average)
    defense = (1 - weight) * baseline.defense + weight * (roster[1] + baseline.average)
    adjusted_net = offense - defense
    names = {row["team_id"]: row["team"] for row in read_rows(ROOT / "data/teams_2026-27.csv")}
    base_ranks = {row["team_id"]: row["rank"] for row in read_rows(ROOT / "results/team_ratings_no_venue_fit.csv")}
    order = sorted(range(len(ids)), key=lambda i: (-adjusted_net[i], ids[i]))
    write_rows(ROOT / "results/team_ratings_blended_player_support.csv", [
        {"rank": rank, "team_id": ids[i], "team": names[ids[i]],
         "baseline_rank": base_ranks[ids[i]], "baseline_adj_net": f"{raw_net[i]:.3f}",
         "rotation_adj_net": f"{player_net[i]:.3f}", "player_weight": weight,
         "player_change_per_100": f"{adjusted_net[i] - raw_net[i]:.3f}",
         "combined_adj_offense": f"{offense[i]:.3f}", "combined_adj_defense": f"{defense[i]:.3f}",
         "combined_adj_net": f"{adjusted_net[i]:.3f}", "through": DEFAULT_CUTOFF}
        for rank, i in enumerate(order, start=1)
    ])


def main():
    samples = {}
    for year in YEARS:
        state = replay(year)
        samples[year] = state[0]
        print(f"Finished December {year - 1}: {len(state[0]['player blend', 0.0])} games", flush=True)

    selected = {
        method: min(settings, key=lambda setting: mean(row[0] for row in samples[2026][method, setting]))
        for method, settings in (("player blend", WEIGHTS), ("team gap scaling", GAP_SCALES))
    }
    rows = [
        {"season_end_year": year, "test_role": "development" if year == 2026 else "comparison",
         "method": method, "setting": setting, "games": len(errors),
         "efficiency_margin_mae_per_100": f"{mean(value[0] for value in errors):.4f}",
         "original_game_margin_mae": f"{mean(value[1] for value in errors):.4f}",
         "selected_on_2025": str(setting == selected[method]).lower()}
        for year, variants in samples.items() for (method, setting), errors in variants.items()
    ]
    write_rows(ROOT / "results/player_support_validation.csv", rows)
    write_support_snapshot(state, selected["player blend"])
    print(f"Selected on December 2025: {selected}")
    for row in rows:
        print(row)


if __name__ == "__main__":
    main()
