/* Tests for the page's half of Inkling. Run with: node --test */
"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const { MODEL, EXAM } = require("./model.js");
const { shrink, read } = require("./reader.js");

const best = (chances) => chances.indexOf(Math.max(...chances));
const line = (...points) => points.map(([x, y]) => ({ x, y }));
const curve = (x, y, wide, high, from, to) => Array.from({ length: 25 }, (_, i) => {
  const angle = ((from + ((to - from) * i) / 24) * Math.PI) / 180;
  return { x: x + wide * Math.cos(angle), y: y + high * Math.sin(angle) };
});

/* One clear drawing of each digit, in a box about 100 wide and 100 high. */
const DRAWINGS = [
  [curve(50, 50, 28, 45, -90, 270)],
  [line([35, 25], [52, 5], [52, 95])],
  [[...curve(50, 30, 25, 25, 180, 390), ...line([22, 95], [80, 95])]],
  [[...curve(48, 28, 25, 23, 200, 450), ...curve(48, 73, 28, 23, -90, 160)]],
  [line([55, 5], [20, 65], [85, 65]), line([62, 35], [62, 95])],
  [[...line([75, 8], [30, 8], [27, 45]), ...curve(48, 67, 28, 27, -130, 150)]],
  [[...line([65, 5], [35, 40]), ...curve(50, 70, 26, 25, 200, -160)]],
  [line([20, 8], [78, 8], [42, 95])],
  [[...curve(50, 28, 20, 22, 90, -270), ...curve(50, 73, 25, 23, -90, 270)]],
  [[...curve(50, 30, 24, 24, 0, -360), ...line([74, 30], [68, 95])]],
];

test("the page passes the same exam as Python", () => {
  const right = EXAM.filter(([answer, letters]) =>
    best(read(MODEL, [...letters].map((c) => parseInt(c, 17) / 16))) === answer).length;
  assert.equal(EXAM.length, 397);
  assert.ok(right / EXAM.length > 0.93, `${right} of ${EXAM.length}`);
});

test("a guess by hand", () => {
  // One hidden neuron doubles pixel 0. Digit 3 likes it, and digit 5 starts one point ahead.
  const blank = new Array(10).fill(0);
  const model = {
    weights1: [[2, ...new Array(63).fill(0)]], bias1: [0],
    weights2: blank.map((_, d) => [d === 3 ? 1 : 0]), bias2: blank.map((_, d) => (d === 5 ? 1 : 0)),
  };
  const chances = read(model, [1, ...new Array(63).fill(0)]);
  const total = Math.exp(2) + Math.exp(1) + 8;
  assert.ok(Math.abs(chances[3] - Math.exp(2) / total) < 1e-12);
  assert.ok(Math.abs(chances[5] - Math.exp(1) / total) < 1e-12);
});

test("it reads a clear drawing of every digit", () => {
  DRAWINGS.forEach((drawing, digit) => assert.equal(best(read(MODEL, shrink(drawing))), digit));
});

test("size and place do not matter", () => {
  for (const drawing of DRAWINGS) {
    const moved = drawing.map((s) => s.map((p) => ({ x: p.x * 4 + 128, y: p.y * 4 + 64 })));
    const [a, b] = [shrink(drawing), shrink(moved)];
    a.forEach((value, i) => assert.ok(Math.abs(value - b[i]) <= 2 / 16)); // rounding at the edges
  }
});

test("every digit gets about as much ink as the practice pictures", () => {
  for (const drawing of DRAWINGS) {
    const ink = shrink(drawing).reduce((a, b) => a + b) * 16;
    assert.ok(Math.abs(ink - 310) < 45, `${ink} squares`);
  }
});

test("empty pads, dots and flat lines do not break it", () => {
  assert.deepEqual(shrink([]), new Array(64).fill(0));
  for (const odd of [[line([5, 5])], [line([5, 5], [5, 5])], [line([0, 9], [90, 9])]]) {
    const pixels = shrink(odd);
    assert.ok(pixels.every((p) => p >= 0 && p <= 1) && pixels.some((p) => p > 0));
    const total = read(MODEL, pixels).reduce((a, b) => a + b);
    assert.ok(Math.abs(total - 1) < 1e-9);
  }
});
