"""Build dated men's Division I roster evidence and team coverage for 2026–27."""

import argparse
import csv
import re
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

from build_roster_inputs import CUTOFF, normalized, prior_minutes, write_rows
from build_snapshot import SOURCE
from evaluate_daily import read_rows
from rate_teams import ROOT

SEASON = "2027"
OPENING_WINDOW_DAYS = 7
PILOT_PATH = ROOT / "data/illinois_preseason_roster_pilot_2026-27.csv"
EVIDENCE_PATH = ROOT / "data/roster_evidence_2026-27.csv"
COVERAGE_PATH = ROOT / "data/roster_evidence_coverage_2026-27.csv"
OFFICIAL_PATH = ROOT / "data/official_preseason_evidence_2026-27.csv"


def opening_games(teams, season=SEASON):
    schedule = {}
    openers = {}
    for row in read_rows(SOURCE / f"mbb_schedule_{season}.csv"):
        if row["season_type"] != "2" or row["status_type_name"] != "STATUS_FINAL":
            continue
        day = date.fromisoformat(row["game_date"])
        if day >= date(int(season) - 1, 12, 1):
            continue
        participants = {row["home_id"], row["away_id"]} & teams.keys()
        if not participants:
            continue
        schedule[row["game_id"]] = day, participants
        for team in participants:
            openers[team] = min(day, openers.get(team, day))
    return schedule, openers


def opening_player_records(teams, season=SEASON):
    schedule, openers = opening_games(teams, season)
    records = []
    entries = []
    numbered = defaultdict(set)
    with (SOURCE / f"player_box_{season}.csv").open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            game_id, team, athlete = row["game_id"], row["team_id"], row["athlete_id"]
            if game_id not in schedule or not athlete:
                continue
            day, participants = schedule[game_id]
            if team not in participants or (day - openers[team]).days >= OPENING_WINDOW_DAYS:
                continue
            name = row["athlete_display_name"]
            identity = game_id, team, normalized(name)
            has_jersey = bool(row["athlete_jersey"].strip())
            if has_jersey:
                numbered[identity].add(athlete)
            entries.append((identity, day, athlete, name, has_jersey, float(row["minutes"] or 0)))

    for identity, day, athlete, name, has_jersey, minutes in entries:
        game_id, team, _ = identity
        if not has_jersey and minutes == 0 and numbered[identity] - {athlete}:
            # In the same box, a same-name jersey-less DNP shadowed a numbered row.
            continue
        records.append((day, game_id, team, athlete, name, minutes))
    return records, openers


def opening_boxes(teams):
    records, openers = opening_player_records(teams)
    observed = {}
    for day, game_id, team, athlete, name, _ in records:
        key = team, athlete
        occurrence = day, game_id
        current = observed.get(key)
        if current is None or occurrence < current[:2]:
            observed[key] = day, game_id, name
    return observed, openers


def player_alias(name):
    return normalized(re.sub(r"\s+(?:Jr\.?|Sr\.?|II|III|IV)$", "", name, flags=re.IGNORECASE))


def preseason_proof(staged, observed, official_path):
    aliases = defaultdict(set)
    for row in staged:
        if row["athlete_id"]:
            aliases[row["team_id"], player_alias(row["player"])].add(row["athlete_id"])
    for (team, athlete), (_, _, name) in observed.items():
        aliases[team, player_alias(name)].add(athlete)

    verified = {}
    for row in read_rows(PILOT_PATH):
        team, name = row["team_id"], player_alias(row["player"])
        matches = aliases[team, name]
        athlete = row["athlete_id"] or (next(iter(matches)) if len(matches) == 1 else f"unlinked:{name}")
        verified[team, athlete] = (
            row["preseason_evidence_date"], row["preseason_evidence_url"],
            "official_illinois_pilot", row["player"],
        )

    if official_path is None:
        return verified

    for row in read_rows(official_path):
        team, player, day = row["team_id"], row["player"], row["evidence_date"]
        name = player_alias(player)
        matches = aliases[team, name]
        if not ("2026-10-01" <= day <= CUTOFF):
            continue
        if len(matches) == 1:
            athlete = next(iter(matches))
        elif (
            row["evidence_type"] == "official_october_exhibition_box"
            and name and not re.search(r"\bcoach\b", player, flags=re.IGNORECASE)
        ):
            athlete = f"unlinked:{name}"
        else:
            continue
        key = team, athlete
        proof = day, row["evidence_url"], row["evidence_type"], player
        if key not in verified or day < verified[key][0]:
            verified[key] = proof
    return verified


