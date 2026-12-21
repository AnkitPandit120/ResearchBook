// node --experimental-strip-types --test tests/sourcePick.test.mjs
import assert from "node:assert/strict";
import test from "node:test";
import {
  MAX_PICK,
  defaultPick,
  enabledIds,
  groupByFolder,
  pickPayload,
  pickProblem,
  readyOnly,
  resolvePick,
  sameIds,
  togglePick,
} from "../src/components/studio/sourcePick.ts";

const src = (id, enabled = true, status = "ready") => ({ id, title: id.toUpperCase(), status, enabled });
const list = [src("a"), src("b", false), src("c"), src("d", true, "processing"), src("e"), src("f", false, "error")];
const ready = readyOnly(list);

test("only processed sources can be picked; the default is what the Sources panel has enabled", () => {
  assert.deepEqual(ready.map((s) => s.id), ["a", "b", "c", "e"]);
  assert.deepEqual(enabledIds(ready), ["a", "c", "e"]);
  assert.deepEqual(defaultPick(ready), ["a", "c", "e"]);
  // Chạy mẫu trên một nguồn: chỉ nguồn đó, kể cả khi đang tắt; nguồn chưa sẵn sàng thì không chọn gì.
  assert.deepEqual(defaultPick(ready, "b"), ["b"]);
  assert.deepEqual(defaultPick(ready, "d"), []);
});

test("an untouched picker follows the default; explicit choices keep list order and drop vanished sources", () => {
  const defaults = defaultPick(ready);
  assert.deepEqual(resolvePick(ready, null, defaults), ["a", "c", "e"]);
  assert.deepEqual(resolvePick(ready, ["e", "zzz", "a"], defaults), ["a", "e"]);
  assert.deepEqual(resolvePick(ready, [], defaults), []);
});

test("toggling single sources and whole groups", () => {
  const sel = ["a", "c", "e"];
  assert.deepEqual(togglePick(ready, sel, ["c"], false), ["a", "e"]);
  assert.deepEqual(togglePick(ready, sel, ["b"], true), ["a", "b", "c", "e"]);
  assert.deepEqual(togglePick(ready, sel, ["a", "c", "e"], false), []);
  assert.deepEqual(togglePick(ready, [], ["e", "a"], true), ["a", "e"]);
  assert.deepEqual(sel, ["a", "c", "e"]);
});

test("source_ids are omitted when the choice equals the enabled sources, unless forced", () => {
  const on = enabledIds(ready);
  assert.equal(pickPayload(["e", "a", "c"], on), null);
  assert.deepEqual(pickPayload(["a", "e"], on), ["a", "e"]);
  assert.deepEqual(pickPayload(["a", "b", "c", "e"], on), ["a", "b", "c", "e"]);
  assert.deepEqual(pickPayload(["a", "c", "e"], on, true), ["a", "c", "e"]);
  assert.equal(pickPayload([], on), null);
  assert.ok(sameIds(["x", "y"], ["y", "x"]));
  assert.ok(!sameIds(["x"], ["x", "y"]));
});

test("a run needs at least one source and at most MAX_PICK sent ids", () => {
  assert.equal(pickProblem([], null), "empty");
  assert.equal(pickProblem(["a"], null), null);
  const many = Array.from({ length: MAX_PICK + 1 }, (_, i) => `s${i}`);
  assert.equal(pickProblem(many, many), "too_many");
  // Trùng các nguồn đang bật -> không gửi mã nào -> không vướng giới hạn.
  assert.equal(pickProblem(many, null), null);
  assert.equal(pickProblem(many.slice(0, MAX_PICK), many.slice(0, MAX_PICK)), null);
});

test("groups follow the folders, a source may sit in several folders, the rest go to the unfiled group", () => {
  const folders = [
    { id: "f1", name: "One", source_ids: ["c", "a"] },
    { id: "f2", name: "Two", source_ids: ["a", "zzz"] },
    { id: "f3", name: "Empty", source_ids: ["d"] },
  ];
  const groups = groupByFolder(ready, folders);
  assert.deepEqual(
    groups.map((g) => [g.folder?.id ?? null, g.items.map((s) => s.id)]),
    [
      ["f1", ["a", "c"]],
      ["f2", ["a"]],
      [null, ["b", "e"]],
    ],
  );
  assert.deepEqual(groupByFolder(ready, []).map((g) => [g.folder, g.items.length]), [[null, 4]]);
  assert.deepEqual(groupByFolder([], folders), []);
});
