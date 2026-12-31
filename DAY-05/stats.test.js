/* Tests for Fluke. Run with: node --test */
"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const S = require("./stats.js");

const near = (actual, expected, margin) =>
  assert.ok(Math.abs(actual - expected) <= margin,
    `${actual} is not within ${margin} of ${expected}`);

/* Slow but obvious: try every way to choose which visitors go to A. */
function countEveryDeal(a, nA, b, nB) {
  const people = nA + nB;
  const signedUp = (1 << (a + b)) - 1; // the first a + b people signed up
  const ones = (x) => x.toString(2).replaceAll("0", "").length;
  const real = Math.abs(a / nA - b / nB);
  let all = 0;
  let asBig = 0;
  for (let group = 0; group < 1 << people; group++) {
    if (ones(group) !== nA) continue;
    const inA = ones(group & signedUp);
    all++;
    if (Math.abs(inA / nA - (a + b - inA) / nB) >= real - 1e-9) asBig++;
  }
  return asBig / all;
}

test("random numbers repeat for the same seed and change for another", () => {
  const take = (seed) => Array.from({ length: 5 }, S.makeRandom(seed));
  assert.deepEqual(take(7), take(7));
  assert.notDeepEqual(take(7), take(8));
});

test("random numbers are spread evenly from 0 to 1", () => {
  const random = S.makeRandom(1);
  const buckets = new Array(10).fill(0);
  for (let i = 0; i < 100000; i++) buckets[Math.floor(random() * 10)]++;
  for (const n of buckets) near(n, 10000, 400);
});

test("a small example worked by hand", () => {
  // 4 of 8 people sign up, all on B. There are 70 ways to choose 4 of 8 people,
  // and only 2 are this lopsided: all four on B, or all four on A.
  near(S.exactP(0, 4, 4, 4), 2 / 70, 1e-12);
});

test("the exact answer matches counting every possible deal", () => {
  for (let nA = 1; nA <= 5; nA++) {
    for (let nB = 1; nB <= 5; nB++) {
      for (let a = 0; a <= nA; a++) {
        for (let b = 0; b <= nB; b++) {
          near(S.exactP(a, nA, b, nB), countEveryDeal(a, nA, b, nB), 1e-9);
        }
      }
    }
  }
});

test("shuffling gets close to the exact answer", () => {
  const cases = [[50, 1000, 65, 1000], [3, 40, 9, 35], [20, 200, 70, 400], [30, 50, 20, 50]];
  for (const [i, c] of cases.entries()) {
    const p = S.shuffleTest(...c, { rounds: 40000, random: S.makeRandom(i) });
    near(p, S.exactP(...c), 0.01);
  }
});

test("the quick deal behaves like really shuffling every person", () => {
  const random = S.makeRandom(3);
  const rounds = 40000;
  const quick = new Array(5).fill(0);
  const full = new Array(5).fill(0);
  for (let r = 0; r < rounds; r++) {
    quick[S.deal(4, 6, 9, random)]++;
    const people = Array.from({ length: 15 }, (_, i) => i < 4);
    for (let i = people.length - 1; i > 0; i--) {
      const j = Math.floor(random() * (i + 1));
      [people[i], people[j]] = [people[j], people[i]];
    }
    full[people.slice(0, 6).filter(Boolean).length]++;
  }
  quick.forEach((n, i) => near(n / rounds, full[i] / rounds, 0.015));
});

test("the same rates with more visitors are stronger evidence", () => {
  near(S.exactP(50, 1000, 65, 1000), 0.178485, 1e-6);
  near(S.exactP(500, 10000, 650, 10000), 5.85592e-6, 1e-10);
});

test("it does not matter which page is called A", () => {
  near(S.exactP(12, 300, 40, 500), S.exactP(40, 500, 12, 300), 1e-12);
});

