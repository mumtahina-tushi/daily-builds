/* The page: reads the forms, runs the simulations and draws the charts. */
"use strict";

const $ = (id) => document.getElementById(id);
const MAX_VISITORS = 200000; // keeps the shuffling quick
const fullNumber = (n) => n.toLocaleString("en");
const percent = (share, digits = 1) => `${(share * 100).toFixed(digits)}%`;
const points = (share) => `${share > 0 ? "+" : share < 0 ? "−" : ""}${Math.abs(share * 100).toFixed(1)}`;

/* ---------- Small drawing helpers ---------- */

function draw(parent, tag, attributes = {}, text) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  if (text !== undefined) node.textContent = text;
  parent.append(node);
  return node;
}

function newChart(box, height, description) {
  box.replaceChildren();
  const width = Math.max(260, box.clientWidth);
  const svg = draw(box, "svg", { viewBox: `0 0 ${width} ${height}`, height, role: "img", "aria-label": description });
  const tip = document.createElement("div");
  tip.className = "tip";
  tip.hidden = true;
  box.append(tip);
  const showTip = (x, text) => {
    tip.textContent = text;
    tip.hidden = false;
    tip.style.left = `${Math.max(0, Math.min(x - tip.offsetWidth / 2, width - tip.offsetWidth))}px`;
  };
  const pointerX = (event) => event.clientX - svg.getBoundingClientRect().left;
  svg.addEventListener("pointerleave", () => { tip.hidden = true; });
  return { svg, width, showTip, pointerX };
}

function fillTable(box, headings, rows) {
  const table = document.createElement("table");
  const addRow = (cells, tag) => {
    const row = table.insertRow();
    for (const cell of cells) {
      const node = document.createElement(tag);
      node.textContent = cell;
      row.append(node);
    }
  };
  addRow(headings, "th");
  rows.forEach((row) => addRow(row, "td"));
  box.replaceChildren(table);
}

function say(box, ...lines) {
  box.replaceChildren(...lines.map(([className, text]) => {
    const p = document.createElement("p");
    p.className = className;
    p.textContent = text;
    return p;
  }));
}

/* Round steps for an axis: 1, 2 or 5 times a power of ten. */
function niceStep(range, most) {
  const rough = range / most;
  const power = 10 ** Math.floor(Math.log10(rough));
  return power * [1, 2, 5, 10].find((m) => m * power >= rough);
}

/* ---------- 1. Is the result luck? ---------- */

let testRun = 0; // goes up with every new run, so an older one knows to stop
let lastTest = null;

function readWhole(id) {
  const text = $(id).value.trim().replaceAll(",", "");
  return /^-?\d+(\.\d+)?$/.test(text) ? Number(text) : NaN;
}

/* Decide which sign-up counts can share one bar, and which range to show. */
function planBars({ a, nA, b, nB }) {
  const signUps = a + b;
  const all = nA + nB;
  const middle = (signUps * nB) / all;
  const spread = Math.sqrt((middle * nA * (all - signUps)) / (all * Math.max(1, all - 1)));
  const reach = Math.max(4 * spread, Math.abs(b - middle) * 1.1, 1);
  const first = Math.max(0, signUps - nA, Math.floor(middle - reach));
  const last = Math.min(signUps, nB, Math.ceil(middle + reach));
  const perBar = Math.max(1, Math.ceil((last - first + 1) / 60));
  return { first, perBar, count: Math.ceil((last - first + 1) / perBar) };
}

