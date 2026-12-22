import assert from "node:assert/strict";
import { test } from "node:test";
import { matchLang } from "../src/i18n/detect.ts";

const SUPPORTED = ["vi", "en", "fr", "zh", "es", "de"];
const detect = (...preferred) => matchLang(preferred, SUPPORTED, "en");

test("nhận ngôn ngữ của trình duyệt, kể cả có mã vùng", () => {
  assert.equal(detect("vi-VN", "en-US"), "vi");
  assert.equal(detect("en-US", "vi"), "en");
  assert.equal(detect("zh-Hant-TW"), "zh");
  assert.equal(detect("FR"), "fr");
});

test("bỏ qua ngôn ngữ chưa hỗ trợ và lấy ngôn ngữ kế tiếp", () => {
  assert.equal(detect("ja-JP", "de-DE", "en"), "de");
});

test("không khớp ngôn ngữ nào thì dùng tiếng Anh", () => {
  assert.equal(detect("ja-JP", "ko"), "en");
  assert.equal(detect(), "en");
});
