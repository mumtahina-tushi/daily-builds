/* The statistics behind Fluke. No page code here, so Node can test it alone. */
"use strict";

const Stats = (() => {
  const CUTOFF = 0.05; // the usual line between "could be luck" and "unlikely to be luck"
  const Z_95 = 1.959964; // 95% of a bell curve lies within this many steps of the middle
  const Z_80 = 0.841621; // 80% of a bell curve lies below this point

  /* Random numbers from a seed: the same seed always gives the same numbers,
     so a simulation can be repeated and tested. This method is "mulberry32". */
  function makeRandom(seed) {
    let state = seed >>> 0;
    return () => {
      state = (state + 0x6d2b79f5) >>> 0;
      let t = state;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  /* a = sign-ups on page A, nA = visitors to page A, and the same for B. */
  function check(a, nA, b, nB) {
    if (![a, nA, b, nB].every(Number.isInteger)) {
      throw new RangeError("Use whole numbers.");
    }
    if (nA < 1 || nB < 1) throw new RangeError("Each page needs at least 1 visitor.");
    if (a < 0 || b < 0) throw new RangeError("Sign-ups cannot be negative.");
    if (a > nA || b > nB) throw new RangeError("Sign-ups cannot be more than visitors.");
  }

  /* The gap between two rates is b/nB - a/nA. Multiplying by nA * nB keeps it a
     whole number, so two equal gaps always compare as equal. */
  const scaledGap = (a, nA, b, nB) => Math.abs(b * nA - a * nB);

  /* Shuffle everyone into two new groups, and return how many sign-ups land in A.
     Moving every visitor would be slow and is not needed: seat the people who
     signed up one at a time, each in a random seat that is still free. */
  function deal(signUps, nA, nB, random) {
    let freeA = nA;
    let free = nA + nB;
    for (let i = 0; i < signUps; i++) {
      if (random() * free < freeA) freeA--;
      free--;
    }
    return nA - freeA;
  }

  /* Shuffle many times and count how often luck makes a gap as big as the real one. */
  function shuffleTest(a, nA, b, nB, { rounds = 10000, random = Math.random } = {}) {
    check(a, nA, b, nB);
    const signUps = a + b;
    const realGap = scaledGap(a, nA, b, nB);
    let asBig = 0;
    for (let i = 0; i < rounds; i++) {
      const inA = deal(signUps, nA, nB, random);
      if (scaledGap(inA, nA, signUps - inA, nB) >= realGap) asBig++;
    }
    return shuffleP(asBig, rounds);
  }

  /* The real result is itself one possible deal, so it is counted too.
     Without the + 1, a limited number of shuffles could claim "impossible". */
  const shuffleP = (asBig, rounds) => (asBig + 1) / (rounds + 1);

  /* The answer that endless shuffling would reach (Fisher's exact test). It adds
     up the probability of every deal with a gap at least as big as the real one. */
  function exactP(a, nA, b, nB) {
    check(a, nA, b, nB);
    const signUps = a + b;
    const realGap = scaledGap(a, nA, b, nB);
    const first = Math.max(0, signUps - nB);
    const last = Math.min(signUps, nA);
    // Work out each probability from the one before, relative to the most likely
    // deal. Starting at the peak stops very small numbers from vanishing.
    const peak = Math.min(last, Math.max(first,
      Math.floor(((signUps + 1) * (nA + 1)) / (nA + nB + 2))));
    let total = 0;
    let tail = 0;
    const add = (inA, weight) => {
      total += weight;
      if (scaledGap(inA, nA, signUps - inA, nB) >= realGap) tail += weight;
    };
    add(peak, 1);
    let weight = 1;
    for (let i = peak; i < last && weight > 0; i++) {
      weight *= ((nA - i) * (signUps - i)) / ((i + 1) * (nB - signUps + i + 1));
      add(i + 1, weight);
    }
    weight = 1;
    for (let i = peak; i > first && weight > 0; i--) {
      weight *= (i * (nB - signUps + i)) / ((nA - i + 1) * (signUps - i + 1));
      add(i - 1, weight);
    }
    return Math.min(1, tail / total);
  }

  /* A quick formula for the same question: how many standard errors apart are the
     two rates? Beyond 1.96 means p is under 5%. The peeking simulation runs this
     thousands of times, where the exact method would be slow. */
  function zScore(a, nA, b, nB) {
    const pooled = (a + b) / (nA + nB);
    const error = Math.sqrt(pooled * (1 - pooled) * (1 / nA + 1 / nB));
    return error === 0 ? 0 : (b / nB - a / nA) / error;
  }

  /* 95% range for one true rate (Wilson's method). */
  function rateRange(k, n) {
    const z2 = Z_95 * Z_95;
    const middle = (k + z2 / 2) / (n + z2);
    const reach = (Z_95 / (n + z2)) * Math.sqrt((k * (n - k)) / n + z2 / 4);
    return [Math.max(0, middle - reach), Math.min(1, middle + reach)];
  }

  /* 95% range for the true gap, B minus A (Newcombe's method). */
  function gapRange(a, nA, b, nB) {
    check(a, nA, b, nB);
    const pA = a / nA;
    const pB = b / nB;
    const [lowA, highA] = rateRange(a, nA);
    const [lowB, highB] = rateRange(b, nB);
    return [
      pB - pA - Math.hypot(pB - lowB, highA - pA),
      pB - pA + Math.hypot(highB - pB, pA - lowA),
    ];
  }

  /* Visitors needed on EACH page to notice a change from one rate to another in
     80% of tests, while two identical pages still raise a false alarm in only 5%. */
  function visitorsNeeded(rate, newRate) {
    if (!(rate > 0 && rate < 1 && newRate > 0 && newRate < 1)) {
      throw new RangeError("Both rates must be between 0% and 100%.");
    }
    if (rate === newRate) throw new RangeError("The two rates must be different.");
    const spread = rate * (1 - rate) + newRate * (1 - newRate);
    return Math.ceil(((Z_95 + Z_80) ** 2 * spread) / (newRate - rate) ** 2);
  }

  /* Run many tests of two IDENTICAL pages, so every "real difference" is a false
     alarm. For each day, return the share of tests that have been fooled:
       peeking - by someone who checks daily and stops at the first good result
       waiting - by someone who checks once, on that day only */
  function simulatePeeking({ rate, perDay, days, tests, random = Math.random }) {
    const peeking = new Array(days).fill(0);
    const waiting = new Array(days).fill(0);
    for (let t = 0; t < tests; t++) {
      let a = 0;
      let b = 0;
      let fooled = false;
      for (let day = 0; day < days; day++) {
        for (let i = 0; i < perDay; i++) {
          if (random() < rate) a++;
          if (random() < rate) b++;
        }
        const visitors = perDay * (day + 1);
        const looksReal = Math.abs(zScore(a, visitors, b, visitors)) > Z_95;
        if (looksReal) {
          fooled = true;
          waiting[day]++;
        }
        if (fooled) peeking[day]++;
      }
    }
    return {
      peeking: peeking.map((n) => n / tests),
      waiting: waiting.map((n) => n / tests),
    };
  }

  return {
    CUTOFF, makeRandom, check, scaledGap, deal, shuffleTest, shuffleP, exactP,
    zScore, gapRange, visitorsNeeded, simulatePeeking,
  };
})();

if (typeof module !== "undefined") module.exports = Stats;
