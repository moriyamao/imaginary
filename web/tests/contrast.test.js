"use strict";
// WCAG 2.2 AA contrast for the text/background pairs the UI uses, in both color schemes.
// Reads web/static/style.css, so a palette change that breaks contrast fails CI.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const css = fs.readFileSync(path.join(__dirname, "../static/style.css"), "utf8");
const vars = (block) => Object.fromEntries([...block.matchAll(/--([\w-]+):\s*(#[0-9a-fA-F]{3,6})/g)].map((m) => [m[1], m[2]]));
const light = vars(css.split("@media (prefers-color-scheme: dark)")[0]);
const dark = { ...light, ...vars(css.split("@media (prefers-color-scheme: dark)")[1].split(/\}\s*\}/)[0]) };

function luminance(hex) {
  let h = hex.slice(1);
  if (h.length === 3) h = [...h].map((c) => c + c).join("");
  const [r, g, b] = [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16) / 255)
    .map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
function ratio(a, b) {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

// [name, foreground var, background var, minimum ratio]
const PAIRS = [
  ["primary button", "on-accent", "accent", 4.5],
  ["body text", "text", "card", 4.5],
  ["muted text on card", "muted", "card", 4.5],
  ["muted text on page", "muted", "bg", 4.5],
  ["chips, queue, secondary button", "accent", "accent-soft", 4.5],
  ["errors and urgent queue", "bad", "bad-soft", 4.5],
  ["over-limit count", "bad", "card", 4.5],
  ["review banner", "warn", "warn-soft", 4.5],
  ["health ok", "ok", "bg", 4.5],
  ["health bad", "bad", "bg", 4.5],
  ["text on flagged row and highlights", "text", "warn-soft", 4.5],
  ["muted text on flagged row", "muted", "warn-soft", 4.5],
  ["focus ring", "accent", "card", 3],
];

for (const [scheme, palette] of [["light", light], ["dark", dark]]) {
  for (const [name, fg, bg, min] of PAIRS) {
    test(`${scheme}: ${name} meets ${min}:1`, () => {
      assert.ok(palette[fg] && palette[bg], `missing --${fg} or --${bg}`);
      const r = ratio(palette[fg], palette[bg]);
      assert.ok(r >= min, `${palette[fg]} on ${palette[bg]} is ${r.toFixed(2)}:1`);
    });
  }
}

test("buttons with an accent background use --on-accent for text", () => {
  assert.match(css, /button\[type=submit\]\s*\{[^}]*color:\s*var\(--on-accent\)/);
});