function drawTest(state) {
  const { input, plan, small, big } = state;
  const { a, nA, b, nB } = input;
  const height = 260;
  const base = height - 46;
  const top = 34;
  const { svg, width, showTip, pointerX } = newChart($("test-chart"), height,
    "Chart of the gaps made by shuffling. The table below has the same numbers.");
  const gapAt = (inB) => inB / nB - (a + b - inB) / nA;
  const step = width / plan.count;
  const x = (inB) => (inB - plan.first + 0.5) * (step / plan.perBar);
  const tallest = Math.max(1, ...small.map((n, i) => n + big[i]));
  const tall = (n) => (n / tallest) * (base - top);

  const spacer = step > 6 ? 2 : 1;
  small.forEach((n, i) => {
    const left = i * step + spacer / 2;
    const barWidth = Math.max(1, step - spacer);
    if (n) draw(svg, "rect", { x: left, y: base - tall(n), width: barWidth, height: tall(n), fill: "var(--luck)" });
    if (big[i]) draw(svg, "rect", { x: left, y: base - tall(n + big[i]), width: barWidth, height: tall(big[i]), fill: "var(--real)" });
  });
  draw(svg, "line", { x1: 0, x2: width, y1: base, y2: base, stroke: "var(--line)" });

  // Axis: the gap in percentage points
  const lowGap = gapAt(plan.first - 0.5);
  const highGap = gapAt(plan.first + plan.count * plan.perBar - 0.5);
  const gapX = (gap) => ((gap - lowGap) / (highGap - lowGap)) * width;
  const tick = niceStep(highGap - lowGap, Math.min(8, width / 45));
  const digits = Math.max(0, -Math.floor(Math.log10(tick * 100) + 1e-9));
  for (let i = Math.ceil(lowGap / tick); i * tick <= highGap; i++) {
    const at = gapX(i * tick);
    if (at < 14 || at > width - 14) continue;
    const label = i === 0 ? "0" : `${i > 0 ? "+" : "−"}${Math.abs(i * tick * 100).toFixed(digits)}`;
    draw(svg, "text", { x: at, y: base + 18, "text-anchor": "middle" }, label);
  }
  draw(svg, "text", { x: width / 2, y: height - 6, "text-anchor": "middle" }, width < 420 ? "Gap: B minus A, in points" : "Gap between the groups (B minus A, in percentage points)");

  // Where the real result sits
  const real = x(b);
  draw(svg, "line", { x1: real, x2: real, y1: 22, y2: base, stroke: "var(--ink)", "stroke-width": 2 });
  const side = real > width - 90 ? "end" : real < 90 ? "start" : "middle";
  draw(svg, "text", { x: real, y: 14, "text-anchor": side, class: "strong" }, `Your result: ${points(b / nB - a / nA)}`);

  const barRange = (i) => {
    const from = plan.first + i * plan.perBar;
    const low = points(gapAt(from));
    const high = points(gapAt(from + plan.perBar - 1));
    return low === high ? low : `${low} to ${high}`;
  };
  svg.addEventListener("pointermove", (event) => {
    const i = Math.max(0, Math.min(plan.count - 1, Math.floor(pointerX(event) / step)));
    showTip((i + 0.5) * step, `${fullNumber(small[i] + big[i])} shuffles\ngap of ${barRange(i)} points`);
  });
  fillTable($("test-table"), ["Gap (points)", "Smaller than yours", "As big or bigger"],
    small.map((n, i) => [barRange(i), fullNumber(n), fullNumber(big[i])]));
}

function describeTest({ input, rounds, asBig }) {
  const { a, nA, b, nB } = input;
  const p = Stats.exactP(a, nA, b, nB);
  const [low, high] = Stats.gapRange(a, nA, b, nB);
  const better = b * nA > a * nB ? "B" : "A";
  let verdict;
  if (b * nA === a * nB) verdict = "The two pages did equally well.";
  else if (p < Stats.CUTOFF) verdict = `Page ${better} did better, and it is unlikely to be luck.`;
  else verdict = `Page ${better} looks better, but this could be luck.`;
  const exact = p < 0.001 ? "less than 0.1%" : p > 0.999 ? "100%" : percent(p);
  const lines = [
    ["verdict", verdict],
    ["detail", `A: ${percent(a / nA)}. B: ${percent(b / nB)}. Luck made a gap this big in ${fullNumber(asBig)} of ${fullNumber(rounds)} shuffles. Counting every possible shuffle gives ${exact}, and under 5% is the usual line for a real difference.`],
    ["detail", `The true gap is probably between ${points(low)} and ${points(high)} points (95% range, B minus A).${p >= Stats.CUTOFF ? " This does not prove the pages are equally good, only that this test cannot tell them apart." : ""}`],
  ];
  say($("test-message"), ...lines);
}

