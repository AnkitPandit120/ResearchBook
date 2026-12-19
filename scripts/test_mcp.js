#!/usr/bin/env node
"use strict";

const assert = require("assert");
const fs = require("fs");
const http = require("http");
const os = require("os");
const path = require("path");
const { spawn } = require("child_process");

const CLI = path.join(__dirname, "..", "bin", "rsbook.js");
const seen = { retrieve: [], uploads: 0, uploadBytes: 0 };

function fakeBackend() {
  const srv = http.createServer((req, res) => {
    let body = Buffer.alloc(0);
    req.on("data", (d) => (body = Buffer.concat([body, d])));
    req.on("end", () => {
      const send = (code, obj) => {
        res.writeHead(code, { "Content-Type": "application/json" });
        res.end(JSON.stringify(obj));
      };
      const u = req.url;
      if (u === "/api/health") return send(200, { status: "ok", version: "test", schema_version: 99 });
      if (u === "/api/notebooks") return send(200, [{ id: "nb1", title: "Sổ thử", source_count: 1, updated_at: "x" }]);
      if (u === "/api/notebooks/nb1/retrieve") {
        seen.retrieve.push(JSON.parse(body.toString("utf8")));
        return send(200, { retrievers: ["fts"], chunks: [] });
      }
      if (u === "/api/notebooks/nb1/sources/upload") {
        seen.uploads += 1;
        seen.uploadBytes += body.length;
        return send(201, { created: [{ id: "s1", title: "ok", type: "text", status: "ready", enabled: true, chunk_count: 1 }], rejected: [] });
      }
      if (u === "/api/sources/s1") return send(200, { id: "s1", title: "ok", type: "text", status: "ready", enabled: true, chunk_count: 1 });
      send(404, { detail: "not found" });
    });
  });
  return new Promise((r) => srv.listen(0, "127.0.0.1", () => r(srv)));
}

function mcp(env, calls) {
  return new Promise((resolve, reject) => {
    const child = spawn(process.execPath, [CLI, "mcp"], {
      stdio: ["pipe", "pipe", "pipe"],
      env: { ...process.env, RESEARCHBOOK_MCP_AUTOSTART: "0", ...env },
    });
    let out = "";
    child.stdout.setEncoding("utf8");
    child.stdout.on("data", (d) => (out += d));
    child.on("error", reject);
    child.on("exit", () => {
      const byId = {};
      for (const line of out.split("\n").filter(Boolean)) {
        const m = JSON.parse(line);
        if (m.id != null) byId[m.id] = m;
      }
      resolve(calls.map((_, i) => byId[i + 2]));
    });
    const msgs = [{ jsonrpc: "2.0", id: 1, method: "initialize", params: { protocolVersion: "2025-06-18", capabilities: {}, clientInfo: { name: "t", version: "0" } } }];
    calls.forEach(([method, params], i) => msgs.push({ jsonrpc: "2.0", id: i + 2, method, params }));
    child.stdin.end(msgs.map((m) => JSON.stringify(m)).join("\n") + "\n");
  });
}

const call = (name, args) => ["tools/call", { name, arguments: args }];
const text = (r) => r.result.content[0].text;

