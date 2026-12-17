#!/usr/bin/env node
/*
 * rsbook - lệnh chạy ResearchBook (cài bằng: npm i -g researchbook).
 *
 *   rsbook                 chạy ResearchBook và mở trình duyệt (menu: mở web, xem nhật ký, tắt)
 *   rsbook stop            tắt ResearchBook đang chạy ở cửa sổ khác
 *   rsbook status          đang chạy không, phiên bản, thư mục dữ liệu
 *   rsbook update          cập nhật lên bản mới nhất
 *   rsbook uninstall       xoá TOÀN BỘ dữ liệu (sổ tay, API key, bộ cài thêm) rồi gỡ chương trình
 *   rsbook report          tạo tệp báo lỗi (phiên bản, nhật ký - đã xoá key) để gửi người hỗ trợ
 *
 * Mọi thứ của người dùng nằm trong ~/.researchbook (đổi bằng biến RESEARCHBOOK_HOME): Python riêng (tải ở lần chạy
 * đầu), môi trường thư viện, cấu hình + key (.env), dữ liệu sổ tay, bộ cài thêm, nhật ký. Công cụ cài đặt uv (~32 MB)
 * chỉ được tải khi cần cài thư viện (lần đầu, thư viện lõi đổi sau cập nhật) rồi xoá khi xong phiên. Thư mục chương trình
 * (do npm quản lý) không bị ghi gì - cập nhật / gỡ bằng npm không đụng tới dữ liệu.
 *
 * Phần máy chủ (FastAPI) do scripts/launcher.py chạy - giống start.bat, với --home <thư mục dữ liệu>.
 */
"use strict";

const fs = require("fs");
const os = require("os");
const path = require("path");
const crypto = require("crypto");
const http = require("http");
const https = require("https");
const readline = require("readline");
const { spawn, spawnSync } = require("child_process");

const PKG_DIR = path.resolve(__dirname, "..");
const PKG = JSON.parse(fs.readFileSync(path.join(PKG_DIR, "package.json"), "utf8"));
const IS_WIN = process.platform === "win32";
const HOME = path.resolve(process.env.RESEARCHBOOK_HOME || path.join(os.homedir(), ".researchbook"));
const MARKER = path.join(HOME, ".researchbook-home");
const RUN_FILE = path.join(HOME, "run.json");
const VERSION_FILE = path.join(HOME, ".version");
const PYTHON_FILE = path.join(HOME, ".python"); // đường dẫn Python riêng (khỏi cần uv để tìm lại)
const VENV_PY = path.join(HOME, "venv", IS_WIN ? "Scripts/python.exe" : "bin/python");
const LOG_DIR = path.join(HOME, "logs");
const LOG_FILE = path.join(LOG_DIR, "researchbook.log");
const LAUNCHER = path.join(PKG_DIR, "scripts", "launcher.py");
const PY_VERSION = "3.12";
const RESTART_CODE = 75;
const UPDATE_CODE = 76;
const LOG_MAX_BYTES = 2 * 1024 * 1024;
// Nơi hỏi bản mới và gói cài khi cập nhật (đổi được để thử trên máy / dùng registry riêng).
const REGISTRY = (process.env.RESEARCHBOOK_REGISTRY || "https://registry.npmjs.org").replace(/\/+$/, "");
const UPDATE_SPEC = process.env.RESEARCHBOOK_UPDATE_SPEC || `${PKG.name}@latest`;

// ------------------------------------------------------------------ in ra màn hình

const TTY = !!process.stdout.isTTY;
const c = (code) => (s) => (TTY ? `\x1b[${code}m${s}\x1b[0m` : String(s));
const copper = (s) => (TTY ? `\x1b[38;2;202;122;94m${s}\x1b[0m` : String(s));
const bold = c("1");
const dim = c("2");
const green = c("32");
const red = c("31");
const yellow = c("33");

// Màn hình tương tác: mọi dòng in ra TRƯỚC giao diện chính (logo lúc chờ, tiến trình cài lần đầu, thông báo khởi động)
// là tạm - đếm lại để xoá đi khi máy chủ sẵn sàng, chỉ còn khung logo + Server + menu.
let transientLines = 0;
function line(text = "") {
  console.log(text);
  transientLines += String(text).split("\n").length;
}
function say(msg) {
  line(`${copper("●")} ${msg}`);
}
function warn(msg) {
  line(`${yellow("!")} ${msg}`);
}
/** Xoá các dòng tạm (nếu còn nằm trong màn hình; trôi quá thì để nguyên cho khỏi xoá nhầm). */
function clearTransient() {
  const rows = process.stdout.rows || 0;
  if (TTY && transientLines > 0 && (!rows || transientLines < rows)) process.stdout.write(`\x1b[${transientLines}A\x1b[0J`);
  transientLines = 0;
}
function fail(msg, code = 1) {
  console.error(`${red("✖")} ${msg}`);
  process.exit(code);
}

const LOGO = [
  "█▀▀█ █▀▀ █▀▀ █▀▀ ▄▀▀▄ █▀▀█ █▀▀ █  █ █▀▀▄ █▀▀█ █▀▀█ █ ▄▀",
  "█▄▄▀ █▀▀ ▀▀█ █▀▀ █▄▄█ █▄▄▀ █   █▀▀█ █▀▀▄ █  █ █  █ █▀▄ ",
  "█  █ █▄▄ ▄▄█ █▄▄ █  █ █  █ █▄▄ █  █ █▄▄▀ █▄▄█ █▄▄█ █  █",
];
const RULE = "═".repeat(LOGO[0].length);
const TAGLINE = () => `${dim("Sổ tay nghiên cứu chạy trên máy của bạn")}  ${dim("·")}  ${bold("v" + shortVersion(PKG.version))}`;

/** Logo lúc đang khởi động / cài (giao diện chính thay nó bằng khung có địa chỉ Server). */
function banner() {
  line("");
  for (const l of LOGO) line("  " + copper(l));
  line("");
  line("  " + TAGLINE());
  line("");
}

/** Giao diện chính: khung logo + địa chỉ máy chủ (menu in ngay dưới). */
function header(url) {
  console.log("");
  console.log("  " + dim(RULE));
  for (const l of LOGO) console.log("  " + copper(l));
  console.log("");
  console.log("  " + TAGLINE());
  console.log(`  Server: ${bold(url)}`);
  console.log("  " + dim(RULE));
  console.log("");
}

