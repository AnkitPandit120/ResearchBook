// node --experimental-strip-types --test tests/inlineTags.test.mjs
import assert from "node:assert/strict";
import test from "node:test";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { remarkInlineTags } from "../src/lib/inlineTags.ts";

const render = (md) =>
  renderToStaticMarkup(
    createElement(ReactMarkdown, { remarkPlugins: [[remarkGfm, { singleTilde: false }], remarkInlineTags] }, md),
  );

test("underline and strikethrough tags become real elements, nested formatting kept", () => {
  assert.equal(render("a <u>gạch chân</u> b"), "<p>a <u>gạch chân</u> b</p>");
  assert.equal(render("**<u>đậm gạch</u>** <ins>x</ins>"), "<p><strong><u>đậm gạch</u></strong> <u>x</u></p>");
  assert.equal(render("<s>y</s> <DEL>*z*</DEL> ~~w~~"), "<p><s>y</s> <s><em>z</em></s> <del>w</del></p>");
  assert.equal(render("- <u>ý</u> trong danh sách"), "<ul>\n<li><u>ý</u> trong danh sách</li>\n</ul>");
});

test("other HTML is not rendered, unclosed tags keep their text, single tilde is plain", () => {
  assert.equal(render("<b>t</b> <u>mở mà không đóng"), "<p>&lt;b&gt;t&lt;/b&gt; mở mà không đóng</p>");
  assert.equal(render("<u>a</s>"), "<p>a&lt;/s&gt;</p>");
  assert.equal(render("khoảng 10~20 người"), "<p>khoảng 10~20 người</p>");
});