async function main() {
  const srv = await fakeBackend();
  const url = `http://127.0.0.1:${srv.address().port}`;
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "rb-mcp-test-"));
  const allowed = path.join(tmp, "allowed");
  const outside = path.join(tmp, "outside");
  const hidden = path.join(allowed, ".ssh");
  for (const d of [allowed, outside, hidden]) fs.mkdirSync(d, { recursive: true });
  const ok = path.join(allowed, "ghi-chu.txt");
  fs.writeFileSync(ok, "Thăng Long năm 1010.");
  fs.writeFileSync(path.join(outside, "bi-mat.txt"), "không được đọc");
  fs.writeFileSync(path.join(hidden, "id_rsa"), "PRIVATE KEY");
  const big = path.join(allowed, "lon.txt");
  fs.writeFileSync(big, Buffer.alloc(2 * 1024 * 1024, 65));
  const env = { RESEARCHBOOK_URL: url, RESEARCHBOOK_MCP_FILE_DIRS: allowed, RESEARCHBOOK_MCP_MAX_FILE_MB: "1" };
  let passed = 0;
  const check = (name, fn) => {
    fn();
    passed += 1;
    console.log(`  ✓ ${name}`);
  };

  try {
    const r = await mcp(env, [
      call("search_notebook", { query: "Thăng Long", notebook: "nb1" }),
      call("search_notebook", { query: "Thăng Long" }),
      call("add_file_source", { notebook: "nb1", paths: [path.join(outside, "bi-mat.txt")], wait_seconds: 0 }),
      call("add_file_source", { notebook: "nb1", paths: [path.join(hidden, "id_rsa")], wait_seconds: 0 }),
      call("add_file_source", { notebook: "nb1", paths: [path.join(allowed, "..", "outside", "bi-mat.txt")], wait_seconds: 0 }),
      call("add_file_source", { notebook: "nb1", paths: [big], wait_seconds: 0 }),
      call("add_file_source", { notebook: "nb1", paths: Array.from({ length: 11 }, (_, i) => path.join(allowed, `f${i}.txt`)), wait_seconds: 0 }),
    ]);
    check("06 search_notebook (một notebook) gửi local_only", () => assert.strictEqual(seen.retrieve[0].local_only, true));
    check("06 search_notebook (mọi notebook) gửi local_only", () => assert.ok(seen.retrieve.length >= 2 && seen.retrieve.every((b) => b.local_only === true)));
    check("07 từ chối tệp ngoài thư mục được phép", () => assert.match(text(r[2]), /ngoài các thư mục được phép/));
    check("07 từ chối thư mục ẩn (.ssh)", () => assert.match(text(r[3]), /thư mục ẩn/));
    check("07 từ chối đường dẫn ../ thoát ra ngoài", () => assert.match(text(r[4]), /ngoài các thư mục được phép/));
    check("07 từ chối tệp quá dung lượng", () => assert.match(text(r[5]), /quá lớn/));
    check("07 từ chối quá 10 tệp", () => assert.match(text(r[6]), /Tối đa 10 tệp/));
    check("07 tệp bị từ chối không được gửi đi byte nào", () => assert.strictEqual(seen.uploads, 0));

    let linkOk = false;
    try {
      fs.symlinkSync(path.join(outside, "bi-mat.txt"), path.join(allowed, "lien-ket.txt"));
      linkOk = true;
    } catch {
      console.log("  - bỏ qua: không tạo được symlink trên máy này");
    }
    const r2 = await mcp(env, [
      call("add_file_source", { notebook: "nb1", paths: [ok], wait_seconds: 0 }),
      ...(linkOk ? [call("add_file_source", { notebook: "nb1", paths: [path.join(allowed, "lien-ket.txt")], wait_seconds: 0 })] : []),
    ]);
    check("07 tệp hợp lệ được tải lên", () => assert.ok(!r2[0].result.isError && seen.uploads === 1, text(r2[0])));
    if (linkOk) check("07 symlink trỏ ra ngoài bị từ chối", () => assert.match(text(r2[1]), /ngoài các thư mục được phép/));

    const r3 = await mcp({ RESEARCHBOOK_URL: "http://example.com:8000" }, [call("list_notebooks", {})]);
    check("07 không gửi tới backend ngoài máy này", () => assert.match(text(r3[0]), /không phải địa chỉ trên máy này/));
    const r4 = await mcp({ RESEARCHBOOK_URL: "http://user:pw@127.0.0.1:1" }, [call("list_notebooks", {})]);
    check("07 không nhận URL có tên đăng nhập", () => assert.ok(r4[0].result.isError));

    const r5 = await mcp({ ...env, RESEARCHBOOK_MCP_READONLY: "1" }, [["tools/list", {}], call("create_studio_note", { notebook: "nb1", task: "summary" })]);
    const names = r5[0].result.tools.map((t) => t.name);
    check("06 chỉ đọc: ẩn công cụ ghi và tốn phí", () => {
      for (const n of ["ask_notebook", "create_studio_note", "add_file_source", "create_note", "create_notebook"]) assert.ok(!names.includes(n), n);
      assert.ok(names.includes("search_notebook"));
      assert.ok(r5[1].result.isError);
    });
    console.log(`\n${passed} kiểm tra đạt.`);
  } finally {
    srv.close();
    fs.rmSync(tmp, { recursive: true, force: true });
  }
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
