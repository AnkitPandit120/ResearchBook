<div align="center">
  <img src="../docs/huong-dan-cai-dat/img/notebook.jpg" alt="ResearchBook：带可点击引用的回答，资料与 Studio 并排显示" width="820"/>

  # ResearchBook - 本地版 NotebookLM 替代品

  **与你的 PDF、Word 文件、幻灯片和网页对话。每个回答都会引用原文的具体段落，点一下就能核对。**

  **在你的电脑上运行（Windows、macOS、Linux），使用你自己的 Gemini、OpenAI、Claude 或 DeepSeek 密钥，并可通过 MCP 接入 Claude Code、Codex 和 Antigravity。**

  [![npm](https://img.shields.io/npm/v/researchbook?color=CA7A5E&label=npm)](https://www.npmjs.com/package/researchbook)
  [![Downloads](https://img.shields.io/npm/dm/researchbook?color=CA7A5E&label=downloads)](https://www.npmjs.com/package/researchbook)
  [![GHCR](https://img.shields.io/badge/GHCR-researchbook-blue?logo=github)](https://github.com/researchbook-team/ResearchBook/pkgs/container/researchbook)
  [![MCP](https://img.shields.io/badge/MCP-Claude%20%C2%B7%20Codex%20%C2%B7%20Antigravity-8A2BE2)](#-配合-ai-助手使用mcp)
  [![ResearchBook MCP server](https://glama.ai/mcp/servers/researchbook-team/ResearchBook/badges/score.svg)](https://glama.ai/mcp/servers/researchbook-team/ResearchBook)
  [![License: MIT](https://img.shields.io/badge/license-MIT-green)](https://github.com/researchbook-team/ResearchBook/blob/main/LICENSE)

  [🚀 快速开始](#-快速开始) • [💡 功能](#-主要功能) • [🤖 MCP](#-配合-ai-助手使用mcp) • [🐳 Docker](#-docker) • [❓ 常见问题](#-常见问题)

  [🇬🇧 English](../README.md) • [🇻🇳 Tiếng Việt](./README.vi.md) • [🇫🇷 Français](./README.fr.md) • [🇪🇸 Español](./README.es.md) • [🇩🇪 Deutsch](./README.de.md)
</div>

---

## 🤔 为什么选择 ResearchBook？

**用 AI 阅读资料，往往意味着交出控制权：**

- ❌ 你的文档存放在别人的云端
- ❌ 回答听起来很笃定，却看不到出处
- ❌ 只能用一家 AI 厂商、一份订阅、一个价格
- ❌ 扫描版 PDF、幻灯片和表格很难搜索
- ❌ 你的编程助手读不到笔记里的论文

**ResearchBook 解决了这些问题：**

- ✅ **本地优先** - 笔记本、笔记和密钥都保存在你电脑上的一个文件夹里。无需账号。
- ✅ **可点击的引用** - 每个要点都带有 `[1]` 这样的编号；点击即可打开对应的原文段落和页码。
- ✅ **自带 AI** - Gemini（有免费额度）、OpenAI、Claude、DeepSeek、Grok、Mistral、Qwen 等 10 多家，另支持任何 OpenAI / Anthropic 兼容网关。内置每日和每月花费上限。
- ✅ **真实文档** - PDF（包括扫描件，通过 OCR 识别）、Word、PowerPoint、Excel、EPUB、OpenDocument（ODT/ODS/ODP）、HTML、图片、Markdown、粘贴的文本、网页、YouTube 视频、音频和视频文件。
- ✅ **Studio** - 摘要、常见问题、学习指南、详细报告、PowerPoint 演示文稿、测验、思维导图、抽认卡、音频概览，以及你自己的提示词模板。
- ✅ **MCP 服务器** - Claude Code、Codex、Antigravity、Cursor 和 VS Code 可以搜索并引用你的笔记本。

---

## 🔄 工作原理

```
┌──────────────────────────┐        ┌──────────────────────────────────────┐
│  你的资料                │        │  ResearchBook（在你的电脑上）        │
│  PDF · Office · EPUB     │ ─────► │  • 提取文本（扫描件使用 OCR）        │
│  图片 · 网页 · YouTube   │        │  • 切分为段落，保留页码              │
└──────────────────────────┘        │  • 关键词搜索（BM25）                │
                                    │  • 语义搜索（本地                    │
┌──────────────────────────┐        │    模型或嵌入 API）                  │
│  Claude Code · Codex     │ ◄────► │  • MCP 服务器（rsbook mcp）          │
│  Antigravity · Cursor    │  MCP   └───────────────┬──────────────────────┘
└──────────────────────────┘                        │ 问题 + 相关段落
                                                    ▼
                                    ┌──────────────────────────────────────┐
                                    │  你选择的 AI 提供商（你的密钥）      │
                                    │  Gemini · OpenAI · Claude · DeepSeek │
                                    └───────────────┬──────────────────────┘
                                                    ▼
                                    带 [1] [2] 引用的回答 → 点击即可核对
```

---

## ⚡ 快速开始

**1. 安装** - 需要 [Node.js](https://nodejs.org) 18+（LTS）。Python 会自动下载。

```bash
npm i -g researchbook
rsbook
```

在 Windows 上，请在 **命令提示符**（`cmd`）中运行这些命令。首次运行需要几秒到几分钟，之后会显示菜单：在 *在浏览器中打开 ResearchBook* 上按 **Enter**（`http://127.0.0.1:8000`）。更喜欢容器？请看 [Docker](#-docker)。

**2. 连接 AI 提供商** - **设置**（齿轮图标）→ **AI 与 API 密钥** → 选择提供商 → **获取密钥** → 粘贴 → **保存密钥**。Google Gemini 有免费额度，最容易上手。

**3. 创建笔记本、添加资料、提问** - 按 `N` 新建笔记本，按 `A` 添加资料（或直接拖放文件），然后提问：

> *"每项研究是如何挑选参与者的？请引用每篇论文的方法部分。"*

点击回答中的 `[1]`、`[2]` 即可阅读原文段落。界面支持 English、Tiếng Việt、Français、简体中文、Español 和 Deutsch（顶部栏的国旗按钮）。

---

## 💡 主要功能

### 💬 可核对的回答

- 每个要点都有编号引用 `[n]`；悬停可预览，点击可在资料中打开对应段落。
- 按章、节或条款提问（*"第 3 章讲了什么？"*、*"第 5 条"*），AI 会读完整个部分。
- 回答风格（默认、学习教练或你自己的指令）和长度（短 / 中 / 长 / 自适应）。
- 每个笔记本可单独设置回答语言：跟随提问语言，或固定为英语 / 越南语 / 法语 / 中文 / 西班牙语 / 德语。可以用一种语言询问另一种语言的文档；问题会被翻译，以便找到正确的段落。
- 每个笔记本可有多个对话、追问建议、将任意回答保存为笔记、一键换用其他模型重试。
- 回答和笔记中可直接绘制图表（Mermaid）。

### 🔎 关键词 + 语义搜索（RAG）

- 在向 AI 发送任何内容之前，先找出相关段落：关键词搜索（BM25）能处理英语、法语、西班牙语、德语、中文和越南语中的声调符号、拼写错误、单复数和缩写。
- 即使用词不同，语义搜索也能找到正确的段落。可使用本地阅读器免费离线运行：[基础版](https://www.npmjs.com/package/researchbook-e5-vien)（英语、越南语、法语）或 [高级版](https://www.npmjs.com/package/researchbook-e5-multi)（增加中文、西班牙语、德语、日语、韩语、俄语等；有中文、西班牙语或德语文档时建议使用），也可使用 Gemini、OpenAI、Voyage AI、Cohere 或 Jina AI 的嵌入。
- 更多本地模型：BGE-M3（效果最好，支持 100 多种语言）和 Granite 97M（轻量），以及可选的本地重排序模型（BGE Reranker v2 M3）。每个模型都是 **设置 → 扩展组件** 中的独立组件：安装之前不会下载任何内容，也可以随时移除以释放磁盘空间。
- 小型笔记本会整体发送；大型笔记本会自动切换为搜索。
- 可一次 **搜索所有笔记本**，或 **在所有笔记本中问 AI**：AI 会规划几次搜索，再根据全部结果写出一个带引用的回答（受密码保护的笔记本会被跳过）。

### 🎓 Studio

将资料转换为摘要、常见问题、学习指南、测验、思维导图、抽认卡和音频概览（播客风格，两位主持人或一位旁白），此外还有：

- **报告** - 按你的要求撰写的详细报告，有规范的标题、章节和引用。
- **演示文稿** - 按你的要求制作幻灯片，可在应用内预览，并下载为 PowerPoint `.pptx` 文件（包含演讲者备注和一张来源幻灯片）。
- **提示词模板** - 选择内置模板（学术论文分析、论证批判性审读、术语与概念…）或自己编写，可在单个资料上运行，也可让它在每次添加新资料时自动运行。

每个任务都会先询问你的要求，并允许你只为本次生成取消勾选部分资料，让 AI 只阅读你需要的内容（也更省 token）。结果会保存为笔记，并可下载为 `.md`、`.txt` 或 `.docx`。

### 🎬 YouTube、音频和视频

粘贴 YouTube 链接即可导入带时间戳的字幕（无需 API 密钥）。音频（MP3、M4A、WAV…）和视频（MP4、MOV、WebM）文件由 Google Gemini 转写并附带时间戳（需要 Gemini 密钥）。添加笔记本中已有的文件或链接时会先询问。

### 💰 费用控制

按实际用量直接向提供商付费。每日和每月上限（美元，自定义网关可按 token 计）、费用面板、精确的 token 计数和提示缓存，让账单清晰可控。

### 🗂️ 整理与保护

置顶笔记本、图标和描述、资料文件夹、启用 / 停用资料、密码保护笔记本、以 `.zip` 导出 / 导入笔记本、一键备份（每次更新前自动备份）、浅色 / 深色主题、六种字体（包括 Times New Roman 和 Arial）、键盘快捷键（`?`）。在同一 Wi-Fi 下用手机打开笔记本（加密传输，有密码保护）。

---

## 🌐 支持的 AI 提供商

Google Gemini · OpenAI · Anthropic (Claude) · DeepSeek · xAI (Grok) · Mistral · Qwen · Z.ai (GLM) · Kimi · MiniMax · Meta · Microsoft AI · Cohere · Groq · OpenRouter · Perplexity · Command Code · Cerebras · NVIDIA · Together AI，以及任何 **OpenAI 兼容** 或 **Anthropic 兼容** 网关（包括本地模型）。一个提供商就够用；每个笔记本可以选择自己的模型。

---

## 🤖 配合 AI 助手使用（MCP）

ResearchBook 内置一个本地 **MCP**（Model Context Protocol）服务器。Claude Code、Claude Desktop、OpenAI Codex、Google Antigravity、Cursor、VS Code 和 Gemini CLI 可以列出你的笔记本、搜索带页码的段落、阅读资料、添加文件、保存笔记并运行 Studio。如果 ResearchBook 没有打开，它会在后台自动启动。

**图文分步说明** - 应用内 **设置 → MCP**：选择你的 AI 应用，点击即可复制每条命令。

**最快的配置方式** - 让 `rsbook` 自动把自己加入应用的 MCP 配置（保留其他服务器，并生成备份 `.researchbook.bak`），或打印一份可直接粘贴的配置：

```bash
rsbook mcp install claude-desktop   # 或: claude-code, codex, antigravity, cursor, vscode, gemini
rsbook mcp config                   # 打印所有应用的配置
rsbook mcp config codex             # 只打印一个应用
```

手动配置（`mcpServers`）：

```json
{
  "mcpServers": {
    "researchbook": { "command": "rsbook", "args": ["mcp"] }
  }
}
```

在 Windows 上使用 `"command": "cmd", "args": ["/c", "rsbook", "mcp"]`。对于 Codex（`~/.codex/config.toml`），添加一个 `[mcp_servers.researchbook]` 表，使用相同的 `command` / `args`，并设置 `tool_timeout_sec = 300`。

| 工具 | 作用 | 费用 |
|---|---|---|
| `search_notebook` | 在一个笔记本或**所有笔记本**中查找段落，完全在你的电脑上运行 | 免费 |
| `list_notebooks`, `list_sources`, `read_source`, `get_chunk`, `list_notes`, `read_note`, `list_models`, `list_templates`, `list_chat_sessions`, `read_chat`, `server_info` | 浏览笔记本、逐页阅读资料、阅读笔记和以往的对话 | 免费 |
| `add_file_source`, `add_url_source`, `add_text_source`, `wait_sources` | 添加本地文件、网页或文本并等待索引完成（会标出读不出文字的扫描件） | 免费* |
| `create_notebook`, `create_note`, `update_notebook`, `update_source`, `update_note` | 创建和重命名笔记本，启用或停用资料，撰写和修改 Markdown 笔记 | 免费 |
| `delete_notebook`, `delete_source`, `delete_note` | 删除，须先预览，再用 id 和 `confirm=true` 第二次调用 | 免费 |
| `ask_notebook` | 由 ResearchBook 自带的 AI 给出带引用的回答；可继续旧对话或开始新对话 | **付费** |
| `ask_all_notebooks` | 一次性从所有笔记本得出一个带引用的回答 | **付费** |
| `create_studio_note` | Studio 摘要、常见问题、测验、思维导图、抽认卡、报告、演示文稿，或你自己的提示词模板，可用于全部或选定的资料 | **付费** |
| `task_status`, `cancel_task` | 跟踪或停止以 `background=true` 启动的任务 | 免费 |

\* 扫描版 PDF 和图片会使用你的 AI 密钥进行 OCR。付费工具遵守你的花费上限，并会在助手取消时停止。较长的回答和 Studio 可使用 `background=true`，避免助手等待超时。

笔记本可用 id 或标题指定，带不带变音符号都可以（`lich su` 能找到 `Lịch sử`）。错误会附带 `NOT_FOUND`、`LOCKED`、`BUDGET` 等代码，并说明重试是否有用。

**提示词**：`research_question`、`summarize_notebook`、`literature_review`（在 Claude Code 中：`/mcp__researchbook__research_question`）。

- 受密码保护的笔记本永远不会通过 MCP 提供。
- 只读模式（隐藏会添加、修改、删除或产生费用的工具）：在服务器的 `env` 中设置 `RESEARCHBOOK_MCP_READONLY=1`。
- `add_file_source` 只读取“文档”、“下载”、“桌面”和 OneDrive 中的文件（绝不读取 `.ssh` 等隐藏文件夹），最多 10 个文件，每个不超过 50 MB。如需允许其他文件夹，请设置 `RESEARCHBOOK_MCP_FILE_DIRS`（Windows 上用 `;` 分隔，其他系统用 `:`）。

---

## 🐳 Docker

`linux/amd64` 和 `linux/arm64` 镜像发布在 GitHub Container Registry：

```bash
docker run -d --name researchbook --restart unless-stopped \
  -p 127.0.0.1:8000:8000 -v researchbook-data:/data \
  ghcr.io/researchbook-team/researchbook:latest
```

打开 `http://127.0.0.1:8000`。所有内容（笔记本、笔记、API 密钥、备份、本地模型）都保存在 `/data` 卷中。也可以使用本仓库中的 [`docker-compose.yml`](../docker-compose.yml)：`docker compose up -d`。

- **更新**：`docker pull ghcr.io/researchbook-team/researchbook:latest`，然后重新创建容器（数据保留在卷中）。可用 `:1.9.7` 这样的标签固定版本。
- **安全**：主端口没有登录验证。请保留 `127.0.0.1:` 前缀，确保只有本机可以访问。`Host` 不是 `localhost` / `127.0.0.1` 的请求会被拒绝，除非已列入 `ALLOWED_HOSTS`。
- 容器以非 root 用户运行。手机访问和 `rsbook` 命令仅在桌面安装版中提供。

---

## ⌨️ `rsbook` 命令

| 命令 | 作用 |
|---|---|
| `rsbook` | 启动 ResearchBook（菜单：在浏览器中打开、日志、错误报告、更新、语言、退出） |
| `rsbook stop` | 停止 ResearchBook |
| `rsbook status` | 是否在运行、版本、磁盘占用、是否有可用更新 |
| `rsbook update` | 更新到最新版本（或在应用中点击 **安装更新**） |
| `rsbook lang en` | 终端语言：`en`、`vi`、`fr`、`zh`、`es`、`de` |
| `rsbook mcp config` | 为 AI 助手生成可直接粘贴的 MCP 配置 |
| `rsbook mcp install cursor` | 自动把 ResearchBook 加入某个 AI 应用的 MCP 配置 |
| `rsbook report` | 生成错误报告文件（不含文档，不含 API 密钥） |
| `rsbook uninstall` | 删除 ResearchBook 的数据并卸载（会先请求确认） |
| `rsbook --port 8080` | 使用其他端口 |

---

## 🔒 数据与隐私

- 所有内容都保存在 `~/.researchbook`（Windows 上为 `%USERPROFILE%\.researchbook`）。更新会保留你的数据；`rsbook uninstall` 只删除 ResearchBook 自己创建的内容。
- **本地存储，在你选择的地方处理。** 使用云端 AI 提供商时，ResearchBook 只发送你的密钥和任务所需的内容：对话和 Studio 发送问题及相关段落，OCR 发送扫描页面，嵌入 API 发送段落文本。本地阅读器让搜索完全在本地进行。
- API 密钥永远不会被完整显示；为自定义网关保存的密钥只会发送到保存时对应的地址。
- 笔记本密码用于保护应用内的访问，不会加密文件。备份中也包含受保护的笔记本，请妥善保管。
- 应用只监听 `127.0.0.1`。作为资料的网页必须是公开的互联网地址，除非已在 `URL_ALLOW_HOSTS` 中允许。
- 无需账号，没有广告，没有遥测。除了你的 AI 提供商，ResearchBook 只会在以下情况联网：首次运行时下载 Python、检查更新、下载你安装的扩展组件和本地模型，以及抓取你添加的网页和 YouTube 字幕。你添加的音频和视频文件会上传到 Gemini 进行转写。

---

## ❓ 常见问题

**免费吗？** ResearchBook 免费且开源（MIT）。你按用量向 AI 提供商付费，或使用 Gemini 的免费额度；本地搜索是免费的。

**和 NotebookLM 有什么不同？** 你的笔记本保存在你自己的电脑上，你可以自选 AI 提供商和模型，引用会打开原文的具体段落，编程助手还能通过 MCP 使用你的笔记本。

**可以离线使用吗？** 阅读、整理和本地搜索都可以离线使用。回答和 Studio 需要你配置的 AI 提供商（或通过 OpenAI 兼容网关接入的本地模型）。

**支持哪些语言？** 界面支持英语、越南语、法语、中文、西班牙语和德语。AI 可用这六种语言回答（或按提问语言回答）；高级版阅读器可以搜索更多语言的文档。

**我的助手能读取受密码保护的笔记本吗？** 不能。这些笔记本只能在网页应用中使用。

---

## 🐛 故障排除

| 问题 | 解决方法 |
|---|---|
| PowerShell 提示 `running scripts is disabled` | 改用 **命令提示符**（`cmd`） |
| `'npm'` 或 `'rsbook' is not recognized` | 关闭终端，重新打开一个 |
| 没有可选的模型 | **设置 → AI 与 API 密钥**，粘贴密钥 |
| "Invalid API key" / "Quota exceeded" | 重新输入密钥、检查余额，或点击 **换个模型重试** |
| 扫描版 PDF / 图片没有文字 | 需要 Gemini、Claude 或 OpenAI 密钥；然后在资料的 ⋮ 菜单中点击 **重新处理** |
| 网页无法抓取 | 该网站屏蔽了自动化工具或需要登录：复制文本后使用 **粘贴文本** |
| 其他问题 | **设置 → 关于 → 生成错误报告**（或 `rsbook report`），并附在 [issue](https://github.com/researchbook-team/ResearchBook/issues) 中 |

---

## 🛠️ 技术栈

FastAPI + Uvicorn · SQLite (WAL, FTS5) · React 19 + Vite + TypeScript + Tailwind · ONNX Runtime (multilingual-e5-small, BGE-M3, Granite 97M, BGE Reranker v2 M3) · httpx（不使用厂商 SDK）· Node.js CLI 和 MCP 服务器（无依赖）。

开发者文档（从源码运行、配置、安全、测试、发布）：[docs/development.md](https://github.com/researchbook-team/ResearchBook/blob/main/docs/development.md) · 翻译：[docs/i18n.md](https://github.com/researchbook-team/ResearchBook/blob/main/docs/i18n.md)。

---

## 🤝 参与贡献

欢迎提交错误报告、翻译、文档和代码。请先阅读 [CONTRIBUTING.md](https://github.com/researchbook-team/ResearchBook/blob/main/CONTRIBUTING.md) 和 [good first issues](https://github.com/researchbook-team/ResearchBook/labels/good%20first%20issue)；问题可在 [Discussions](https://github.com/researchbook-team/ResearchBook/discussions) 讨论。安全问题请按 [SECURITY.md](https://github.com/researchbook-team/ResearchBook/blob/main/SECURITY.md) 私下报告。

---

## 📬 联系我们

- 官方网站：[huyrsbook.dev](https://huyrsbook.dev/)
- 电子邮件：[khongcobiet1049@gmail.com](mailto:khongcobiet1049@gmail.com)
- Discord：[discord.com/invite/8KA7KvGEp](https://discord.com/invite/8KA7KvGEp)
- GitHub：[researchbook-team/ResearchBook](https://github.com/researchbook-team/ResearchBook)
- npm：[researchbook](https://www.npmjs.com/package/researchbook)

---

## 📄 许可证

[MIT](https://github.com/researchbook-team/ResearchBook/blob/main/LICENSE) - 可免费使用、复制、修改和分发（包括商业用途），只需保留版权声明和许可证。
