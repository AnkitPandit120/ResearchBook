<div align="center">
  <img src="../docs/huong-dan-cai-dat/img/notebook.jpg" alt="ResearchBook: câu trả lời có trích dẫn bấm được, nguồn và Studio đặt cạnh nhau" width="820"/>

  # ResearchBook - Sổ tay nghiên cứu AI chạy trên máy

  **Hỏi đáp với PDF, Word, PowerPoint và trang web của bạn. Mỗi ý trong câu trả lời đều trích đúng đoạn gốc, bấm một lần là kiểm tra được.**

  **Chạy trên máy (Windows, macOS, Linux), dùng API key Gemini, OpenAI, Claude hay DeepSeek của chính bạn, và nối được với Claude Code, Codex, Antigravity qua MCP. Một lựa chọn thay thế NotebookLM, mã nguồn mở.**

  [![npm](https://img.shields.io/npm/v/researchbook?color=CA7A5E&label=npm)](https://www.npmjs.com/package/researchbook)
  [![Downloads](https://img.shields.io/npm/dm/researchbook?color=CA7A5E&label=t%E1%BA%A3i%2Fth%C3%A1ng)](https://www.npmjs.com/package/researchbook)
  [![GHCR](https://img.shields.io/badge/GHCR-researchbook-blue?logo=github)](https://github.com/researchbook-team/ResearchBook/pkgs/container/researchbook)
  [![MCP](https://img.shields.io/badge/MCP-Claude%20%C2%B7%20Codex%20%C2%B7%20Antigravity-8A2BE2)](#-dùng-với-trợ-lý-ai-mcp)
  [![ResearchBook MCP server](https://glama.ai/mcp/servers/researchbook-team/ResearchBook/badges/score.svg)](https://glama.ai/mcp/servers/researchbook-team/ResearchBook)
  [![License: MIT](https://img.shields.io/badge/license-MIT-green)](https://github.com/researchbook-team/ResearchBook/blob/main/LICENSE)

  [🚀 Bắt đầu nhanh](#-bắt-đầu-nhanh) • [💡 Tính năng](#-tính-năng-chính) • [🤖 MCP](#-dùng-với-trợ-lý-ai-mcp) • [🐳 Docker](#-docker) • [❓ Hỏi đáp](#-câu-hỏi-thường-gặp)

  [🇬🇧 English](../README.md) • [🇫🇷 Français](./README.fr.md) • [🇨🇳 简体中文](./README.zh-CN.md) • [🇪🇸 Español](./README.es.md) • [🇩🇪 Deutsch](./README.de.md)
</div>

---

## 🤔 Vì sao chọn ResearchBook?

**Đọc tài liệu với AI thường phải đánh đổi:**

- ❌ Tài liệu nằm trên đám mây của người khác
- ❌ Câu trả lời nghe rất chắc, nhưng không biết lấy từ đâu
- ❌ Bị buộc vào một hãng AI, một gói thuê bao, một mức giá
- ❌ PDF scan, slide, bảng tính khó tìm kiếm
- ❌ Trợ lý lập trình không đọc được các bài báo trong sổ ghi chép của bạn

**ResearchBook giải quyết:**

- ✅ **Lưu trên máy** - sổ tay, ghi chú và API key nằm trong một thư mục trên máy bạn. Không cần tài khoản.
- ✅ **Trích dẫn bấm được** - mỗi ý có số `[1]`; bấm vào là mở đúng đoạn và số trang trong nguồn.
- ✅ **Tự chọn AI** - Gemini (có gói miễn phí), OpenAI, Claude, DeepSeek, Grok, Mistral, Qwen và hơn 10 hãng khác, cùng mọi cổng API tương thích OpenAI / Anthropic. Có sẵn hạn mức chi tiêu ngày / tháng.
- ✅ **Tài liệu thật** - PDF (kể cả bản scan, nhờ AI đọc chữ), Word, PowerPoint, Excel, EPUB, OpenDocument (ODT/ODS/ODP), HTML, ảnh, Markdown, văn bản dán, trang web, video YouTube, tệp âm thanh và video.
- ✅ **Studio** - tóm tắt, câu hỏi thường gặp, hướng dẫn ôn tập, báo cáo chi tiết, bản trình bày PowerPoint, bài kiểm tra, sơ đồ tư duy, thẻ ghi nhớ, tóm tắt âm thanh và mẫu prompt của riêng bạn.
- ✅ **Máy chủ MCP** - Claude Code, Codex, Antigravity, Cursor, VS Code tìm và trích dẫn ngay trong sổ tay của bạn.

---

## 🔄 Cách hoạt động

```
┌──────────────────────────┐        ┌──────────────────────────────────────┐
│  Nguồn của bạn           │        │  ResearchBook (trên máy bạn)         │
│  PDF · Office · EPUB     │ ─────► │  • lấy chữ (AI đọc chữ cho bản scan) │
│  ảnh · web · YouTube     │        │  • chia đoạn, giữ số trang           │
└──────────────────────────┘        │  • tìm theo từ khoá (BM25)           │
                                    │  • tìm theo ý nghĩa (mô hình chạy    │
┌──────────────────────────┐        │    trên máy hoặc API của một hãng)   │
│  Claude Code · Codex     │ ◄────► │  • máy chủ MCP (rsbook mcp)          │
│  Antigravity · Cursor    │  MCP   └───────────────┬──────────────────────┘
└──────────────────────────┘                        │ câu hỏi + các đoạn liên quan
                                                    ▼
                                    ┌──────────────────────────────────────┐
                                    │  Hãng AI bạn chọn (key của bạn)      │
                                    │  Gemini · OpenAI · Claude · DeepSeek │
                                    └───────────────┬──────────────────────┘
                                                    ▼
                                    Câu trả lời có trích dẫn [1] [2] → bấm để kiểm tra
```

---

## ⚡ Bắt đầu nhanh

**1. Cài đặt** - cần [Node.js](https://nodejs.org) 18 trở lên (bản LTS). Không cần cài Python, ResearchBook tự tải.

```bash
npm i -g researchbook
rsbook
```

Trên Windows, gõ hai lệnh trong **Command Prompt** (bấm phím Windows, gõ `cmd`, Enter). Lần đầu mất từ vài chục giây đến vài phút, sau đó hiện menu: nhấn **Enter** ở mục *Mở ResearchBook trên trình duyệt* (`http://127.0.0.1:8000`). macOS / Linux báo lỗi `EACCES` thì dùng `sudo npm i -g researchbook` hoặc cài Node.js bằng [nvm](https://github.com/nvm-sh/nvm) / Homebrew. Thích dùng container? Xem [Docker](#-docker).

**2. Kết nối một hãng AI** - **Cài đặt** (biểu tượng bánh răng) → **AI & API key** → chọn hãng → **Lấy key** → dán key → **Lưu key**. Google Gemini có gói miễn phí, dễ bắt đầu nhất.

**3. Tạo notebook, thêm nguồn, đặt câu hỏi** - phím `N` để tạo notebook, `A` để thêm nguồn (hoặc kéo thả tệp), rồi hỏi:

> *"Hai nghiên cứu chọn mẫu khác nhau thế nào? Trích dẫn phần phương pháp của từng bài."*

Bấm `[1]`, `[2]` trong câu trả lời để đọc lại đoạn gốc. Giao diện có tiếng Việt, English, Français, 简体中文, Español, Deutsch (nút cờ ở thanh trên cùng). Hướng dẫn đầy đủ có hình nằm trong app: **Cài đặt → Giới thiệu → Hướng dẫn dùng sổ tay**.

---

## 💡 Tính năng chính

### 💬 Câu trả lời kiểm tra được

- Trích dẫn `[n]` cho từng ý; rê chuột để xem nhanh, bấm để mở đúng đoạn trong nguồn.
- Hỏi theo tên chương / phần / điều (*"chương 3 nói gì?"*, *"Article 5"*) thì AI đọc trọn phần đó.
- Phong cách trả lời (mặc định, hướng dẫn học tập, hoặc tự viết chỉ dẫn) và độ dài (ngắn / vừa / dài / linh hoạt).
- **Ngôn ngữ trả lời** cho từng notebook (nút **Tuỳ chỉnh**): theo ngôn ngữ câu hỏi, hoặc luôn tiếng Việt / Anh / Pháp / Trung / Tây Ban Nha / Đức. Hỏi khác ngôn ngữ tài liệu thì AI tự dịch câu hỏi để tìm đúng đoạn.
- Nhiều cuộc trò chuyện trong mỗi notebook, gợi ý câu hỏi tiếp theo, lưu câu trả lời thành ghi chú, đổi model và thử lại ngay trong khung chat.
- Sơ đồ (Mermaid) được vẽ ngay trong câu trả lời và ghi chú.

### 🔎 Tìm theo từ khoá và ý nghĩa (RAG)

- Các đoạn liên quan được tìm trước khi gửi gì cho AI: tìm từ khoá (BM25) hiểu tiếng Việt có dấu và không dấu, gõ sai chính tả, số ít / số nhiều, viết tắt, cả tiếng Anh, Pháp, Tây Ban Nha, Đức và Trung.
- Tìm theo ý nghĩa vẫn ra đúng đoạn dù không trùng chữ (*"kinh đô"* vẫn ra đoạn viết *"thủ đô"*). Chạy miễn phí, không cần mạng với **Bộ cài → Bộ đọc hiểu chạy trên máy**: bản [Cơ bản](https://www.npmjs.com/package/researchbook-e5-vien) (Việt, Anh, Pháp) hoặc [Nâng cao](https://www.npmjs.com/package/researchbook-e5-multi) (thêm Trung, Tây Ban Nha, Đức, Nhật, Hàn, Nga…; nên dùng khi có tài liệu tiếng Trung, Tây Ban Nha hoặc Đức), hoặc dùng bộ đọc hiểu của Gemini, OpenAI, Voyage AI, Cohere, Jina AI.
- Thêm bộ đọc hiểu chạy trên máy: BGE-M3 (tốt nhất, hơn 100 ngôn ngữ) và Granite 97M (nhẹ), cùng bộ xếp hạng lại chạy trên máy (BGE Reranker v2 M3, bật khi cần). Mỗi bộ là một mục cài riêng trong **Cài đặt → Bộ cài**: chưa cài thì chưa tải gì về, và gỡ được bất cứ lúc nào để giải phóng dung lượng ổ đĩa.
- Notebook nhỏ được gửi toàn bộ; notebook lớn tự chuyển sang tìm kiếm.
- **Tìm trong mọi notebook** cùng lúc, hoặc **Hỏi AI trên mọi notebook**: AI tách câu hỏi thành vài lượt tìm rồi viết một câu trả lời có trích dẫn từ tất cả notebook (bỏ qua notebook có mật khẩu).

### 🎓 Studio

Biến nguồn thành tóm tắt, câu hỏi thường gặp, hướng dẫn ôn tập, bài kiểm tra, sơ đồ tư duy, thẻ ghi nhớ và tóm tắt âm thanh (nghe như podcast, hai người dẫn hoặc một người đọc), cùng với:

- **Báo cáo** - báo cáo chi tiết có tiêu đề đàng hoàng, bố cục rõ ràng và trích dẫn, viết theo yêu cầu của bạn.
- **Bản trình bày** - slide làm theo yêu cầu của bạn, xem trước ngay trong ứng dụng và tải về dạng tệp PowerPoint `.pptx` (kèm ghi chú cho người thuyết trình và một slide nguồn).
- **Mẫu prompt** - chọn mẫu có sẵn (phân tích bài báo khoa học, phản biện lập luận, thuật ngữ…) hoặc tự viết, chạy trên một nguồn, hoặc để mẫu tự chạy mỗi khi thêm nguồn mới.

Mọi tác vụ đều hỏi yêu cầu của bạn trước và cho bỏ tick nguồn chỉ riêng cho lần tạo đó, để AI chỉ đọc đúng phần bạn cần (và tốn ít token hơn). Kết quả được lưu thành ghi chú, tải về được dạng `.md`, `.txt` hoặc `.docx`.

### 🎬 YouTube, âm thanh và video

Dán link YouTube để lấy phụ đề kèm mốc thời gian (không cần API key). Tệp âm thanh (MP3, M4A, WAV…) và video (MP4, MOV, WebM) được Google Gemini chép lời kèm mốc thời gian (cần key Gemini). Thêm tệp hoặc link đã có trong notebook thì ResearchBook hỏi lại trước.

### 💰 Kiểm soát chi phí

Trả tiền trực tiếp cho hãng AI theo lượng dùng. Hạn mức ngày / tháng (USD, hoặc token với cổng tuỳ chỉnh), trang thống kê chi phí (**Cài đặt → Chi phí & sao lưu**), đếm token chính xác và prompt caching giúp không bị bất ngờ.

### 🗂️ Sắp xếp và an toàn

Ghim notebook, biểu tượng và mô tả, thư mục cho nguồn, bật / tắt từng nguồn, mật khẩu notebook, xuất / nhập notebook dạng `.zip`, sao lưu một nút bấm (tự sao lưu trước mỗi lần cập nhật), giao diện sáng / tối, sáu font chữ (có cả Times New Roman và Arial), phím tắt (`?`). **Mở từ điện thoại** trong cùng WiFi (mã hoá, có mật khẩu, **Cài đặt → Điện thoại**).

---

## 🌐 Hãng AI hỗ trợ

Google Gemini · OpenAI · Anthropic (Claude) · DeepSeek · xAI (Grok) · Mistral · Qwen · Z.ai (GLM) · Kimi · MiniMax · Meta · Microsoft AI · Cohere · Groq · OpenRouter · Perplexity · Command Code · Cerebras · NVIDIA · Together AI, và mọi cổng API **tương thích OpenAI** hoặc **tương thích Anthropic** (kể cả model chạy trên máy). Chỉ cần một hãng là dùng được; mỗi notebook chọn model riêng.

---

## 🤖 Dùng với trợ lý AI (MCP)

ResearchBook có sẵn máy chủ **MCP** (Model Context Protocol) chạy trên máy. Claude Code, Claude Desktop, OpenAI Codex, Google Antigravity, Cursor, VS Code, Gemini CLI xem được danh sách notebook, tìm đoạn liên quan kèm số trang, đọc nguồn, thêm tệp, lưu ghi chú và chạy Studio. ResearchBook chưa mở thì tự bật ngầm.

**Từng bước, có hình minh hoạ** - **Cài đặt → MCP** trong app: chọn ứng dụng AI, rồi bấm để sao chép từng lệnh.

**Cách nối nhanh nhất** - để `rsbook` tự thêm vào cấu hình MCP của ứng dụng (giữ nguyên các máy chủ khác, có bản sao lưu `.researchbook.bak`), hoặc in sẵn cấu hình để dán:

```bash
rsbook mcp install claude-desktop   # hoặc: claude-code, codex, antigravity, cursor, vscode, gemini
rsbook mcp config                   # in cấu hình cho mọi ứng dụng
rsbook mcp config codex             # chỉ một ứng dụng
```

Tự viết cấu hình (`mcpServers`):

```json
{
  "mcpServers": {
    "researchbook": { "command": "rsbook", "args": ["mcp"] }
  }
}
```

Trên Windows dùng `"command": "cmd", "args": ["/c", "rsbook", "mcp"]`. Với Codex (`~/.codex/config.toml`), thêm mục `[mcp_servers.researchbook]` với `command` / `args` như trên và `tool_timeout_sec = 300`.

| Công cụ | Việc | Phí |
|---|---|---|
| `search_notebook` | Tìm đoạn liên quan trong một notebook hoặc **mọi notebook**, chạy hoàn toàn trên máy | Miễn phí |
| `list_notebooks`, `list_sources`, `read_source`, `get_chunk`, `list_notes`, `read_note`, `list_models`, `list_templates`, `list_chat_sessions`, `read_chat`, `server_info` | Xem notebook, đọc nguồn theo trang, đọc ghi chú và các cuộc trò chuyện cũ | Miễn phí |
| `add_file_source`, `add_url_source`, `add_text_source`, `wait_sources` | Thêm tệp trên máy, trang web, văn bản và chờ xử lý xong (báo cả bản scan không đọc được chữ) | Miễn phí* |
| `create_notebook`, `create_note`, `update_notebook`, `update_source`, `update_note` | Tạo và đổi tên notebook, bật/tắt nguồn, viết và sửa ghi chú Markdown | Miễn phí |
| `delete_notebook`, `delete_source`, `delete_note` | Xoá, chỉ sau khi xem trước và gọi lại lần hai với id kèm `confirm=true` | Miễn phí |
| `ask_notebook` | AI của ResearchBook trả lời có trích dẫn; hỏi tiếp cuộc trò chuyện cũ hoặc mở cuộc mới | **Tốn phí** |
| `ask_all_notebooks` | Một câu trả lời có trích dẫn từ mọi notebook cùng lúc | **Tốn phí** |
| `create_studio_note` | Studio tạo tóm tắt, câu hỏi thường gặp, bài kiểm tra, sơ đồ tư duy, thẻ ghi nhớ, báo cáo, bản trình bày hoặc chạy mẫu prompt của bạn, trên mọi nguồn hay vài nguồn chọn | **Tốn phí** |
| `task_status`, `cancel_task` | Theo dõi hoặc dừng việc chạy với `background=true` | Miễn phí |

\* PDF scan / ảnh dùng API key của bạn để AI đọc chữ. Các việc tốn phí đều áp hạn mức chi tiêu và dừng ngay khi trợ lý huỷ lệnh. Câu trả lời dài và Studio có thể chạy với `background=true` để trợ lý không bị hết thời gian chờ.

Gọi notebook bằng id hoặc tên, có dấu hay không dấu đều được (`lich su` tìm ra `Lịch sử`). Lỗi trả về kèm mã như `NOT_FOUND`, `LOCKED`, `BUDGET` và cho biết thử lại có ích không.

**Lệnh tắt (prompts)**: `research_question`, `summarize_notebook`, `literature_review` (trong Claude Code: `/mcp__researchbook__research_question`).

- Notebook có mật khẩu không bao giờ dùng được qua MCP.
- Chỉ đọc (ẩn các việc thêm, sửa, xoá và tốn phí): đặt `RESEARCHBOOK_MCP_READONLY=1` trong mục `env` của cấu hình.
- `add_file_source` chỉ lấy tệp trong Documents, Downloads, Desktop, OneDrive (không bao giờ lấy thư mục ẩn như `.ssh`), tối đa 10 tệp, 50 MB mỗi tệp. Thư mục khác: đặt `RESEARCHBOOK_MCP_FILE_DIRS` (cách nhau bằng `;` trên Windows, `:` nơi khác).

---

## 🐳 Docker

Image cho `linux/amd64` và `linux/arm64` được phát hành trên GitHub Container Registry:

```bash
docker run -d --name researchbook --restart unless-stopped \
  -p 127.0.0.1:8000:8000 -v researchbook-data:/data \
  ghcr.io/researchbook-team/researchbook:latest
```

Mở `http://127.0.0.1:8000`. Mọi thứ (notebook, ghi chú, API key, bản sao lưu, mô hình đọc hiểu) nằm trong volume `/data`. Hoặc dùng [`docker-compose.yml`](../docker-compose.yml) trong repo: `docker compose up -d`.

- **Cập nhật**: `docker pull ghcr.io/researchbook-team/researchbook:latest` rồi tạo lại container (dữ liệu vẫn trong volume). Giữ một phiên bản cố định bằng tag như `:1.9.7`.
- **Bảo mật**: cổng chính không có đăng nhập. Giữ phần `127.0.0.1:` để chỉ máy này truy cập được. Yêu cầu có `Host` khác `localhost` / `127.0.0.1` bị từ chối, trừ khi khai báo trong `ALLOWED_HOSTS`.
- Container chạy bằng user thường (không phải root). Mở từ điện thoại và lệnh `rsbook` là tính năng của bản cài trên máy.

---

## ⌨️ Lệnh `rsbook`

| Lệnh | Tác dụng |
|---|---|
| `rsbook` | Mở ResearchBook (menu: mở trình duyệt, nhật ký, tệp báo lỗi, cập nhật, ngôn ngữ, tắt) |
| `rsbook stop` | Tắt ResearchBook |
| `rsbook status` | Đang chạy không, phiên bản, dung lượng, có bản mới không |
| `rsbook update` | Cập nhật lên bản mới nhất (hoặc bấm **Cập nhật bản mới** trong app) |
| `rsbook lang vi` | Ngôn ngữ cửa sổ lệnh: `vi`, `en`, `fr`, `zh`, `es`, `de` |
| `rsbook mcp config` | In cấu hình MCP dán sẵn cho trợ lý AI |
| `rsbook report` | Tạo tệp báo lỗi (không chứa tài liệu hay API key) |
| `rsbook uninstall` | Xoá dữ liệu của ResearchBook rồi gỡ chương trình (có hỏi xác nhận) |
| `rsbook --port 8080` | Chạy ở cổng khác |

---

## 🔒 Dữ liệu và quyền riêng tư

- Mọi thứ nằm trong `~/.researchbook` (Windows: `%USERPROFILE%\.researchbook`). Cập nhật không làm mất dữ liệu; `rsbook uninstall` chỉ xoá những gì ResearchBook tạo ra.
- **Lưu trên máy, xử lý ở nơi bạn chọn.** Khi dùng hãng AI trên mạng, ResearchBook gửi key và đúng phần tác vụ cần: câu hỏi và các đoạn liên quan khi hỏi đáp / Studio, trang scan khi AI đọc chữ, văn bản các đoạn khi đọc hiểu bằng API. Bộ đọc hiểu chạy trên máy giữ phần tìm kiếm hoàn toàn trên máy.
- API key không bao giờ hiện lại đầy đủ; key lưu cho cổng tuỳ chỉnh chỉ được gửi tới đúng địa chỉ đã lưu.
- Mật khẩu notebook bảo vệ thao tác trong ứng dụng, **không mã hoá** tệp dữ liệu. Bản sao lưu chứa cả notebook có mật khẩu, hãy cất giữ cẩn thận.
- Ứng dụng chỉ mở cho `127.0.0.1`. Trang web làm nguồn phải là địa chỉ Internet công khai, trừ máy chủ khai báo trong `URL_ALLOW_HOSTS`.
- Không cần tài khoản, không quảng cáo, không thu thập dữ liệu sử dụng. Ngoài hãng AI bạn chọn, ResearchBook chỉ dùng Internet để tải Python lần đầu, kiểm tra bản mới, tải các mục trong **Bộ cài** và bộ đọc hiểu chạy trên máy mà bạn cài, đọc trang web và lấy phụ đề YouTube bạn thêm làm nguồn. Tệp âm thanh và video bạn thêm được tải lên Gemini để chép lời.

---

## ❓ Câu hỏi thường gặp

**Có miễn phí không?** ResearchBook miễn phí và mã nguồn mở (MIT). Bạn trả tiền hãng AI theo lượng dùng, hoặc dùng gói miễn phí của Gemini; tìm kiếm trên máy thì miễn phí.

**Khác gì NotebookLM?** Sổ tay nằm trên máy bạn, bạn tự chọn hãng AI và model, trích dẫn mở đúng đoạn gốc, và trợ lý lập trình dùng được sổ tay qua MCP.

**Dùng được khi không có mạng?** Đọc, sắp xếp và tìm kiếm trên máy dùng được. Hỏi đáp và Studio cần hãng AI bạn đã cấu hình (hoặc model chạy trên máy qua cổng tương thích OpenAI).

**Hỗ trợ ngôn ngữ nào?** Giao diện có tiếng Việt, Anh, Pháp, Trung, Tây Ban Nha, Đức. AI trả lời được bằng cả 6 thứ tiếng (hoặc theo ngôn ngữ câu hỏi); bộ đọc hiểu Nâng cao tìm được tài liệu ở nhiều thứ tiếng hơn.

**Trợ lý AI có đọc được notebook có mật khẩu không?** Không. Những notebook đó chỉ mở được trên giao diện web.

---

## 🐛 Xử lý sự cố

| Hiện tượng | Cách xử lý |
|---|---|
| PowerShell báo `running scripts is disabled` | Dùng **Command Prompt** (`cmd`) thay cho PowerShell |
| `'npm'` hoặc `'rsbook' is not recognized` | Đóng cửa sổ dòng lệnh rồi mở cửa sổ mới |
| Chưa có model nào để chọn | **Cài đặt → AI & API key**, dán key của một hãng |
| "API key không hợp lệ" / "Hết hạn mức" | Nhập lại key, kiểm tra số dư trên trang của hãng, hoặc chọn **Thử lại bằng model khác** |
| PDF scan / ảnh chưa đọc được chữ | Cần key Gemini, Claude hoặc OpenAI; rồi bấm **Xử lý lại** ở menu ⋮ của nguồn |
| Trang web không lấy được nội dung | Trang chặn công cụ tự động hoặc cần đăng nhập: sao chép nội dung rồi dùng **Dán văn bản** |
| Điện thoại không mở được | Điện thoại và máy tính phải cùng WiFi; cho phép ResearchBook qua tường lửa (mạng *Riêng tư*) |
| Lỗi khác | **Cài đặt → Giới thiệu → Tạo tệp báo lỗi** (hoặc `rsbook report`) rồi gửi kèm một [issue](https://github.com/researchbook-team/ResearchBook/issues) |

---

## 🛠️ Công nghệ

FastAPI + Uvicorn · SQLite (WAL, FTS5) · React 19 + Vite + TypeScript + Tailwind · ONNX Runtime (multilingual-e5-small, BGE-M3, Granite 97M, BGE Reranker v2 M3) · httpx (không dùng SDK của hãng) · lệnh và máy chủ MCP viết bằng Node.js (không thư viện ngoài).

Tài liệu cho người phát triển (chạy từ mã nguồn, cấu hình, bảo mật, kiểm thử, phát hành): [docs/development.md](https://github.com/researchbook-team/ResearchBook/blob/main/docs/development.md) · quy ước đa ngôn ngữ: [docs/i18n.md](https://github.com/researchbook-team/ResearchBook/blob/main/docs/i18n.md).

---

## 🤝 Đóng góp

Mọi đóng góp đều quý: báo lỗi, dịch, tài liệu, mã nguồn. Bắt đầu từ [CONTRIBUTING.md](https://github.com/researchbook-team/ResearchBook/blob/main/CONTRIBUTING.md) và các [issue cho người mới](https://github.com/researchbook-team/ResearchBook/labels/good%20first%20issue); hỏi đáp ở [Discussions](https://github.com/researchbook-team/ResearchBook/discussions). Lỗi bảo mật xin báo riêng theo [SECURITY.md](https://github.com/researchbook-team/ResearchBook/blob/main/SECURITY.md).

---

## 📬 Liên hệ

- Website chính thức: [huyrsbook.dev](https://huyrsbook.dev/)
- Email: [khongcobiet1049@gmail.com](mailto:khongcobiet1049@gmail.com)
- Discord: [discord.com/invite/8KA7KvGEp](https://discord.com/invite/8KA7KvGEp)
- GitHub: [researchbook-team/ResearchBook](https://github.com/researchbook-team/ResearchBook)
- npm: [researchbook](https://www.npmjs.com/package/researchbook)

---

## 📄 Giấy phép

[MIT](https://github.com/researchbook-team/ResearchBook/blob/main/LICENSE) - được dùng, sao chép, sửa đổi và phân phối lại miễn phí, kể cả cho mục đích thương mại, chỉ cần giữ thông báo bản quyền và nội dung giấy phép.
