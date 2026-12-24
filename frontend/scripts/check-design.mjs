#!/usr/bin/env node
// Design-rule check — the mechanical half of docs/DESIGN.md.
// Fails (exit 1) when a component breaks a rule a machine can see. Rules that
// need judgement (whitespace over lines, purposeful motion) live in the doc.
//
//   npm run lint:design

import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";

const ROOT = new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1");
const SRC = join(ROOT, "src");

// Files allowed to hold raw colour values: third-party brand marks, and the
// OG image (rendered outside the CSS, so it can't use tokens).
const COLOUR_EXEMPT = new Set(["src/components/icons.tsx", "src/app/opengraph-image.tsx"]);

const RULES = [
  { id: "13 no-small-text", re: /text-\[(\d+(?:\.\d+)?)px\]/g, msg: (m) => `${m[0]} — use a type token (text-label … text-figure); nothing below 12px` },
  { id: "15 svh", re: /\b(?:[a-z-]+:)*(?:min-|max-)?h-(?:dvh|screen)(?![-\w])|\d+dvh/g, msg: (m) => `${m[0]} — use h-screen-s / min-h-screen-s (svh with vh fallback)` },
  { id: "16 tinted-shadows", re: /rgba?\(\s*0\s*,\s*0\s*,\s*0|shadow-black|shadow-\[[^\]]*#000/g, msg: (m) => `${m[0]} — shadows are tinted (use shadow-sheet / shadow-pop / shadow-lift / shadow-float)` },
  { id: "no-glass", re: /backdrop-blur/g, msg: (m) => `${m[0]} — no glassmorphism; use a solid surface` },
  { id: "11 focus-ring", re: /(?:focus(?:-visible)?:)?outline-(?:none|0)\b|focus(?:-visible)?:ring-0/g, msg: (m) => `${m[0]} — keep the focus ring` },
  { id: "4 one-hue", re: /-\[#[0-9a-fA-F]{3,8}\]/g, colour: true, msg: (m) => `${m[0]} — raw colour; add a token in globals.css @theme` },
  { id: "13 contrast-on-dark", re: /text-paper\/([0-6]\d)\b/g, msg: (m) => `${m[0]} — below 70% paper on ink fails contrast; use /70 or more` },
  { id: "12 fixed-width", re: /\bw-\[(\d+)px\]/g, test: (m, line) => Number(m[1]) > 340 && !/max-w-|min\(/.test(line), msg: (m) => `${m[0]} — fixed width over 340px without max-w-full scrolls sideways on phones` },
];

const CSS_RULES = [
  { id: "13 no-small-text (css)", re: /font-size:\s*(\d+(?:\.\d+)?)px/g, test: (m) => Number(m[1]) < 12, msg: (m) => `${m[0]} — nothing below 12px` },
  { id: "16 tinted-shadows (css)", re: /rgba?\(\s*0\s*,\s*0\s*,\s*0/g, msg: (m) => `${m[0]} — tint shadows with the surface hue` },
  { id: "11 focus-ring (css)", re: /outline:\s*(?:none|0)\b/g, msg: (m) => `${m[0]} — keep the focus ring` },
];

function walk(dir) {
  return readdirSync(dir).flatMap((name) => {
    const p = join(dir, name);
    return statSync(p).isDirectory() ? walk(p) : [p];
  });
}

const problems = [];
for (const file of walk(SRC)) {
  const rel = relative(ROOT, file).replaceAll("\\", "/");
  const isTsx = /\.(tsx|ts)$/.test(file);
  const isCss = file.endsWith(".css");
  if (!isTsx && !isCss) continue;
  const lines = readFileSync(file, "utf8").split("\n");
  const rules = isCss ? CSS_RULES : RULES;
  lines.forEach((line, i) => {
    for (const rule of rules) {
      if (rule.colour && COLOUR_EXEMPT.has(rel)) continue;
      for (const m of line.matchAll(rule.re)) {
        if (rule.test && !rule.test(m, line)) continue;
        problems.push(`${rel}:${i + 1}  [${rule.id}]  ${rule.msg(m)}`);
      }
    }
  });
}

if (problems.length) {
  console.error(`Design check: ${problems.length} problem(s)\n`);
  console.error(problems.join("\n"));
  console.error("\nSee docs/DESIGN.md for the rules and the tokens to use instead.");
  process.exit(1);
}
console.log("Design check: all rules pass.");
