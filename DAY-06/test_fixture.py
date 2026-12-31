"""Tests for Fixture. Run with: python3 -m unittest -v"""

import contextlib
import csv
import io
import itertools
import json
import os
import random
import tempfile
import unittest

import fixture
from fixture import FOUND, GAVE_UP, IMPOSSIBLE, FixtureError, broken_rules, parse, solve

HERE = os.path.dirname(os.path.abspath(__file__))
METHODS = [dict(look_ahead=a, hardest_first=b) for a in (False, True) for b in (False, True)]


def example(name):
    return os.path.join(HERE, "examples", name)


def cup(**changes):
    """Three teams, one court, one day with three times."""
    return {"days": {"Mon": ["10:00", "11:00", "12:00"]}, "groups": {"G": ["A", "B", "C"]}, **changes}


def random_cup(rng):
    teams = rng.sample("ABCDEF", rng.randint(3, 4))
    groups = {"G": teams} if len(teams) == 3 or rng.random() < 0.5 else {"G": teams[:2], "H": teams[2:]}
    size = rng.randint(2, 3) if len(teams) == 4 else rng.randint(1, 3)
    days = {day: rng.sample(["09:00", "10:00", "11:00", "13:00"], size)
            for day in ("Mon", "Tue")[:rng.randint(1, 2)]}
    away = {team: [rng.choice([d, f"{d} {rng.choice(days[d])}"])]
            for team in teams if rng.random() < 0.3 for d in [rng.choice(list(days))]}
    return parse({"days": days, "groups": groups, "unavailable": away,
                  "courts": rng.randint(1, 2), "rest_minutes": rng.choice([0, 30, 60, 90]),
                  "max_per_day": rng.randint(1, 3)})


def every_timetable(t):
    """Try all possible timetables, good and bad, and keep the good ones."""
    for choice in itertools.product(range(len(t.slots)), repeat=len(t.matches)):
        if not broken_rules(t, dict(enumerate(choice))):
            yield choice