// ------------------------------------------------------------------ tiến trình cài lần đầu

const SIZE = { uv: 20, python: 25, libs: 15 };              // MB tải về (hiện cho người dùng)
const EXPECT = { python: 71 * 1024 ** 2, libs: 49 * 1024 ** 2 }; // dung lượng sau khi cài (đo 12/2026, Windows x64)
let installHeaderShown = false;

/** Dòng tiêu đề "Đang cài..." (một lần), tổng dung lượng các phần còn phải tải. */
function installHeader(parts) {
  if (installHeaderShown) return;
  installHeaderShown = true;
  const mb = parts.reduce((s, k) => s + SIZE[k], 0);
  say(`Đang cài các thành phần (~${mb} MB, chỉ lần đầu):`);
}

/** Một dòng: "- Python (~25 MB)  ██████░░░░  60%" - vẽ lại tại chỗ, không xuống dòng. */
class Progress {
  constructor(label, sizeMb) {
    this.text = `  - ${label} (~${sizeMb} MB)`.padEnd(32);
    this.frac = 0;
    this.closed = false;
    if (TTY) process.stdout.write(this.render());
    else console.log(this.text.trimEnd() + "...");
  }

  render() {
    const width = 24;
    const fill = Math.round(this.frac * width);
    const pct = `${Math.floor(this.frac * 100)}%`.padStart(4);
    return `\r\x1b[2K${this.text} ${copper("█".repeat(fill))}${dim("░".repeat(width - fill))} ${pct}`;
  }

  update(frac) {
    if (this.closed) return;
    this.frac = Math.max(this.frac, Math.min(frac, 0.99)); // 100% chỉ khi xong thật
    if (TTY) process.stdout.write(this.render());
  }

  /** Theo dõi một thư mục lớn dần tới dung lượng dự kiến (cài không báo tiến độ). */
  watch(dir, expected) {
    this.timer = setInterval(() => this.update(dirSize(dir) / expected), 400);
  }

  done() {
    if (this.closed) return;
    clearInterval(this.timer);
    this.frac = 1;
    this.closed = true;
    if (TTY) process.stdout.write(this.render() + "\n");
    transientLines += 1;
  }

  fail() {
    if (this.closed) return;
    clearInterval(this.timer);
    this.closed = true;
    if (TTY) process.stdout.write("\n");
    transientLines += 1;
  }
}

function shortVersion(v) {
  return /^\d+\.\d+\.0$/.test(v) ? v.replace(/\.0$/, "") : v;
}

function versionTuple(v) {
  const nums = (String(v).split("-")[0].match(/\d+/g) || []).slice(0, 3).map(Number);
  while (nums.length < 3) nums.push(0);
  return nums;
}

function isNewer(a, b) {
  const x = versionTuple(a);
  const y = versionTuple(b);
  for (let i = 0; i < 3; i++) if (x[i] !== y[i]) return x[i] > y[i];
  return false;
}

function formatSize(bytes) {
  if (bytes >= 1024 ** 3) return `${(bytes / 1024 ** 3).toFixed(1)} GB`;
  return `${Math.round(bytes / 1024 ** 2)} MB`;
}

function dirSize(dir) {
  let total = 0;
  let entries;
  try {
    entries = fs.readdirSync(dir, { withFileTypes: true });
  } catch {
    return 0;
  }
  for (const e of entries) {
    const p = path.join(dir, e.name);
    try {
      if (e.isDirectory()) total += dirSize(p);
      else if (e.isFile()) total += fs.statSync(p).size;
    } catch {
      /* bỏ qua tệp đang bị khoá */
    }
  }
  return total;
}

// ------------------------------------------------------------------ uv + Python (lần chạy đầu)

// Biến của Python / môi trường khác trên máy (vd. PYTHONHOME do một bản Python cũ đặt, venv / conda đang bật) không được
// lọt vào Python riêng của ResearchBook: lọt vào là Python riêng chạy sai thư viện hoặc không khởi động được.
const FOREIGN_ENV = new Set(["PYTHONHOME", "PYTHONPATH", "PYTHONSTARTUP", "PYTHONUSERBASE", "VIRTUAL_ENV", "CONDA_PREFIX",
  "CONDA_DEFAULT_ENV", "PIP_REQUIRE_VIRTUALENV"]);

function uvEnv() {
  const env = {};
  for (const [k, v] of Object.entries(process.env)) if (!FOREIGN_ENV.has(k.toUpperCase())) env[k] = v;
  return {
    ...env,
    PYTHONNOUSERSITE: "1",   // không nạp thư viện cài riêng cho người dùng của Python khác
    UV_PYTHON_INSTALL_DIR: path.join(HOME, "python"),
    UV_PYTHON_PREFERENCE: "only-managed", // KHÔNG dùng Python có sẵn trên máy: luôn dùng bản riêng trong thư mục dữ liệu
    UV_NO_CACHE: "1", // không giữ bộ nhớ đệm: thư mục dữ liệu nhẹ nhất có thể
    UV_LINK_MODE: "copy",
    UV_NO_PROGRESS: "1",
  };
}

function which(cmd) {
  const r = spawnSync(IS_WIN ? "where" : "which", [cmd], { encoding: "utf8" });
  if (r.status !== 0) return null;
  const first = (r.stdout || "").split(/\r?\n/).find((l) => l.trim());
  return first ? first.trim() : null;
}

function uvAsset() {
  const arch = { x64: "x86_64", arm64: "aarch64" }[process.arch];
  if (!arch) return null;
  if (IS_WIN) return { name: `uv-${arch}-pc-windows-msvc`, ext: "zip" };
  if (process.platform === "darwin") return { name: `uv-${arch}-apple-darwin`, ext: "tar.gz" };
  if (process.platform === "linux") return { name: `uv-${arch}-unknown-linux-gnu`, ext: "tar.gz" };
  return null;
}

/**
 * GET (theo chuyển hướng), KHÔNG giữ kết nối mở. Không dùng fetch(): Node 24 trên Windows có thể báo
 * "Assertion failed ... async.c" khi thoát ngay sau fetch.
 */
function get(url, timeoutMs = 30000, redirects = 5) {
  return new Promise((resolve, reject) => {
    const mod = url.startsWith("https:") ? https : http;
    const req = mod.get(url, { agent: false, headers: { "User-Agent": "rsbook", Accept: "*/*" } }, (res) => {
      if (res.statusCode >= 300 && res.statusCode < 400 && res.headers.location && redirects > 0) {
        res.resume();
        resolve(get(new URL(res.headers.location, url).toString(), timeoutMs, redirects - 1));
        return;
      }
      resolve(res);
    });
    req.setTimeout(timeoutMs, () => req.destroy(new Error("hết thời gian chờ")));
    req.on("error", reject);
  });
}

