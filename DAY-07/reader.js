/* Turns a drawing into 64 pixels, and runs the trained network on them. No page code here. */
"use strict";

const SIDE = 32; // the drawing is first made 32 x 32, then shrunk to 8 x 8
const INK = 310; // small squares filled: in the practice pictures, thin digits have thick lines
const WIDEST = 26; // the practice pictures leave the left and right edges empty

/* How far is the point (x, y) from the line between a and b? */
function distance(x, y, a, b) {
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const along = dx || dy ? ((x - a.x) * dx + (y - a.y) * dy) / (dx * dx + dy * dy) : 0;
  const t = Math.min(1, Math.max(0, along));
  return Math.hypot(x - a.x - t * dx, y - a.y - t * dy);
}

/* Draw the strokes on a 32 x 32 grid with a round pen. Returns the filled squares. */
function ink(strokes, pen) {
  const points = strokes.flat();
  const xs = points.map((p) => p.x);
  const ys = points.map((p) => p.y);
  const [left, right, top, bottom] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  const scale = Math.min((SIDE - 2 * pen) / (bottom - top || 1e-9), (WIDEST - 2 * pen) / (right - left || 1e-9));
  const place = (p) => ({
    x: (p.x - (left + right) / 2) * scale + SIDE / 2,
    y: (p.y - (top + bottom) / 2) * scale + SIDE / 2,
  });
  const lines = strokes.flatMap((stroke) => {
    const placed = stroke.map(place);
    return placed.map((p, i) => [placed[Math.max(0, i - 1)], p]);
  });
  const filled = [];
  for (let y = 0; y < SIDE; y++) {
    for (let x = 0; x < SIDE; x++) {
      if (lines.some(([a, b]) => distance(x + 0.5, y + 0.5, a, b) <= pen)) filled.push([x, y]);
    }
  }
  return filled;
}

/* A drawing is a list of strokes, and a stroke is a list of points {x, y}.
   It is given the same size, place and amount of ink as the practice pictures,
   so it does not matter where you draw, or how big. */
function shrink(strokes) {
  const pixels = new Array(64).fill(0);
  if (!strokes.flat().length) return pixels;
  let [thin, thick] = [0.5, 6];
  for (let i = 0; i < 8; i++) { // halve the gap until the amount of ink is right
    const pen = (thin + thick) / 2;
    if (ink(strokes, pen).length < INK) thin = pen; else thick = pen;
  }
  for (const [x, y] of ink(strokes, thick)) {
    pixels[Math.floor(y / 4) * 8 + Math.floor(x / 4)] += 1 / 16; // 16 small squares in each pixel
  }
  return pixels;
}

const dot = (a, b) => a.reduce((sum, value, i) => sum + value * b[i], 0);

/* The same sums as Network.forward in inkling.py. Returns ten probabilities. */
function read(model, pixels) {
  const hidden = model.weights1.map((row, h) => Math.max(0, dot(row, pixels) + model.bias1[h]));
  const scores = model.weights2.map((row, d) => dot(row, hidden) + model.bias2[d]);
  const top = Math.max(...scores);
  const powers = scores.map((s) => Math.exp(s - top));
  const total = powers.reduce((a, b) => a + b);
  return powers.map((p) => p / total);
}

if (typeof module !== "undefined") module.exports = { shrink, read };
