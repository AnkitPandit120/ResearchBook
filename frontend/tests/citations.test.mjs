import assert from "node:assert/strict";
import { test } from "node:test";
import { linkCitations, plainForCopy } from "../src/lib/citations.ts";

const valid = new Set([1, 2]);

test("citation links do not change inline code or fenced code", () => {
  const code = "`arr[0]`\n\n~~~python\nfirst = data[0]\nsecond = data[1]\n~~~";
  assert.equal(linkCitations(`${code}\n\nEvidence [1].`, valid, true), `${code}\n\nEvidence [1](#cite-1).`);
});

test("nested, indented and unclosed code blocks keep their text", () => {
  const code = "> ```python\n> arr[1]\n> ```\n\n    arr[0]\n\n```python\narr[1]";
  assert.equal(linkCitations(code, valid, true), code);
});

test("math intervals are preserved while prose citations are linked", () => {
  const text = "aged [18, 60] and x ∈ [0, 1]. Evidence [2].";
  assert.equal(linkCitations(text, valid, true), "aged [18, 60] and x ∈ [0, 1]. Evidence [2](#cite-2).");
});

test("copy removes prose citations while preserving code and both kinds of interval", () => {
  const code = "    first = data[0]\n    second = data[1]\n\n`arr[0]`";
  const text = "aged [18, 60] and x ∈ [0, 1]. Evidence [1, 2].";
  assert.equal(plainForCopy(`${code}\n\n${text}`, valid, true), `${code}\n\naged [18, 60] and x ∈ [0, 1]. Evidence.`);
});

test("existing citation groups and explicit links still render as before", () => {
  const text = "`arr[0]` Evidence [1][2][3][4] and [1](https://example.com).";
  assert.equal(
    linkCitations(text, new Set([1, 2, 3, 4]), true),
    "`arr[0]` Evidence [1–4](#cites-1.2.3.4) and [1](https://example.com).",
  );
});
