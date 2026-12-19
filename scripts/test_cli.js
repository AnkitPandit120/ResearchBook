#!/usr/bin/env node
"use strict";

const assert = require("assert");
const fs = require("fs");
const os = require("os");
const path = require("path");
const { spawnSync } = require("child_process");

const CLI = path.join(__dirname, "..", "bin", "rsbook.js");

function rsbook(home, args) {
  const r = spawnSync(process.execPath, [CLI, ...args], {
    env: { ...process.env, RESEARCHBOOK_HOME: home, RSBOOK_LANG: "vi" },
    encoding: "utf8",
  });
  return { code: r.status, out: `${r.stdout}${r.stderr}` };
}

const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "rb-cli-test-"));
let passed = 0;
const check = (name, fn) => {
  fn();
  passed += 1;
  console.log(`  ✓ ${name}`);
};

try {
  const userHome = rsbook(os.homedir(), ["lang", "en"]);
  check("12 từ chối thư mục người dùng làm thư mục dữ liệu", () => {
    assert.notStrictEqual(userHome.code, 0);
    assert.match(userHome.out, /không dùng làm thư mục dữ liệu được/);
    assert.ok(!fs.existsSync(path.join(os.homedir(), ".researchbook-home")));
  });

  const root = rsbook(path.parse(tmp).root, ["lang", "en"]);
  check("12 từ chối ổ đĩa gốc", () => assert.notStrictEqual(root.code, 0));

  const shared = path.join(tmp, "shared");
  fs.mkdirSync(shared);
  fs.writeFileSync(path.join(shared, "luan-van.docx"), "x");
  const r = rsbook(shared, ["lang", "en"]);
  check("12 từ chối thư mục đã có tệp lạ", () => {
    assert.notStrictEqual(r.code, 0);
    assert.match(r.out, /đã có tệp khác/);
    assert.ok(!fs.existsSync(path.join(shared, ".researchbook-home")));
    assert.deepStrictEqual(fs.readdirSync(shared), ["luan-van.docx"]);
  });

  const fresh = path.join(tmp, "fresh");
  const ok = rsbook(fresh, ["lang", "en"]);
  check("12 nhận thư mục mới", () => {
    assert.strictEqual(ok.code, 0, ok.out);
    assert.ok(fs.existsSync(path.join(fresh, ".researchbook-home")));
  });
  const again = rsbook(fresh, ["lang", "vi"]);
  check("12 dùng lại thư mục đã đánh dấu", () => assert.strictEqual(again.code, 0, again.out));

  console.log(`\n${passed} kiểm tra đạt.`);
} finally {
  fs.rmSync(tmp, { recursive: true, force: true });
}