async function getText(url, timeoutMs) {
  const res = await get(url, timeoutMs);
  let body = "";
  res.setEncoding("utf8");
  for await (const chunk of res) body += chunk;
  return { status: res.statusCode, body };
}

async function download(url, dest, onProgress) {
  const res = await get(url, 120000);
  if (res.statusCode !== 200) {
    res.resume();
    throw new Error(`HTTP ${res.statusCode} khi tải ${url}`);
  }
  const total = Number(res.headers["content-length"]) || 0;
  const out = fs.createWriteStream(dest);
  let got = 0;
  let last = 0;
  for await (const chunk of res) {
    out.write(chunk);
    got += chunk.length;
    if (onProgress && total && Date.now() - last > 150) {
      last = Date.now();
      onProgress(got / total);
    }
  }
  await new Promise((resolve, reject) => out.end((err) => (err ? reject(err) : resolve())));
}

/** Giải nén .zip (Windows) / .tar.gz. Windows: dùng tar.exe của Windows (bản tar khác, vd. của Git, không đọc được
 * .zip), không có thì dùng PowerShell. */
function extract(archive, dest) {
  if (IS_WIN) {
    const sysTar = path.join(process.env.SystemRoot || "C:\\Windows", "System32", "tar.exe");
    if (fs.existsSync(sysTar) && spawnSync(sysTar, ["-xf", archive, "-C", dest], { stdio: "ignore" }).status === 0) {
      return true;
    }
    const ps = spawnSync("powershell", ["-NoProfile", "-NonInteractive", "-Command",
      `Expand-Archive -LiteralPath '${archive.replace(/'/g, "''")}' -DestinationPath '${dest.replace(/'/g, "''")}' -Force`],
      { stdio: "ignore" });
    return ps.status === 0;
  }
  return spawnSync("tar", ["-xzf", archive, "-C", dest], { stdio: "ignore" }).status === 0;
}

function findFile(dir, name) {
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, e.name);
    if (e.isFile() && e.name === name) return p;
    if (e.isDirectory()) {
      const hit = findFile(p, name);
      if (hit) return hit;
    }
  }
  return null;
}

/** uv tự tải nằm ở đây; uv có sẵn của máy (nằm chỗ khác) không bao giờ bị xoá. */
const OWN_UV = path.join(HOME, "bin", IS_WIN ? "uv.exe" : "uv");

function dropOwnUv() {
  if (process.env.RESEARCHBOOK_KEEP_UV === "1") return;
  try {
    fs.rmSync(OWN_UV, { force: true });
  } catch {
    /* đang được dùng: lần sau xoá */
  }
}

