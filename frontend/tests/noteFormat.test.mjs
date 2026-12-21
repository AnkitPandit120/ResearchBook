// node --experimental-strip-types --test tests/noteFormat.test.mjs
import assert from "node:assert/strict";
import test from "node:test";
import { shortcutFormat, toggleFormat } from "../src/components/studio/noteFormat.ts";

/** Áp một lần định dạng lên chuỗi có dấu | đánh dấu đầu / cuối đoạn chọn -> chuỗi mới cũng đánh dấu đoạn chọn. */
function run(marked, kind) {
  const start = marked.indexOf("|");
  const end = marked.indexOf("|", start + 1) - 1;
  const text = marked.replace(/\|/g, "");
  const e = toggleFormat(text, start, end, kind);
  const next = text.slice(0, e.from) + e.insert + text.slice(e.to);
  return next.slice(0, e.selStart) + "|" + next.slice(e.selStart, e.selEnd) + "|" + next.slice(e.selEnd);
}

test("wrap the selection with each format, trimming spaces outside the marks", () => {
  assert.equal(run("Một |từ khoá| quan trọng", "bold"), "Một |**từ khoá**| quan trọng");
  assert.equal(run("Một| từ khoá |quan trọng", "italic"), "Một| *từ khoá* |quan trọng");
  assert.equal(run("|gạch chân|", "underline"), "|<u>gạch chân</u>|");
  assert.equal(run("bỏ |chữ này|", "strike"), "bỏ |~~chữ này~~|");
});

test("toggle off when the marks sit just outside or inside the selection", () => {
  assert.equal(run("Một **|từ khoá|** quan trọng", "bold"), "Một |từ khoá| quan trọng");
  assert.equal(run("Một |**từ khoá**| quan trọng", "bold"), "Một |từ khoá| quan trọng");
  assert.equal(run("<u>|x|</u>", "underline"), "|x|");
  assert.equal(run("~~|x|~~", "strike"), "|x|");
  assert.equal(run("*|x|*", "italic"), "|x|");
  // In nghiêng trên chữ đang in đậm: thêm dấu, không gỡ nhầm dấu đậm.
  assert.equal(run("**|x|**", "italic"), "**|*x*|**");
  assert.equal(run("***|x|***", "italic"), "**|x|**");
  assert.equal(run("***|x|***", "bold"), "*|x|*");
});

test("empty selection inserts a pair and puts the caret inside", () => {
  assert.equal(run("abc ||", "bold"), "abc **||**");
  assert.equal(run("||", "underline"), "<u>||</u>");
});

test("multi-line selections wrap each line and keep list / heading / quote markers outside", () => {
  assert.equal(
    run("|- một\n  2. hai\n\n> ba\n## bốn|", "bold"),
    "|- **một**\n  2. **hai**\n\n> **ba**\n## **bốn**|",
  );
  // Đoạn chọn bắt đầu giữa dòng: dòng đầu không coi "- " là gạch đầu dòng.
  assert.equal(run("x |- y\nz|", "strike"), "x |~~- y~~\n~~z~~|");
});

test("keyboard shortcuts", () => {
  const k = (key, o = {}) => shortcutFormat({ key, ctrlKey: true, metaKey: false, shiftKey: false, altKey: false, ...o });
  assert.equal(k("b"), "bold");
  assert.equal(k("I"), "italic");
  assert.equal(k("u"), "underline");
  assert.equal(k("x", { shiftKey: true }), "strike");
  assert.equal(k("x"), null);
  assert.equal(k("b", { altKey: true }), null);
  assert.equal(k("b", { ctrlKey: false, metaKey: true }), "bold");
  assert.equal(shortcutFormat({ key: "b", ctrlKey: false, metaKey: false, shiftKey: false, altKey: false }), null);
});
