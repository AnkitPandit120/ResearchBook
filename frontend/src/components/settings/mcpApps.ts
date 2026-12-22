/**
 * Các ứng dụng AI nối được với ResearchBook qua MCP (Cài đặt → MCP): tên, logo, lệnh nối và cấu hình để tự dán.
 * Mã ứng dụng, tên tệp và khoá cấu hình phải khớp với bin/mcp.js (rsbook mcp install / config).
 *
 * Logo ứng dụng: Lobe Icons (@lobehub/icons-static-svg 1.104.0, MIT), nằm sẵn trong public/logos; logo thuộc về hãng
 * tương ứng.
 */

export type McpOs = "win" | "mac" | "linux";

export type McpAppId = "claude-desktop" | "claude-code" | "codex" | "antigravity" | "cursor" | "vscode" | "gemini" | "other";

export interface McpApp {
  id: McpAppId;
  /** Tên ứng dụng (không dịch). "Ứng dụng khác": tên lấy từ appName() trong McpPanel. */
  name: string;
  /** Hãng / dịch vụ AI đi kèm; để trống: trang hiện nhãn chung. */
  vendor: string;
  logo?: string;
  /** Logo đơn sắc: đảo màu ở giao diện tối. */
  mono?: boolean;
  /** Dùng trong cửa sổ lệnh: mở bằng lệnh này. */
  run?: string;
  /** Trợ lý tự chạy được lệnh trên máy nên tự nối được. */
  self: boolean;
}

export const MCP_APPS: McpApp[] = [
  { id: "claude-desktop", name: "Claude Desktop", vendor: "Anthropic", logo: "claude-color.svg", self: false },
  { id: "claude-code", name: "Claude Code", vendor: "Anthropic", logo: "claudecode-color.svg", run: "claude", self: true },
  { id: "codex", name: "Codex", vendor: "OpenAI", logo: "codex-color.svg", self: true },
  { id: "antigravity", name: "Antigravity", vendor: "Google Gemini", logo: "antigravity-color.svg", self: true },
  { id: "gemini", name: "Gemini CLI", vendor: "Google", logo: "geminicli-color.svg", run: "gemini", self: true },
  { id: "cursor", name: "Cursor", vendor: "", logo: "cursor.svg", mono: true, self: true },
  { id: "vscode", name: "VS Code", vendor: "GitHub Copilot", logo: "githubcopilot.svg", mono: true, self: true },
  { id: "other", name: "", vendor: "", self: false },
];

export const installCommand = (id: McpAppId) => `rsbook mcp install ${id}`;

/** Hệ điều hành của máy đang xem (đổi tay được trên trang). */
export function detectOs(): McpOs {
  const ua = navigator.userAgent;
  if (/Macintosh|Mac OS X/.test(ua) && !/iPhone|iPad/.test(ua)) return "mac";
  if (/Linux|X11|CrOS/.test(ua) && !/Android/.test(ua)) return "linux";
  return "win";
}

const READONLY = "RESEARCHBOOK_MCP_READONLY";

/** Windows: rsbook là rsbook.cmd nên phải gọi qua cmd. */
const entry = (os: McpOs) =>
  os === "win" ? { command: "cmd", args: ["/c", "rsbook", "mcp"] } : { command: "rsbook", args: ["mcp"] };

export interface ManualConfig {
  /** Tệp để dán vào; không có: chạy lệnh trong cửa sổ lệnh. */
  file?: string;
  text: string;
  /** Mục chứa researchbook trong tệp JSON. */
  key?: string;
}

const FILES: Record<Exclude<McpAppId, "claude-code" | "other">, Record<McpOs, string>> = {
  "claude-desktop": {
    win: "%APPDATA%\\Claude\\claude_desktop_config.json",
    mac: "~/Library/Application Support/Claude/claude_desktop_config.json",
    linux: "~/.config/Claude/claude_desktop_config.json",
  },
  codex: { win: "%USERPROFILE%\\.codex\\config.toml", mac: "~/.codex/config.toml", linux: "~/.codex/config.toml" },
  antigravity: {
    win: "%USERPROFILE%\\.gemini\\config\\mcp_config.json",
    mac: "~/.gemini/config/mcp_config.json",
    linux: "~/.gemini/config/mcp_config.json",
  },
  gemini: { win: "%USERPROFILE%\\.gemini\\settings.json", mac: "~/.gemini/settings.json", linux: "~/.gemini/settings.json" },
  cursor: { win: "%USERPROFILE%\\.cursor\\mcp.json", mac: "~/.cursor/mcp.json", linux: "~/.cursor/mcp.json" },
  vscode: {
    win: "%APPDATA%\\Code\\User\\mcp.json",
    mac: "~/Library/Application Support/Code/User/mcp.json",
    linux: "~/.config/Code/User/mcp.json",
  },
};

/** Cấu hình để tự dán (không dùng rsbook mcp install). readonly: chỉ cho trợ lý tìm và đọc. */
export function manualConfig(id: McpAppId, os: McpOs, readonly: boolean): ManualConfig {
  const { command, args } = entry(os);
  if (id === "claude-code") {
    const env = readonly ? ` --env ${READONLY}=1` : "";
    return { text: `claude mcp add researchbook --scope user${env} -- ${[command, ...args].join(" ")}` };
  }
  if (id === "codex") {
    const lines = [
      "[mcp_servers.researchbook]",
      `command = ${JSON.stringify(command)}`,
      `args = [${args.map((a) => JSON.stringify(a)).join(", ")}]`,
      "tool_timeout_sec = 300",
    ];
    if (readonly) lines.push(`env = { ${READONLY} = "1" }`);
    return { file: FILES.codex[os], text: lines.join("\n") };
  }
  const key = id === "vscode" ? "servers" : "mcpServers";
  const fields = [
    ...(id === "vscode" ? ['"type": "stdio"'] : []),
    `"command": ${JSON.stringify(command)}`,
    `"args": [${args.map((a) => JSON.stringify(a)).join(", ")}]`,
    ...(readonly ? [`"env": { "${READONLY}": "1" }`] : []),
  ];
  const text = `{\n  "${key}": {\n    "researchbook": {\n${fields.map((f) => `      ${f}`).join(",\n")}\n    }\n  }\n}`;
  return { file: id === "other" ? undefined : FILES[id][os], text, key };
}