def run(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = fixture.main(list(args))
    return code, out.getvalue(), err.getvalue()


class SolverTests(unittest.TestCase):
    def test_agrees_with_trying_every_timetable(self):
        """The most important test: nothing missed, nothing broken, nothing repeated."""
        rng = random.Random(6)
        possible = impossible = 0
        for _ in range(120):
            t = random_cup(rng)
            expected = sorted(every_timetable(t))
            for method in METHODS:
                search = fixture.Search(t, limit=10**9, **method)
                found = [tuple(s[m] for m in range(len(t.matches))) for s in search.solutions()]
                self.assertEqual(sorted(found), expected)
                self.assertEqual(solve(t, limit=10**9, **method).status,
                                 FOUND if expected else IMPOSSIBLE)
            if fixture.quick_reasons(t):
                self.assertEqual(expected, [], "a quick reason was wrong")
            possible, impossible = possible + bool(expected), impossible + (not expected)
        self.assertGreater(possible, 20)
        self.assertGreater(impossible, 20)

    def test_giving_up_is_not_the_same_as_impossible(self):
        league = fixture.load(example("league.json"))
        self.assertEqual(solve(league, limit=50).status, GAVE_UP)
        self.assertEqual(solve(league).status, FOUND)

    def test_looking_ahead_and_hardest_first_save_work(self):
        league = fixture.load(example("league.json"))
        self.assertEqual(solve(league, look_ahead=False, hardest_first=False, limit=5000).status, GAVE_UP)
        self.assertLess(solve(league, limit=5000).steps, 1000)

    def test_a_team_that_is_never_available(self):
        t = parse(cup(unavailable={"C": ["Mon"]}))
        for method in METHODS:
            self.assertEqual(solve(t, limit=1, **method), (IMPOSSIBLE, None, 0))


class RuleTests(unittest.TestCase):
    """broken_rules judges the solver, so each rule is checked by hand here."""

    def problems(self, timetable, **changes):
        return broken_rules(parse(cup(**changes)), timetable)

    def test_good_timetable(self):
        self.assertEqual(self.problems({0: 0, 1: 1, 2: 2}), [])

    def test_missing_match(self):
        self.assertIn("missing", self.problems({0: 0, 1: 1})[0])

    def test_too_few_courts(self):
        self.assertIn("Mon 10:00: 2 matches on 1 courts", self.problems({0: 0, 1: 0, 2: 2}))

    def test_two_matches_at_once(self):
        self.assertIn("A gets too little rest on Mon", self.problems({0: 0, 1: 0, 2: 2}, courts=2))

    def test_rest_is_exact(self):
        times = {"Mon": ["10:00", "11:30", "13:00"]}
        self.assertEqual(self.problems({0: 0, 1: 1, 2: 2}, days=times, rest_minutes=30), [])
        self.assertTrue(self.problems({0: 0, 1: 1, 2: 2}, days=times, rest_minutes=31))

    def test_rest_does_not_cross_days(self):
        days = {"Mon": ["10:00"], "Tue": ["10:00"], "Wed": ["10:00"]}
        self.assertEqual(self.problems({0: 0, 1: 1, 2: 2}, days=days, rest_minutes=600), [])

    def test_daily_limit(self):
        self.assertIn("A plays 2 matches on Mon", self.problems({0: 0, 1: 1, 2: 2}, max_per_day=1))

    def test_unavailable(self):
        self.assertEqual(self.problems({0: 0, 1: 1, 2: 2}, unavailable={"C": ["Mon 10:00"]}), [])
        self.assertEqual(self.problems({0: 0, 1: 1, 2: 2}, unavailable={"A": ["Mon 10:00"]}),
                         ["A is not available on Mon at 10:00"])


class ExplainTests(unittest.TestCase):
    def test_too_many_matches(self):
        t = parse(cup(days={"Mon": ["10:00", "11:00"]}))
        self.assertIn("There are 3 matches but only 2 places (2 times x 1 courts).", fixture.quick_reasons(t))

    def test_team_without_enough_time(self):
        t = parse(cup(unavailable={"B": ["Mon 11:00", "Mon 12:00"]}))
        self.assertEqual(fixture.quick_reasons(t), ["B has 2 matches but can play at most 1."])

    def test_daily_limit_leaves_too_few_matches(self):
        self.assertIn("A has 2 matches but can play at most 1.",
                      fixture.quick_reasons(parse(cup(max_per_day=1))))

    def test_suggested_changes_are_the_ones_that_work(self):
        t = fixture.load(example("impossible.json"))
        self.assertEqual(fixture.fixes(t), ["raise the daily limit from 2 to 3 per team",
                                            "ask Falcons to be available at every time"])

    def test_other_suggestions(self):
        four = {"G": ["A", "B"], "H": ["C", "D"]}
        self.assertEqual(fixture.fixes(parse(cup(groups=four, days={"Mon": ["10:00"]}))), ["add one court"])
        self.assertEqual(fixture.fixes(parse(cup(rest_minutes=30))), ["drop the 30-minute rest"])


class FileTests(unittest.TestCase):
    def test_every_pair_in_a_group_meets_once(self):
        t = parse(cup(groups={"G": ["A", "B", "C"], "H": ["D", "E"]}))
        self.assertEqual([m[1:] for m in t.matches], [("A", "B"), ("A", "C"), ("B", "C"), ("D", "E")])

    def test_times_are_sorted(self):
        t = parse(cup(days={"Mon": ["12:00", "09:00", "10:00"]}))
        self.assertEqual([s.time for s in t.slots], ["09:00", "10:00", "12:00"])

    def test_mistakes_are_explained(self):
        for change, message in [
            ({"cuorts": 2}, 'Unknown setting "cuorts"'),
            ({"courts": 0}, '"courts" must be a whole number, 1 or more'),
            ({"courts": True}, '"courts" must be'),
            ({"rest_minutes": -5}, '"rest_minutes" must be'),
            ({"days": {}}, '"days" must list'),
            ({"days": {"Mon": "10:00"}}, "needs a list"),
            ({"days": {"Mon": ["9:00"]}}, "is not a time"),
            ({"days": {"Mon": ["25:00"]}}, "is not a time"),
            ({"days": {"Mon": ["10:00", "10:30"]}}, "still being played at 10:30"),
            ({"groups": {"G": ["A"]}}, "at least two"),
            ({"groups": {"G": ["A", "B"], "H": ["A", "C"]}}, '"A" is listed twice'),
            ({"groups": {"G": ["A", 5]}}, "at least two team names"),
            ({"unavailable": {"Z": ["Mon"]}}, "not in any group"),
            ({"unavailable": {"A": "Mon"}}, "must be a list"),
            ({"unavailable": {"A": ["Mon 10:15"]}}, 'no slot matches "Mon 10:15"'),
        ]:
            with self.subTest(change=change), self.assertRaises(FixtureError) as caught:
                parse(cup(**change))
            self.assertIn(message, str(caught.exception))


class CommandTests(unittest.TestCase):
    def test_timetable_and_csv(self):
        data = cup(groups={"গ্রুপ": ["ঢাকা", "B", "C"]}, title="Test Cup")
        with tempfile.TemporaryDirectory() as folder:
            source, target = os.path.join(folder, "cup.json"), os.path.join(folder, "out.csv")
            with open(source, "w", encoding="utf-8") as file:
                json.dump(data, file)
            code, out, _ = run(source, "--csv", target)
            with open(target, encoding="utf-8-sig", newline="") as file:
                table = list(csv.reader(file))
        self.assertEqual(code, 0)
        self.assertIn("Test Cup: 3 matches", out)
        self.assertIn("10:00  Court 1  ঢাকা v B", out)
        self.assertEqual(table[:2], [["Day", "Time", "Court", "Group", "Team 1", "Team 2"],
                                     ["Mon", "10:00", "1", "গ্রুপ", "ঢাকা", "B"]])
        self.assertEqual(len(table), 4)

    def test_courts_are_numbered_within_each_time(self):
        t = fixture.load(example("campus-cup.json"))
        places = [row[:3] for row in fixture.rows(t, solve(t).timetable)]
        self.assertEqual(len(set(places)), 12)
        self.assertLessEqual({court for _, _, court in places}, {1, 2})

    def test_exit_codes(self):
        self.assertEqual(run(example("campus-cup.json"))[0], 0)
        self.assertEqual(run(example("impossible.json"))[0], 1)
        self.assertEqual(run("no-such-file.json")[0], 2)
        code, out, _ = run(example("league.json"), "--limit", "50")
        self.assertEqual(code, 3)
        self.assertIn("may still exist", out)

    def test_broken_json_gives_a_clear_error(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "bad.json")
            with open(path, "w", encoding="utf-8") as file:
                file.write('{"courts": 2,\n oops}')
            code, _, err = run(path)
        self.assertEqual(code, 2)
        self.assertIn("line 2", err)

    def test_compare_shows_all_three_methods(self):
        out = run(example("campus-cup.json"), "--compare")[1]
        for name in ("Backtracking only", "+ looking ahead", "+ hardest match first"):
            self.assertIn(name, out)


if __name__ == "__main__":
    unittest.main()