def compile_rows(teams, observed, verified):
    keys = observed.keys() | verified.keys()
    history, appearances = prior_minutes({athlete for _, athlete in keys if not athlete.startswith("unlinked:")})
    output = []
    for key in keys:
        team, athlete = key
        box = observed.get(key)
        proof = verified.get(key)
        if proof:
            day, link, kind, player = proof
        else:
            game_day, game_id, player = box
            day = game_day.isoformat()
            link = f"https://www.espn.com/mens-college-basketball/boxscore/_/gameId/{game_id}"
            kind = "opening_week_box_score"

        if box:
            player = box[2]
        linked = not athlete.startswith("unlinked:")
        prior = history[athlete]
        prior_team = (
            "unlinked" if not linked else "returning" if team in prior
            else "different_team" if prior else "no_prior_minutes"
        )
        output.append({
            "team_id": team,
            "team": teams[team],
            "athlete_id": athlete if linked else "",
            "player": player,
            "verified_preseason": "true" if proof else "false",
            "first_evidence_date": day,
            "first_usable_date": (date.fromisoformat(day) + timedelta(days=1)).isoformat(),
            "evidence_type": kind,
            "evidence_url": link,
            "first_opening_week_box_date": box[0].isoformat() if box else "",
            "prior_team_ids": "|".join(sorted(prior)),
            "prior_games_played": appearances[athlete] if linked else "",
            "prior_minutes": sum(prior.values()) if linked else "",
            "prior_minutes_same_team": prior[team] if linked else "",
            "prior_team_relationship": prior_team,
        })
    return sorted(output, key=lambda row: (row["team"], row["player"], row["athlete_id"]))


def summarize(teams, openers, rows):
    preseason = Counter(row["team_id"] for row in rows if row["verified_preseason"] == "true")
    opening_week = Counter(row["team_id"] for row in rows if row["first_opening_week_box_date"])
    opening_game = Counter(
        row["team_id"] for row in rows
        if row["first_opening_week_box_date"] == openers[row["team_id"]].isoformat()
    )
    coverage = []
    for team, name in sorted(teams.items(), key=lambda item: item[1]):
        day = openers[team]
        coverage.append({
            "team_id": team,
            "team": name,
            "season_opener": day.isoformat(),
            "preseason_verified_players": preseason[team],
            "opener_box_players": opening_game[team],
            "opening_week_box_players": opening_week[team],
            "opening_week_complete_by": (day + timedelta(days=OPENING_WINDOW_DAYS)).isoformat(),
        })
    return coverage


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--official-evidence", type=Path, default=OFFICIAL_PATH,
        help="Dated official school evidence CSV",
    )
    args = parser.parse_args()
    teams = {row["team_id"]: row["team"] for row in read_rows(ROOT / "data/teams_2026-27.csv")}
    staged = read_rows(ROOT / "data/roster_candidates_2026-27.csv")
    observed, openers = opening_boxes(teams)
    if openers.keys() != teams.keys():
        raise ValueError("Missing opening game for one or more modeled teams")
    verified = preseason_proof(staged, observed, args.official_evidence)
    rows = compile_rows(teams, observed, verified)
    coverage = summarize(teams, openers, rows)
    write_rows(EVIDENCE_PATH, rows)
    write_rows(COVERAGE_PATH, coverage)
    print(f"{len(coverage)} teams; {len(observed):,} opening-week player-team records")
    print(f"{len(verified):,} preseason-confirmed player-team records across "
          f"{sum(row['preseason_verified_players'] > 0 for row in coverage)} teams")
    print(f"Wrote {EVIDENCE_PATH} and {COVERAGE_PATH}")


if __name__ == "__main__":
    main()
