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
 *   rsbook lang [mã]       xem / đổi ngôn ngữ của rsbook (vi, en, fr, zh, es, de; cũng đổi được ở menu "Ngôn ngữ · Language")
 *
 * Ngôn ngữ: theo ngôn ngữ của máy, không hỗ trợ thì tiếng Anh; lựa chọn lưu ở ~/.researchbook/.lang (biến RSBOOK_LANG ghi đè, cho script / kiểm
 * tra). Chữ hiển thị viết bằng t("câu tiếng Việt") như giao diện web (docs/i18n.md); bản dịch ở cuối tệp (messages()).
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

// ------------------------------------------------------------------ ngôn ngữ

// Tên ngôn ngữ luôn viết bằng chính ngôn ngữ đó (giống frontend/src/i18n).
const LANGS = [
  { code: "vi", name: "Tiếng Việt", locale: "vi-VN" },
  { code: "en", name: "English", locale: "en-GB" },
  { code: "fr", name: "Français", locale: "fr-FR" },
  { code: "zh", name: "简体中文", locale: "zh-CN" },
  { code: "es", name: "Español", locale: "es-ES" },
  { code: "de", name: "Deutsch", locale: "de-DE" },
];
const SOURCE_LANG = "vi";
const DEFAULT_LANG = "en";
const LANG_FILE = path.join(HOME, ".lang"); // ngôn ngữ đã chọn (menu "Ngôn ngữ · Language" hoặc rsbook lang)
// Vừa đổi ngôn ngữ ở rsbook: lần mở trình duyệt kế tiếp thêm ?lang=<mã> MỘT lần để trang web đổi theo (web tự nhớ),
// sau đó mở địa chỉ thường để không ghi đè ngôn ngữ người dùng tự chọn trên web.
const WEB_LANG_FILE = path.join(HOME, ".lang-web");

/** "en", "EN", "en_US.UTF-8", "zh-CN" -> mã ngôn ngữ có hỗ trợ; null nếu không. */
function normLang(value) {
  const code = String(value || "").trim().toLowerCase().split(/[-_.]/)[0];
  return LANGS.some((l) => l.code === code) ? code : null;
}

function firstLang(values) {
  return values.map(normLang).find(Boolean) || DEFAULT_LANG;
}

function envLang(env) {
  const value = env.LC_ALL || env.LC_MESSAGES || env.LANG;
  if (!value) return null;
  if (/^(c|posix)([.@]|$)/i.test(value.trim())) return DEFAULT_LANG;
  return firstLang([...(env.LANGUAGE || "").split(":"), value]);
}

function windowsLanguages() {
  const desktop = "HKCU\\Control Panel\\Desktop";
  const sources = [
    [desktop, "PreferredUILanguages"],
    [`${desktop}\\MuiCached`, "MachinePreferredUILanguages"],
  ];
  const reg = path.join(process.env.SystemRoot || "C:\\Windows", "System32", "reg.exe");
  for (const [key, name] of sources) {
    const r = spawnSync(reg, ["query", key, "/v", name], { encoding: "utf8", windowsHide: true, timeout: 3000 });
    const found = /REG_(?:MULTI_)?SZ\s+(\S+)/.exec(r.stdout || "");
    if (r.status === 0 && found) return found[1].split("\\0").filter(Boolean);
  }
  return [];
}

function systemLang() {
  const fromEnv = envLang(process.env);
  if (fromEnv) return fromEnv;
  const languages = IS_WIN ? windowsLanguages() : [];
  return firstLang(languages.length ? languages : [Intl.DateTimeFormat().resolvedOptions().locale]);
}

function storedLang() {
  try {
    return normLang(fs.readFileSync(LANG_FILE, "utf8"));
  } catch {
    return null;
  }
}

/** Ngôn ngữ đã lưu (bỏ qua biến RSBOOK_LANG). */
function savedLang() {
  return storedLang() || systemLang();
}

let LANG = normLang(process.env.RSBOOK_LANG) || savedLang();

function langInfo(code = LANG) {
  return LANGS.find((l) => l.code === code) || LANGS[0];
}

let catalog = null;

/**
 * Dịch: câu tiếng Việt chính là khoá (như web, docs/i18n.md); thiếu bản dịch thì hiện tiếng Việt. Thay {tên} bằng vars.
 * Cùng chữ khác nghĩa: thêm ngữ cảnh sau "||" (tiếng Việt chỉ hiện phần trước "||").
 */
function t(vi, vars) {
  if (!catalog) catalog = messages();
  const entry = LANG === SOURCE_LANG ? null : catalog[vi];
  let s = (entry && entry[LANG]) || vi.split("||")[0];
  if (vars) s = s.replace(/\{(\w+)\}/g, (m, k) => (k in vars ? String(vars[k]) : m));
  return s;
}

/** Đổi ngôn ngữ ngay (cả phiên này) và nhớ cho lần sau; trang web đổi theo ở lần mở tới. */
function setLang(code) {
  const before = storedLang();
  LANG = code;
  try {
    fs.writeFileSync(LANG_FILE, code);
    if (code !== before) fs.writeFileSync(WEB_LANG_FILE, code);
  } catch {
    /* không ghi được (thư mục chỉ đọc...): chỉ đổi trong phiên này */
  }
}

/** Địa chỉ mở trên trình duyệt: kèm ?lang=<mã> một lần nếu vừa đổi ngôn ngữ ở rsbook. */
function webUrl(url) {
  let code;
  try {
    code = normLang(fs.readFileSync(WEB_LANG_FILE, "utf8"));
  } catch {
    return url;
  }
  try {
    fs.rmSync(WEB_LANG_FILE, { force: true });
  } catch {
    /* lần sau thử xoá lại */
  }
  if (!code) return url;
  try {
    const u = new URL(url);
    u.searchParams.set("lang", code);
    return u.toString();
  } catch {
    return url;
  }
}

/** Nhãn mục ngôn ngữ: luôn kèm chữ "Language" để người không đọc được ngôn ngữ hiện tại vẫn tìm ra (như nút cờ trên web). */
function langLabel() {
  return LANG === "en" ? "Language" : `${t("Ngôn ngữ")} · Language`;
}

