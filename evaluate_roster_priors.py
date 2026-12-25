"""Compare returning-minute and player-value priors for no-recency team ratings."""

import csv
from collections import Counter, defaultdict
from datetime import date, timedelta
from statistics import mean

import numpy as np
from scipy.sparse import coo_matrix

from build_league_roster import OPENING_WINDOW_DAYS, opening_player_records
from build_roster_inputs import write_rows
from build_snapshot import SOURCE
from evaluate_daily import read_rows
from evaluate_historical_ratings import archive_team_games, indexed_game
from evaluate_rating_variants import COMMON_HOME_MARGIN
from rate_teams import DEFAULT_CUTOFF, ROOT, fit, read_games, solve_coefficients, write_ratings

PLAYER_RIDGE = 0.25
PLAYER_BOX_FIELDS = (
    "points", "field_goals_attempted", "free_throws_attempted", "offensive_rebounds",
    "defensive_rebounds", "assists", "turnovers", "steals", "blocks",
)
YEARS = (2026, 2027)


def prior_player_boxes(year, boxes, *, box_statistics=None):
    matchups = {box["game_id"]: (box["home_team_id"], box["away_team_id"]) for box in boxes}
    rotations = defaultdict(Counter)
    names = {}
    with (SOURCE / f"player_box_{year}.csv").open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            game, team, athlete = row["game_id"], row["team_id"], row["athlete_id"]
            minutes = float(row["minutes"] or 0)
            if not athlete or minutes <= 0 or team not in matchups.get(game, ()):
                continue
            rotation = rotations[game, team]
            if athlete in rotation:
                raise ValueError(f"Duplicate positive-minute player row: {game}, {team}, {athlete}")
            rotation[athlete] = minutes
            if box_statistics is not None:
                box_statistics[game].append((athlete, np.asarray([minutes, *(
                    float(row[field] or 0) for field in PLAYER_BOX_FIELDS
                )])))
            names[athlete] = row["athlete_display_name"]
    return rotations, names


def complete_rotations(box, rotations):
    sides = [rotations[box["game_id"], box[f"{side}_team_id"]] for side in ("home", "away")]
    totals = [sum(rotation.values()) for rotation in sides]
    # Regulation is 200 player minutes, with 25 more per overtime. Allow rounding.
    periods = [round((total - 200) / 25) for total in totals]
    if min(periods) < 0 or periods[0] != periods[1]:
        return None
    if any(abs(total - (200 + 25 * overtime)) > 7 for total, overtime in zip(totals, periods)):
        return None
    return sides


def player_contributions(boxes, rotations, *, prior_values=None):
    usable = []
    prior_team_minutes = defaultdict(Counter)
    total_player_minutes = Counter()
    for box in boxes:
        sides = complete_rotations(box, rotations)
        if sides is None:
            continue
        usable.append((box, sides))
        for side, rotation in zip(("home", "away"), sides):
            prior_team_minutes[box[f"{side}_team_id"]].update(rotation)
            total_player_minutes.update(rotation)

    player_ids = sorted(total_player_minutes)
    indices = {athlete: index for index, athlete in enumerate(player_ids)}
    n = len(indices)
    rows, cols, values, targets, weights = [], [], [], [], []
    typical_pace = mean(box["estimated_possessions"] for box, _ in usable)
    for box, (home, away) in usable:
        pace = box["estimated_possessions"]
        for offense, defense, points in (
            (home, away, box["home_points"]), (away, home, box["away_points"]),
        ):
            row = len(targets)
            targets.append(100 * points / pace)
            weights.append(pace / typical_pace)
            rows.append(row)
            cols.append(0)
            values.append(1.0)
            for offset, rotation in ((1, offense), (1 + n, defense)):
                total = sum(rotation.values())
                for athlete, minutes in rotation.items():
                    rows.append(row)
                    cols.append(offset + indices[athlete])
                    values.append(minutes / total)

    design = coo_matrix((values, (rows, cols)), shape=(len(targets), 2 * n + 2)).tocsr()
    priors = None
    if prior_values is not None:
        priors = np.array([prior_values.get(athlete, (0.0, 0.0)) for athlete in player_ids]).T
    coefficients = solve_coefficients(
        design, targets, weights, n, PLAYER_RIDGE, None, prior_effects=priors,
    )
    effects = coefficients[1:-1].reshape(2, n)
    league_minutes = [total_player_minutes[player] for player in player_ids]
    effects -= np.average(effects, axis=1, weights=league_minutes)[:, None]
    values_by_player = {player: effects[:, index] for player, index in indices.items()}
    return values_by_player, prior_team_minutes, total_player_minutes, len(usable)


def opening_rosters(teams, year):
    records, openers = opening_player_records(teams, year)
    minutes = defaultdict(Counter)
    for _, _, team, player, _, time in records:
        minutes[team][player] += time
    if minutes.keys() != teams.keys():
        raise ValueError(f"Missing opening roster evidence for {year}")
    roster_lock = max(openers.values()) + timedelta(days=OPENING_WINDOW_DAYS)
    return minutes, roster_lock


def build_priors(team_ids, previous_effects, previous_minutes, opening_minutes, player_values):
    returning = np.zeros((2, len(team_ids)))
    player = np.zeros_like(returning)
    features = []
    for idx, team in enumerate(team_ids):
        last_rotation = previous_minutes[team]
        current_rotation = opening_minutes[team]
        total_prior = sum(last_rotation.values())
        returning_minutes = sum(last_rotation[athlete] for athlete in current_rotation)
        continuity = returning_minutes / total_prior if total_prior else 0.0
        if team in previous_effects:
            returning[:, idx] = continuity * previous_effects[team]

        rotation_total = sum(current_rotation.values())
        if rotation_total <= 0:
            raise ValueError(f"Missing positive opening-week minutes for {team}")
        linked_minutes = 0.0
        for athlete, minutes in current_rotation.items():
            if athlete in player_values:
                player[:, idx] += player_values[athlete] * minutes / rotation_total
                linked_minutes += minutes
        features.append((continuity, linked_minutes / rotation_total))
    return returning, player, features


