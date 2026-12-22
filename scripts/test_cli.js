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

  const helpIn = (home, env) => {
    const clean = { ...process.env };
    for (const k of ["RSBOOK_LANG", "LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE"]) delete clean[k];
    const run = spawnSync(process.execPath, [CLI, "--help"], {
      env: { ...clean, RESEARCHBOOK_HOME: home, ...env },
      encoding: "utf8",
    });
    assert.strictEqual(run.status, 0, run.stderr);
    return run.stdout;
  };
  const EN = /start ResearchBook and open the browser/;
  const VI = /chạy ResearchBook và mở trình duyệt/;
  const none = path.join(tmp, "none");
  check("ngôn ngữ: C, POSIX và ngôn ngữ chưa hỗ trợ dùng tiếng Anh", () => {
    for (const LANG of ["C", "C.UTF-8", "POSIX", "en_US.UTF-8", "ja_JP.UTF-8"]) assert.match(helpIn(none, { LANG }), EN);
  });
  check("ngôn ngữ: theo ngôn ngữ của máy", () => {
    assert.match(helpIn(none, { LANG: "vi_VN.UTF-8" }), VI);
    assert.match(helpIn(none, { LANG: "en_US.UTF-8", LC_ALL: "vi_VN.UTF-8" }), VI);
    assert.match(helpIn(none, { LANG: "ja_JP.UTF-8", LANGUAGE: "ja:vi" }), VI);
    assert.ok(!fs.existsSync(none));
  });
  check("ngôn ngữ: lựa chọn đã lưu và RSBOOK_LANG được ưu tiên", () => {
    assert.match(helpIn(fresh, { LANG: "en_US.UTF-8" }), VI);
    assert.match(helpIn(fresh, { LANG: "vi_VN.UTF-8", RSBOOK_LANG: "en" }), EN);
  });
  check("ngôn ngữ: chọn lần đầu luôn báo cho trang web", () => {
    const first = path.join(tmp, "first");
    assert.strictEqual(rsbook(first, ["lang", "en"]).code, 0);
    assert.strictEqual(fs.readFileSync(path.join(first, ".lang-web"), "utf8"), "en");
  });

  console.log(`\n${passed} kiểm tra đạt.`);
} finally {
  fs.rmSync(tmp, { recursive: true, force: true });
}