async function ensureUv() {
  const exe = IS_WIN ? "uv.exe" : "uv";
  const own = OWN_UV;
  if (fs.existsSync(own)) return own;
  const system = which("uv"); // máy đã có uv: dùng luôn, khỏi tải thêm
  if (system) return system;

  const asset = uvAsset();
  if (!asset) fail(`Chưa hỗ trợ máy này (${process.platform} ${process.arch}).`);
  installHeader(["uv", ...(knownPython() ? [] : ["python"]), ...(venvReady() ? [] : ["libs"])]);
  const bar = new Progress("Công cụ cài đặt uv", SIZE.uv);
  const base = "https://github.com/astral-sh/uv/releases/latest/download";
  const tmp = fs.mkdtempSync(path.join(HOME, "tmp-"));
  let problem = null;
  try {
    const archive = path.join(tmp, `${asset.name}.${asset.ext}`);
    await download(`${base}/${asset.name}.${asset.ext}`, archive, (f) => bar.update(f));
    const sha = await getText(`${base}/${asset.name}.${asset.ext}.sha256`);
    if (sha.status !== 200) throw new Error("không tải được mã kiểm tra của uv");
    const want = sha.body.trim().split(/\s+/)[0].toLowerCase();
    const have = crypto.createHash("sha256").update(fs.readFileSync(archive)).digest("hex");
    if (want !== have) throw new Error("tệp uv tải về bị hỏng (sai mã SHA-256)");
    if (!extract(archive, tmp)) throw new Error("không giải nén được uv");
    const found = findFile(tmp, exe);
    if (!found) throw new Error("không tìm thấy uv trong tệp tải về");
    fs.mkdirSync(path.dirname(own), { recursive: true });
    fs.copyFileSync(found, own);
    if (!IS_WIN) fs.chmodSync(own, 0o755);
  } catch (err) {
    problem = err;
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
  if (problem) {
    bar.fail();
    fail(`Chưa tải được uv: ${problem.message}. Kiểm tra kết nối mạng rồi chạy lại rsbook.`);
  }
  bar.done();
  return own;
}

function findPython(uv) {
  const r = spawnSync(uv, ["python", "find", PY_VERSION], { env: uvEnv(), encoding: "utf8" });
  const p = (r.stdout || "").trim().split(/\r?\n/).pop();
  return r.status === 0 && p && fs.existsSync(p) ? p : null;
}

/** Python riêng đã cài (nhớ ở lần trước): chạy được mà không cần uv. */
function knownPython() {
  try {
    const p = fs.readFileSync(PYTHON_FILE, "utf8").trim();
    return p && fs.existsSync(p) ? p : null;
  } catch {
    return null;
  }
}

function rememberPython(py) {
  try {
    fs.writeFileSync(PYTHON_FILE, py);
  } catch {
    /* lần sau tìm lại bằng uv */
  }
  return py;
}

/** Môi trường thư viện đã cài đúng thư viện lõi của bản này (launcher.py ghi mã băm requirements.txt sau khi cài). */
function venvReady() {
  try {
    const want = crypto.createHash("sha256").update(fs.readFileSync(path.join(PKG_DIR, "backend", "requirements.txt"))).digest("hex");
    return fs.existsSync(VENV_PY) && fs.readFileSync(path.join(HOME, "venv", ".requirements.sha256"), "utf8").trim() === want;
  } catch {
    return false;
  }
}

async function ensurePython(uv) {
  let py = findPython(uv);
  if (py) return rememberPython(py);
  installHeader(["python", ...(venvReady() ? [] : ["libs"])]);
  const bar = new Progress(`Python ${PY_VERSION}`, SIZE.python);
  bar.watch(path.join(HOME, "python"), EXPECT.python);
  // --no-bin / --no-registry: không đặt python.exe vào ~/.local/bin, không ghi registry của Windows - mọi thứ nằm
  // gọn trong thư mục dữ liệu, gỡ là sạch. Lời của uv không in ra (chỉ hiện khi lỗi).
  const r = await new Promise((resolve) => {
    const child = spawn(uv, ["python", "install", PY_VERSION, "--no-bin", "--no-registry"], {
      env: uvEnv(), stdio: ["ignore", "pipe", "pipe"],
    });
    let out = "";
    child.stdout.on("data", (b) => (out += b));
    child.stderr.on("data", (b) => (out += b));
    child.on("error", (err) => resolve({ status: 1, out: String(err) }));
    child.on("exit", (code) => resolve({ status: code, out }));
  });
  if (r.status !== 0) {
    bar.fail();
    console.log(dim(r.out.trim().split(/\r?\n/).slice(-8).map((l) => "  " + l).join("\n")));
    fail("Chưa tải được Python. Kiểm tra kết nối mạng rồi chạy lại rsbook.");
  }
  bar.done();
  py = findPython(uv);
  if (!py) fail("Đã tải Python nhưng không tìm thấy. Hãy chạy lại rsbook.");
  slimPython(py);
  return rememberPython(py);
}

/**
 * Python riêng của ResearchBook chỉ chạy máy chủ: bỏ các phần không bao giờ dùng (giao diện Tk, IDLE, pip và ensurepip
 * của bản gốc - thư viện do uv cài vào môi trường riêng) cho nhẹ (~24 MB).
 */
function slimPython(py) {
  const root = IS_WIN ? path.dirname(py) : path.dirname(path.dirname(py));
  const lib = IS_WIN ? path.join(root, "Lib") : path.join(root, "lib", `python${PY_VERSION}`);
  const drop = [
    path.join(root, "tcl"),
    path.join(root, "include"), // tệp tiêu đề và thư viện liên kết: chỉ dùng khi biên dịch, thư viện đều có bản dựng sẵn
    path.join(root, "libs"),
    path.join(root, "lib", `tcl8.6`),
    path.join(root, "lib", `tk8.6`),
    ...["tkinter", "idlelib", "turtledemo", "ensurepip", "test"].map((n) => path.join(lib, n)),
  ];
  const sp = path.join(lib, "site-packages");
  try {
    for (const n of fs.readdirSync(sp)) if (/^pip([-.]|$)/i.test(n)) drop.push(path.join(sp, n));
  } catch {
    /* không có */
  }
  const dlls = path.join(root, "DLLs");
  try {
    for (const n of fs.readdirSync(dlls)) if (/^(tcl|tk)\d+t?\.dll$|^_tkinter\.|^_test/i.test(n)) drop.push(path.join(dlls, n));
  } catch {
    /* không phải Windows */
  }
  for (const p of drop) fs.rmSync(p, { recursive: true, force: true });
}

// ------------------------------------------------------------------ phiên đang chạy

function readRunInfo() {
  try {
    return JSON.parse(fs.readFileSync(RUN_FILE, "utf8"));
  } catch {
    return null;
  }
}

async function healthy(url, timeoutMs = 2000) {
  try {
    return (await getText(`${url}/api/health`, timeoutMs)).status === 200;
  } catch {
    return false;
  }
}

/** Phiên ResearchBook đang chạy (ở cửa sổ này hay cửa sổ khác), null nếu không có. */
async function running() {
  const info = readRunInfo();
  if (!info || !info.url) return null;
  if (await healthy(info.url)) return info;
  return null;
}

function requestStop(info) {
  try {
    fs.writeFileSync(info.control, "shutdown", "utf8");
    return true;
  } catch {
    return false;
  }
}

async function waitStopped(info, seconds = 20) {
  const until = Date.now() + seconds * 1000;
  while (Date.now() < until) {
    if (!(await healthy(info.url, 1000))) return true;
    await new Promise((r) => setTimeout(r, 400));
  }
  return false;
}

function openBrowser(url) {
  const cmd = IS_WIN ? "cmd" : process.platform === "darwin" ? "open" : "xdg-open";
  const args = IS_WIN ? ["/c", "start", '""', url] : [url];
  const fallback = () => say(`Mở trình duyệt và vào: ${url}`);
  try {
    // Máy Linux không có giao diện / thiếu xdg-open: báo địa chỉ thay vì làm dừng rsbook (lỗi spawn đến sau, qua "error").
    const child = spawn(cmd, args, { detached: true, stdio: "ignore", windowsVerbatimArguments: IS_WIN });
    child.on("error", fallback);
    child.unref();
  } catch {
    fallback();
  }
}

// ------------------------------------------------------------------ chạy

function openLog() {
  fs.mkdirSync(LOG_DIR, { recursive: true });
  try {
    if (fs.statSync(LOG_FILE).size > LOG_MAX_BYTES) fs.renameSync(LOG_FILE, LOG_FILE + ".old");
  } catch {
    /* chưa có nhật ký */
  }
  return fs.createWriteStream(LOG_FILE, { flags: "a" });
}

function tailLog(lines = 30) {
  try {
    return fs.readFileSync(LOG_FILE, "utf8").split(/\r?\n/).filter(Boolean).slice(-lines);
  } catch {
    return [];
  }
}

function killTree(child) {
  if (child.exitCode !== null) return;
  if (IS_WIN) spawnSync("taskkill", ["/PID", String(child.pid), "/T", "/F"], { stdio: "ignore" });
  else child.kill("SIGTERM");
}

/** Gợi ý khi npm cài / gỡ toàn cục thất bại: trên Mac / Linux thường do Node cài cho cả máy (cần quyền quản trị). */
function npmPermissionHint(action) {
  if (IS_WIN) return;
  warn(`Nếu lỗi là EACCES (không có quyền): gõ ${bold(`sudo npm ${action}`)}, hoặc cài Node.js bằng nvm / Homebrew để khỏi cần sudo.`);
}

function npmGlobal(args) {
  if (!IS_WIN) return spawnSync("npm", args, { stdio: "inherit" });
  // Windows: npm là npm.cmd nên phải chạy qua shell; ghép sẵn MỘT chuỗi lệnh (có ngoặc kép cho đường dẫn có dấu cách).
  const line = ["npm", ...args.map((a) => (/[\s"&|<>^]/.test(a) ? `"${a.replace(/"/g, '\\"')}"` : a))].join(" ");
  return spawnSync(line, { stdio: "inherit", shell: true });
}

let sigintHooked = false;

/** Một lượt chạy launcher. Trả về mã thoát (0 tắt, 75 khởi động lại, 76 cập nhật, khác = lỗi). */
function runOnce(py, uv, opts) {
  return new Promise((resolve) => {
    const args = [LAUNCHER, "--home", HOME, "--no-browser"];
    if (opts.restarted) args.push("--restarted");
    const env = { ...uvEnv(), RESEARCHBOOK_UV: uv || "", PYTHONUNBUFFERED: "1", PYTHONUTF8: "1",
      RESEARCHBOOK_NODE_VERSION: process.versions.node, RESEARCHBOOK_CLI_VERSION: PKG.version };
    if (opts.port) env.PORT = String(opts.port);
    const interactive = TTY && process.stdin.isTTY && !opts.plain;
    const child = spawn(py, args, { cwd: PKG_DIR, env, stdio: interactive ? ["ignore", "pipe", "pipe"] : "inherit" });
    // Ctrl+C khi chưa có menu (đang cài / khởi động): cửa sổ gửi tín hiệu cho cả launcher; rsbook chờ nó dừng êm.
    if (!sigintHooked) {
      sigintHooked = true;
      process.on("SIGINT", () => {});
    }
    if (!interactive) {
      child.on("exit", (code) => resolve(code ?? 1));
      if (!opts.noBrowser && !opts.restarted) waitReady(60).then((info) => info && openBrowser(info.url));
      return;
    }

    const log = openLog();
    let ready = false;
    // Launcher báo "Tạo môi trường Python..." / "Cài thư viện Python..." (lần đầu, hoặc thư viện lõi đổi sau cập
    // nhật): hiện thành MỘT dòng tiến trình, theo dung lượng thư mục môi trường lớn dần.
    let libs = null;
    const endLibs = (ok) => {
      if (!libs) return;
      if (ok) libs.done();
      else libs.fail();
      libs = null;
    };
    const echo = (buf) => {
      log.write(buf);
      if (ready) return;
      for (const text of buf.toString("utf8").split(/\r?\n/)) {
        const m = text.match(/^\[ResearchBook\] (.*)$/);
        if (m && /^(Tạo môi trường Python|Cài thư viện Python)/.test(m[1])) {
          if (!libs) {
            installHeader(["libs"]);
            libs = new Progress("Thư viện", SIZE.libs);
            libs.watch(path.join(HOME, "venv"), EXPECT.libs);
          }
        } else if (m) {
          endLibs(!/^LỖI/.test(m[1]));
          if (!/^Đang khởi động tại/.test(m[1])) say(m[1]);
        } else if (/error|lỗi|traceback/i.test(text)) {
          endLibs(false);
          line(dim("  " + text));
        }
      }
    };
    child.stdout.on("data", echo);
    child.stderr.on("data", echo);

    const tui = new Menu(child);
    waitReady(300, () => child.exitCode !== null).then((info) => {
      if (!info || child.exitCode !== null) return;
      endLibs(true);
      ready = true;
      if (!opts.noBrowser && !opts.restarted) openBrowser(info.url);
      tui.start(info);
    });
    child.on("exit", (code) => {
      endLibs(false);
      tui.stop();
      log.end();
      if (!ready && code !== 0 && code !== RESTART_CODE && code !== UPDATE_CODE) {
        console.log(dim(tailLog(15).map((l) => "  " + l).join("\n")));
      }
      resolve(code ?? 1);
    });
  });
}

async function waitReady(seconds, stopped = () => false) {
  const until = Date.now() + seconds * 1000;
  while (Date.now() < until && !stopped()) {
    const info = readRunInfo();
    if (info && info.url && (await healthy(info.url, 1500))) return info;
    await new Promise((r) => setTimeout(r, 500));
  }
  return null;
}

/** Menu kiểu 9router: ↑/↓ chọn, Enter xác nhận, Ctrl+C tắt. */
class Menu {
  constructor(child) {
    this.child = child;
    this.items = [
      { label: "Mở ResearchBook trên trình duyệt", run: () => openBrowser(this.info.url) },
      { label: "Xem nhật ký gần đây", run: () => this.showLog() },
      { label: "Tạo tệp báo lỗi", run: () => this.makeReport() },
      { label: "Tắt ResearchBook", run: () => this.shutdown() },
    ];
    this.index = 0;
    this.lines = 0;
    this.onKey = this.onKey.bind(this);
  }

  start(info) {
    this.info = info;
    // Thay logo chờ + tiến trình cài bằng giao diện chính gọn: khung logo, địa chỉ Server, menu.
    clearTransient();
    header(info.url);
    readline.emitKeypressEvents(process.stdin);
    process.stdin.setRawMode(true);
    process.stdin.resume();
    process.stdin.on("keypress", this.onKey);
    this.render();
  }

  stop() {
    if (!this.info) return;
    process.stdin.off("keypress", this.onKey);
    if (process.stdin.isTTY) process.stdin.setRawMode(false);
    process.stdin.pause();
    this.info = null;
  }

  render() {
    if (this.lines) process.stdout.write(`\x1b[${this.lines}A\x1b[0J`);
    const out = this.items.map((it, i) => (i === this.index ? `  ${copper("❯")} ${bold(it.label)}` : `    ${it.label}`));
    out.push("", `  ${dim("↑/↓ chọn · Enter xác nhận · Ctrl+C tắt")}`);
    process.stdout.write(out.join("\n") + "\n");
    this.lines = out.length;
  }

  onKey(_str, key) {
    if (!key || !this.info) return;
    if (key.ctrl && key.name === "c") return this.shutdown();
    if (key.name === "up") this.index = (this.index + this.items.length - 1) % this.items.length;
    else if (key.name === "down") this.index = (this.index + 1) % this.items.length;
    else if (key.name === "return") return this.items[this.index].run();
    else if (/^[1-9]$/.test(key.sequence || "") && Number(key.sequence) <= this.items.length) {
      this.index = Number(key.sequence) - 1;
      this.render();
      return this.items[this.index].run();
    } else return;
    this.render();
  }

  showLog() {
    process.stdout.write(`\x1b[${this.lines}A\x1b[0J`);
    console.log(dim(`--- ${LOG_FILE} ---`));
    for (const l of tailLog(25)) console.log(dim("  " + l));
    console.log("");
    this.lines = 0;
    this.render();
  }

  async makeReport() {
    process.stdout.write(`\x1b[${this.lines}A\x1b[0J`);
    this.lines = 0;
    await report();
    console.log("");
    if (this.info) this.render();
  }

  shutdown() {
    if (!this.info) return;
    const info = this.info;
    this.stop();
    process.stdout.write(`\x1b[${this.lines}A\x1b[0J`);
    say("Đang tắt ResearchBook...");
    if (!requestStop(info)) killTree(this.child);
    setTimeout(() => killTree(this.child), 20000).unref();
  }
}

async function start(opts) {
  const info = await running();
  if (info) {
    say(`ResearchBook đang chạy ở cửa sổ khác: ${bold(info.url)}`);
    if (!opts.noBrowser) openBrowser(info.url);
    return 0;
  }
  if (!opts.restarted) banner();
  fs.mkdirSync(HOME, { recursive: true });
  if (!fs.existsSync(MARKER)) fs.writeFileSync(MARKER, "Thư mục dữ liệu của ResearchBook (rsbook uninstall xoá thư mục này).\n");
  cleanAfterUpdate();
  // uv chỉ cần khi phải cài thư viện (lần đầu / thư viện lõi đổi sau cập nhật). Không cần thì dùng uv có sẵn của máy
  // (nếu có) và xoá bản tự tải còn sót; Cài đặt → Bộ cài tự tải lại khi cần (backend/app/services/uvtool.py).
  let py = knownPython();
  let uv;
  if (py && venvReady()) {
    dropOwnUv();
    uv = which("uv");
  } else {
    uv = await ensureUv();
    py = await ensurePython(uv);
  }
  try {
    return await serve(py, uv, opts);
  } finally {
    if (uv === OWN_UV) dropOwnUv();
  }
}

async function serve(py, uv, opts) {
  for (;;) {
    const code = await runOnce(py, uv, opts);
    if (code === RESTART_CODE) {
      opts = { ...opts, restarted: true };
      continue;
    }
    if (code === UPDATE_CODE) {
      say("Đang tải bản mới của ResearchBook từ npm...");
      const r = npmGlobal(["install", "-g", UPDATE_SPEC, "--no-fund", "--no-audit"]);
      if (r.status === 0) {
        // Chạy bản MỚI (tệp chương trình vừa được npm thay).
        const next = spawn(process.execPath, [path.join(PKG_DIR, "bin", "rsbook.js"), "--restarted", ...passThrough(opts)], {
          stdio: "inherit",
        });
        return await new Promise((resolve) => next.on("exit", (c2) => resolve(c2 ?? 0)));
      }
      warn("Chưa cập nhật được (xem lỗi ở trên). Đang chạy lại bản hiện tại.");
      npmPermissionHint(`i -g ${PKG.name}@latest`);
      warn(`Có thể cập nhật tay: npm i -g ${PKG.name}@latest`);
      opts = { ...opts, restarted: true };
      continue;
    }
    if (code === 0) {
      say("Đã tắt ResearchBook. Hẹn gặp lại!");
      return 0;
    }
    console.error(red(`ResearchBook đã dừng do lỗi (mã ${code}). Nhật ký: ${LOG_FILE}`));
    return code;
  }
}

/**
 * Vừa cập nhật lên phiên bản mới: xoá bytecode biên dịch sẵn của mã cũ (pycache - tự tạo lại) và thư mục tạm còn sót.
 * Phần còn lại (thư viện không còn dùng, database...) do máy chủ tự dọn lúc khởi động (backend/app/services/cleanup.py).
 */
function cleanAfterUpdate() {
  let prev = null;
  try {
    prev = fs.readFileSync(VERSION_FILE, "utf8").trim();
  } catch {
    /* lần đầu */
  }
  if (prev === PKG.version) return;
  const stale = [path.join(HOME, "pycache")];
  try {
    for (const n of fs.readdirSync(HOME)) if (n.startsWith("tmp-")) stale.push(path.join(HOME, n));
  } catch {
    /* chưa có thư mục */
  }
  for (const p of stale) fs.rmSync(p, { recursive: true, force: true });
  try {
    fs.writeFileSync(VERSION_FILE, PKG.version);
  } catch {
    /* thử lại lần sau */
  }
}

function passThrough(opts) {
  const out = [];
  if (opts.noBrowser) out.push("--no-browser");
  if (opts.port) out.push("--port", String(opts.port));
  return out;
}

// ------------------------------------------------------------------ các lệnh khác

async function stop() {
  const info = await running();
  if (!info) {
    say("ResearchBook không chạy.");
    return 0;
  }
  if (!requestStop(info)) fail("Không gửi được lệnh tắt. Hãy tắt ở cửa sổ đang chạy ResearchBook.");
  say("Đang tắt ResearchBook...");
  if (await waitStopped(info)) {
    say("Đã tắt.");
    return 0;
  }
  fail("ResearchBook chưa tắt sau 20 giây. Hãy tắt ở cửa sổ đang chạy.");
}

async function latestVersion() {
  try {
    const res = await getText(`${REGISTRY}/${PKG.name}/latest`, 8000);
    if (res.status !== 200) return null;
    return JSON.parse(res.body).version || null;
  } catch {
    return null;
  }
}

async function status() {
  const info = await running();
  console.log(`ResearchBook ${bold("v" + shortVersion(PKG.version))}`);
  console.log(info ? `  ${green("Đang chạy")} tại ${info.url}` : `  ${dim("Không chạy")}`);
  console.log(`  Dữ liệu: ${HOME} (${fs.existsSync(HOME) ? formatSize(dirSize(HOME)) : "chưa có"})`);
  if (fs.existsSync(HOME)) {
    const part = (...names) => names.reduce((s, n) => s + dirSize(path.join(HOME, n)), 0);
    console.log(`    Python và thư viện: ${formatSize(part("python", "venv", "bin", "pycache"))}`);
    console.log(`    Bộ cài thêm (mô hình): ${formatSize(part("models"))}`);
    console.log(`    Sổ tay, tài liệu, sao lưu: ${formatSize(part("data"))}`);
  }
  const latest = await latestVersion();
  if (latest && isNewer(latest, PKG.version)) console.log(`  ${yellow("Có bản mới " + shortVersion(latest))}: rsbook update`);
  return 0;
}

async function update() {
  const latest = await latestVersion();
  if (!latest) fail("Không kiểm tra được bản mới (kiểm tra kết nối mạng).");
  if (!isNewer(latest, PKG.version)) {
    say(`Bạn đang dùng bản mới nhất (v${shortVersion(PKG.version)}).`);
    return 0;
  }
  const info = await running();
  if (info) {
    say("Tắt ResearchBook đang chạy để cập nhật...");
    requestStop(info);
    await waitStopped(info);
  }
  say(`Cập nhật v${shortVersion(PKG.version)} → v${shortVersion(latest)}...`);
  const r = npmGlobal(["install", "-g", UPDATE_SPEC, "--no-fund", "--no-audit"]);
  if (r.status !== 0) {
    npmPermissionHint(`i -g ${PKG.name}@latest`);
    fail(`Chưa cập nhật được. Thử lại: npm i -g ${PKG.name}@latest`);
  }
  say("Xong. Gõ rsbook để chạy bản mới.");
  return 0;
}

function ask(question) {
  return new Promise((resolve) => {
    const rl = readline.createInterface({ input: process.stdin, output: process.stdout });
    rl.question(question, (answer) => {
      rl.close();
      resolve(answer);
    });
  });
}

async function uninstall(opts) {
  const exists = fs.existsSync(HOME);
  if (exists && !fs.existsSync(MARKER)) {
    fail(`${HOME} không phải thư mục dữ liệu do ResearchBook tạo, nên không xoá.`);
  }
  console.log(bold("Gỡ ResearchBook khỏi máy"));
  if (exists) {
    console.log(`  Sẽ xoá: ${HOME} (${formatSize(dirSize(HOME))})`);
    console.log("  gồm toàn bộ sổ tay, nguồn, ghi chú, API key, bộ cài thêm và Python riêng của ResearchBook.");
  }
  console.log(`  Sau đó gỡ chương trình (npm uninstall -g ${PKG.name}).`);
  console.log(yellow("  Không thể hoàn tác. Muốn giữ sổ tay, hãy sao lưu trước trong Cài đặt → Chi phí & sao lưu."));
  if (!opts.yes) {
    const answer = await ask(`\nGõ ${bold("XOA")} để xác nhận (Enter để huỷ): `);
    if (answer.trim().toUpperCase() !== "XOA") {
      say("Đã huỷ, không xoá gì.");
      return 0;
    }
  }
  const info = await running();
  if (info) {
    say("Tắt ResearchBook đang chạy...");
    requestStop(info);
    await waitStopped(info);
  }
  cleanOutside();
  if (exists) {
    say("Đang xoá dữ liệu...");
    try {
      fs.rmSync(HOME, { recursive: true, force: true, maxRetries: 5, retryDelay: 400 });
    } catch (err) {
      fail(`Chưa xoá hết được (${err.code || err.message}). Tắt ResearchBook ở mọi cửa sổ rồi chạy lại lệnh này.`);
    }
  }
  say("Đang gỡ chương trình...");
  const r = npmGlobal(["uninstall", "-g", PKG.name]);
  if (r.status !== 0) {
    warn(`Chưa gỡ được chương trình. Gỡ tay: npm uninstall -g ${PKG.name}`);
    npmPermissionHint(`uninstall -g ${PKG.name}`);
  }
  else say("Đã gỡ ResearchBook. Cảm ơn bạn đã dùng!");
  return 0;
}

/**
 * Bản 1.8.0 cài Python bằng uv mà chưa tắt hai việc uv tự làm thêm: đặt python3.12.exe vào ~/.local/bin và ghi bản
 * Python vào registry (HKCU\\Software\\Python\\Astral). Gỡ cài đặt thì dọn đúng những thứ TRỎ VÀO thư mục dữ liệu này.
 */
function cleanOutside() {
  const home = HOME.toLowerCase();
  const binDirs = [process.env.UV_PYTHON_BIN_DIR, process.env.XDG_BIN_HOME, path.join(os.homedir(), ".local", "bin")];
  for (const dir of binDirs.filter(Boolean)) {
    let names = [];
    try {
      names = fs.readdirSync(dir);
    } catch {
      continue;
    }
    for (const n of names.filter((x) => /^python3?(\.\d+)?(\.exe)?$/i.test(x))) {
      const p = path.join(dir, n);
      try {
        const target = fs.lstatSync(p).isSymbolicLink() ? fs.readlinkSync(p) : fs.readFileSync(p).toString("latin1");
        if (target.toLowerCase().includes(home) || Buffer.from(target, "latin1").toString("utf8").toLowerCase().includes(home)) {
          fs.rmSync(p, { force: true });
        }
      } catch {
        /* không đọc được: để nguyên */
      }
    }
  }
  if (!IS_WIN) return;
  const base = "HKCU\\Software\\Python\\Astral";
  const list = spawnSync("reg", ["query", base], { encoding: "utf8" });
  // reg trả về tên đầy đủ: HKEY_CURRENT_USER\Software\Python\Astral\CPython3.12.16
  const keys = (list.stdout || "").split(/\r?\n/).map((l) => l.trim()).filter((l) => /\\Software\\Python\\Astral\\./i.test(l));
  for (const key of keys) {
    const q = spawnSync("reg", ["query", `${key}\\InstallPath`, "/ve"], { encoding: "utf8" });
    const m = (q.stdout || "").match(/REG_SZ\s+(.+)/);
    if (m && m[1].trim().toLowerCase().startsWith(home)) spawnSync("reg", ["delete", key, "/f"], { stdio: "ignore" });
  }
}

// ------------------------------------------------------------------ tệp báo lỗi (rsbook report)

// Cùng quy tắc với backend/app/services/report.py: xoá giá trị thật của biến bí mật + các mẫu key quen thuộc.
const SECRET_NAME = /(KEY|TOKEN|SECRET|PASSWORD|PASS)$/i;
const SECRET_PATTERNS = [
  [/\bsk-(?:ant-|proj-|or-v1-)?[A-Za-z0-9_-]{16,}/g, false],
  [/\bAIza[0-9A-Za-z_-]{30,}/g, false],
  [/\b(?:xai|gsk|pa|jina|hf|ghp|gho|github_pat|nvapi)[_-][A-Za-z0-9_-]{20,}/g, false],
  [/\bbearer\s+[A-Za-z0-9._-]{8,}/gi, false],
  [/((?:api[_-]?key|x-api-key|token|password|passwd|secret|authorization|cookie|session)["']?\s*[:=]\s*["']?)[^\s"',;&]{6,}/gi, true],
];

function secretValues() {
  const values = new Set();
  for (const [k, v] of Object.entries(process.env)) if (SECRET_NAME.test(k) && v && v.trim().length >= 6) values.add(v.trim());
  try {
    for (const line of fs.readFileSync(path.join(HOME, ".env"), "utf8").split(/\r?\n/)) {
      const i = line.indexOf("=");
      if (i < 0) continue;
      const v = line.slice(i + 1).trim().replace(/^["']|["']$/g, "");
      if (SECRET_NAME.test(line.slice(0, i).trim()) && v.length >= 6) values.add(v);
    }
  } catch {
    /* chưa có .env */
  }
  return [...values].sort((a, b) => b.length - a.length);
}

function redact(text) {
  for (const v of secretValues()) text = text.split(v).join("[đã xoá]");
  for (const [re, keepName] of SECRET_PATTERNS) text = text.replace(re, (m, g1) => (keepName ? g1 : "") + "[đã xoá]");
  text = text.replace(/\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b/g, "[email]");
  const home = os.homedir();
  if (home.length > 3) {
    for (const h of new Set([home, home.replace(/\\/g, "/"), home.replace(/\\/g, "\\\\")])) {
      text = text.replace(new RegExp(h.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "gi"), "~");
    }
  }
  return text;
}

/** Bản cơ bản khi máy chủ không chạy (vd. không mở được ResearchBook): phiên bản, máy, dung lượng, nhật ký của rsbook. */
function basicReport() {
  const part = (...names) => names.reduce((s, n) => s + dirSize(path.join(HOME, n)), 0);
  const read = (f) => {
    try {
      return fs.readFileSync(f, "utf8").trim();
    } catch {
      return "-";
    }
  };
  const lines = [
    `ResearchBook - tệp báo lỗi (máy chủ không chạy) · tạo lúc ${new Date().toLocaleString("vi-VN")}`,
    "Tệp này KHÔNG chứa nội dung tài liệu, câu hỏi, câu trả lời hay API key.",
    "",
    "== Phiên bản ==",
    `rsbook ${PKG.version} · Node ${process.versions.node} · ${os.type()} ${os.release()} (${process.arch})`,
    `Dữ liệu: ${HOME} · phiên bản đã chạy lần cuối: ${read(VERSION_FILE)}`,
    `Python riêng: ${read(PYTHON_FILE)} · môi trường thư viện: ${venvReady() ? "đủ" : "chưa đủ / cần cài lại"}`,
    `Dung lượng: Python và thư viện ${formatSize(part("python", "venv", "bin", "pycache"))}, bộ cài thêm ${formatSize(part("models"))}, sổ tay ${formatSize(part("data"))}`,
    "",
    "== Nhật ký gần đây ==",
  ];
  for (const f of [LOG_FILE + ".old", LOG_FILE]) {
    try {
      lines.push(`--- ${path.basename(f)} ---`, ...fs.readFileSync(f, "utf8").split(/\r?\n/).slice(-600));
    } catch {
      /* chưa có */
    }
  }
  return lines.join("\n") + "\n";
}

async function report() {
  const d = new Date();
  const two = (n) => String(n).padStart(2, "0");
  const stamp = `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}_${two(d.getHours())}${two(d.getMinutes())}${two(d.getSeconds())}`;
  const dir = [path.join(os.homedir(), "Desktop"), os.homedir()].find((d) => fs.existsSync(d)) || process.cwd();
  const dest = path.join(dir, `researchbook-bao-loi-${stamp}.txt`);
  let body = null;
  const info = await running();
  if (info) {
    try {
      const r = await getText(`${info.url}/api/system/report`, 20000);
      if (r.status === 200) body = r.body;
    } catch {
      /* máy chủ không trả lời: dùng bản cơ bản */
    }
  }
  fs.writeFileSync(dest, redact(body || basicReport()), "utf8");
  say(`Đã tạo tệp báo lỗi: ${bold(dest)}`);
  console.log(`  ${dim("Gửi tệp này cho người hỗ trợ bạn. Tệp không chứa tài liệu hay API key; mở xem trước nếu muốn.")}`);
  return 0;
}

function help() {
  console.log(`${bold("rsbook")} - ResearchBook v${shortVersion(PKG.version)}

  rsbook               chạy ResearchBook và mở trình duyệt
  rsbook stop          tắt ResearchBook đang chạy
  rsbook status        xem đang chạy không, phiên bản, dung lượng dữ liệu
  rsbook update        cập nhật lên bản mới nhất
  rsbook uninstall     xoá toàn bộ dữ liệu rồi gỡ chương trình
  rsbook report        tạo tệp báo lỗi để gửi người hỗ trợ (không có tài liệu hay API key)

  Tuỳ chọn khi chạy:  --no-browser (không tự mở trình duyệt)   --port <số> (đổi cổng)
  Dữ liệu: ${HOME}`);
  return 0;
}

// ------------------------------------------------------------------ vào lệnh

async function main(argv) {
  const major = Number(process.versions.node.split(".")[0]);
  if (major < 18) fail(`Cần Node.js 18 trở lên (đang dùng ${process.versions.node}).`);
  const opts = { noBrowser: false, restarted: false, yes: false, plain: false, port: null };
  const rest = [];
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === "--no-browser") opts.noBrowser = true;
    else if (a === "--restarted") opts.restarted = true;
    else if (a === "--yes" || a === "-y") opts.yes = true;
    else if (a === "--plain") opts.plain = true;
    else if (a === "--port") opts.port = Number(argv[++i]) || null;
    else if (a === "--version" || a === "-v") return console.log(shortVersion(PKG.version)), 0;
    else if (a === "--help" || a === "-h") return help();
    else rest.push(a);
  }
  const cmd = rest[0] || "start";
  switch (cmd) {
    case "start":
      return start(opts);
    case "stop":
      return stop();
    case "status":
      return status();
    case "update":
      return update();
    case "uninstall":
      return uninstall(opts);
    case "report":
      return report();
    case "help":
      return help();
    default:
      console.error(red(`Không có lệnh "${cmd}".`));
      help();
      return 1;
  }
}

main(process.argv.slice(2)).then(
  (code) => process.exit(code || 0),
  (err) => fail(err && err.stack ? err.stack : String(err)),
);
