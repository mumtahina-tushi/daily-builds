/* The page: takes the drawing, asks the network, and shows the answer. */
"use strict";

const $ = (id) => document.getElementById(id);
const pad = $("pad");
const seen = $("seen");
const color = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

let strokes = []; // each stroke is a list of points
let pixels = null; // the 64 numbers on show, or null
let drawing = false;
let waiting = false; // is a new guess already on its way?
let mistakesShown = 0;

const exam = EXAM.map(([answer, letters]) => {
  const picture = [...letters].map((letter) => parseInt(letter, 17) / 16);
  const chances = read(MODEL, picture);
  return { answer, pixels: picture, right: chances.indexOf(Math.max(...chances)) === answer };
});
const mistakes = exam.filter((picture) => !picture.right);

const bars = Array.from({ length: 10 }, (_, digit) => {
  const row = document.createElement("li");
  row.innerHTML = `<span>${digit}</span><span class="track"><span class="fill"></span></span><span class="share"></span>`;
  $("bars").append(row);
  return row;
});

function paintPad() {
  const pen = pad.getContext("2d");
  pen.clearRect(0, 0, pad.width, pad.height);
  pen.strokeStyle = color("--ink");
  pen.lineWidth = 30;
  pen.lineCap = pen.lineJoin = "round";
  for (const stroke of strokes) {
    pen.beginPath();
    pen.moveTo(stroke[0].x, stroke[0].y);
    stroke.forEach((p) => pen.lineTo(p.x, p.y)); // a single point still makes a dot
    pen.stroke();
  }
}

function paintSeen() {
  const pen = seen.getContext("2d");
  const size = seen.width / 8;
  pen.clearRect(0, 0, seen.width, seen.height);
  (pixels ?? new Array(64).fill(0)).forEach((value, i) => {
    const [x, y] = [(i % 8) * size, Math.floor(i / 8) * size];
    pen.globalAlpha = value;
    pen.fillStyle = color("--ink");
    pen.fillRect(x, y, size, size);
    pen.globalAlpha = 1;
    pen.strokeStyle = color("--rule");
    pen.strokeRect(x, y, size, size);
  });
}

/* Show the guess. For an exam picture, the right answer is known too. */
function show(newPixels, answer) {
  pixels = newPixels;
  paintPad();
  paintSeen();
  const chances = pixels ? read(MODEL, pixels) : new Array(10).fill(0);
  const best = pixels ? chances.indexOf(Math.max(...chances)) : -1;
  bars.forEach((row, digit) => {
    row.className = digit === best ? "best" : "";
    row.querySelector(".fill").style.width = `${chances[digit] * 100}%`;
    row.querySelector(".share").textContent = pixels ? `${Math.round(chances[digit] * 100)}%` : "";
  });
  if (!pixels) {
    $("answer").textContent = "Draw a big digit from 0 to 9.";
    return;
  }
  const guess = document.createElement("b");
  guess.textContent = best;
  const before = chances[best] < 0.6 ? "Not sure. Maybe " : "I read ";
  const after = answer === undefined ? "." : answer === best ? ". That is right." : `. Wrong: the writer meant ${answer}.`;
  $("answer").replaceChildren(before, guess, after);
}

function pointAt(event) {
  const box = pad.getBoundingClientRect();
  return {
    x: ((event.clientX - box.left) / box.width) * pad.width,
    y: ((event.clientY - box.top) / box.height) * pad.height,
  };
}

pad.addEventListener("pointerdown", (event) => {
  if (!event.isPrimary || event.button !== 0) return;
  pad.setPointerCapture(event.pointerId);
  drawing = true;
  strokes.push([pointAt(event)]);
  show(shrink(strokes));
});
pad.addEventListener("pointermove", (event) => {
  if (!drawing || !event.isPrimary) return;
  const stroke = strokes.at(-1);
  const point = pointAt(event);
  const last = stroke.at(-1);
  if (Math.hypot(point.x - last.x, point.y - last.y) < 14) return; // skip tiny moves, to stay fast
  stroke.push(point);
  if (!waiting) { // guess at most once for each frame on the screen
    waiting = true;
    requestAnimationFrame(() => {
      waiting = false;
      if (strokes.length) show(shrink(strokes));
    });
  }
});
for (const name of ["pointerup", "pointercancel"]) pad.addEventListener(name, () => { drawing = false; });

function showPicture(picture) {
  strokes = [];
  show(picture.pixels, picture.answer);
}

$("clear").addEventListener("click", () => { strokes = []; drawing = false; show(null); });
$("exam").addEventListener("click", () => showPicture(exam[Math.floor(Math.random() * exam.length)]));
$("mistake").addEventListener("click", () => showPicture(mistakes[mistakesShown++ % mistakes.length]));
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => { paintPad(); paintSeen(); });

show(null);
