"""Attach rotation and player context to the validated Christmas team rankings."""

import csv
from collections import Counter, defaultdict

from build_roster_inputs import write_rows
from build_snapshot import SOURCE
from evaluate_daily import read_rows
from rate_teams import DEFAULT_CUTOFF, ROOT, fit, read_games, write_ratings

STAT_FIELDS = ("points", "field_goals_attempted", "free_throws_attempted",
               "assists", "rebounds", "turnovers", "steals", "blocks")


def rotation_stats(schedule):
    eligible = {
        (game["game_id"], game[f"{side}_team_id"])
        for game in schedule if game["box_score_status"] == "ok"
        and game["game_date_et"] <= DEFAULT_CUTOFF.isoformat()
        for side in ("home", "away")
    }
    stats = defaultdict(Counter)
    names = {}
    covered = defaultdict(set)
    seen = set()
    with (SOURCE / "player_box_2027.csv").open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            game, team, player = row["game_id"], row["team_id"], row["athlete_id"]
            if (game, team) not in eligible or not player:
                continue
            minutes = float(row["minutes"] or 0.0)
            if minutes <= 0:
                continue
            key = game, team, player
            if key in seen:
                raise ValueError(f"Duplicate player box score: {key}")
            seen.add(key)
            total = stats[team, player]
            total["minutes"] += minutes
            total["games"] += 1
            total.update({field: int(row[field] or 0) for field in STAT_FIELDS})
            names[team, player] = row["athlete_display_name"]
            covered[team].add(game)
    return stats, names, covered


def main():
    output = ROOT / "results"
    schedule_path = ROOT / "data/games_through_2026-12-23.csv"
    teams = read_rows(ROOT / "data/teams_2026-27.csv")
    indices = {team["team_id"]: i for i, team in enumerate(teams)}
    games = read_games(schedule_path, indices, DEFAULT_CUTOFF)
    baseline = fit(games, len(teams), DEFAULT_CUTOFF, None, fixed_home_advantage=0.0)
    baseline_path = output / "team_ratings_no_venue_fit.csv"
    write_ratings(baseline_path, teams, games, baseline, DEFAULT_CUTOFF)

    priors = {row["team_id"]: row for row in read_rows(output / "team_roster_priors_2026-27.csv")}
    player_priors = {
        row["athlete_id"]: row["net_points_per_100_on_court"]
        for row in read_rows(output / "player_contributions_2025-26.csv")
    }
    stats, names, covered = rotation_stats(read_rows(schedule_path))
    by_team = defaultdict(list)
    for (team, player), totals in stats.items():
        by_team[team].append((player, totals))

    summary = []
    details = []
    for rating in read_rows(baseline_path):
        team = rating["team_id"]
        roster = priors[team]
        rotation = sorted(by_team[team], key=lambda row: (-row[1]["minutes"], row[0]))
        total_minutes = sum(totals["minutes"] for _, totals in rotation)
        leaders = rotation[:3]
        summary.append({
            **rating, "games_with_player_boxes": len(covered[team]),
            "top_three_by_minutes": " | ".join(names[team, player] for player, _ in leaders),
            "top_three_minute_share": f"{sum(totals['minutes'] for _, totals in leaders) / total_minutes:.4f}",
            "prior_season_minute_share_returned": roster["returning_minute_share"],
            "opening_rotation_net_prior": (
                f"{float(roster['player_off_prior']) - float(roster['player_def_prior']):.4f}"
            ),
            "opening_rotation_share_with_player_prior": roster["opening_rotation_share_with_prior_player_value"],
        })
        for rank, (player, totals) in enumerate(leaders, start=1):
            count = totals["games"]
            attempts = totals["field_goals_attempted"] + 0.475 * totals["free_throws_attempted"]
            details.append({
                "team_id": team, "team": rating["team"], "team_rank": rating["rank"],
                "minute_rank": rank, "athlete_id": player, "player": names[team, player],
                "games": count, "minutes": f"{totals['minutes']:.1f}",
                "minutes_per_game": f"{totals['minutes'] / count:.2f}",
                **{f"{field}_per_game": f"{totals[field] / count:.2f}"
                   for field in ("points", "rebounds", "assists", "turnovers", "steals", "blocks")},
                "true_shooting_pct": f"{100 * totals['points'] / (2 * attempts):.2f}" if attempts else "",
                "prior_net_points_per_100_on_court": player_priors.get(player, ""),
                "through": DEFAULT_CUTOFF,
            })

    write_rows(output / "team_ratings_player_support.csv", summary)
    write_rows(output / "team_player_support_details.csv", details)
    print(f"{len(summary)} team rankings, {len(details)} rotation-leader records")


if __name__ == "__main__":
    main()
