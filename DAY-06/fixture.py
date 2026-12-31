#!/usr/bin/env python3
"""Fixture: build a tournament timetable that breaks none of your rules."""

import argparse
import csv
import itertools
import json
import re
import sys
from collections import Counter, namedtuple
from dataclasses import dataclass

FOUND, IMPOSSIBLE, GAVE_UP = "found", "impossible", "gave up"
DEFAULT_LIMIT = 20_000  # placements to try before giving up

Match = namedtuple("Match", "group home away")
Slot = namedtuple("Slot", "day time minutes")  # minutes = minutes after midnight
Result = namedtuple("Result", "status timetable steps")


class FixtureError(Exception):
    """A problem with the tournament file, explained in plain words."""


@dataclass(frozen=True)
class Tournament:
    title: str
    matches: tuple
    slots: tuple
    courts: int
    match_minutes: int
    rest_minutes: int
    max_per_day: int
    unavailable: frozenset  # pairs of (team, slot number)

    @property
    def teams(self):
        return sorted({team for m in self.matches for team in (m.home, m.away)})

    def too_close(self, a, b):
        """Could one team not play in both of these slots?"""
        a, b = self.slots[a], self.slots[b]
        gap = abs(a.minutes - b.minutes)
        return a.day == b.day and gap < self.match_minutes + self.rest_minutes


# ---------- Reading the tournament file ----------

def need(condition, message):
    if not condition:
        raise FixtureError(message)


def whole_number(data, key, default, smallest):
    value = data.get(key, default)
    need(type(value) is int and value >= smallest,
         f'"{key}" must be a whole number, {smallest} or more')
    return value


