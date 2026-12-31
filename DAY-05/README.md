# Day 05: Fluke, a checker for A/B tests

A web page that shows whether the difference between two versions of something is real, or just luck.

The goal is to answer one question: **if B did better than A, would B do better again?**

![Fluke showing that a 5.0% against 6.5% result could be luck](screenshot.png)

## The concept: shuffle and see

You show two versions of a sign-up page to 1,000 people each. A gets 50 sign-ups and B gets 65. B looks 30% better, but two identical pages would not match exactly either. How big a gap can luck make?

1. Pretend the pages are identical. Then the 115 sign-ups would have happened anyway, and the labels "A" and "B" mean nothing.
2. Put all 2,000 people in one pile, shuffle, and deal them into two new groups of 1,000.
3. Measure the gap between the new groups. This gap is pure luck.
4. Repeat 10,000 times.
5. Count how often luck made a gap at least as big as the real one. That share is the **p-value**.

Here it is about 18%, so luck could easily explain the result. By custom, a result counts as real when the p-value is under 5%.

Three ideas to take away:

- **More people make the evidence stronger.** The same two rates with 10,000 visitors each give a p-value of about 0.0006%.
- **"Could be luck" does not mean "no difference".** It means this test was too small to tell.
- **Peeking breaks the test.** Every extra look gives luck another chance to fool you.

## Features

- Shuffles the visitors 10,000 times and draws the gaps as they build up
- Gives a plain answer, with the likely range of the true gap
- Simulates 2,000 tests to show the danger of stopping early
- Works out how many visitors a test needs before it starts
- Works on phones, in dark mode and without an internet connection
- Offers every chart as a table too

## Tech stack

HTML, CSS and JavaScript, with charts drawn as SVG. There are no libraries. The tests use Node.js 20 or newer.

## Usage

```bash
git clone https://github.com/mumtahina-tushi/daily-builds.git
cd daily-builds/DAY-05
```

Then double-click `index.html`. Nothing needs to be installed.

## Results

**Peeking.** Both pages are identical here, so every "winner" is a false alarm. Each row is 2,000 simulated tests with a 5% sign-up rate and 500 visitors a day for each page.

| Length of test | Checks every day, stops at the first "winner" | Checks once at the end |
| --- | --- | --- |
| 7 days | 17.3% | 5.5% |
| 14 days | 22.2% | 5.5% |
| 30 days | 26.6% | 5.0% |

Checking daily for two weeks turns a 1 in 20 chance of being fooled into more than 1 in 5.

**Visitors needed.** Starting from a 5% sign-up rate, for an 80% chance of noticing the change:

| New rate | Visitors for each page |
| --- | --- |
| 5.5% | 31,231 |
| 6.0% | 8,155 |
| 6.5% | 3,778 |
| 10.0% | 432 |

The example above, with 1,000 visitors for each page, was too small from the start.

## Tests

```bash
node --test
```

The 17 tests check the statistics in three ways:

- **Against brute force.** For every small case, up to 5 people on each page, the exact answer must match counting every possible way to deal the people.
- **Against a published example.** The range for the true gap must match one in a statistics paper by Newcombe (1998).
- **Against their own promises.** A "95%" range must hold the truth in about 95% of simulated tests, and a test sized for 80% must find the change about 80% of the time.

The simulations use a fixed seed, so the tests give the same result on every run.

## How it works

| File | Job |
| --- | --- |
| [stats.js](stats.js) | The statistics. It knows nothing about the page, so Node can test it alone. |
| [app.js](app.js) | Reads the forms, runs the simulations and draws the charts |
| [index.html](index.html) | The page and its styles |

- **`deal`** is the shuffle. Moving all 2,000 people is not needed, because only the sign-ups matter. It gives each person who signed up a random free seat in group A or B. A test checks that this behaves like a full shuffle.
- **`exactP`** adds up the probability of every possible deal. This is Fisher's exact test, the answer that endless shuffling would reach.
- **`makeRandom`** makes random numbers from a seed, so a simulation can be repeated.
- **`runTest`** shuffles in small batches, one for each frame of animation, so the page never freezes.

## Limitations

- It compares two versions with yes-or-no results, such as sign-ups or clicks. It does not handle amounts, such as money spent.
- It assumes each visitor is counted once and was sent to A or B at random.
- The 5% line is a custom, not a law of nature. About one in twenty tests of identical pages will still cross it.
- The peeking simulation uses a quick formula instead of the exact method, to stay fast.

## Learning outcomes

- What a p-value means, and what it does not mean
- Answering a probability question by simulation (the Monte Carlo method)
- Testing code whose results are random
- Building a page with HTML, CSS and JavaScript, and drawing charts with SVG
- Keeping calculations separate from the page, so they are easy to test

## Future improvements

- Compare more than two versions
- Allow safe early stopping, with a stricter line for each look
- Compare amounts, such as average spending

Built with Claude as a coding mentor.
