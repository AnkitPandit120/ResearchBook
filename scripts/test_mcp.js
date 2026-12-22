#!/usr/bin/env node
"use strict";

const assert = require("assert");
const fs = require("fs");
const http = require("http");
const os = require("os");
const path = require("path");
const { spawn } = require("child_process");

const CLI = path.join(__dirname, "..", "bin", "rsbook.js");
const seen = { retrieve: [], uploads: 0, uploadBytes: 0, deletes: [], chats: [], patches: [], studio: [] };
const NOTEBOOKS = [
  { id: "nb1", title: "Sổ thử", source_count: 1, updated_at: "x" },
  { id: "nb2", title: "Lịch sử Việt Nam", source_count: 0, updated_at: "x" },
  { id: "nb3", title: "Lịch sử thế giới", source_count: 0, updated_at: "x" },
  { id: "nb4", title: "Nhật ký riêng", source_count: 0, updated_at: "x", locked: true },
];
const SOURCE = { id: "s1", notebook_id: "nb1", title: "ok", type: "text", status: "ready", enabled: true, chunk_count: 1 };

function sse(res, events, delayMs = 0) {
  res.writeHead(200, { "Content-Type": "text/event-stream" });
  let i = 0;
  const next = () => {
    if (i >= events.length) return res.end();
    const [event, data] = events[i++];
    res.write(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`);
    setTimeout(next, delayMs);
  };
  next();
}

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
      if (req.method === "DELETE") {
        seen.deletes.push(u);
        res.writeHead(204);
        return res.end();
      }
      if (req.method === "PATCH") {
        seen.patches.push({ url: u, body: JSON.parse(body.toString("utf8")) });
        if (u === "/api/notebooks/nb2") return send(200, { ...NOTEBOOKS[1], ...JSON.parse(body.toString("utf8")) });
        if (u === "/api/notes/n1") return send(200, { id: "n1", notebook_id: "nb1", title: "Ghi chú", content: "x" });
      }
      if (u === "/api/health") return send(200, { status: "ok", version: "test", schema_version: 99 });
      if (u === "/api/budget") return send(200, { blocked: false });
      if (u === "/api/notebooks") return send(200, NOTEBOOKS);
      if (["/api/notebooks/nb2/notes", "/api/notebooks/nb2/chat-sessions", "/api/notebooks/nb2/sources"].includes(u)) return send(200, []);
      if (u === "/api/notes/n1") return send(200, { id: "n1", notebook_id: "nb1", kind: "manual", title: "Ghi chú", content: "Dòng đầu", updated_at: "x" });
      if (u === "/api/notebooks/nb1/chat") {
        seen.chats.push(JSON.parse(body.toString("utf8")));
        return sse(res, [
          ["start", { message_id: "m1", session_id: "cs1", model_label: "Thử" }],
          ["token", { text: "Năm 1010 " }],
          ["token", { text: "[1]." }],
          ["citations", { citations: [{ n: 1, chunk_id: 7, source_id: "s1", source_title: "ok", page: 3 }] }],
          ["usage", { cost_usd: 0.0012 }],
          ["done", { message_id: "m1", status: "done" }],
        ], 150);
      }
      if (u.startsWith("/api/notebooks/nb1/studio/")) {
        seen.studio.push({ task: u.split("/").pop(), body: JSON.parse(body.toString("utf8")) });
        return sse(res, [
          ["start", { task: "presentation", title: "Bản trình bày" }],
          ["progress", { stage: "write", done: 0, total: 1, message: "Đang viết kết quả…" }],
          ["token", { text: "# Deck\n\n## Trang 1\n- Ý [1]" }],
          ["usage", { cost_usd: 0.002 }],
          ["done", { note_id: "n9", note: { id: "n9", kind: "presentation", title: "Bản trình bày 6 trang chiếu", content: "# Deck\n\n## Trang 1\n- Ý [1]" } }],
        ]);
      }
      if (u === "/api/notebooks/nb1/retrieve") {
        seen.retrieve.push(JSON.parse(body.toString("utf8")));
        return send(200, { retrievers: ["fts"], chunks: [] });
      }
      if (u === "/api/notebooks/nb1/sources/upload") {
        seen.uploads += 1;
        seen.uploadBytes += body.length;
        return send(201, { created: [{ id: "s1", title: "ok", type: "text", status: "ready", enabled: true, chunk_count: 1 }], rejected: [] });
      }
      if (u === "/api/sources/s1") return send(200, SOURCE);
      if (u === "/api/sources/s2") return send(200, { ...SOURCE, id: "s2", notebook_id: "nb4" });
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

function session(env) {
  const child = spawn(process.execPath, [CLI, "mcp"], {
    stdio: ["pipe", "pipe", "pipe"],
    env: { ...process.env, RESEARCHBOOK_MCP_AUTOSTART: "0", ...env },
  });
  const waiting = new Map();
  let buf = "";
  let id = 1;
  child.stdout.setEncoding("utf8");
  child.stdout.on("data", (d) => {
    buf += d;
    let nl;
    while ((nl = buf.indexOf("\n")) !== -1) {
      const m = JSON.parse(buf.slice(0, nl));
      buf = buf.slice(nl + 1);
      if (m.id != null && waiting.has(m.id)) {
        waiting.get(m.id)(m);
        waiting.delete(m.id);
      }
    }
  });
  const request = (method, params) =>
    new Promise((resolve) => {
      const msgId = ++id;
      waiting.set(msgId, resolve);
      child.stdin.write(`${JSON.stringify({ jsonrpc: "2.0", id: msgId, method, params })}\n`);
    });
  child.stdin.write(`${JSON.stringify({ jsonrpc: "2.0", id: 1, method: "initialize", params: { protocolVersion: "2025-06-18", capabilities: {}, clientInfo: { name: "t", version: "0" } } })}\n`);
  return {
    tool: (name, args) => request("tools/call", { name, arguments: args }),
    close: () => new Promise((resolve) => {
      child.on("exit", resolve);
      child.stdin.end();
    }),
  };
}

function runCli(args, env) {
  const { spawnSync } = require("child_process");
  return spawnSync(process.execPath, [CLI, ...args], { encoding: "utf8", env: { ...process.env, RSBOOK_LANG: "vi", ...env } });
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
    check("06 chỉ đọc: ẩn cả công cụ sửa, xoá, hỏi mọi notebook", () => {
      for (const n of ["delete_notebook", "delete_source", "delete_note", "update_note", "update_source", "update_notebook", "ask_all_notebooks"]) {
        assert.ok(!names.includes(n), n);
      }
      assert.ok(names.includes("wait_sources") && names.includes("server_info"));
    });

    const studioTool = r5.length && (await mcp(env, [["tools/list", {}]]))[0].result.tools.find((t) => t.name === "create_studio_note");
    check("13 Studio: có report / presentation, bỏ outline / timeline", () => {
      const tasks = studioTool.inputSchema.properties.task.enum;
      for (const k of ["summary", "report", "presentation", "custom"]) assert.ok(tasks.includes(k), k);
      for (const k of ["outline", "timeline"]) assert.ok(!tasks.includes(k), k);
      assert.match(studioTool.description, /presentation/);
    });
    const r13 = await mcp(env, [
      call("create_studio_note", { notebook: "nb1", task: "report" }),
      call("create_studio_note", { notebook: "nb1", task: "presentation", topic: "  " }),
      call("create_studio_note", { notebook: "nb1", task: "timeline", topic: "x" }),
      call("create_studio_note", { notebook: "nb1", task: "presentation", topic: "Hai mốc lịch sử", count: 6 }),
    ]);
    check("13 Studio: report / presentation cần topic, timeline bị từ chối, không gọi máy chủ", () => {
      assert.match(text(r13[0]), /report cần topic/);
      assert.match(text(r13[1]), /presentation cần topic/);
      assert.match(text(r13[2]), /task phải là một trong/);
      assert.strictEqual(seen.studio.length, 1);
    });
    check("13 Studio: tạo bản trình bày gửi đúng topic + count", () => {
      assert.ok(!r13[3].result.isError, text(r13[3]));
      assert.deepStrictEqual(seen.studio[0], { task: "presentation", body: { topic: "Hai mốc lịch sử", count: 6 } });
      assert.strictEqual(r13[3].result.structuredContent.kind, "presentation");
      assert.match(text(r13[3]), /## Trang 1/);
    });

    const r6 = await mcp(env, [
      call("list_sources", { notebook: "lich su viet" }),
      call("list_sources", { notebook: "Lịch sử" }),
      call("list_sources", { notebook: "su viet nam xua" }),
      call("list_sources", { notebook: "nhat ky" }),
      call("list_sources", { notebook: "khong co" }),
    ]);
    check("08 tìm notebook không cần gõ dấu", () => assert.strictEqual(r6[0].result.structuredContent.notebook.id, "nb2"));
    check("08 tên trùng nhiều notebook báo AMBIGUOUS", () => {
      assert.ok(r6[1].result.isError);
      assert.strictEqual(r6[1].result.structuredContent.error.code, "AMBIGUOUS");
      assert.match(text(r6[1]), /nb2/);
      assert.match(text(r6[1]), /nb3/);
    });
    check("08 gõ gần đúng thì gợi ý tên", () => assert.match(text(r6[2]), /Có phải: "Lịch sử Việt Nam" \(nb2\)/));
    check("08 notebook có mật khẩu vẫn bị chặn", () => assert.strictEqual(r6[3].result.structuredContent.error.code, "LOCKED"));
    check("08 lỗi có mã và cờ thử lại", () => {
      const e = r6[4].result.structuredContent.error;
      assert.strictEqual(e.code, "NOT_FOUND");
      assert.strictEqual(e.retriable, false);
      assert.match(text(r6[4]), /\[NOT_FOUND\]/);
    });

    const r7 = await mcp(env, [
      call("delete_notebook", { notebook: "lich su viet nam" }),
      call("delete_notebook", { notebook: "lich su viet nam", confirm: true }),
      call("delete_source", { source_id: "s1" }),
      call("delete_note", { note_id: "n1" }),
      call("delete_source", { source_id: "s2", confirm: true }),
    ]);
    check("09 xoá: lần đầu chỉ xem trước, không gọi DELETE", () => {
      assert.strictEqual(r7[0].result.structuredContent.status, "needs_confirmation");
      assert.match(text(r7[0]), /CHƯA xoá/);
      assert.strictEqual(r7[2].result.structuredContent.status, "needs_confirmation");
      assert.strictEqual(r7[3].result.structuredContent.status, "needs_confirmation");
    });
    check("09 xoá thật bằng tên bị từ chối", () => assert.match(text(r7[1]), /cần đúng id/));
    check("09 không xoá nguồn trong notebook có mật khẩu", () => assert.strictEqual(r7[4].result.structuredContent.error.code, "LOCKED"));
    check("09 chưa có lệnh DELETE nào được gửi", () => assert.deepStrictEqual(seen.deletes, []));
    const r8 = await mcp(env, [
      call("delete_notebook", { notebook: "nb2", confirm: true }),
      call("delete_note", { note_id: "n1", confirm: true }),
      call("update_notebook", { notebook: "nb2", title: "Sử Việt" }),
      call("update_note", { note_id: "n1", append: "Dòng thêm" }),
    ]);
    check("09 xoá thật bằng id", () => {
      assert.strictEqual(r8[0].result.structuredContent.status, "deleted");
      // Các lệnh trong một lượt chạy song song: thứ tự hai lệnh DELETE không cố định.
      assert.deepStrictEqual([...seen.deletes].sort(), ["/api/notebooks/nb2", "/api/notes/n1"]);
    });
    check("10 sửa notebook và nối thêm vào ghi chú", () => {
      assert.strictEqual(r8[2].result.structuredContent.status, "updated");
      // Hai lệnh sửa cũng chạy song song: tìm theo địa chỉ, không theo thứ tự.
      const nbPatch = seen.patches.find((p) => p.url === "/api/notebooks/nb2");
      const notePatch = seen.patches.find((p) => p.url !== "/api/notebooks/nb2");
      assert.deepStrictEqual(nbPatch, { url: "/api/notebooks/nb2", body: { title: "Sử Việt" } });
      assert.strictEqual(notePatch.body.content, "Dòng đầu\n\nDòng thêm");
    });

    const s = session(env);
    const started = await s.tool("ask_notebook", { notebook: "so thu", question: "Năm nào?", session: "cs1", background: true });
    const taskId = started.result.structuredContent.task_id;
    const early = await s.tool("task_status", { task_id: taskId, wait_seconds: 0 });
    const done = await s.tool("task_status", { task_id: taskId, wait_seconds: 10 });
    const listed = await s.tool("task_status", {});
    const cancelled = await s.tool("cancel_task", { task_id: taskId });
    await s.close();
    check("11 chạy nền trả task_id ngay", () => {
      assert.strictEqual(started.result.structuredContent.status, "started");
      assert.ok(taskId);
      assert.strictEqual(early.result.structuredContent.status, "running");
    });
    check("11 task_status chờ và trả câu trả lời", () => {
      assert.strictEqual(done.result.structuredContent.status, "done");
      assert.match(text(done), /Năm 1010 \[1\]\./);
      assert.strictEqual(done.result.structuredContent.result.session_id, "cs1");
      assert.strictEqual(seen.chats[0].session_id, "cs1");
      assert.ok(!("background" in seen.chats[0]));
    });
    check("11 liệt kê và huỷ tác vụ đã xong", () => {
      assert.strictEqual(listed.result.structuredContent.tasks.length, 1);
      assert.strictEqual(cancelled.result.structuredContent.status, "already_finished");
    });

    const home = path.join(tmp, "home");
    const homeEnv = { USERPROFILE: home, HOME: home, APPDATA: path.join(home, "AppData", "Roaming") };
    const cursorFile = path.join(home, ".cursor", "mcp.json");
    fs.mkdirSync(path.dirname(cursorFile), { recursive: true });
    fs.writeFileSync(cursorFile, JSON.stringify({ mcpServers: { khac: { command: "x" }, researchbook: { command: "cu", env: { RESEARCHBOOK_MCP_READONLY: "1" } } } }));
    const i1 = runCli(["mcp", "install", "cursor"], homeEnv);
    const i2 = runCli(["mcp", "install", "cursor"], homeEnv);
    check("12 mcp install giữ máy chủ khác và biến env cũ, có bản sao lưu", () => {
      assert.strictEqual(i1.status, 0, i1.stderr);
      const cfg = JSON.parse(fs.readFileSync(cursorFile, "utf8"));
      assert.deepStrictEqual(cfg.mcpServers.khac, { command: "x" });
      assert.strictEqual(cfg.mcpServers.researchbook.command, process.execPath);
      assert.deepStrictEqual(cfg.mcpServers.researchbook.env, { RESEARCHBOOK_MCP_READONLY: "1" });
      assert.ok(fs.existsSync(`${cursorFile}.researchbook.bak`));
      assert.match(i2.stdout, /đã có sẵn/);
    });
    const e1 = runCli(["mcp", "install", "cursor"], { ...homeEnv, RSBOOK_LANG: "en" });
    const e2 = runCli(["mcp", "config"], { ...homeEnv, RSBOOK_LANG: "en" });
    check("12 mcp install / config nói cùng ngôn ngữ với rsbook", () => {
      assert.match(e1.stdout, /^ResearchBook is already in .*mcp\.json\n$/);
      assert.strictEqual(e2.status, 0, e2.stderr);
      assert.ok(!/[ăâđêôơưĂÂĐÊÔƠƯạ-ỹẠ-Ỹ]/.test(e2.stdout.replaceAll(process.execPath, "").replaceAll(tmp, "")), e2.stdout);
    });
    const agNew = path.join(home, ".gemini", "config", "mcp_config.json");
    const agOld = path.join(home, ".gemini", "antigravity", "mcp_config.json");
    fs.mkdirSync(path.dirname(agOld), { recursive: true });
    fs.writeFileSync(agOld, "{}");
    const a1 = runCli(["mcp", "install", "antigravity"], homeEnv);
    fs.mkdirSync(path.dirname(agNew), { recursive: true });
    const a2 = runCli(["mcp", "install", "antigravity"], homeEnv);
    check("12 mcp install antigravity ghi vào tệp bản Antigravity đang dùng", () => {
      assert.strictEqual(a1.status, 0, a1.stderr);
      assert.ok(JSON.parse(fs.readFileSync(agOld, "utf8")).mcpServers.researchbook);
      assert.strictEqual(a2.status, 0, a2.stderr);
      assert.ok(JSON.parse(fs.readFileSync(agNew, "utf8")).mcpServers.researchbook);
    });
    const codexFile = path.join(home, ".codex", "config.toml");
    fs.mkdirSync(path.dirname(codexFile), { recursive: true });
    fs.writeFileSync(codexFile, 'model = "x"\n\n[mcp_servers.researchbook]\ncommand = "cu"\n\n[mcp_servers.researchbook.env]\nA = "1"\n\n[mcp_servers.khac]\ncommand = "y"\n');
    const i3 = runCli(["mcp", "install", "codex"], homeEnv);
    check("12 mcp install codex thay đúng bảng researchbook", () => {
      assert.strictEqual(i3.status, 0, i3.stderr);
      const toml = fs.readFileSync(codexFile, "utf8");
      assert.ok(toml.includes(`command = ${JSON.stringify(process.execPath)}`));
      assert.ok(!toml.includes('command = "cu"'));
      assert.ok(toml.includes('[mcp_servers.researchbook.env]\nA = "1"'));
      assert.ok(toml.includes('[mcp_servers.khac]\ncommand = "y"'));
      assert.ok(toml.startsWith('model = "x"'));
    });
    const badFile = path.join(home, ".gemini", "settings.json");
    fs.mkdirSync(path.dirname(badFile), { recursive: true });
    fs.writeFileSync(badFile, '{ // chú thích\n "a": 1 }');
    const i4 = runCli(["mcp", "install", "gemini"], homeEnv);
    check("12 mcp install không ghi đè tệp JSON có chú thích", () => {
      assert.strictEqual(i4.status, 1);
      assert.strictEqual(fs.readFileSync(badFile, "utf8"), '{ // chú thích\n "a": 1 }');
    });

    // Issue #38: search_notebook over all notebooks must not swallow errors
    const makeErrServer = (failIds, failStatus = 500) => new Promise((resolve) => {
      const s = http.createServer((req, res) => {
        const send = (code, obj) => {
          res.writeHead(code, { "Content-Type": "application/json" });
          res.end(JSON.stringify(obj));
        };
        if (req.url === "/api/notebooks") {
          return send(200, [
            { id: "a", title: "Alpha", source_count: 1, updated_at: "x" },
            { id: "b", title: "Beta", source_count: 1, updated_at: "x" },
          ]);
        }
        const m = req.url.match(/^\/api\/notebooks\/([^/]+)\/retrieve$/);
        if (m) {
          if (failIds.includes(m[1])) return send(failStatus, { detail: "boom" });
          const top = m[1] === "a" ? 0.9 : 0.5;
          return send(200, {
            retrievers: ["fts"],
            chunks: [0, 1].map((i) => ({ chunk_id: i + 1, source_id: "s1", source_title: "Doc", content: `hit ${m[1]}${i}`, score: top - i * 0.1 })),
          });
        }
        return send(404, { detail: "not found" });
      });
      s.listen(0, "127.0.0.1", () => resolve({ s, url: `http://127.0.0.1:${s.address().port}` }));
    });

    const allFail = await makeErrServer(["a", "b"]);
    try {
      const rf = await mcp({ RESEARCHBOOK_URL: allFail.url }, [call("search_notebook", { query: "test" })]);
      check("38 search_notebook trả lỗi khi tất cả notebook thất bại", () => {
        assert.strictEqual(rf[0].result.isError, true, text(rf[0]));
        assert.match(text(rf[0]), /Alpha/);
        assert.match(text(rf[0]), /Beta/);
      });
    } finally {
      allFail.s.close();
    }

    const busy = await makeErrServer(["a", "b"], 429);
    try {
      const rb = await mcp({ RESEARCHBOOK_URL: busy.url }, [call("search_notebook", { query: "test" })]);
      check("38 search_notebook giữ mã lỗi khi mọi notebook lỗi giống nhau", () => {
        assert.strictEqual(rb[0].result.structuredContent.error.code, "RATE_LIMITED");
        assert.strictEqual(rb[0].result.structuredContent.error.retriable, true);
      });
    } finally {
      busy.s.close();
    }

    const allOk = await makeErrServer([]);
    try {
      const ro = await mcp({ RESEARCHBOOK_URL: allOk.url }, [call("search_notebook", { query: "test" })]);
      check("38 search_notebook xen kẽ kết quả của các notebook theo thứ hạng", () => {
        const order = ro[0].result.structuredContent.chunks.map((c) => c.content);
        assert.deepStrictEqual(order, ["hit a0", "hit b0", "hit a1", "hit b1"]);
      });
    } finally {
      allOk.s.close();
    }

    const partialFail = await makeErrServer(["b"]);
    try {
      const rp = await mcp({ RESEARCHBOOK_URL: partialFail.url }, [call("search_notebook", { query: "test" })]);
      check("38 search_notebook trả kết quả và nêu notebook lỗi khi thất bại một phần", () => {
        assert.ok(!rp[0].result.isError, text(rp[0]));
        assert.match(text(rp[0]), /hit/);
        assert.match(text(rp[0]), /Beta/);
        assert.strictEqual(rp[0].result.structuredContent.failed_notebooks.length, 1);
        assert.strictEqual(rp[0].result.structuredContent.failed_notebooks[0].id, "b");
      });
    } finally {
      partialFail.s.close();
    }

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