/** Độ rộng hiển thị trên terminal: bỏ mã màu, dấu kết hợp = 0 cột, chữ Hán / toàn khổ = 2 cột. */
function displayWidth(text) {
  let w = 0;
  for (const ch of String(text).replace(/\x1b\[[0-9;]*m/g, "").normalize("NFC")) {
    const cp = ch.codePointAt(0);
    if (cp < 0x20 || /\p{M}/u.test(ch) || cp === 0x200b || cp === 0xfeff) continue;
    w += isWide(cp) ? 2 : 1;
  }
  return w;
}

function isWide(cp) {
  return cp >= 0x1100 && (cp <= 0x115f || cp === 0x2329 || cp === 0x232a ||
    (cp >= 0x2e80 && cp <= 0x303e) || (cp >= 0x3041 && cp <= 0x33ff) || (cp >= 0x3400 && cp <= 0x4dbf) ||
    (cp >= 0x4e00 && cp <= 0x9fff) || (cp >= 0xa000 && cp <= 0xa4cf) || (cp >= 0xac00 && cp <= 0xd7a3) ||
    (cp >= 0xf900 && cp <= 0xfaff) || (cp >= 0xfe30 && cp <= 0xfe4f) || (cp >= 0xff00 && cp <= 0xff60) ||
    (cp >= 0xffe0 && cp <= 0xffe6) || (cp >= 0x1f300 && cp <= 0x1f64f) || (cp >= 0x1f900 && cp <= 0x1f9ff) ||
    (cp >= 0x20000 && cp <= 0x3fffd));
}

/** padEnd theo độ rộng hiển thị (chữ Hán chiếm 2 cột). */
function padEndW(text, width) {
  return text + " ".repeat(Math.max(0, width - displayWidth(text)));
}

/** Số dòng màn hình các dòng chữ chiếm (dòng dài hơn bề ngang cửa sổ bị xuống dòng). */
function rowsOf(lines) {
  const cols = process.stdout.columns || 0;
  return lines.reduce((n, l) => n + (cols ? Math.max(1, Math.ceil(displayWidth(l) / cols)) : 1), 0);
}

// ------------------------------------------------------------------ in ra màn hình

const TTY = !!process.stdout.isTTY;
const c = (code) => (s) => (TTY ? `\x1b[${code}m${s}\x1b[0m` : String(s));
const copper = (s) => (TTY ? `\x1b[38;2;202;122;94m${s}\x1b[0m` : String(s));
const bold = c("1");
const dim = c("2");
const green = c("32");
const red = c("31");
const yellow = c("33");
// Menu ẩn con trỏ; thoát kiểu nào cũng phải hiện lại để cửa sổ lệnh dùng tiếp bình thường.
process.on("exit", () => {
  if (TTY) process.stdout.write("\x1b[?25h");
});

// Màn hình tương tác: mọi dòng in ra TRƯỚC giao diện chính (logo lúc chờ, tiến trình cài lần đầu, thông báo khởi động)
// là tạm - đếm lại để xoá đi khi máy chủ sẵn sàng, chỉ còn khung logo + Server + menu.
let transientLines = 0;
function line(text = "") {
  console.log(text);
  transientLines += rowsOf(String(text).split("\n"));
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
const TAGLINE = () =>
  `${dim(t("Sổ tay nghiên cứu chạy trên máy của bạn"))}  ${dim("·")}  ${bold("v" + shortVersion(PKG.version))}`;

/** Logo lúc đang khởi động / cài (giao diện chính thay nó bằng khung có địa chỉ Server). */
function banner() {
  line("");
  for (const l of LOGO) line("  " + copper(l));
  line("");
  line("  " + TAGLINE());
  line("");
}

/**
 * Giao diện chính: khung logo + địa chỉ máy chủ (menu in ngay dưới). Đường kẻ rộng bằng dòng dài nhất (dòng giới thiệu
 * tiếng Pháp / Tây Ban Nha / Đức dài hơn logo), không quá bề ngang cửa sổ.
 */
function headerLines(url) {
  const tag = TAGLINE();
  const server = t("Server: {url}", { url: bold(url) });
  let width = Math.max(displayWidth(LOGO[0]), displayWidth(tag), displayWidth(server));
  const cols = process.stdout.columns || 0;
  if (cols > 12) width = Math.min(width, cols - 3);
  const rule = "  " + dim("═".repeat(width));
  return ["", rule, ...LOGO.map((l) => "  " + copper(l)), "", "  " + tag, "  " + server, rule, ""];
}

/** In khung logo; trả về số dòng màn hình đã dùng (để vẽ lại khi đổi ngôn ngữ). */
function header(url) {
  const out = headerLines(url);
  console.log(out.join("\n"));
  return rowsOf(out);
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
  say(t("Đang cài các thành phần (~{size}, chỉ lần đầu):", { size: t("{n} MB", { n: mb }) }));
}

/** Một dòng: "- Python (~25 MB)  ██████░░░░  60%" - vẽ lại tại chỗ, không xuống dòng. */
class Progress {
  constructor(label, sizeMb) {
    this.text = padEndW(`  - ${label} (~${t("{n} MB", { n: sizeMb })})`, 32);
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
  if (bytes >= 1024 ** 3) {
    const n = (bytes / 1024 ** 3).toLocaleString(langInfo().locale, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
    return t("{n} GB", { n });
  }
  return t("{n} MB", { n: Math.round(bytes / 1024 ** 2) });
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
function get(url, timeoutMs = 30000, redirects = 5, headers = {}) {
  return new Promise((resolve, reject) => {
    const mod = url.startsWith("https:") ? https : http;
    const req = mod.get(url, { agent: false, headers: { "User-Agent": "rsbook", Accept: "*/*", ...headers } }, (res) => {
      if (res.statusCode >= 300 && res.statusCode < 400 && res.headers.location && redirects > 0) {
        res.resume();
        resolve(get(new URL(res.headers.location, url).toString(), timeoutMs, redirects - 1, headers));
        return;
      }
      resolve(res);
    });
    req.setTimeout(timeoutMs, () => req.destroy(new Error(t("hết thời gian chờ"))));
    req.on("error", reject);
  });
}

async function getText(url, timeoutMs, headers) {
  const res = await get(url, timeoutMs, 5, headers);
  let body = "";
  res.setEncoding("utf8");
  for await (const chunk of res) body += chunk;
  return { status: res.statusCode, body };
}

async function download(url, dest, onProgress) {
  const res = await get(url, 120000);
  if (res.statusCode !== 200) {
    res.resume();
    throw new Error(t("HTTP {status} khi tải {url}", { status: res.statusCode, url }));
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
  if (!asset) fail(t("Chưa hỗ trợ máy này ({platform}).", { platform: `${process.platform} ${process.arch}` }));
  installHeader(["uv", ...(knownPython() ? [] : ["python"]), ...(venvReady() ? [] : ["libs"])]);
  const bar = new Progress(t("Công cụ cài đặt uv"), SIZE.uv);
  const base = "https://github.com/astral-sh/uv/releases/latest/download";
  const tmp = fs.mkdtempSync(path.join(HOME, "tmp-"));
  let problem = null;
  try {
    const archive = path.join(tmp, `${asset.name}.${asset.ext}`);
    await download(`${base}/${asset.name}.${asset.ext}`, archive, (f) => bar.update(f));
    const sha = await getText(`${base}/${asset.name}.${asset.ext}.sha256`);
    if (sha.status !== 200) throw new Error(t("không tải được mã kiểm tra của uv"));
    const want = sha.body.trim().split(/\s+/)[0].toLowerCase();
    const have = crypto.createHash("sha256").update(fs.readFileSync(archive)).digest("hex");
    if (want !== have) throw new Error(t("tệp uv tải về bị hỏng (sai mã SHA-256)"));
    if (!extract(archive, tmp)) throw new Error(t("không giải nén được uv"));
    const found = findFile(tmp, exe);
    if (!found) throw new Error(t("không tìm thấy uv trong tệp tải về"));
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
    fail(t("Chưa tải được uv: {error}. Kiểm tra kết nối mạng rồi chạy lại rsbook.", { error: problem.message }));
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
    fail(t("Chưa tải được Python. Kiểm tra kết nối mạng rồi chạy lại rsbook."));
  }
  bar.done();
  py = findPython(uv);
  if (!py) fail(t("Đã tải Python nhưng không tìm thấy. Hãy chạy lại rsbook."));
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
  const fallback = () => say(t("Mở trình duyệt và vào: {url}", { url }));
  try {
    // Máy Linux không có giao diện / thiếu xdg-open: báo địa chỉ thay vì làm dừng rsbook (lỗi spawn đến sau, qua "error").
    const child = spawn(cmd, args, { detached: true, stdio: "ignore", windowsVerbatimArguments: IS_WIN });
    child.on("error", fallback);
    child.unref();
  } catch {
    fallback();
  }
}

/** Mở ResearchBook trên trình duyệt (kèm ?lang= một lần nếu vừa đổi ngôn ngữ ở rsbook). */
function openWeb(url) {
  openBrowser(webUrl(url));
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
  warn(t("Nếu lỗi là EACCES (không có quyền): gõ {cmd}, hoặc cài Node.js bằng nvm / Homebrew để khỏi cần sudo.",
    { cmd: bold(`sudo npm ${action}`) }));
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
      RESEARCHBOOK_NODE_VERSION: process.versions.node, RESEARCHBOOK_CLI_VERSION: PKG.version,
      RESEARCHBOOK_LANG: LANG }; // launcher in thông báo cùng ngôn ngữ với rsbook
    if (opts.port) env.PORT = String(opts.port);
    const interactive = TTY && process.stdin.isTTY && !opts.plain;
    // Màn hình tương tác: launcher gắn nhãn cho các dòng rsbook cần nhận ra ([ResearchBook:venv] / :error / :ready),
    // nên nhận ra được ở mọi ngôn ngữ mà không phải so chữ.
    if (interactive) env.RESEARCHBOOK_TAGS = "1";
    const child = spawn(py, args, { cwd: PKG_DIR, env, stdio: interactive ? ["ignore", "pipe", "pipe"] : "inherit" });
    // Ctrl+C khi chưa có menu (đang cài / khởi động): cửa sổ gửi tín hiệu cho cả launcher; rsbook chờ nó dừng êm.
    if (!sigintHooked) {
      sigintHooked = true;
      process.on("SIGINT", () => {});
    }
    if (!interactive) {
      child.on("exit", (code) => resolve(code ?? 1));
      if (!opts.noBrowser && !opts.restarted) waitReady(60).then((info) => info && openWeb(info.url));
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
        // [ResearchBook:venv] tạo môi trường / cài thư viện · [ResearchBook:error] lỗi · [ResearchBook:ready] địa chỉ
        const m = text.match(/^\[ResearchBook(?::(\w+))?\] (.*)$/);
        if (m && m[1] === "venv") {
          if (!libs) {
            installHeader(["libs"]);
            libs = new Progress(t("Thư viện"), SIZE.libs);
            libs.watch(path.join(HOME, "venv"), EXPECT.libs);
          }
        } else if (m) {
          endLibs(m[1] !== "error");
          if (m[1] !== "ready") say(m[2]);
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
      if (!opts.noBrowser && !opts.restarted) openWeb(info.url);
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

/**
 * Menu kiểu 9router: ↑/↓ chọn, Enter xác nhận, Ctrl+C tắt. Mục "Ngôn ngữ · Language" mở danh sách ngôn ngữ ngay tại chỗ
 * (Esc quay lại); chọn xong cả màn hình (khung logo + menu) vẽ lại bằng ngôn ngữ mới.
 */
class Menu {
  constructor(child) {
    this.child = child;
    this.mode = "main"; // "main" | "lang" (đang chọn ngôn ngữ)
    this.index = 0;
    this.langIndex = 0;
    this.note = ""; // dòng báo ngắn dưới menu (vd. vừa đổi ngôn ngữ)
    this.lines = 0; // số dòng màn hình menu đang chiếm (để vẽ lại tại chỗ)
    this.headerRows = 0; // số dòng của khung logo ngay trên menu; 0 = giữa hai phần đã có chữ khác (nhật ký...)
    this.onKey = this.onKey.bind(this);
  }

  /** Các mục của menu chính - tạo lại mỗi lần vẽ để nhãn theo ngôn ngữ hiện tại. */
  items() {
    return [
      { label: t("Mở ResearchBook trên trình duyệt"), run: () => openWeb(this.info.url) },
      { label: t("Xem nhật ký gần đây"), run: () => this.showLog() },
      { label: t("Tạo tệp báo lỗi"), run: () => this.makeReport() },
      { label: langLabel(), hint: langInfo().name, run: () => this.openLangs() },
      { label: t("Tắt ResearchBook"), run: () => this.shutdown() },
    ];
  }

  /** Các dòng menu sẽ in (không gồm khung logo); tách riêng để kiểm tra được mà không cần terminal thật. */
  frame() {
    // Dòng đang chọn: thanh nền màu đồng (màu logo), chữ đậm; mọi thanh dài bằng nhau cho gọn.
    const rows = (entries, current) => {
      const width = Math.max(...entries.map((e) => displayWidth(` ❯ ${e.text}${e.tail ? "  " + e.tail : ""} `)));
      return entries.map((e, i) => {
        if (i !== current || !TTY) {
          const mark = i === current ? "❯" : " ";
          return `   ${mark} ${e.text}${e.tail ? `  ${dim(e.tail)}` : ""}`; // thẳng cột với chữ trong thanh màu
        }
        const text = padEndW(` ❯ ${e.text}${e.tail ? "  " + e.tail : ""} `, width);
        return `  \x1b[48;2;202;122;94m\x1b[38;2;24;16;12m\x1b[1m${text}\x1b[0m`;
      });
    };
    if (this.mode === "lang") {
      return [
        `  ${bold(langLabel())}`,
        ...rows(LANGS.map((l) => ({ text: l.name, tail: l.code === LANG ? "✓" : "" })), this.langIndex),
        "",
        `  ${dim(t("↑/↓ chọn · Enter xác nhận · Esc quay lại"))}`,
      ];
    }
    const out = rows(this.items().map((it) => ({ text: it.label, tail: it.hint || "" })), this.index);
    if (this.note) out.push("", `  ${this.note}`);
    out.push("", `  ${dim(t("↑/↓ chọn · Enter xác nhận · Ctrl+C tắt"))}`);
    return out;
  }

  start(info) {
    this.info = info;
    // Thay logo chờ + tiến trình cài bằng giao diện chính gọn: khung logo, địa chỉ Server, menu.
    clearTransient();
    this.headerRows = header(info.url);
    readline.emitKeypressEvents(process.stdin);
    process.stdin.setRawMode(true);
    process.stdin.resume();
    process.stdin.on("keypress", this.onKey);
    if (TTY) process.stdout.write("\x1b[?25l"); // ẩn con trỏ nhấp nháy khi đang ở menu
    this.render();
  }

  stop() {
    if (!this.info) return;
    process.stdin.off("keypress", this.onKey);
    if (process.stdin.isTTY) process.stdin.setRawMode(false);
    process.stdin.pause();
    if (TTY) process.stdout.write("\x1b[?25h");
    this.info = null;
  }

  /** Xoá menu đang hiện (đưa con trỏ về đầu menu). */
  erase() {
    if (this.lines) process.stdout.write(`\x1b[${this.lines}A\x1b[0J`);
    this.lines = 0;
  }

  /** Vẽ menu bằng MỘT lần ghi, đè lên các dòng cũ (không xoá trắng trước) nên chuyển mục không bị chớp. */
  render() {
    const out = this.frame();
    let buf = this.lines ? `\x1b[${this.lines}A` : "";
    for (const l of out) buf += `\r${l}\x1b[K\n`;
    buf += "\x1b[0J"; // menu mới ngắn hơn menu cũ: xoá phần thừa bên dưới
    process.stdout.write(buf);
    this.lines = rowsOf(out);
  }

  /** Vẽ lại cả khung logo + menu (vừa đổi ngôn ngữ). Khung đã trôi khỏi màn hình / bị chen thì in khung mới bên dưới. */
  redraw() {
    const rows = process.stdout.rows || 0;
    const total = this.headerRows + this.lines;
    if (this.headerRows && (!rows || total < rows)) {
      process.stdout.write(`\x1b[${total}A\x1b[0J`);
      this.lines = 0;
    } else this.erase();
    this.headerRows = header(this.info.url);
    this.render();
  }

  onKey(_str, key) {
    if (!key || !this.info) return;
    if (key.ctrl && key.name === "c") return this.shutdown();
    if (this.mode === "lang") return this.onLangKey(key);
    const items = this.items();
    if (key.name === "up") this.index = (this.index + items.length - 1) % items.length;
    else if (key.name === "down") this.index = (this.index + 1) % items.length;
    else if (key.name === "return") return this.run(items[this.index]);
    else if (/^[1-9]$/.test(key.sequence || "") && Number(key.sequence) <= items.length) {
      this.index = Number(key.sequence) - 1;
      this.render();
      return this.run(items[this.index]);
    } else return;
    this.render();
  }

  run(item) {
    this.note = "";
    return item.run();
  }

  onLangKey(key) {
    const n = LANGS.length;
    if (key.name === "up") this.langIndex = (this.langIndex + n - 1) % n;
    else if (key.name === "down") this.langIndex = (this.langIndex + 1) % n;
    else if (key.name === "return") return this.chooseLang(LANGS[this.langIndex].code);
    else if (/^[1-9]$/.test(key.sequence || "") && Number(key.sequence) <= n) {
      return this.chooseLang(LANGS[Number(key.sequence) - 1].code);
    } else if (["escape", "left", "backspace", "q"].includes(key.name)) this.mode = "main";
    else return;
    this.render();
  }

  openLangs() {
    this.mode = "lang";
    this.langIndex = Math.max(0, LANGS.findIndex((l) => l.code === LANG));
    this.render();
  }

  chooseLang(code) {
    this.mode = "main";
    if (code === LANG) return this.render();
    setLang(code);
    this.note = `${green("✓")} ${t("Trang web cũng sẽ đổi theo ở lần mở tới.")}`;
    this.redraw();
  }

  showLog() {
    this.erase();
    console.log(dim(`--- ${LOG_FILE} ---`));
    for (const l of tailLog(25)) console.log(dim("  " + l));
    console.log("");
    this.headerRows = 0;
    this.render();
  }

  async makeReport() {
    this.erase();
    this.headerRows = 0;
    await report();
    console.log("");
    if (this.info) this.render();
  }

  shutdown() {
    if (!this.info) return;
    const info = this.info;
    this.stop();
    this.erase();
    say(t("Đang tắt ResearchBook..."));
    if (!requestStop(info)) killTree(this.child);
    setTimeout(() => killTree(this.child), 20000).unref();
  }
}

async function start(opts) {
  const info = await running();
  if (info) {
    say(t("ResearchBook đang chạy ở cửa sổ khác: {url}", { url: bold(info.url) }));
    if (!opts.noBrowser) openWeb(info.url);
    return 0;
  }
  if (!opts.restarted) banner();
  ensureHome();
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
      say(t("Đang tải bản mới của ResearchBook từ npm..."));
      const r = npmGlobal(["install", "-g", UPDATE_SPEC, "--no-fund", "--no-audit"]);
      if (r.status === 0) {
        // Chạy bản MỚI (tệp chương trình vừa được npm thay).
        const next = spawn(process.execPath, [path.join(PKG_DIR, "bin", "rsbook.js"), "--restarted", ...passThrough(opts)], {
          stdio: "inherit",
        });
        return await new Promise((resolve) => next.on("exit", (c2) => resolve(c2 ?? 0)));
      }
      warn(t("Chưa cập nhật được (xem lỗi ở trên). Đang chạy lại bản hiện tại."));
      npmPermissionHint(`i -g ${PKG.name}@latest`);
      warn(t("Có thể cập nhật tay: {cmd}", { cmd: `npm i -g ${PKG.name}@latest` }));
      opts = { ...opts, restarted: true };
      continue;
    }
    if (code === 0) {
      say(t("Đã tắt ResearchBook. Hẹn gặp lại!"));
      return 0;
    }
    console.error(red(t("ResearchBook đã dừng do lỗi (mã {code}). Nhật ký: {log}", { code, log: LOG_FILE })));
    return code;
  }
}

/** Tạo thư mục dữ liệu (kèm tệp đánh dấu để rsbook uninstall biết là thư mục của ResearchBook). */
const MANAGED_ENTRIES = new Set([".env", ".researchbook-home", ".version", ".python", ".lang", ".lang-web", "data", "logs",
  "pycache", "python", "run.json", "venv", "models", "copilot-runtime", "bin"]);

function isManagedEntry(name) {
  return MANAGED_ENTRIES.has(name) || name.startsWith("tmp-");
}

function unsafeHome(dir) {
  const real = (() => {
    try {
      return fs.realpathSync(dir);
    } catch {
      return path.resolve(dir);
    }
  })();
  const norm = (x) => (IS_WIN ? x.toLowerCase() : x).replace(/[\\/]+$/, "");
  const target = norm(real);
  const home = norm(path.resolve(os.homedir()));
  if (target === norm(path.parse(real).root) || target === home) return true;
  const rel = path.relative(target, home);
  return rel === "" || (!rel.startsWith("..") && !path.isAbsolute(rel));
}

function foreignEntries(dir) {
  try {
    return fs.readdirSync(dir).filter((n) => !isManagedEntry(n));
  } catch {
    return [];
  }
}

function ensureHome() {
  if (unsafeHome(HOME)) {
    fail(t("{path} không dùng làm thư mục dữ liệu được (thư mục người dùng hoặc ổ đĩa). Đặt RESEARCHBOOK_HOME là một thư mục con riêng.", { path: HOME }));
  }
  if (fs.existsSync(HOME) && !fs.existsSync(MARKER) && foreignEntries(HOME).length) {
    fail(t("{path} đã có tệp khác nên không dùng làm thư mục dữ liệu của ResearchBook. Chọn một thư mục trống.", { path: HOME }));
  }
  fs.mkdirSync(HOME, { recursive: true });
  if (!fs.existsSync(MARKER)) fs.writeFileSync(MARKER, "Thư mục dữ liệu của ResearchBook (rsbook uninstall xoá thư mục này).\n");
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
    say(t("ResearchBook không chạy."));
    return 0;
  }
  if (!requestStop(info)) fail(t("Không gửi được lệnh tắt. Hãy tắt ở cửa sổ đang chạy ResearchBook."));
  say(t("Đang tắt ResearchBook..."));
  if (await waitStopped(info)) {
    say(t("Đã tắt."));
    return 0;
  }
  fail(t("ResearchBook chưa tắt sau 20 giây. Hãy tắt ở cửa sổ đang chạy."));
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
  console.log(info ? `  ${green("●")} ${t("Đang chạy tại {url}", { url: info.url })}` : `  ${dim("○ " + t("Không chạy"))}`);
  const size = fs.existsSync(HOME) ? formatSize(dirSize(HOME)) : t("chưa có");
  console.log(`  ${t("Dữ liệu: {path} ({size})", { path: HOME, size })}`);
  if (fs.existsSync(HOME)) {
    const part = (...names) => names.reduce((s, n) => s + dirSize(path.join(HOME, n)), 0);
    console.log(`    ${t("Python và thư viện: {size}", { size: formatSize(part("python", "venv", "bin", "pycache")) })}`);
    console.log(`    ${t("Bộ cài thêm (mô hình): {size}", { size: formatSize(part("models")) })}`);
    console.log(`    ${t("Sổ tay, tài liệu, sao lưu: {size}", { size: formatSize(part("data")) })}`);
  }
  console.log(`  ${t("Ngôn ngữ: {name}", { name: langInfo().name })}`);
  const latest = await latestVersion();
  if (latest && isNewer(latest, PKG.version)) {
    console.log(`  ${yellow(t("Có bản mới {version}: {cmd}", { version: shortVersion(latest), cmd: "rsbook update" }))}`);
  }
  return 0;
}

async function update() {
  const latest = await latestVersion();
  if (!latest) fail(t("Không kiểm tra được bản mới (kiểm tra kết nối mạng)."));
  if (!isNewer(latest, PKG.version)) {
    say(t("Bạn đang dùng bản mới nhất ({version}).", { version: "v" + shortVersion(PKG.version) }));
    return 0;
  }
  const info = await running();
  if (info) {
    say(t("Tắt ResearchBook đang chạy để cập nhật..."));
    requestStop(info);
    await waitStopped(info);
  }
  say(t("Cập nhật {from} → {to}...", { from: "v" + shortVersion(PKG.version), to: "v" + shortVersion(latest) }));
  const r = npmGlobal(["install", "-g", UPDATE_SPEC, "--no-fund", "--no-audit"]);
  if (r.status !== 0) {
    npmPermissionHint(`i -g ${PKG.name}@latest`);
    fail(t("Chưa cập nhật được. Thử lại: {cmd}", { cmd: `npm i -g ${PKG.name}@latest` }));
  }
  say(t("Xong. Gõ rsbook để chạy bản mới."));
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
  if (exists && (!fs.existsSync(MARKER) || unsafeHome(HOME))) {
    fail(t("{path} không phải thư mục dữ liệu do ResearchBook tạo, nên không xoá.", { path: HOME }));
  }
  const foreign = exists ? foreignEntries(HOME) : [];
  console.log(bold(t("Gỡ ResearchBook khỏi máy")));
  if (exists) {
    console.log(`  ${t("Sẽ xoá: {path} ({size})", { path: HOME, size: formatSize(dirSize(HOME)) })}`);
    console.log(`  ${t("gồm toàn bộ sổ tay, nguồn, ghi chú, API key, bộ cài thêm và Python riêng của ResearchBook.")}`);
  }
  console.log(`  ${t("Sau đó gỡ chương trình ({cmd}).", { cmd: `npm uninstall -g ${PKG.name}` })}`);
  console.log(yellow(`  ${t("Không thể hoàn tác. Muốn giữ sổ tay, hãy sao lưu trước trong Cài đặt → Chi phí & sao lưu.")}`));
  if (!opts.yes) {
    // Từ xác nhận theo ngôn ngữ (gõ được không cần bộ gõ dấu); "XOA" luôn được nhận (tài liệu cũ hướng dẫn gõ XOA).
    const word = t("XOA||từ phải gõ để xác nhận xoá");
    const answer = await ask(`\n${t("Gõ {word} để xác nhận (Enter để huỷ): ", { word: bold(word) })}`);
    if (![word, "XOA"].includes(answer.trim().toUpperCase())) {
      say(t("Đã huỷ, không xoá gì."));
      return 0;
    }
  }
  const info = await running();
  if (info) {
    say(t("Tắt ResearchBook đang chạy..."));
    requestStop(info);
    await waitStopped(info);
  }
  cleanOutside();
  if (exists) {
    say(t("Đang xoá dữ liệu..."));
    try {
      for (const name of fs.readdirSync(HOME).filter(isManagedEntry)) {
        fs.rmSync(path.join(HOME, name), { recursive: true, force: true, maxRetries: 5, retryDelay: 400 });
      }
      if (foreign.length) {
        warn(t("Giữ lại {n} mục không phải của ResearchBook trong {path}: {names}", { n: foreign.length, path: HOME, names: foreign.slice(0, 5).join(", ") }));
      } else {
        fs.rmSync(HOME, { recursive: true, force: true, maxRetries: 5, retryDelay: 400 });
      }
    } catch (err) {
      fail(t("Chưa xoá hết được ({error}). Tắt ResearchBook ở mọi cửa sổ rồi chạy lại lệnh này.", { error: err.code || err.message }));
    }
  }
  say(t("Đang gỡ chương trình..."));
  const r = npmGlobal(["uninstall", "-g", PKG.name]);
  if (r.status !== 0) {
    warn(t("Chưa gỡ được chương trình. Gỡ tay: {cmd}", { cmd: `npm uninstall -g ${PKG.name}` }));
    npmPermissionHint(`uninstall -g ${PKG.name}`);
  }
  else say(t("Đã gỡ ResearchBook. Cảm ơn bạn đã dùng!"));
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
  [/([?&](?:unlock|ticket|dl)=)[^\s&"'#]+/gi, true],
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
  const gone = t("[đã xoá]");
  for (const v of secretValues()) text = text.split(v).join(gone);
  for (const [re, keepName] of SECRET_PATTERNS) text = text.replace(re, (m, g1) => (keepName ? g1 : "") + gone);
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
    t("ResearchBook - tệp báo lỗi (máy chủ không chạy) · tạo lúc {time}", { time: new Date().toLocaleString(langInfo().locale) }),
    t("Tệp này KHÔNG chứa nội dung tài liệu, câu hỏi, câu trả lời hay API key."),
    "",
    t("== Phiên bản =="),
    `rsbook ${PKG.version} · Node ${process.versions.node} · ${os.type()} ${os.release()} (${process.arch}) · ${LANG}`,
    t("Dữ liệu: {path} · phiên bản đã chạy lần cuối: {version}", { path: HOME, version: read(VERSION_FILE) }),
    t("Python riêng: {python} · môi trường thư viện: {venv}",
      { python: read(PYTHON_FILE), venv: venvReady() ? t("đủ") : t("chưa đủ / cần cài lại") }),
    t("Dung lượng: Python và thư viện {python}, bộ cài thêm {addons}, sổ tay {data}", {
      python: formatSize(part("python", "venv", "bin", "pycache")), addons: formatSize(part("models")), data: formatSize(part("data")),
    }),
    "",
    t("== Nhật ký gần đây =="),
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
  const name = t("researchbook-bao-loi||tên tệp báo lỗi: chữ thường không dấu, nối bằng gạch ngang");
  const dest = path.join(dir, `${name}-${stamp}.txt`);
  let body = null;
  const info = await running();
  if (info) {
    try {
      // X-RB-Lang: máy chủ viết tệp báo lỗi bằng ngôn ngữ này nếu có hỗ trợ (backend/app/i18n.py).
      const r = await getText(`${info.url}/api/system/report`, 20000, { "X-RB-Lang": LANG });
      if (r.status === 200) body = r.body;
    } catch {
      /* máy chủ không trả lời: dùng bản cơ bản */
    }
  }
  fs.writeFileSync(dest, redact(body || basicReport()), "utf8");
  say(t("Đã tạo tệp báo lỗi: {path}", { path: bold(dest) }));
  console.log(`  ${dim(t("Gửi tệp này cho người hỗ trợ bạn. Tệp không chứa tài liệu hay API key; mở xem trước nếu muốn."))}`);
  return 0;
}

function help() {
  const rows = [
    ["rsbook", t("chạy ResearchBook và mở trình duyệt")],
    ["rsbook stop", t("tắt ResearchBook đang chạy")],
    ["rsbook status", t("xem đang chạy không, phiên bản, dung lượng dữ liệu")],
    ["rsbook update", t("cập nhật lên bản mới nhất")],
    ["rsbook uninstall", t("xoá toàn bộ dữ liệu rồi gỡ chương trình")],
    ["rsbook report", t("tạo tệp báo lỗi để gửi người hỗ trợ (không có tài liệu hay API key)")],
    ["rsbook mcp config", t("cấu hình dán sẵn để nối trợ lý AI (Claude, Codex, Antigravity...) qua MCP")],
    [`rsbook mcp install ${t("[ứng dụng]")}`, t("tự thêm ResearchBook vào cấu hình MCP của ứng dụng đó")],
    [`rsbook lang ${t("[mã]")}`, t("xem / đổi ngôn ngữ ({codes})", { codes: LANGS.map((l) => l.code).join(", ") })],
  ];
  const width = Math.max(21, ...rows.map(([cmd]) => displayWidth(cmd) + 2));
  console.log(`${bold("rsbook")} - ResearchBook v${shortVersion(PKG.version)}\n`);
  for (const [cmd, desc] of rows) console.log(`  ${padEndW(cmd, width)}${desc}`);
  console.log(`\n  ${t("Tuỳ chọn khi chạy:  --no-browser (không tự mở trình duyệt)   --port <số> (đổi cổng)")}`);
  console.log(`  ${t("Dữ liệu: {path}", { path: HOME })}`);
  return 0;
}

/** rsbook lang: xem ngôn ngữ hiện tại + danh sách; rsbook lang <mã>: đổi (lưu cho lần sau, trang web đổi theo). */
function langCommand(arg) {
  if (arg) {
    const code = normLang(arg);
    if (!code) {
      fail(t('Không có ngôn ngữ "{code}". Chọn một trong: {codes}', { code: arg, codes: LANGS.map((l) => l.code).join(", ") }));
    }
    ensureHome();
    setLang(code);
    say(t("Ngôn ngữ: {name}", { name: bold(langInfo().name) }));
    console.log(`  ${dim(t("Trang web cũng sẽ đổi theo ở lần mở tới."))}`);
  } else {
    console.log(bold(langLabel()));
    for (const l of LANGS) console.log(`  ${l.code}  ${padEndW(l.name, 12)}${l.code === LANG ? green("✓") : ""}`);
    console.log(`\n  ${dim(t("Đổi: {cmd}", { cmd: "rsbook lang <" + LANGS.map((l) => l.code).join("|") + ">" }))}`);
  }
  const env = normLang(process.env.RSBOOK_LANG);
  if (env && env !== savedLang()) {
    warn(t("Biến RSBOOK_LANG={value} đang được đặt nên rsbook vẫn dùng ngôn ngữ đó.", { value: process.env.RSBOOK_LANG }));
  }
  return 0;
}

// ------------------------------------------------------------------ vào lệnh

async function main(argv) {
  const major = Number(process.versions.node.split(".")[0]);
  if (major < 18) fail(t("Cần Node.js 18 trở lên (đang dùng {version}).", { version: process.versions.node }));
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
    case "lang":
    case "language":
      return langCommand(rest[1]);
    case "mcp":
      if (rest[1] === "config") return require("./mcp.js").printConfig(rest[2]);
      if (rest[1] === "install") return require("./mcp.js").installConfig(rest[2]);
      // Không process.exit() khi xong: trên Windows, thoát ngay lúc kết nối fetch còn đang đóng làm Node sập
      // ("Assertion failed: !(handle->flags & UV_HANDLE_CLOSING)"). Đặt mã thoát rồi để Node tự kết thúc khi hết việc.
      return require("./mcp.js").run().then((code) => {
        process.exitCode = code;
        return new Promise(() => {});
      });
    case "help":
      return help();
    default:
      console.error(red(t('Không có lệnh "{cmd}".', { cmd })));
      help();
      return 1;
  }
}

if (require.main === module) {
  main(process.argv.slice(2)).then(
    (code) => process.exit(code || 0),
    (err) => fail(err && err.stack ? err.stack : String(err)),
  );
} else {
  // Nạp bằng require() (chỉ để kiểm tra): không chạy lệnh nào.
  module.exports = { t, messages, LANGS, setLang, webUrl, savedLang, normLang, displayWidth, headerLines, Menu,
    help, getLang: () => LANG };
}

// ------------------------------------------------------------------ bản dịch

/**
 * Bản dịch của mọi chữ rsbook in ra: { "câu tiếng Việt": { en, fr, zh, es, de } }. Văn phong + thuật ngữ theo
 * docs/i18n.md (fr xưng "vous", es "tú", de "du", zh "你"; giữ nguyên {biến}, lệnh, tên sản phẩm). Thêm câu mới: viết
 * t("câu tiếng Việt") rồi thêm một mục ở đây (thiếu thì hiện tiếng Việt, không hỏng). Khai báo hàm nên dùng được từ trên
 * tệp.
 */
function messages() {
  return {
    "{path} không dùng làm thư mục dữ liệu được (thư mục người dùng hoặc ổ đĩa). Đặt RESEARCHBOOK_HOME là một thư mục con riêng.": {
      en: "{path} cannot be the data folder (it is your user folder or a drive). Set RESEARCHBOOK_HOME to a dedicated subfolder.",
      fr: "{path} ne peut pas servir de dossier de données (dossier utilisateur ou lecteur). Définissez RESEARCHBOOK_HOME sur un sous-dossier dédié.",
      zh: "{path} 不能用作数据文件夹（这是用户文件夹或磁盘根目录）。请把 RESEARCHBOOK_HOME 设为一个专用子文件夹。",
      es: "{path} no puede ser la carpeta de datos (es tu carpeta de usuario o una unidad). Pon RESEARCHBOOK_HOME en una subcarpeta propia.",
      de: "{path} kann nicht als Datenordner verwendet werden (es ist dein Benutzerordner oder ein Laufwerk). Setze RESEARCHBOOK_HOME auf einen eigenen Unterordner.",
    },
    "{path} đã có tệp khác nên không dùng làm thư mục dữ liệu của ResearchBook. Chọn một thư mục trống.": {
      en: "{path} already contains other files, so it cannot be ResearchBook's data folder. Choose an empty folder.",
      fr: "{path} contient déjà d'autres fichiers et ne peut pas servir de dossier de données ResearchBook. Choisissez un dossier vide.",
      zh: "{path} 中已有其他文件，不能用作 ResearchBook 的数据文件夹。请选择一个空文件夹。",
      es: "{path} ya contiene otros archivos, así que no puede ser la carpeta de datos de ResearchBook. Elige una carpeta vacía.",
      de: "{path} enthält bereits andere Dateien und kann daher nicht der Datenordner von ResearchBook sein. Wähle einen leeren Ordner.",
    },
    "Giữ lại {n} mục không phải của ResearchBook trong {path}: {names}": {
      en: "Kept {n} items in {path} that do not belong to ResearchBook: {names}",
      fr: "{n} éléments de {path} n'appartenant pas à ResearchBook ont été conservés : {names}",
      zh: "保留了 {path} 中 {n} 个不属于 ResearchBook 的项目：{names}",
      es: "Se conservaron {n} elementos de {path} que no son de ResearchBook: {names}",
      de: "{n} Elemente in {path} gehören nicht zu ResearchBook und wurden behalten: {names}",
    },
    // --- khung logo, cài lần đầu
    "Sổ tay nghiên cứu chạy trên máy của bạn": {
      en: "A research notebook that runs on your own computer",
      fr: "Un carnet de recherche qui fonctionne sur votre ordinateur",
      zh: "在你自己电脑上运行的研究笔记本",
      es: "Un cuaderno de investigación que funciona en tu ordenador",
      de: "Ein Forschungs-Notebook, das auf deinem Computer läuft",
    },
    "Server: {url}": { en: "Server: {url}", fr: "Serveur : {url}", zh: "服务器：{url}", es: "Servidor: {url}", de: "Server: {url}" },
    "{n} MB": { en: "{n} MB", fr: "{n} Mo", zh: "{n} MB", es: "{n} MB", de: "{n} MB" },
    "{n} GB": { en: "{n} GB", fr: "{n} Go", zh: "{n} GB", es: "{n} GB", de: "{n} GB" },
    "Đang cài các thành phần (~{size}, chỉ lần đầu):": {
      en: "Installing components (~{size}, first run only):",
      fr: "Installation des composants (~{size}, uniquement la première fois) :",
      zh: "正在安装组件（约 {size}，仅首次需要）：",
      es: "Instalando componentes (~{size}, solo la primera vez):",
      de: "Komponenten werden installiert (~{size}, nur beim ersten Start):",
    },
    "Công cụ cài đặt uv": { en: "uv installer", fr: "Installateur uv", zh: "uv 安装工具", es: "Instalador uv", de: "uv-Installer" },
    "Thư viện": { en: "Libraries", fr: "Bibliothèques", zh: "依赖库", es: "Bibliotecas", de: "Bibliotheken" },
    "hết thời gian chờ": {
      en: "timed out",
      fr: "délai d'attente dépassé",
      zh: "等待超时",
      es: "tiempo de espera agotado",
      de: "Zeitüberschreitung",
    },
    "HTTP {status} khi tải {url}": {
      en: "HTTP {status} while downloading {url}",
      fr: "HTTP {status} lors du téléchargement de {url}",
      zh: "下载 {url} 时出错（HTTP {status}）",
      es: "HTTP {status} al descargar {url}",
      de: "HTTP {status} beim Herunterladen von {url}",
    },
    "Chưa hỗ trợ máy này ({platform}).": {
      en: "This computer isn't supported yet ({platform}).",
      fr: "Cet ordinateur n'est pas encore pris en charge ({platform}).",
      zh: "暂不支持这台电脑（{platform}）。",
      es: "Este equipo aún no es compatible ({platform}).",
      de: "Dieser Computer wird noch nicht unterstützt ({platform}).",
    },
    "không tải được mã kiểm tra của uv": {
      en: "couldn't download the uv checksum",
      fr: "impossible de télécharger la somme de contrôle de uv",
      zh: "无法下载 uv 的校验码",
      es: "no se pudo descargar la suma de verificación de uv",
      de: "die Prüfsumme von uv konnte nicht heruntergeladen werden",
    },
    "tệp uv tải về bị hỏng (sai mã SHA-256)": {
      en: "the downloaded uv file is corrupted (SHA-256 mismatch)",
      fr: "le fichier uv téléchargé est corrompu (SHA-256 incorrect)",
      zh: "下载的 uv 文件已损坏（SHA-256 不匹配）",
      es: "el archivo de uv descargado está dañado (el SHA-256 no coincide)",
      de: "die heruntergeladene uv-Datei ist beschädigt (SHA-256 stimmt nicht überein)",
    },
    "không giải nén được uv": {
      en: "couldn't extract uv",
      fr: "impossible d'extraire uv",
      zh: "无法解压 uv",
      es: "no se pudo descomprimir uv",
      de: "uv konnte nicht entpackt werden",
    },
    "không tìm thấy uv trong tệp tải về": {
      en: "uv wasn't found in the download",
      fr: "uv est introuvable dans le fichier téléchargé",
      zh: "下载的文件中找不到 uv",
      es: "no se encontró uv en el archivo descargado",
      de: "uv wurde im Download nicht gefunden",
    },
    "Chưa tải được uv: {error}. Kiểm tra kết nối mạng rồi chạy lại rsbook.": {
      en: "Couldn't download uv: {error}. Check your internet connection and run rsbook again.",
      fr: "Impossible de télécharger uv : {error}. Vérifiez votre connexion Internet, puis relancez rsbook.",
      zh: "无法下载 uv：{error}。请检查网络连接，然后重新运行 rsbook。",
      es: "No se pudo descargar uv: {error}. Revisa tu conexión a internet y vuelve a ejecutar rsbook.",
      de: "uv konnte nicht heruntergeladen werden: {error}. Prüfe deine Internetverbindung und starte rsbook erneut.",
    },
    "Chưa tải được Python. Kiểm tra kết nối mạng rồi chạy lại rsbook.": {
      en: "Couldn't download Python. Check your internet connection and run rsbook again.",
      fr: "Impossible de télécharger Python. Vérifiez votre connexion Internet, puis relancez rsbook.",
      zh: "无法下载 Python。请检查网络连接，然后重新运行 rsbook。",
      es: "No se pudo descargar Python. Revisa tu conexión a internet y vuelve a ejecutar rsbook.",
      de: "Python konnte nicht heruntergeladen werden. Prüfe deine Internetverbindung und starte rsbook erneut.",
    },
    "Đã tải Python nhưng không tìm thấy. Hãy chạy lại rsbook.": {
      en: "Python was downloaded but can't be found. Please run rsbook again.",
      fr: "Python a été téléchargé mais reste introuvable. Relancez rsbook.",
      zh: "Python 已下载，但找不到它。请重新运行 rsbook。",
      es: "Python se descargó, pero no se encuentra. Vuelve a ejecutar rsbook.",
      de: "Python wurde heruntergeladen, ist aber nicht auffindbar. Starte rsbook erneut.",
    },
    "Mở trình duyệt và vào: {url}": {
      en: "Open your browser and go to: {url}",
      fr: "Ouvrez votre navigateur et allez sur : {url}",
      zh: "请打开浏览器并访问：{url}",
      es: "Abre el navegador y ve a: {url}",
      de: "Öffne deinen Browser und gehe zu: {url}",
    },
    "Nếu lỗi là EACCES (không có quyền): gõ {cmd}, hoặc cài Node.js bằng nvm / Homebrew để khỏi cần sudo.": {
      en: "If the error is EACCES (permission denied): type {cmd}, or install Node.js with nvm / Homebrew so you don't need sudo.",
      fr: "Si l'erreur est EACCES (permission refusée) : tapez {cmd}, ou installez Node.js avec nvm / Homebrew pour ne plus avoir besoin de sudo.",
      zh: "如果错误是 EACCES（没有权限）：输入 {cmd}，或用 nvm / Homebrew 安装 Node.js，就不再需要 sudo。",
      es: "Si el error es EACCES (permiso denegado): escribe {cmd}, o instala Node.js con nvm / Homebrew para no necesitar sudo.",
      de: "Wenn der Fehler EACCES lautet (keine Berechtigung): gib {cmd} ein oder installiere Node.js mit nvm / Homebrew, damit du kein sudo brauchst.",
    },

    // --- menu
    "Mở ResearchBook trên trình duyệt": {
      en: "Open ResearchBook in your browser",
      fr: "Ouvrir ResearchBook dans le navigateur",
      zh: "在浏览器中打开 ResearchBook",
      es: "Abrir ResearchBook en el navegador",
      de: "ResearchBook im Browser öffnen",
    },
    "Xem nhật ký gần đây": {
      en: "View recent logs",
      fr: "Voir les journaux récents",
      zh: "查看最近的日志",
      es: "Ver registros recientes",
      de: "Letzte Protokolle anzeigen",
    },
    "Tạo tệp báo lỗi": {
      en: "Create bug report",
      fr: "Créer un rapport de bug",
      zh: "生成错误报告",
      es: "Crear informe de errores",
      de: "Fehlerbericht erstellen",
    },
    "Ngôn ngữ": { en: "Language", fr: "Langue", zh: "语言", es: "Idioma", de: "Sprache" },
    "Tắt ResearchBook": {
      en: "Turn off ResearchBook",
      fr: "Arrêter ResearchBook",
      zh: "关闭 ResearchBook",
      es: "Apagar ResearchBook",
      de: "ResearchBook beenden",
    },
    "↑/↓ chọn · Enter xác nhận · Ctrl+C tắt": {
      en: "↑/↓ select · Enter confirm · Ctrl+C turn off",
      fr: "↑/↓ choisir · Entrée valider · Ctrl+C arrêter",
      zh: "↑/↓ 选择 · Enter 确认 · Ctrl+C 关闭",
      es: "↑/↓ elegir · Enter confirmar · Ctrl+C apagar",
      de: "↑/↓ auswählen · Enter bestätigen · Ctrl+C beenden",
    },
    "↑/↓ chọn · Enter xác nhận · Esc quay lại": {
      en: "↑/↓ select · Enter confirm · Esc back",
      fr: "↑/↓ choisir · Entrée valider · Échap retour",
      zh: "↑/↓ 选择 · Enter 确认 · Esc 返回",
      es: "↑/↓ elegir · Enter confirmar · Esc volver",
      de: "↑/↓ auswählen · Enter bestätigen · Esc zurück",
    },
    "Trang web cũng sẽ đổi theo ở lần mở tới.": {
      en: "The web page will switch too the next time you open it.",
      fr: "La page web suivra à sa prochaine ouverture.",
      zh: "下次打开网页时，网页也会随之切换。",
      es: "La página web también cambiará la próxima vez que la abras.",
      de: "Die Webseite wechselt beim nächsten Öffnen ebenfalls.",
    },
    "Đang tắt ResearchBook...": {
      en: "Turning off ResearchBook...",
      fr: "Arrêt de ResearchBook...",
      zh: "正在关闭 ResearchBook...",
      es: "Apagando ResearchBook...",
      de: "ResearchBook wird beendet...",
    },

    // --- chạy / dừng
    "ResearchBook đang chạy ở cửa sổ khác: {url}": {
      en: "ResearchBook is already running in another window: {url}",
      fr: "ResearchBook est déjà ouvert dans une autre fenêtre : {url}",
      zh: "ResearchBook 已在另一个窗口中运行：{url}",
      es: "ResearchBook ya se está ejecutando en otra ventana: {url}",
      de: "ResearchBook läuft bereits in einem anderen Fenster: {url}",
    },
    "Đang tải bản mới của ResearchBook từ npm...": {
      en: "Downloading the new version of ResearchBook from npm...",
      fr: "Téléchargement de la nouvelle version de ResearchBook depuis npm...",
      zh: "正在从 npm 下载 ResearchBook 新版本...",
      es: "Descargando la nueva versión de ResearchBook desde npm...",
      de: "Neue Version von ResearchBook wird von npm heruntergeladen...",
    },
    "Chưa cập nhật được (xem lỗi ở trên). Đang chạy lại bản hiện tại.": {
      en: "Couldn't update (see the error above). Restarting the current version.",
      fr: "Échec de la mise à jour (voir l'erreur ci-dessus). Redémarrage de la version actuelle.",
      zh: "更新失败（见上方错误）。正在重新运行当前版本。",
      es: "No se pudo actualizar (mira el error de arriba). Reiniciando la versión actual.",
      de: "Update fehlgeschlagen (siehe Fehler oben). Die aktuelle Version wird neu gestartet.",
    },
    "Có thể cập nhật tay: {cmd}": {
      en: "You can update manually: {cmd}",
      fr: "Vous pouvez mettre à jour manuellement : {cmd}",
      zh: "也可以手动更新：{cmd}",
      es: "Puedes actualizar manualmente: {cmd}",
      de: "Du kannst manuell aktualisieren: {cmd}",
    },
    "Đã tắt ResearchBook. Hẹn gặp lại!": {
      en: "ResearchBook is off. See you soon!",
      fr: "ResearchBook est arrêté. À bientôt !",
      zh: "ResearchBook 已关闭。再见！",
      es: "ResearchBook se ha apagado. ¡Hasta pronto!",
      de: "ResearchBook wurde beendet. Bis bald!",
    },
    "ResearchBook đã dừng do lỗi (mã {code}). Nhật ký: {log}": {
      en: "ResearchBook stopped because of an error (code {code}). Log: {log}",
      fr: "ResearchBook s'est arrêté à cause d'une erreur (code {code}). Journal : {log}",
      zh: "ResearchBook 因出错而停止（代码 {code}）。日志：{log}",
      es: "ResearchBook se detuvo por un error (código {code}). Registro: {log}",
      de: "ResearchBook wurde wegen eines Fehlers beendet (Code {code}). Protokoll: {log}",
    },
    "ResearchBook không chạy.": {
      en: "ResearchBook isn't running.",
      fr: "ResearchBook n'est pas lancé.",
      zh: "ResearchBook 没有在运行。",
      es: "ResearchBook no se está ejecutando.",
      de: "ResearchBook läuft nicht.",
    },
    "Không gửi được lệnh tắt. Hãy tắt ở cửa sổ đang chạy ResearchBook.": {
      en: "Couldn't send the shutdown command. Turn it off from the window where ResearchBook is running.",
      fr: "Impossible d'envoyer la commande d'arrêt. Arrêtez-le depuis la fenêtre où ResearchBook est ouvert.",
      zh: "无法发送关闭命令。请在运行 ResearchBook 的窗口中关闭它。",
      es: "No se pudo enviar la orden de apagado. Apágalo desde la ventana donde se ejecuta ResearchBook.",
      de: "Der Befehl zum Beenden konnte nicht gesendet werden. Beende ResearchBook in dem Fenster, in dem es läuft.",
    },
    "Đã tắt.": { en: "Turned off.", fr: "Arrêté.", zh: "已关闭。", es: "Apagado.", de: "Beendet." },
    "ResearchBook chưa tắt sau 20 giây. Hãy tắt ở cửa sổ đang chạy.": {
      en: "ResearchBook still hasn't stopped after 20 seconds. Turn it off from the window where it's running.",
      fr: "ResearchBook ne s'est pas arrêté au bout de 20 secondes. Arrêtez-le depuis la fenêtre où il est ouvert.",
      zh: "20 秒后 ResearchBook 仍未关闭。请在运行它的窗口中关闭。",
      es: "ResearchBook sigue sin apagarse tras 20 segundos. Apágalo desde la ventana donde se ejecuta.",
      de: "ResearchBook ist nach 20 Sekunden noch nicht beendet. Beende es in dem Fenster, in dem es läuft.",
    },

    // --- rsbook status / update
    "Đang chạy tại {url}": {
      en: "Running at {url}",
      fr: "En cours d'exécution sur {url}",
      zh: "正在运行：{url}",
      es: "En ejecución en {url}",
      de: "Läuft unter {url}",
    },
    "Không chạy": { en: "Not running", fr: "Arrêté", zh: "未运行", es: "Detenido", de: "Läuft nicht" },
    "Dữ liệu: {path} ({size})": {
      en: "Data: {path} ({size})",
      fr: "Données : {path} ({size})",
      zh: "数据：{path}（{size}）",
      es: "Datos: {path} ({size})",
      de: "Daten: {path} ({size})",
    },
    "chưa có": { en: "not created yet", fr: "pas encore créé", zh: "尚未创建", es: "aún no existe", de: "noch nicht angelegt" },
    "Python và thư viện: {size}": {
      en: "Python and libraries: {size}",
      fr: "Python et bibliothèques : {size}",
      zh: "Python 和依赖库：{size}",
      es: "Python y bibliotecas: {size}",
      de: "Python und Bibliotheken: {size}",
    },
    "Bộ cài thêm (mô hình): {size}": {
      en: "Add-ons (models): {size}",
      fr: "Modules (modèles) : {size}",
      zh: "扩展组件（模型）：{size}",
      es: "Complementos (modelos): {size}",
      de: "Add-ons (Modelle): {size}",
    },
    "Sổ tay, tài liệu, sao lưu: {size}": {
      en: "Notebooks, documents, backups: {size}",
      fr: "Notebooks, documents, sauvegardes : {size}",
      zh: "笔记本、文档、备份：{size}",
      es: "Cuadernos, documentos, copias de seguridad: {size}",
      de: "Notebooks, Dokumente, Backups: {size}",
    },
    "Ngôn ngữ: {name}": { en: "Language: {name}", fr: "Langue : {name}", zh: "语言：{name}", es: "Idioma: {name}", de: "Sprache: {name}" },
    "Có bản mới {version}: {cmd}": {
      en: "New version {version} available: {cmd}",
      fr: "Nouvelle version {version} disponible : {cmd}",
      zh: "有新版本 {version}：{cmd}",
      es: "Hay una versión nueva ({version}): {cmd}",
      de: "Neue Version {version} verfügbar: {cmd}",
    },
    "Không kiểm tra được bản mới (kiểm tra kết nối mạng).": {
      en: "Couldn't check for a new version (check your internet connection).",
      fr: "Impossible de vérifier les mises à jour (vérifiez votre connexion Internet).",
      zh: "无法检查新版本（请检查网络连接）。",
      es: "No se pudo buscar una versión nueva (revisa tu conexión a internet).",
      de: "Suche nach neuer Version fehlgeschlagen (prüfe deine Internetverbindung).",
    },
    "Bạn đang dùng bản mới nhất ({version}).": {
      en: "You're on the latest version ({version}).",
      fr: "Vous utilisez la dernière version ({version}).",
      zh: "你正在使用最新版本（{version}）。",
      es: "Estás usando la versión más reciente ({version}).",
      de: "Du verwendest bereits die neueste Version ({version}).",
    },
    "Tắt ResearchBook đang chạy để cập nhật...": {
      en: "Turning off ResearchBook to update...",
      fr: "Arrêt de ResearchBook pour la mise à jour...",
      zh: "正在关闭 ResearchBook 以便更新...",
      es: "Apagando ResearchBook para actualizar...",
      de: "ResearchBook wird für das Update beendet...",
    },
    "Cập nhật {from} → {to}...": {
      en: "Updating {from} → {to}...",
      fr: "Mise à jour {from} → {to}...",
      zh: "正在更新 {from} → {to}...",
      es: "Actualizando {from} → {to}...",
      de: "Update {from} → {to}...",
    },
    "Chưa cập nhật được. Thử lại: {cmd}": {
      en: "Couldn't update. Try again: {cmd}",
      fr: "Échec de la mise à jour. Réessayez : {cmd}",
      zh: "更新失败。请重试：{cmd}",
      es: "No se pudo actualizar. Inténtalo de nuevo: {cmd}",
      de: "Update fehlgeschlagen. Versuch es erneut: {cmd}",
    },
    "Xong. Gõ rsbook để chạy bản mới.": {
      en: "Done. Type rsbook to run the new version.",
      fr: "Terminé. Tapez rsbook pour lancer la nouvelle version.",
      zh: "完成。输入 rsbook 运行新版本。",
      es: "Listo. Escribe rsbook para ejecutar la nueva versión.",
      de: "Fertig. Gib rsbook ein, um die neue Version zu starten.",
    },

    // --- rsbook uninstall
    "{path} không phải thư mục dữ liệu do ResearchBook tạo, nên không xoá.": {
      en: "{path} isn't a data folder created by ResearchBook, so it won't be deleted.",
      fr: "{path} n'est pas un dossier de données créé par ResearchBook : il ne sera pas supprimé.",
      zh: "{path} 不是 ResearchBook 创建的数据文件夹，因此不会删除。",
      es: "{path} no es una carpeta de datos creada por ResearchBook, así que no se borrará.",
      de: "{path} ist kein von ResearchBook angelegter Datenordner und wird daher nicht gelöscht.",
    },
    "Gỡ ResearchBook khỏi máy": {
      en: "Uninstall ResearchBook from this computer",
      fr: "Désinstaller ResearchBook de cet ordinateur",
      zh: "从这台电脑卸载 ResearchBook",
      es: "Desinstalar ResearchBook de este equipo",
      de: "ResearchBook von diesem Computer deinstallieren",
    },
    "Sẽ xoá: {path} ({size})": {
      en: "Will delete: {path} ({size})",
      fr: "Sera supprimé : {path} ({size})",
      zh: "将删除：{path}（{size}）",
      es: "Se borrará: {path} ({size})",
      de: "Wird gelöscht: {path} ({size})",
    },
    "gồm toàn bộ sổ tay, nguồn, ghi chú, API key, bộ cài thêm và Python riêng của ResearchBook.": {
      en: "including all notebooks, sources, notes, API keys, add-ons and ResearchBook's own Python.",
      fr: "y compris tous les notebooks, sources, notes, clés API, modules et le Python propre à ResearchBook.",
      zh: "包括所有笔记本、来源、笔记、API 密钥、扩展组件以及 ResearchBook 自带的 Python。",
      es: "incluidos todos los cuadernos, fuentes, notas, claves API, complementos y el Python propio de ResearchBook.",
      de: "einschließlich aller Notebooks, Quellen, Notizen, API-Schlüssel, Add-ons und des eigenen Python von ResearchBook.",
    },
    "Sau đó gỡ chương trình ({cmd}).": {
      en: "Then the program is removed ({cmd}).",
      fr: "Le programme est ensuite désinstallé ({cmd}).",
      zh: "然后卸载程序（{cmd}）。",
      es: "Después se desinstala el programa ({cmd}).",
      de: "Danach wird das Programm deinstalliert ({cmd}).",
    },
    "Không thể hoàn tác. Muốn giữ sổ tay, hãy sao lưu trước trong Cài đặt → Chi phí & sao lưu.": {
      en: "This can't be undone. To keep your notebooks, back them up first in Settings → Costs & backup.",
      fr: "Action irréversible. Pour garder vos notebooks, sauvegardez-les d'abord dans Paramètres → Coûts et sauvegarde.",
      zh: "此操作无法撤销。如需保留笔记本，请先在“设置 → 费用与备份”中备份。",
      es: "No se puede deshacer. Si quieres conservar tus cuadernos, haz antes una copia en Ajustes → Costes y copia de seguridad.",
      de: "Das kann nicht rückgängig gemacht werden. Wenn du deine Notebooks behalten willst, erstelle vorher ein Backup unter Einstellungen → Kosten & Backup.",
    },
    "XOA||từ phải gõ để xác nhận xoá": { en: "DELETE", fr: "SUPPRIMER", zh: "DELETE", es: "BORRAR", de: "ENTFERNEN" },
    "Gõ {word} để xác nhận (Enter để huỷ): ": {
      en: "Type {word} to confirm (Enter to cancel): ",
      fr: "Tapez {word} pour confirmer (Entrée pour annuler) : ",
      zh: "输入 {word} 确认（按 Enter 取消）：",
      es: "Escribe {word} para confirmar (Enter para cancelar): ",
      de: "Gib {word} ein, um zu bestätigen (Enter zum Abbrechen): ",
    },
    "Đã huỷ, không xoá gì.": {
      en: "Cancelled. Nothing was deleted.",
      fr: "Annulé : rien n'a été supprimé.",
      zh: "已取消，没有删除任何内容。",
      es: "Cancelado. No se ha borrado nada.",
      de: "Abgebrochen. Es wurde nichts gelöscht.",
    },
    "Tắt ResearchBook đang chạy...": {
      en: "Turning off ResearchBook...",
      fr: "Arrêt de ResearchBook...",
      zh: "正在关闭 ResearchBook...",
      es: "Apagando ResearchBook...",
      de: "ResearchBook wird beendet...",
    },
    "Đang xoá dữ liệu...": {
      en: "Deleting data...",
      fr: "Suppression des données...",
      zh: "正在删除数据...",
      es: "Borrando datos...",
      de: "Daten werden gelöscht...",
    },
    "Chưa xoá hết được ({error}). Tắt ResearchBook ở mọi cửa sổ rồi chạy lại lệnh này.": {
      en: "Couldn't delete everything ({error}). Turn off ResearchBook in every window, then run this command again.",
      fr: "Impossible de tout supprimer ({error}). Arrêtez ResearchBook dans toutes les fenêtres, puis relancez cette commande.",
      zh: "未能全部删除（{error}）。请在所有窗口中关闭 ResearchBook，然后重新运行此命令。",
      es: "No se pudo borrar todo ({error}). Apaga ResearchBook en todas las ventanas y vuelve a ejecutar este comando.",
      de: "Nicht alles konnte gelöscht werden ({error}). Beende ResearchBook in allen Fenstern und führe diesen Befehl erneut aus.",
    },
    "Đang gỡ chương trình...": {
      en: "Removing the program...",
      fr: "Désinstallation du programme...",
      zh: "正在卸载程序...",
      es: "Desinstalando el programa...",
      de: "Programm wird deinstalliert...",
    },
    "Chưa gỡ được chương trình. Gỡ tay: {cmd}": {
      en: "Couldn't remove the program. Remove it manually: {cmd}",
      fr: "Impossible de désinstaller le programme. Désinstallez-le manuellement : {cmd}",
      zh: "无法卸载程序。请手动卸载：{cmd}",
      es: "No se pudo desinstalar el programa. Desinstálalo manualmente: {cmd}",
      de: "Das Programm konnte nicht deinstalliert werden. Deinstalliere es manuell: {cmd}",
    },
    "Đã gỡ ResearchBook. Cảm ơn bạn đã dùng!": {
      en: "ResearchBook has been uninstalled. Thanks for using it!",
      fr: "ResearchBook a été désinstallé. Merci de l'avoir utilisé !",
      zh: "ResearchBook 已卸载。感谢使用！",
      es: "ResearchBook se ha desinstalado. ¡Gracias por usarlo!",
      de: "ResearchBook wurde deinstalliert. Danke fürs Benutzen!",
    },

    // --- tệp báo lỗi
    "[đã xoá]": { en: "[removed]", fr: "[supprimé]", zh: "[已删除]", es: "[eliminado]", de: "[entfernt]" },
    "researchbook-bao-loi||tên tệp báo lỗi: chữ thường không dấu, nối bằng gạch ngang": {
      en: "researchbook-bug-report",
      fr: "researchbook-rapport-bug",
      zh: "researchbook-bug-report",
      es: "researchbook-informe-errores",
      de: "researchbook-fehlerbericht",
    },
    "ResearchBook - tệp báo lỗi (máy chủ không chạy) · tạo lúc {time}": {
      en: "ResearchBook - bug report (server not running) · created {time}",
      fr: "ResearchBook - rapport de bug (serveur arrêté) · créé le {time}",
      zh: "ResearchBook - 错误报告（服务器未运行）· 生成于 {time}",
      es: "ResearchBook - informe de errores (servidor detenido) · creado el {time}",
      de: "ResearchBook - Fehlerbericht (Server läuft nicht) · erstellt am {time}",
    },
    "Tệp này KHÔNG chứa nội dung tài liệu, câu hỏi, câu trả lời hay API key.": {
      en: "This file does NOT contain your documents, questions, answers or API keys.",
      fr: "Ce fichier ne contient PAS vos documents, questions, réponses ni clés API.",
      zh: "此文件不包含文档内容、提问、回答或 API 密钥。",
      es: "Este archivo NO contiene tus documentos, preguntas, respuestas ni claves API.",
      de: "Diese Datei enthält KEINE Dokumente, Fragen, Antworten oder API-Schlüssel.",
    },
    "== Phiên bản ==": { en: "== Version ==", fr: "== Version ==", zh: "== 版本 ==", es: "== Versión ==", de: "== Version ==" },
    "Dữ liệu: {path} · phiên bản đã chạy lần cuối: {version}": {
      en: "Data: {path} · last version run: {version}",
      fr: "Données : {path} · dernière version lancée : {version}",
      zh: "数据：{path} · 上次运行的版本：{version}",
      es: "Datos: {path} · última versión ejecutada: {version}",
      de: "Daten: {path} · zuletzt gestartete Version: {version}",
    },
    "Python riêng: {python} · môi trường thư viện: {venv}": {
      en: "Bundled Python: {python} · library environment: {venv}",
      fr: "Python dédié : {python} · environnement des bibliothèques : {venv}",
      zh: "自带 Python：{python} · 依赖库环境：{venv}",
      es: "Python propio: {python} · entorno de bibliotecas: {venv}",
      de: "Eigenes Python: {python} · Bibliotheksumgebung: {venv}",
    },
    "đủ": { en: "complete", fr: "complet", zh: "完整", es: "completo", de: "vollständig" },
    "chưa đủ / cần cài lại": {
      en: "incomplete / needs reinstalling",
      fr: "incomplet / à réinstaller",
      zh: "不完整 / 需要重新安装",
      es: "incompleto / hay que reinstalarlo",
      de: "unvollständig / muss neu installiert werden",
    },
    "Dung lượng: Python và thư viện {python}, bộ cài thêm {addons}, sổ tay {data}": {
      en: "Disk usage: Python and libraries {python}, add-ons {addons}, notebooks {data}",
      fr: "Espace utilisé : Python et bibliothèques {python}, modules {addons}, notebooks {data}",
      zh: "占用空间：Python 和依赖库 {python}，扩展组件 {addons}，笔记本 {data}",
      es: "Espacio usado: Python y bibliotecas {python}, complementos {addons}, cuadernos {data}",
      de: "Speicherbelegung: Python und Bibliotheken {python}, Add-ons {addons}, Notebooks {data}",
    },
    "== Nhật ký gần đây ==": {
      en: "== Recent logs ==",
      fr: "== Journaux récents ==",
      zh: "== 最近的日志 ==",
      es: "== Registros recientes ==",
      de: "== Letzte Protokolle ==",
    },
    "Đã tạo tệp báo lỗi: {path}": {
      en: "Bug report created: {path}",
      fr: "Rapport de bug créé : {path}",
      zh: "已生成错误报告：{path}",
      es: "Informe de errores creado: {path}",
      de: "Fehlerbericht erstellt: {path}",
    },
    "Gửi tệp này cho người hỗ trợ bạn. Tệp không chứa tài liệu hay API key; mở xem trước nếu muốn.": {
      en: "Send this file to whoever is helping you. It contains no documents or API keys; feel free to open it first.",
      fr: "Envoyez ce fichier à la personne qui vous aide. Il ne contient ni documents ni clés API ; vous pouvez l'ouvrir pour vérifier.",
      zh: "把这个文件发给帮助你的人。文件不含文档或 API 密钥；发送前可以先打开看看。",
      es: "Envía este archivo a quien te esté ayudando. No incluye documentos ni claves API; si quieres, ábrelo antes para revisarlo.",
      de: "Schick diese Datei an die Person, die dir hilft. Sie enthält keine Dokumente oder API-Schlüssel; du kannst sie vorher öffnen und prüfen.",
    },

    // --- rsbook help / lang / lỗi lệnh
    "chạy ResearchBook và mở trình duyệt": {
      en: "start ResearchBook and open the browser",
      fr: "lancer ResearchBook et ouvrir le navigateur",
      zh: "启动 ResearchBook 并打开浏览器",
      es: "iniciar ResearchBook y abrir el navegador",
      de: "ResearchBook starten und den Browser öffnen",
    },
    "tắt ResearchBook đang chạy": {
      en: "turn off the running ResearchBook",
      fr: "arrêter ResearchBook s'il est lancé",
      zh: "关闭正在运行的 ResearchBook",
      es: "apagar ResearchBook si se está ejecutando",
      de: "laufendes ResearchBook beenden",
    },
    "xem đang chạy không, phiên bản, dung lượng dữ liệu": {
      en: "show whether it's running, the version and data size",
      fr: "afficher l'état, la version et la taille des données",
      zh: "查看运行状态、版本和数据占用",
      es: "ver si se está ejecutando, la versión y el tamaño de los datos",
      de: "Status, Version und Datengröße anzeigen",
    },
    "cập nhật lên bản mới nhất": {
      en: "update to the latest version",
      fr: "mettre à jour vers la dernière version",
      zh: "更新到最新版本",
      es: "actualizar a la última versión",
      de: "auf die neueste Version aktualisieren",
    },
    "xoá toàn bộ dữ liệu rồi gỡ chương trình": {
      en: "delete all data, then uninstall the program",
      fr: "supprimer toutes les données, puis désinstaller le programme",
      zh: "删除所有数据，然后卸载程序",
      es: "borrar todos los datos y desinstalar el programa",
      de: "alle Daten löschen und dann das Programm deinstallieren",
    },
    "cấu hình dán sẵn để nối trợ lý AI (Claude, Codex, Antigravity...) qua MCP": {
      en: "ready-to-paste config to connect AI assistants (Claude, Codex, Antigravity...) via MCP",
      fr: "configuration prête à coller pour connecter des assistants IA (Claude, Codex, Antigravity...) via MCP",
      zh: "可直接粘贴的配置，通过 MCP 连接 AI 助手（Claude、Codex、Antigravity 等）",
      es: "configuración lista para pegar y conectar asistentes de IA (Claude, Codex, Antigravity...) por MCP",
      de: "fertige Konfiguration zum Einfügen, um KI-Assistenten (Claude, Codex, Antigravity...) per MCP zu verbinden",
    },
    "[ứng dụng]": { en: "[app]", fr: "[app]", zh: "[应用]", es: "[app]", de: "[App]" },
    "tự thêm ResearchBook vào cấu hình MCP của ứng dụng đó": {
      en: "add ResearchBook to that app's MCP config for you",
      fr: "ajouter ResearchBook à la configuration MCP de cette app",
      zh: "自动把 ResearchBook 加入该应用的 MCP 配置",
      es: "añadir ResearchBook a la configuración MCP de esa app",
      de: "ResearchBook automatisch in die MCP-Konfiguration dieser App eintragen",
    },
    "tạo tệp báo lỗi để gửi người hỗ trợ (không có tài liệu hay API key)": {
      en: "create a bug report to send to whoever helps you (no documents or API keys)",
      fr: "créer un rapport de bug à envoyer à la personne qui vous aide (sans documents ni clés API)",
      zh: "生成错误报告，发给帮助你的人（不含文档或 API 密钥）",
      es: "crear un informe de errores para quien te ayude (sin documentos ni claves API)",
      de: "Fehlerbericht für die Person erstellen, die dir hilft (ohne Dokumente oder API-Schlüssel)",
    },
    "[mã]": { en: "[code]", fr: "[code]", zh: "[代码]", es: "[código]", de: "[Code]" },
    "xem / đổi ngôn ngữ ({codes})": {
      en: "show / change the language ({codes})",
      fr: "afficher / changer la langue ({codes})",
      zh: "查看 / 切换语言（{codes}）",
      es: "ver / cambiar el idioma ({codes})",
      de: "Sprache anzeigen / ändern ({codes})",
    },
    "Tuỳ chọn khi chạy:  --no-browser (không tự mở trình duyệt)   --port <số> (đổi cổng)": {
      en: "Start options:  --no-browser (don't open the browser)   --port <number> (use another port)",
      fr: "Options de lancement :  --no-browser (ne pas ouvrir le navigateur)   --port <numéro> (changer de port)",
      zh: "启动选项：  --no-browser（不自动打开浏览器）   --port <端口号>（更换端口）",
      es: "Opciones al iniciar:  --no-browser (no abrir el navegador)   --port <número> (cambiar de puerto)",
      de: "Startoptionen:  --no-browser (Browser nicht öffnen)   --port <Nummer> (anderen Port verwenden)",
    },
    "Dữ liệu: {path}": { en: "Data: {path}", fr: "Données : {path}", zh: "数据：{path}", es: "Datos: {path}", de: "Daten: {path}" },
    'Không có ngôn ngữ "{code}". Chọn một trong: {codes}': {
      en: 'Unknown language "{code}". Choose one of: {codes}',
      fr: "Langue inconnue : « {code} ». Choisissez parmi : {codes}",
      zh: "没有“{code}”这种语言。可选：{codes}",
      es: 'No existe el idioma "{code}". Elige uno de: {codes}',
      de: "Unbekannte Sprache „{code}“. Wähle eine davon: {codes}",
    },
    "Đổi: {cmd}": { en: "Change: {cmd}", fr: "Changer : {cmd}", zh: "切换：{cmd}", es: "Cambiar: {cmd}", de: "Ändern: {cmd}" },
    "Biến RSBOOK_LANG={value} đang được đặt nên rsbook vẫn dùng ngôn ngữ đó.": {
      en: "RSBOOK_LANG={value} is set, so rsbook keeps using that language.",
      fr: "La variable RSBOOK_LANG={value} est définie : rsbook continue d'utiliser cette langue.",
      zh: "已设置 RSBOOK_LANG={value}，rsbook 会继续使用该语言。",
      es: "La variable RSBOOK_LANG={value} está definida, así que rsbook sigue usando ese idioma.",
      de: "RSBOOK_LANG={value} ist gesetzt, daher verwendet rsbook weiterhin diese Sprache.",
    },
    "Cần Node.js 18 trở lên (đang dùng {version}).": {
      en: "Node.js 18 or later is required (you have {version}).",
      fr: "Node.js 18 ou une version plus récente est requis (version actuelle : {version}).",
      zh: "需要 Node.js 18 或更高版本（当前为 {version}）。",
      es: "Se necesita Node.js 18 o posterior (tienes {version}).",
      de: "Node.js 18 oder neuer wird benötigt (du hast {version}).",
    },
    'Không có lệnh "{cmd}".': {
      en: 'Unknown command "{cmd}".',
      fr: "Commande inconnue : « {cmd} ».",
      zh: "没有“{cmd}”这个命令。",
      es: 'No existe el comando "{cmd}".',
      de: "Unbekannter Befehl „{cmd}“.",
    },
  };
}