function runTest(random = Math.random) {
  const run = ++testRun;
  const input = { a: readWhole("a"), nA: readWhole("nA"), b: readWhole("b"), nB: readWhole("nB") };
  try {
    Stats.check(input.a, input.nA, input.b, input.nB);
    if (Math.max(input.nA, input.nB) > MAX_VISITORS) {
      throw new RangeError(`Use up to ${fullNumber(MAX_VISITORS)} visitors for each page.`);
    }
  } catch (error) {
    lastTest = null;
    $("test-result").hidden = true;
    say($("test-message"), ["error", error.message]);
    return;
  }
  const { a, nA, b, nB } = input;
  const signUps = a + b;
  const plan = planBars(input);
  const state = {
    input, plan, asBig: 0, done: 0,
    small: new Array(plan.count).fill(0),
    big: new Array(plan.count).fill(0),
    // Very large tests need fewer shuffles to stay quick
    rounds: Math.max(1000, Math.min(10000, Math.floor(3e8 / Math.max(1, signUps) / 1000) * 1000)),
  };
  const realGap = Stats.scaledGap(a, nA, b, nB);
  $("test-result").hidden = false;
  say($("test-message"), ["verdict", "Shuffling…"]);

  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const perFrame = calm ? state.rounds : Math.ceil(state.rounds / 50);
  const frame = () => {
    if (run !== testRun) return; // a newer run has started
    const stopAt = performance.now() + (calm ? Infinity : 30);
    const target = Math.min(state.rounds, state.done + perFrame);
    while (state.done < target && performance.now() < stopAt) {
      const inA = Stats.deal(signUps, nA, nB, random);
      const inB = signUps - inA;
      // Rare gaps beyond the edge of the chart are counted in the last bar
      const bar = Math.max(0, Math.min(plan.count - 1, Math.floor((inB - plan.first) / plan.perBar)));
      if (Stats.scaledGap(inA, nA, inB, nB) >= realGap) {
        state.big[bar]++;
        state.asBig++;
      } else {
        state.small[bar]++;
      }
      state.done++;
    }
    drawTest(state);
    if (state.done < state.rounds) requestAnimationFrame(frame);
    else {
      lastTest = state;
      describeTest(state);
    }
  };
  frame();
}

$("test-form").addEventListener("submit", (event) => {
  event.preventDefault();
  runTest();
});
// An old answer next to new numbers would mislead, so remove it
$("test-form").addEventListener("input", () => {
  testRun++;
  lastTest = null;
  $("test-result").hidden = true;
  say($("test-message"), ["detail", "Press Shuffle to check these numbers."]);
});

/* ---------- 2. Peeking ---------- */

let lastPeek = null;

