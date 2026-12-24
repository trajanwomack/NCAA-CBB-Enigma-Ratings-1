"""Stage 2026–27 roster inputs and verify an Illinois preseason pilot."""

import csv
import re
import unicodedata
from collections import Counter, defaultdict
from html import unescape

from build_snapshot import SOURCE
from evaluate_daily import read_rows
from rate_teams import ROOT

CUTOFF = "2026-10-31"
ROSTER_DATE = "2026-12-23"
ILLINOIS = "356"
OFFICIAL = "https://fightingillini.com"
EXHIBITIONS = {
    "2026-10-17": "/sports/mens-basketball/stats/2026-27/cincinnati-exh-/boxscore/29429",
    "2026-10-23": "/sports/mens-basketball/stats/2026-27/baylor-exh-/boxscore/29430",
    "2026-10-28": "/sports/mens-basketball/stats/2026-27/uic-exh-/boxscore/29431",
}
RECAP = (
    "/news/2026/10/17/mens-basketball-illini-earn-105-96-exhibition-win-at-cincinnati"
)
ROSTER_PLAYER = re.compile(
    r'<a\b[^>]*href="(/sports/mens-basketball/roster/[^"]+)"[^>]*>(.*?)</a>', re.S
)


def normalized(name):
    plain = unicodedata.normalize("NFKD", name.casefold())
    return "".join(char for char in plain if char.isascii() and char.isalpha())


def verify_illinois():
    evidence = {}
    for day, path in EXHIBITIONS.items():
        page = (SOURCE / f"illinois_{day}_exhibition.html").read_text(encoding="utf-8")
        for _, rendered_name in ROSTER_PLAYER.findall(page):
            name = unescape(re.sub(r"<[^>]+>", "", rendered_name)).strip()
            if ", " not in name:
                continue
            last, first = name.split(", ", 1)
            full_name = f"{first} {last}"
            evidence.setdefault(normalized(full_name), (full_name, day, OFFICIAL + path))

    # The dated recap specifically identifies Mirkovic as absent from the exhibition.
    recap = (SOURCE / "illinois_2026-10-17_exhibition_recap.html").read_text(encoding="utf-8")
    if not re.search(r'Despite missing preseason All-American.{0,350}>David Mirkovic</a>', recap):
        raise ValueError("The Illinois recap no longer verifies Mirkovic")
    evidence[normalized("David Mirkovic")] = ("David Mirkovic", "2026-10-17", OFFICIAL + RECAP)
    return evidence


def prior_minutes(athlete_ids):
    minutes = defaultdict(Counter)
    games = Counter()
    seen = set()
    with (SOURCE / "player_box_2026.csv").open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            player = row["athlete_id"]
            if player not in athlete_ids or row["season"] != "2026" or row["game_date"] > CUTOFF:
                continue
            played = float(row["minutes"] or 0.0)
            if played <= 0:
                continue
            key = player, row["game_id"]
            if key in seen:
                raise ValueError(f"Duplicate prior-season participation: {key}")
            seen.add(key)
            games[player] += 1
            minutes[player][row["team_id"]] += played
    return minutes, games


def build_rows(rosters, teams, evidence):
    minutes, games = prior_minutes({row["athlete_id"] for row in rosters})
    unmatched_evidence = evidence.copy()
    result = []
    for row in rosters:
        player, team = row["athlete_id"], row["team_id"]
        proof = unmatched_evidence.pop(normalized(row["full_name"]), None) if team == ILLINOIS else None
        history = minutes[player]
        relation = "returning" if team in history else "different_team" if history else "no_prior_minutes"
        result.append({
            "team_id": team, "team": teams[team], "athlete_id": player, "player": row["full_name"],
            "preseason_cutoff": CUTOFF,
            "roster_evidence": "confirmed_before_cutoff" if proof else "post_cutoff_archive_only",
            "preseason_evidence_date": proof[1] if proof else "",
            "preseason_evidence_url": proof[2] if proof else "",
            "archive_date": ROSTER_DATE, "prior_team_ids": "|".join(sorted(history)),
            "prior_games_played": games[player], "prior_minutes": sum(history.values()),
            "prior_minutes_same_team": history[team], "prior_team_relationship": relation,
        })
    for player, evidence_date, url in unmatched_evidence.values():
        result.append({
            "team_id": ILLINOIS, "team": teams[ILLINOIS], "athlete_id": "", "player": player,
            "preseason_cutoff": CUTOFF, "roster_evidence": "confirmed_before_cutoff",
            "preseason_evidence_date": evidence_date, "preseason_evidence_url": url,
            "archive_date": "", "prior_team_ids": "", "prior_games_played": "",
            "prior_minutes": "", "prior_minutes_same_team": "", "prior_team_relationship": "unlinked",
        })
    return sorted(result, key=lambda row: (row["team"], row["player"]))


def write_rows(path, rows):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    teams = {
        row["team_id"]: row["team"] for row in read_rows(ROOT / "data/teams_2026-27.csv")
    }
    rosters = [
        row for row in read_rows(SOURCE / "rosters_2027.csv") if row["team_id"] in teams
    ]
    if len({row["athlete_id"] for row in rosters}) != len(rosters):
        raise ValueError("Expected one current D-I roster assignment per ESPN athlete ID")

    rows = build_rows(rosters, teams, verify_illinois())
    pilot = [row for row in rows if row["roster_evidence"] == "confirmed_before_cutoff"]
    write_rows(ROOT / "data/roster_candidates_2026-27.csv", rows)
    write_rows(ROOT / "data/illinois_preseason_roster_pilot_2026-27.csv", pilot)
    print(f"{len(rosters):,} archive players across {len({r['team_id'] for r in rows})} teams")
    print(f"{len(pilot)} preseason-verified Illinois players; "
          f"{sum(bool(row['athlete_id']) for row in pilot)} linked ESPN IDs")
    print(Counter(row["prior_team_relationship"] for row in pilot))


if __name__ == "__main__":
    main()
