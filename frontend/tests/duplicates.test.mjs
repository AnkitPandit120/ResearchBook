import assert from "node:assert/strict";
import test from "node:test";
import { findUrlDuplicate, normalizeUrl, splitDuplicateFiles } from "../src/components/sources/duplicates.ts";

test("tracking parameters, www, fragments and trailing slashes are ignored", () => {
  const base = normalizeUrl("https://example.com/a/b?x=1&y=2");
  for (const url of [
    "http://www.example.com/a/b/?y=2&x=1#top",
    "example.com/a/b?x=1&utm_source=mail&y=2&fbclid=abc",
    "HTTPS://EXAMPLE.COM/a/b?x=1&y=2&gclid=z",
  ]) {
    assert.equal(normalizeUrl(url), base);
  }
  assert.notEqual(normalizeUrl("https://example.com/a/b?x=2&y=2"), base);
  assert.notEqual(normalizeUrl("https://example.com/A/b?x=1&y=2"), base);
});

test("every YouTube link form maps to the same video", () => {
  const key = normalizeUrl("https://www.youtube.com/watch?v=dQw4w9WgXcQ");
  assert.equal(key, "youtube:dQw4w9WgXcQ");
  for (const url of [
    "https://youtu.be/dQw4w9WgXcQ?si=xyz",
    "https://m.youtube.com/watch?feature=share&v=dQw4w9WgXcQ&t=42",
    "https://www.youtube.com/shorts/dQw4w9WgXcQ",
    "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ",
  ]) {
    assert.equal(normalizeUrl(url), key);
  }
});

const sources = [
  { id: "1", title: "Bài báo", url: "https://example.com/post/", original_name: null, status: "ready" },
  { id: "2", title: "Quy định", url: null, original_name: "Quy định.pdf", status: "ready" },
  { id: "3", title: "Lỗi", url: "https://failed.example.com", original_name: "broken.pdf", status: "error" },
];

test("url duplicates are found and failed sources are skipped", () => {
  assert.equal(findUrlDuplicate("example.com/post?utm_medium=x", sources)?.id, "1");
  assert.equal(findUrlDuplicate("https://failed.example.com/", sources), null);
  assert.equal(findUrlDuplicate("https://other.example.com/post", sources), null);
  assert.equal(findUrlDuplicate("https://example.com/post", undefined), null);
});

test("file names match across Unicode normalization and case", () => {
  const decomposed = "Quy định.pdf".normalize("NFD").toUpperCase();
  const files = [{ name: decomposed }, { name: "new.pdf" }, { name: "broken.pdf" }];
  const { fresh, dupes } = splitDuplicateFiles(files, sources);
  assert.deepEqual(fresh.map((f) => f.name), ["new.pdf", "broken.pdf"]);
  assert.equal(dupes.length, 1);
  assert.equal(dupes[0].source.id, "2");
});