test("no gap at all is always explained by luck", () => {
  near(S.exactP(10, 100, 10, 100), 1, 1e-12);
  near(S.exactP(0, 100, 0, 50), 1, 1e-12);
  near(S.exactP(100, 100, 50, 50), 1, 1e-12);
  assert.equal(S.zScore(0, 100, 0, 100), 0);
});

test("shuffling never claims a result is impossible", () => {
  const p = S.shuffleTest(0, 500, 500, 500, { rounds: 100, random: S.makeRandom(1) });
  assert.equal(p, 1 / 101);
});

test("big tests still give a sensible answer", () => {
  near(S.exactP(100000, 200000, 100000, 200000), 1, 1e-9);
  const p = S.exactP(10000, 200000, 10300, 200000);
  // The quick formula should agree closely at this size: z = 2.16, p = 0.0307
  near(Math.abs(S.zScore(10000, 200000, 10300, 200000)), 2.1614, 0.001);
  near(p, 0.0312, 0.001);
});

test("the likely range matches a published example", () => {
  // Newcombe (1998): 56 of 70 against 48 of 80 gives 0.0524 to 0.3339
  const [low, high] = S.gapRange(48, 80, 56, 70);
  near(low, 0.0524, 0.0001);
  near(high, 0.3339, 0.0001);
});

test("the likely range holds the true gap about 95% of the time", () => {
  const random = S.makeRandom(11);
  const count = (n, rate) => {
    let k = 0;
    for (let i = 0; i < n; i++) if (random() < rate) k++;
    return k;
  };
  let held = 0;
  for (let i = 0; i < 4000; i++) {
    const [low, high] = S.gapRange(count(400, 0.1), 400, count(300, 0.16), 300);
    if (low <= 0.06 && 0.06 <= high) held++;
  }
  near(held / 4000, 0.95, 0.015);
});

test("the suggested number of visitors finds a real change 80% of the time", () => {
  const n = S.visitorsNeeded(0.05, 0.065);
  assert.equal(n, 3778);
  const random = S.makeRandom(5);
  let found = 0;
  for (let t = 0; t < 2000; t++) {
    let a = 0;
    let b = 0;
    for (let i = 0; i < n; i++) {
      if (random() < 0.05) a++;
      if (random() < 0.065) b++;
    }
    if (S.zScore(a, n, b, n) > 1.96) found++;
  }
  near(found / 2000, 0.8, 0.03);
});

test("smaller changes need more visitors", () => {
  assert.ok(S.visitorsNeeded(0.05, 0.055) > S.visitorsNeeded(0.05, 0.06));
});

test("checking once gives about 5% false alarms, and peeking gives far more", () => {
  const { peeking, waiting } = S.simulatePeeking({
    rate: 0.05, perDay: 500, days: 14, tests: 3000, random: S.makeRandom(2),
  });
  for (const share of waiting) near(share, 0.05, 0.015);
  assert.equal(peeking[0], waiting[0]); // on day 1 the two people are the same
  assert.ok(peeking[13] > 0.17, `only ${peeking[13]}`);
  for (let d = 1; d < 14; d++) assert.ok(peeking[d] >= peeking[d - 1]);
});

test("impossible numbers are refused with a clear message", () => {
  assert.throws(() => S.exactP(11, 10, 1, 10), /more than visitors/);
  assert.throws(() => S.exactP(1, 10, 11, 10), /more than visitors/);
  assert.throws(() => S.exactP(0, 0, 1, 10), /at least 1 visitor/);
  assert.throws(() => S.exactP(-1, 10, 1, 10), /negative/);
  assert.throws(() => S.exactP(1.5, 10, 1, 10), /whole numbers/);
  assert.throws(() => S.exactP(NaN, 10, 1, 10), /whole numbers/);
  assert.throws(() => S.visitorsNeeded(0, 0.1), /between 0% and 100%/);
  assert.throws(() => S.visitorsNeeded(0.1, 0.1), /different/);
});