function drawPeek({ peeking, waiting }) {
  const days = peeking.length;
  const height = 270;
  const base = height - 46;
  const top = 12;
  const left = 40;
  const { svg, width, showTip, pointerX } = newChart($("peek-chart"), height,
    `Chart of false alarms by day. After ${days} days: ${percent(peeking[days - 1], 0)} with daily checks, ${percent(waiting[days - 1], 0)} with one check.`);
  const right = width - 52;
  const highest = Math.max(0.1, Math.ceil(Math.max(...peeking, ...waiting) * 20) / 20);
  const x = (day) => left + (day / (days - 1)) * (right - left);
  const y = (share) => base - (share / highest) * (base - top);
  const tick = highest > 0.25 ? 0.1 : 0.05;
  for (let i = 0; i * tick <= highest + 1e-9; i++) {
    draw(svg, "line", { x1: left, x2: right, y1: y(i * tick), y2: y(i * tick), stroke: "var(--line)" });
    draw(svg, "text", { x: left - 8, y: y(i * tick) + 4, "text-anchor": "end" }, percent(i * tick, 0));
  }
  const every = Math.ceil(days / 8);
  for (let day = 0; day < days; day += every) {
    draw(svg, "text", { x: x(day), y: base + 18, "text-anchor": "middle" }, day + 1);
  }
  draw(svg, "text", { x: (left + right) / 2, y: height - 6, "text-anchor": "middle" }, "Day of the test");
  const hair = draw(svg, "line", { y1: top, y2: base, stroke: "var(--field)", visibility: "hidden" });
  for (const [line, color] of [[waiting, "var(--calm)"], [peeking, "var(--real)"]]) {
    draw(svg, "polyline", {
      points: line.map((share, day) => `${x(day)},${y(share)}`).join(" "),
      fill: "none", stroke: color, "stroke-width": 2, "stroke-linejoin": "round",
    });
    const end = line[days - 1];
    draw(svg, "circle", { cx: x(days - 1), cy: y(end), r: 4, fill: color });
    draw(svg, "text", { x: right + 9, y: y(end) + 4, class: "strong" }, percent(end));
  }
  svg.addEventListener("pointermove", (event) => {
    const day = Math.max(0, Math.min(days - 1, Math.round(((pointerX(event) - left) / (right - left)) * (days - 1))));
    for (const end of ["x1", "x2"]) hair.setAttribute(end, x(day));
    hair.setAttribute("visibility", "visible");
    showTip(x(day), `Day ${day + 1}\n${percent(peeking[day])} checking every day\n${percent(waiting[day])} checking once`);
  });
  svg.addEventListener("pointerleave", () => hair.setAttribute("visibility", "hidden"));
  fillTable($("peek-table"), ["Day", "Checks every day", "Checks once"],
    peeking.map((share, day) => [day + 1, percent(share), percent(waiting[day])]));
}

function runPeek(random = Math.random) {
  const days = Number($("days").value);
  lastPeek = Stats.simulatePeeking({ rate: 0.05, perDay: 500, days, tests: 2000, random });
  drawPeek(lastPeek);
  $("peek-verdict").textContent =
    `Checking every day for ${days} days gave a false winner in ${percent(lastPeek.peeking[days - 1])} of tests. Checking once gave ${percent(lastPeek.waiting[days - 1])}.`;
}

$("peek-form").addEventListener("submit", (event) => {
  event.preventDefault();
  runPeek();
});
$("days").addEventListener("change", () => runPeek());

/* ---------- 3. How many visitors ---------- */

function showSize() {
  const rate = parseFloat($("rate").value) / 100;
  const newRate = parseFloat($("new-rate").value) / 100;
  try {
    const each = Stats.visitorsNeeded(rate, newRate);
    say($("size-message"),
      ["verdict", `About ${fullNumber(each)} visitors for each page.`],
      ["detail", "With that many, a change this size is noticed in about 80% of tests, and two identical pages raise a false alarm in about 5%."]);
  } catch (error) {
    say($("size-message"), ["error", error.message]);
  }
}

$("size-form").addEventListener("input", showSize);
$("size-form").addEventListener("submit", (event) => event.preventDefault());

/* ---------- Start ---------- */

let resizing;
addEventListener("resize", () => {
  clearTimeout(resizing);
  resizing = setTimeout(() => {
    if (lastTest) drawTest(lastTest);
    if (lastPeek) drawPeek(lastPeek);
  }, 100);
});

// The first view uses fixed seeds, so everyone opens the page to the same picture
runTest(Stats.makeRandom(1));
runPeek(Stats.makeRandom(1));
showSize();
