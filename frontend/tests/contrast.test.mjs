// node --experimental-strip-types --test tests/contrast.test.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const css = readFileSync(new URL("../src/index.css", import.meta.url), "utf8");

function readVars(selector) {
  const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const blockRe = new RegExp(`(?:^|\\n)${escaped}\\s*\\{([^}]*)\\}`, "g");
  const vars = {};
  for (const match of css.matchAll(blockRe)) {
    for (const [, name, value] of match[1].matchAll(/(--rb-[\w-]+)\s*:\s*(#[0-9a-fA-F]{6})\s*;/g)) {
      vars[name] = value.toLowerCase();
    }
  }
  return vars;
}

function relativeLuminance(hex) {
  const n = parseInt(hex.slice(1), 16);
  const [r, g, b] = [n >> 16, (n >> 8) & 255, n & 255].map((v) => {
    const s = v / 255;
    return s <= 0.04045 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrastRatio(fg, bg) {
  const l1 = relativeLuminance(fg);
  const l2 = relativeLuminance(bg);
  return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
}

const PAIRS = [
  ["--rb-fg-3", "--rb-canvas"],
  ["--rb-fg-3", "--rb-surface"],
  ["--rb-fg-3", "--rb-raised"],
  ["--rb-fg-3", "--rb-subtle"],
  ["--rb-accent-fg", "--rb-accent"],
  ["--rb-accent-fg", "--rb-accent-hover"],
];

for (const [theme, selector] of [
  ["light", ":root"],
  ["dark", ".dark"],
]) {
  const vars = readVars(selector);

  test(`${theme} theme text and primary button pairs meet WCAG AA (4.5:1)`, () => {
    for (const [fgName, bgName] of PAIRS) {
      const fg = vars[fgName];
      const bg = vars[bgName];
      assert.ok(fg, `missing ${fgName} in ${theme} theme`);
      assert.ok(bg, `missing ${bgName} in ${theme} theme`);
      const ratio = contrastRatio(fg, bg);
      assert.ok(
        ratio >= 4.5,
        `${theme} ${fgName} (${fg}) on ${bgName} (${bg}) is ${ratio.toFixed(2)}:1 (< 4.5:1)`,
      );
    }
  });

  test(`${theme} theme keeps --rb-fg-3 visually distinct from --rb-fg-2`, () => {
    assert.ok(vars["--rb-fg-2"], `missing --rb-fg-2 in ${theme} theme`);
    assert.ok(vars["--rb-fg-3"], `missing --rb-fg-3 in ${theme} theme`);
    assert.notEqual(vars["--rb-fg-3"], vars["--rb-fg-2"]);
    assert.ok(
      contrastRatio(vars["--rb-fg-3"], vars["--rb-fg-2"]) >= 1.25,
      `${theme} --rb-fg-3 (${vars["--rb-fg-3"]}) is too close to --rb-fg-2 (${vars["--rb-fg-2"]})`,
    );
  });
}
