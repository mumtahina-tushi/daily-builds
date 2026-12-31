# Day 06: Fixture, a tournament scheduler

A command-line tool that builds a tournament timetable from your teams, courts, times and rules.

The goal is to answer one question: **how can a program find an answer among a trillion possibilities without checking them all?**

## The concept: constraint solving

Take 2 groups of 4 teams, where each team plays the others in its group. That makes 12 matches. With 10 time slots, each match could go in any of 10 places, so there are 10¹² (a trillion) possible timetables. Checking a million per second would take over 11 days.

Three ideas avoid most of that work:

1. **Backtracking.** Place one match at a time. When nothing fits, undo the last choice and try another. One bad early choice rules out millions of timetables at once.
2. **Looking ahead.** After placing a match, cross off every slot that no longer works for the others. If a match has no slots left, go back immediately.
3. **Hardest first.** Always place the match with the fewest slots left.

Sudoku works the same way: pencil in the options, cross some off, and fill the tightest box first.

## Results

`examples/league.json` is a hard case: 8 teams, 28 matches and exactly 28 places to put them.

| Method | Placements tried |
| --- | --- |
| Backtracking only | 744,982 |
| + looking ahead | 46,304 |
| + hardest match first | 245 |

The full method did about 3,000 times less work than plain backtracking. To repeat this, run:

```bash
python3 fixture.py examples/league.json --compare --limit 2000000
```

**Hardest first is not always faster.** With 30 minutes of rest and 8 times a day, the same league took 9,632 placements with it and 975 without it. It is a good guess, not a guarantee. Computer scientists call this a **heuristic**.

## Features

- Keeps every rule: courts, rest between matches, matches per day, and times when a team is away
- Says when no timetable can exist, and which single change would fix it
- Keeps "impossible" separate from "I gave up"
- Checks every timetable again with separate code before showing it
- Saves a spreadsheet that opens in Excel or Google Sheets
- Explains mistakes in the tournament file in plain words

## Tech stack

Python 3.10 or newer. Nothing else to install.

## Usage

```bash
git clone https://github.com/mumtahina-tushi/daily-builds.git
cd daily-builds/DAY-06
python3 fixture.py examples/campus-cup.json
python3 fixture.py examples/campus-cup.json --csv timetable.csv
```

When the rules cannot all be kept, it says why:

```
$ python3 fixture.py examples/impossible.json
Campus Cup, two matches a day: 12 matches, 10 times, 2 court(s)

No timetable can keep every rule.
  Falcons has 3 matches but can play at most 2.

Any one of these changes would fix it:
  - raise the daily limit from 2 to 3 per team
  - ask Falcons to be available at every time
```

### Your own tournament

Copy `examples/campus-cup.json` and change it.

| Setting | Meaning | If left out |
| --- | --- | --- |
| `days` | Each day and its start times, in 24-hour form | Required |
| `groups` | Each group and its teams. Every pair in a group plays once. | Required |
| `courts` | Matches that can be played at the same time | 1 |
| `match_minutes` | Length of one match | 60 |
| `rest_minutes` | Shortest break for a team between matches | 0 |
| `max_per_day` | Most matches for one team in a day | No limit |
| `unavailable` | Days (`"Friday"`) or times (`"Friday 10:00"`) a team cannot play | None |
| `title` | Name of the tournament | "Tournament" |

The exit code is 0 for a timetable, 1 for impossible, 2 for a mistake in the file and 3 for giving up.

## Tests

```bash
python3 -m unittest -v
```

The most important of the 25 tests makes 120 small random tournaments. For each one it tries **every** possible timetable, and checks that the solver finds exactly the same good ones.

## How it works

| Part | Job |
| --- | --- |
| `parse` | Reads the tournament file and explains any mistakes |
| `Search` | Places matches, looks ahead and backtracks |
| `broken_rules` | Checks a finished timetable without using the solver's code |
| `quick_reasons` | Proves some cases impossible just by counting |
| `fixes` | Loosens one rule at a time and solves again |

The search chooses times, not courts. Courts are all alike, so swapping two matches between them would only repeat the same timetable. Court numbers are added at the end.

## Limitations

- It finds **a** timetable that keeps the rules, not the best or fairest one.
- Groups only. It does not plan knockout rounds.
- Very tight tournaments can reach the limit of 20,000 placements. `--limit` raises it.
- All courts are treated as the same, and every match has the same length.

## Learning outcomes

- Describing a problem as choices and rules, and letting a search find the answer
- Backtracking, looking ahead (forward checking) and choosing the hardest item first
- The difference between proving something impossible and running out of time
- Testing a clever method against a slow one that is easy to trust

## Future improvements

- Prefer fairer timetables, with similar rest for every team
- Lock some matches in place and plan around them
- Add semi-finals and a final

Built with Claude as a coding mentor.