def evaluate(games, team_count, priors, first_usable):
    schedule = defaultdict(list)
    for game in games:
        schedule[game.day].append(game)
    train = []
    errors = defaultdict(list)
    for day, slate in sorted(schedule.items()):
        if day >= first_usable:
            month = "post-lock November" if day.month == 11 else "December"
            home = np.array([g.home for g in slate])
            away = np.array([g.away for g in slate])
            neutral = np.array([g.neutral for g in slate])
            observed = np.array([(g.home_points - g.away_points) * 100 / g.possessions for g in slate])
            actual_neutral = observed - np.where(neutral, 0.0, COMMON_HOME_MARGIN)
            for label, prior in priors.items():
                rating = fit(train, team_count, day - timedelta(days=1), None,
                             fixed_home_advantage=0.0, prior_effects=prior)
                net = rating.offense - rating.defense
                miss = np.abs(actual_neutral - (net[home] - net[away]))
                errors[month, label, "all"].extend(miss)
                errors[month, label, "neutral"].extend(miss[neutral])
        train.extend(slate)
    return errors


def current_games(year):
    if year == 2027:
        teams = read_rows(ROOT / "data/teams_2026-27.csv")
        indices = {row["team_id"]: i for i, row in enumerate(teams)}
        return teams, read_games(ROOT / "data/games_through_2026-12-23.csv", indices, DEFAULT_CUTOFF)
    boxes, team_ids, _, _ = archive_team_games(year, f"{year - 1}-12-23")
    indices = {team: i for i, team in enumerate(team_ids)}
    names = {box[f"{side}_team_id"]: box[f"{side}_team"] for box in boxes for side in ("home", "away")}
    return ([{"team_id": team, "team": names[team]} for team in team_ids],
            [indexed_game(box, indices) for box in boxes])


def season_work(year):
    previous_year = year - 1
    previous_cutoff = date(previous_year, 4, 30)
    boxes, previous_ids, _, _ = archive_team_games(
        previous_year, previous_cutoff.isoformat(), include_postseason=True,
    )
    indices = {team: i for i, team in enumerate(previous_ids)}
    old_games = [indexed_game(box, indices) for box in boxes]
    previous = fit(old_games, len(indices), previous_cutoff, None, fixed_home_advantage=0.0)
    previous_effects = {
        team: np.array([previous.offense[i], previous.defense[i]]) - previous.average
        for team, i in indices.items()
    }
    rotations, names = prior_player_boxes(previous_year, boxes)
    values, minutes_by_team, player_minutes, count = player_contributions(boxes, rotations)
    teams, games = current_games(year)
    names_by_team = {row["team_id"]: row["team"] for row in teams}
    minutes, roster_lock = opening_rosters(names_by_team, year)
    returning, player, coverage = build_priors(
        list(names_by_team), previous_effects, minutes_by_team, minutes, values,
    )
    priors = {
        "League-average": None,
        "Returning minutes": returning,
        "Player contributions": player,
        "50/50 roster blend": (returning + player) / 2,
    }
    print(f"{year}: prior fitted on {count:,}/{len(boxes):,} games with complete rotations; "
          f"{len(values):,} player values; opening rosters locked {roster_lock}", flush=True)
    error_sets = evaluate(games, len(teams), priors, roster_lock)
    results = []
    for (period, method, subset), errors in error_sets.items():
        results.append({
            "season_end_year": year, "roster_lock": roster_lock, "period": period,
            "method": method, "subset": subset, "games": len(errors),
            "margin_mae_per_100": f"{mean(errors):.4f}" if errors else "",
        })

    if year == 2027:
        output = ROOT / "results"
        for slug, prior in (("returning_minutes", returning), ("player_contributions", player)):
            rating = fit(games, len(teams), DEFAULT_CUTOFF, None,
                         fixed_home_advantage=0.0, prior_effects=prior)
            write_ratings(output / f"team_ratings_{slug}.csv", teams, games, rating, DEFAULT_CUTOFF)
        write_rows(output / "player_contributions_2025-26.csv", [
            {"athlete_id": player_id, "player": names[player_id], "prior_minutes_used": player_minutes[player_id],
             "offense_points_per_100_on_court": f"{effect[0] / 5:.4f}",
             "defense_points_allowed_per_100_on_court": f"{effect[1] / 5:.4f}",
             "net_points_per_100_on_court": f"{(effect[0] - effect[1]) / 5:.4f}"}
            for player_id, effect in sorted(values.items())
        ])
        write_rows(output / "team_roster_priors_2026-27.csv", [
            {"team_id": team["team_id"], "team": team["team"], "roster_lock": roster_lock,
             "returning_minute_share": f"{coverage[i][0]:.4f}",
             "opening_rotation_share_with_prior_player_value": f"{coverage[i][1]:.4f}",
             "returning_off_prior": f"{returning[0,i]:.4f}", "returning_def_prior": f"{returning[1,i]:.4f}",
             "player_off_prior": f"{player[0,i]:.4f}", "player_def_prior": f"{player[1,i]:.4f}"}
            for i, team in enumerate(teams)
        ])
    return results


def main():
    results = [row for year in YEARS for row in season_work(year)]
    write_rows(ROOT / "results/roster_prior_validation.csv", results)
    for row in results:
        if row["subset"] == "all":
            print(row["season_end_year"], row["period"], row["method"],
                  row["margin_mae_per_100"], row["games"])


if __name__ == "__main__":
    main()