def read_time(text):
    need(isinstance(text, str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", text),
         f'{text!r} is not a time. Use the 24-hour form, like "09:30"')
    return int(text[:2]) * 60 + int(text[3:])


def is_names(value):
    return isinstance(value, list) and all(isinstance(v, str) and v.strip() for v in value)


def parse(data):
    """Turn the contents of a tournament file into a Tournament."""
    need(isinstance(data, dict), "The file must hold one JSON object: { ... }")
    known = {"title", "courts", "match_minutes", "rest_minutes", "max_per_day",
             "days", "groups", "unavailable"}
    for key in data:
        need(key in known, f'Unknown setting "{key}". Known settings: {", ".join(sorted(known))}')

    match_minutes = whole_number(data, "match_minutes", 60, 1)

    days = data.get("days")
    need(isinstance(days, dict) and days, '"days" must list at least one day and its start times')
    slots = []
    for day, times in days.items():
        need(isinstance(times, list) and times, f'"{day}" needs a list of start times')
        starts = sorted((read_time(t), t) for t in times)
        for (first, a), (second, b) in itertools.pairwise(starts):
            need(second - first >= match_minutes,
                 f"{day}: the {a} match is still being played at {b}")
        slots += [Slot(day, text, minutes) for minutes, text in starts]

    groups = data.get("groups")
    need(isinstance(groups, dict) and groups, '"groups" must list at least one group of teams')
    seen, matches = set(), []
    for group, teams in groups.items():
        need(is_names(teams) and len(teams) >= 2, f'"{group}" needs at least two team names')
        for team in teams:
            need(team not in seen, f'"{team}" is listed twice')
            seen.add(team)
        matches += [Match(group, a, b) for a, b in itertools.combinations(teams, 2)]

    blocked = set()
    unavailable = data.get("unavailable", {})
    need(isinstance(unavailable, dict), '"unavailable" must map team names to lists of times')
    for team, entries in unavailable.items():
        need(team in seen, f'"unavailable" names "{team}", which is not in any group')
        need(is_names(entries), f'"unavailable" for "{team}" must be a list of days or times')
        for entry in entries:
            hits = {(team, i) for i, s in enumerate(slots) if entry in (s.day, f"{s.day} {s.time}")}
            need(hits, f'"unavailable" for "{team}": no slot matches "{entry}"')
            blocked |= hits

    return Tournament(
        title=str(data.get("title", "Tournament")),
        matches=tuple(matches),
        slots=tuple(slots),
        courts=whole_number(data, "courts", 1, 1),
        match_minutes=match_minutes,
        rest_minutes=whole_number(data, "rest_minutes", 0, 0),
        max_per_day=whole_number(data, "max_per_day", len(slots), 1),
        unavailable=frozenset(blocked),
    )


def load(path):
    try:
        with open(path, encoding="utf-8") as file:
            return parse(json.load(file))
    except json.JSONDecodeError as error:
        raise FixtureError(f"{path} is not valid JSON: line {error.lineno}, {error.msg}") from None
    except UnicodeDecodeError:
        raise FixtureError(f"{path} is not a text file") from None
    except OSError as error:
        raise FixtureError(f"Cannot read {path}: {error.strerror}") from None


# ---------- The solver ----------

class Search:
    """Places matches one at a time, and undoes a choice when it leads nowhere.

    Courts are all alike, so the search only chooses times. Swapping two matches
    between courts would give the same timetable again, and only waste time.
    """

    def __init__(self, tournament, look_ahead=True, hardest_first=True, limit=DEFAULT_LIMIT):
        self.t = tournament
        self.look_ahead = look_ahead
        self.hardest_first = hardest_first
        self.limit = limit
        self.steps = 0
        self.placed = {}  # match number -> slot number
        self.plays = {team: [] for team in tournament.teams}  # team -> its slot numbers
        self.used = Counter()  # slot number -> courts in use
        self.options = {
            m: [s for s in range(len(tournament.slots))
                if not {(match.home, s), (match.away, s)} & tournament.unavailable]
            for m, match in enumerate(tournament.matches)
        }

    def fits(self, m, s):
        """Can match m go in slot s, given everything placed so far?"""
        if self.used[s] >= self.t.courts:
            return False
        day = self.t.slots[s].day
        for team in self.t.matches[m][1:]:
            if any(self.t.too_close(s, other) for other in self.plays[team]):
                return False
            if sum(self.t.slots[other].day == day for other in self.plays[team]) >= self.t.max_per_day:
                return False
        return True

    def place(self, m, s):
        self.placed[m] = s
        self.used[s] += 1
        for team in self.t.matches[m][1:]:
            self.plays[team].append(s)

    def undo(self, m):
        s = self.placed.pop(m)
        self.used[s] -= 1
        for team in self.t.matches[m][1:]:
            self.plays[team].pop()

    def solutions(self):
        """Yield every timetable, one at a time."""
        waiting = [m for m in self.options if m not in self.placed]
        if not waiting:
            yield dict(self.placed)
            return
        if self.hardest_first:
            m = min(waiting, key=lambda n: len(self.options[n]))
        else:
            m = waiting[0]
        for s in self.options[m]:
            if self.steps >= self.limit:
                return
            self.steps += 1
            if not self.fits(m, s):
                continue
            self.place(m, s)
            before = self.options
            if self.look_ahead:
                self.options = {n: [o for o in before[n] if self.fits(n, o)]
                                for n in waiting if n != m}
            if all(self.options[n] for n in waiting if n != m):
                yield from self.solutions()
            self.options = before
            self.undo(m)


def solve(tournament, **settings):
    search = Search(tournament, **settings)
    if not all(search.options.values()):
        return Result(IMPOSSIBLE, None, 0)
    timetable = next(search.solutions(), None)
    if timetable is not None:
        return Result(FOUND, timetable, search.steps)
    # Only a finished search proves anything. Running out of steps does not.
    return Result(GAVE_UP if search.steps >= search.limit else IMPOSSIBLE, None, search.steps)


# ---------- Checking and explaining ----------

def broken_rules(t, timetable):
    """Check a timetable from scratch, without using any of the solver's code."""
    problems = []
    if set(timetable) != set(range(len(t.matches))):
        problems.append("Some matches are missing")
    for s, count in Counter(timetable.values()).items():
        if count > t.courts:
            problems.append(f"{t.slots[s].day} {t.slots[s].time}: {count} matches on {t.courts} courts")
    for team in t.teams:
        plays = sorted((t.slots[s].day, t.slots[s].minutes, s)
                       for m, s in timetable.items() if team in t.matches[m][1:])
        for day, _, s in plays:
            if (team, s) in t.unavailable:
                problems.append(f"{team} is not available on {day} at {t.slots[s].time}")
        for (day, start, _), (next_day, next_start, _) in itertools.pairwise(plays):
            if day == next_day and next_start < start + t.match_minutes + t.rest_minutes:
                problems.append(f"{team} gets too little rest on {day}")
        for day, count in Counter(day for day, _, _ in plays).items():
            if count > t.max_per_day:
                problems.append(f"{team} plays {count} matches on {day}")
    return problems


def quick_reasons(t):
    """Find simple proofs that no timetable exists, by counting."""
    reasons = []
    places = len(t.slots) * t.courts
    if len(t.matches) > places:
        reasons.append(f"There are {len(t.matches)} matches but only {places} places "
                       f"({len(t.slots)} times x {t.courts} courts).")
    for team in t.teams:
        wanted = sum(team in m[1:] for m in t.matches)
        possible, last, today = 0, None, Counter()
        for s, slot in enumerate(t.slots):  # taking the earliest free slot fits the most in
            if (team, s) in t.unavailable or today[slot.day] >= t.max_per_day:
                continue
            if last is None or not t.too_close(last, s):
                possible, last = possible + 1, s
                today[slot.day] += 1
        if wanted > possible:
            reasons.append(f"{team} has {wanted} matches but can play at most {possible}.")
    return reasons


def single_changes(t):
    """Yield every way to loosen exactly one rule."""
    def changed(**new):
        return Tournament(**{**t.__dict__, **new})

    yield "add one court", changed(courts=t.courts + 1)
    if t.rest_minutes:
        yield f"drop the {t.rest_minutes}-minute rest", changed(rest_minutes=0)
    if t.max_per_day < len(t.slots):
        yield (f"raise the daily limit from {t.max_per_day} to {t.max_per_day + 1} per team",
               changed(max_per_day=t.max_per_day + 1))
    for team in sorted({team for team, _ in t.unavailable}):
        yield (f"ask {team} to be available at every time",
               changed(unavailable=frozenset(u for u in t.unavailable if u[0] != team)))


def fixes(t, limit=DEFAULT_LIMIT):
    return [text for text, looser in single_changes(t)
            if not quick_reasons(looser) and solve(looser, limit=limit).status == FOUND]


# ---------- Showing the answer ----------

def rows(t, timetable):
    """The timetable in order of time, with a court number for each match."""
    used = Counter()
    for m, s in sorted(timetable.items(), key=lambda item: (item[1], item[0])):
        used[s] += 1
        yield t.slots[s].day, t.slots[s].time, used[s], t.matches[m]


def as_text(t, timetable):
    lines, current = [], None
    for day, time, court, match in rows(t, timetable):
        if day != current:
            lines += ["", day]
            current = day
        lines.append(f"  {time}  Court {court}  {match.home} v {match.away}  ({match.group})")
    return "\n".join(lines[1:])


def save_csv(path, t, timetable):
    try:
        # utf-8-sig lets Excel show Bangla and other non-English names correctly
        with open(path, "w", newline="", encoding="utf-8-sig") as file:
            writer = csv.writer(file)
            writer.writerow(["Day", "Time", "Court", "Group", "Team 1", "Team 2"])
            writer.writerows([d, time, c, *match] for d, time, c, match in rows(t, timetable))
    except OSError as error:
        raise FixtureError(f"Cannot write {path}: {error.strerror}") from None


def compare(t, limit):
    print(f"\n{'Method':<34}{'Placements tried':>18}  Result")
    for name, look_ahead, hardest_first in [
        ("Backtracking only", False, False),
        ("+ looking ahead", True, False),
        ("+ hardest match first", True, True),
    ]:
        result = solve(t, look_ahead=look_ahead, hardest_first=hardest_first, limit=limit)
        print(f"{name:<34}{result.steps:>18,}  {result.status}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", help="the tournament, as a JSON file")
    parser.add_argument("--csv", metavar="PATH", help="also save the timetable as a spreadsheet")
    parser.add_argument("--compare", action="store_true", help="show how much work each idea saves")
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT,
                        help="placements to try before giving up (default: %(default)s)")
    args = parser.parse_args(argv)
    if args.limit < 1:
        parser.error("--limit must be 1 or more")
    try:
        t = load(args.file)
        print(f"{t.title}: {len(t.matches)} matches, {len(t.slots)} times, {t.courts} court(s)\n")
        reasons = quick_reasons(t)
        result = Result(IMPOSSIBLE, None, 0) if reasons else solve(t, limit=args.limit)
        if result.status == FOUND:
            problems = broken_rules(t, result.timetable)
            need(not problems, "Bug in the solver: " + "; ".join(problems))
            print(as_text(t, result.timetable))
            print(f"\nEvery rule is kept. Placements tried: {result.steps:,}")
            if args.csv:
                save_csv(args.csv, t, result.timetable)
                print(f"Saved {args.csv}")
        elif result.status == IMPOSSIBLE:
            print("No timetable can keep every rule.")
            print("\n".join(f"  {reason}" for reason in reasons)
                  or f"  The search ruled out every option after {result.steps:,} placements.")
            found = fixes(t, args.limit)
            print("\nAny one of these changes would fix it:" if found
                  else "\nI found no single change that fixes it.")
            for text in found:
                print(f"  - {text}")
        else:
            print(f"Gave up after {result.steps:,} placements. A timetable may still exist.")
            print("Try a larger --limit, or loosen a rule.")
        if args.compare:
            compare(t, args.limit)
        return {FOUND: 0, IMPOSSIBLE: 1, GAVE_UP: 3}[result.status]
    except FixtureError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
