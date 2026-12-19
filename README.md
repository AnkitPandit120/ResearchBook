# ResearchBook – Hỏi đáp tài liệu với AI và kiểm tra trích dẫn

[![npm](https://img.shields.io/npm/v/researchbook?color=CA7A5E&label=npm)](https://www.npmjs.com/package/researchbook)
[![npm downloads](https://img.shields.io/npm/dm/researchbook?color=CA7A5E&label=t%E1%BA%A3i%2Fth%C3%A1ng)](https://www.npmjs.com/package/researchbook)
[![Windows · macOS · Linux](https://img.shields.io/badge/Windows%20%C2%B7%20macOS%20%C2%B7%20Linux-CA7A5E)](#cài-đặt)
[![MCP](https://img.shields.io/badge/MCP-Claude%20%C2%B7%20Codex%20%C2%B7%20Antigravity-CA7A5E)](#dùng-với-trợ-lý-ai-mcp)
[![License: MIT](https://img.shields.io/badge/license-MIT-CA7A5E)](https://github.com/researchbook-team/ResearchBook/blob/main/LICENSE)

**ResearchBook** là sổ tay nghiên cứu AI mã nguồn mở, một lựa chọn thay thế NotebookLM trên Windows, macOS và Linux.
Thêm PDF, Word, PowerPoint hoặc trang web, đặt câu hỏi bằng tiếng Việt rồi bấm vào trích dẫn `[1]`
để kiểm tra đoạn gốc. Sổ tay được lưu trên máy. Khi bạn hỏi AI, ResearchBook gửi câu hỏi và các đoạn
liên quan tới nhà cung cấp bạn chọn bằng API key của bạn.

**ResearchBook is a local-first, open-source NotebookLM alternative.** Chat with PDFs, check citations
against the original text, or search your notebooks from Claude Code, Codex and Antigravity via the built-in MCP server.

[Cài đặt](#cài-đặt) · [English quick start](#english) · [Cấu hình MCP](#dùng-với-trợ-lý-ai-mcp) ·
[GitHub](https://github.com/researchbook-team/ResearchBook) · [npm](https://www.npmjs.com/package/researchbook)

- 📚 **Nguồn đa dạng**: PDF (kể cả bản scan), Word, PowerPoint, Excel, ảnh, TXT/Markdown, văn bản dán, trang web.
- 💬 **Hỏi đáp theo nguồn**. Chọn tài liệu cần so sánh và mở từng trích dẫn để đối chiếu câu trả lời.
- 🎓 **Studio**: tóm tắt, ôn tập & câu hỏi, mục lục chủ đề, dòng thời gian, bài kiểm tra, sơ đồ tư duy, thẻ ghi nhớ,
  tóm tắt âm thanh (nghe như podcast).
- 🔒 **Lưu trữ trên máy**. Không cần tài khoản ResearchBook. Xem [dữ liệu gửi tới dịch vụ AI](#dữ-liệu-và-quyền-riêng-tư).
- 🌍 **5 ngôn ngữ giao diện** (Tiếng Việt, English, Français, 简体中文, Español). AI trả lời bằng tiếng Việt, tiếng Anh
  hoặc tiếng Pháp.
- 🪶 **Nhẹ**: bản cài khoảng 90 MB, chạy được trên máy cấu hình thấp; Windows, macOS và Linux.
- 🤖 **Kết nối trợ lý AI** (MCP): Claude, Codex, Antigravity, Cursor… tìm và trích dẫn ngay trong sổ tay của bạn.

## Cài đặt

Cần **[Node.js](https://nodejs.org) 18 trở lên** (bản LTS). Không cần cài Python: ResearchBook tự lo.

**Windows**: mở **Command Prompt** (bấm phím Windows, gõ `cmd`, Enter) rồi gõ:

```
npm i -g researchbook
rsbook
```

Lần đầu `rsbook` tự tải những gì cần thiết (vài chục giây đến vài phút tuỳ mạng) rồi mở ResearchBook trên trình duyệt.
Những lần sau chỉ cần gõ `rsbook`.

**macOS / Linux**: mở Terminal, gõ đúng hai lệnh trên. Nếu báo lỗi `EACCES` (không có quyền), dùng
`sudo npm i -g researchbook`, hoặc cài Node.js bằng [nvm](https://github.com/nvm-sh/nvm) / Homebrew để khỏi cần `sudo`.

> Lần đầu mở, ResearchBook có hướng dẫn từng bước. Hướng dẫn đầy đủ có hình minh hoạ nằm trong app:
> **Cài đặt → Giới thiệu → Hướng dẫn dùng sổ tay**.

## Bắt đầu trong 3 bước

1. **Kết nối một hãng AI**: **Cài đặt** (biểu tượng bánh răng) → **AI & API key** → chọn hãng → **Lấy key** → dán key →
   **Lưu key**. Google Gemini có gói miễn phí, dễ bắt đầu nhất. Key chỉ lưu trên máy bạn.
2. **Tạo notebook** ở trang đầu (phím `N`), mỗi notebook cho một chủ đề: một môn học, một dự án, một luận văn…
3. **Thêm nguồn** (phím `A`) hoặc kéo thả tệp vào notebook, rồi đặt câu hỏi.

### Hỏi đáp PDF có trích dẫn

Thêm hai bài báo vào cùng một notebook rồi hỏi *“Hai nghiên cứu chọn mẫu khác nhau thế nào?
Trích dẫn phần phương pháp của từng bài.”* Bấm từng số `[1]`, `[2]` trong câu trả lời để đọc lại
đoạn tương ứng. Với PDF scan, hãy [kiểm tra cấu hình OCR](#gặp-sự-cố) nếu chưa đọc được chữ.

## Hãng AI hỗ trợ

Google Gemini · OpenAI · Anthropic (Claude) · DeepSeek · xAI (Grok) · Mistral · Qwen · Z.ai (GLM) · Kimi · MiniMax ·
Meta · Microsoft AI · Groq · OpenRouter · Perplexity · Command Code, và mọi cổng API tương thích OpenAI / Anthropic
(**Add OpenAI Compatible**, **Add Anthropic Compatible**). Chỉ cần một hãng là dùng được; mỗi notebook chọn model riêng.

Bạn trả tiền trực tiếp cho hãng AI theo lượng dùng. ResearchBook có **hạn mức chi tiêu theo ngày / tháng** và thống kê
chi phí (**Cài đặt → Chi phí & sao lưu**) để không bị bất ngờ.

## Tính năng chính

### Hỏi đáp

- Trích dẫn `[n]` cho từng ý; rê chuột để xem nhanh, bấm để mở đúng đoạn trong nguồn.
- Hỏi theo tên chương / phần / điều ("chương 3 nói gì?", "Article 5", "chapitre deux") thì AI đọc trọn phần đó.
- Phong cách trả lời: mặc định, hướng dẫn học tập, hoặc tự viết chỉ dẫn riêng; độ dài ngắn / vừa / dài / linh hoạt.
- **Ngôn ngữ trả lời** cho từng notebook (nút **Tuỳ chỉnh**): theo ngôn ngữ câu hỏi, hoặc luôn tiếng Việt / Anh / Pháp.
  Hỏi khác ngôn ngữ tài liệu (vd. hỏi tiếng Pháp về tài liệu tiếng Việt), AI tự dịch câu hỏi để tìm đúng đoạn.
- Gợi ý câu hỏi tiếp theo, lưu câu trả lời vào ghi chú, đổi model và thử lại ngay trong khung chat.

### Tìm kiếm theo từ khoá và ngữ nghĩa (RAG)

ResearchBook tìm các đoạn liên quan trước khi gửi câu hỏi cho AI. Tìm theo từ khoá (BM25) hỗ trợ
tiếng Việt có dấu và không dấu. Khi bật bộ đọc hiểu, ứng dụng kết hợp kết quả này với tìm kiếm theo ngữ nghĩa.

- Hỏi bằng lời của bạn, AI vẫn tìm đúng đoạn dù không trùng từ ("kinh đô" vẫn ra đoạn viết "thủ đô").
- Chạy miễn phí ngay trên máy với **Bộ cài → Bộ đọc hiểu chạy trên máy**. Chọn [Cơ bản](https://www.npmjs.com/package/researchbook-e5-vien)
  (tiếng Việt, Anh và Pháp) hoặc [Đa ngôn ngữ](https://www.npmjs.com/package/researchbook-e5-multi)
  (thêm tiếng Trung, Nhật, Hàn, Nga…). ResearchBook tự tải mô hình. Bạn cũng có thể dùng bộ đọc hiểu của
  Gemini, OpenAI, Voyage AI, Cohere, Jina AI cho tài liệu dài.

### Sắp xếp và an toàn

- Ghim notebook, biểu tượng và mô tả, thư mục cho nguồn, bật / tắt từng nguồn.
- Đặt mật khẩu cho notebook; xuất / nhập notebook dạng `.zip`; sao lưu một nút bấm (tự sao lưu trước mỗi lần cập nhật).
- **Mở từ điện thoại** trong cùng WiFi: quét mã QR, nhập mật khẩu, kết nối được mã hoá (**Cài đặt → Điện thoại**).
- Giao diện sáng / tối, chọn font chữ, phím tắt (bấm `?` để xem).

## Lệnh `rsbook`

| Lệnh | Tác dụng |
|---|---|
| `rsbook` | Mở ResearchBook (đang chạy rồi thì chỉ mở trình duyệt). Cửa sổ có menu: mở trình duyệt, nhật ký, tệp báo lỗi, ngôn ngữ, tắt |
| `rsbook stop` | Tắt ResearchBook |
| `rsbook status` | Đang chạy không, phiên bản, dung lượng, có bản mới không |
| `rsbook update` | Cập nhật lên bản mới nhất (hoặc bấm **Cập nhật** góc dưới trang đầu) |
| `rsbook lang en` | Đổi ngôn ngữ cửa sổ lệnh: `vi`, `en`, `fr`, `zh`, `es` |
| `rsbook mcp config` | In cấu hình dán sẵn để nối Claude, Codex, Antigravity… với ResearchBook (xem [bên dưới](#dùng-với-trợ-lý-ai-mcp)) |
| `rsbook report` | Tạo tệp báo lỗi để gửi người hỗ trợ (không chứa tài liệu hay API key) |
| `rsbook uninstall` | **Xoá toàn bộ** dữ liệu (notebook, ghi chú, API key) rồi gỡ chương trình; có hỏi xác nhận |
| `rsbook --port 8080` | Chạy ở cổng khác |

## Dùng với trợ lý AI (MCP)

ResearchBook có sẵn máy chủ **MCP** (Model Context Protocol): **Claude Code / Claude Desktop**, **OpenAI Codex**,
**Google Antigravity**, Cursor, VS Code, Gemini CLI… đọc được notebook của bạn, tìm đoạn liên quan kèm số trang để trích
dẫn, thêm tài liệu, lưu ghi chú, tạo tóm tắt / FAQ / bài kiểm tra bằng Studio. Không cần cài thêm gì; ResearchBook chưa
mở thì tự bật ngầm.

**Cách nối nhanh nhất**: gõ `rsbook mcp config`. Lệnh in sẵn cấu hình cho từng ứng dụng (Claude Code, Claude Desktop,
Codex, Antigravity, Cursor, VS Code, Gemini CLI) với đúng đường dẫn trên máy bạn, chỉ việc dán vào. Chỉ cần một ứng dụng:
`rsbook mcp config codex`. Ví dụ với Claude Code: chạy dòng `claude mcp add ...` mà lệnh in ra.

Muốn tự viết cấu hình thì dùng lệnh `rsbook mcp`. Trên Windows, `rsbook` là tệp `.cmd` nên phải chạy qua `cmd /c`:

```json
{
  "mcpServers": {
    "researchbook": { "command": "cmd", "args": ["/c", "rsbook", "mcp"] }
  }
}
```

(macOS / Linux: `"command": "rsbook", "args": ["mcp"]`. Codex dùng `~/.codex/config.toml`, mục
`[mcp_servers.researchbook]` với `command` / `args` như trên, nên thêm `tool_timeout_sec = 300`.)

**Trợ lý AI dùng được gì**

| Công cụ | Việc | Phí |
|---|---|---|
| `search_notebook` | Tìm đoạn liên quan trong một notebook hoặc **mọi notebook** cùng lúc; chạy hoàn toàn trên máy (từ khoá + bộ đọc hiểu chạy trên máy), không gửi gì cho hãng AI | Miễn phí |
| `list_notebooks`, `list_sources`, `read_source`, `get_chunk`, `list_notes`, `read_note`, `list_models` | Xem notebook, đọc toàn văn nguồn theo trang, đọc ghi chú | Miễn phí |
| `add_file_source`, `add_url_source`, `add_text_source` | Thêm tệp trên máy (nhiều tệp một lần), trang web, văn bản; chờ xử lý xong rồi mới báo | Miễn phí* |
| `create_notebook`, `create_note` | Tạo notebook, lưu ghi chú Markdown | Miễn phí |
| `ask_notebook` | AI của ResearchBook trả lời có trích dẫn (lưu vào lịch sử chat) | **Tốn phí** |
| `create_studio_note` | Studio tạo tóm tắt, FAQ, mục lục chủ đề, dòng thời gian, ôn tập, bài kiểm tra, sơ đồ tư duy, thẻ ghi nhớ | **Tốn phí** |

\* PDF scan / ảnh cần AI đọc chữ thì tốn phí như khi thêm trên giao diện. Các việc tốn phí đều áp hạn mức chi tiêu
ngày / tháng; ứng dụng AI huỷ lệnh giữa chừng (vd. bấm dừng) thì ResearchBook
cũng dừng gọi AI ngay.

**Lệnh tắt (prompts)**: `research_question` (trả lời có trích dẫn từ notebook), `summarize_notebook`,
`literature_review` (tổng quan tài liệu theo chủ đề). Trong Claude Code gõ `/mcp__researchbook__research_question`.

- Notebook có mật khẩu **không** dùng được qua MCP: mật khẩu không đi qua trợ lý AI.
- Chỉ cho đọc / tìm (ẩn các việc thêm, ghi và tốn phí): đặt `RESEARCHBOOK_MCP_READONLY=1` trong mục `env` của cấu hình.
- `add_file_source` chỉ lấy tệp trong Documents, Downloads, Desktop, OneDrive (không bao giờ lấy thư mục ẩn như `.ssh`),
  tối đa 10 tệp, 50 MB mỗi tệp. Thư mục khác: đặt `RESEARCHBOOK_MCP_FILE_DIRS` (nhiều thư mục cách nhau bằng `;` trên
  Windows, `:` trên macOS / Linux).
- Máy chủ MCP chỉ nói chuyện với ResearchBook trên chính máy này.
- Thử: hỏi trợ lý *"Trong ResearchBook có những notebook nào?"* hoặc *"Tìm trong mọi notebook đoạn nói về phương pháp
  nghiên cứu, trích số trang"*.

## Dữ liệu và quyền riêng tư

- Mọi thứ nằm trong thư mục `.researchbook` ở thư mục người dùng (Windows: `%USERPROFILE%\.researchbook`, macOS / Linux:
  `~/.researchbook`). Cập nhật không làm mất dữ liệu; `rsbook uninstall` chỉ xoá những gì ResearchBook tạo ra.
- **Nơi lưu khác nơi xử lý.** ResearchBook lưu sổ tay và cấu hình trên máy. Khi dùng dịch vụ AI bên ngoài, ứng dụng gửi
  thông tin xác thực (API key) và dữ liệu cần cho từng tác vụ tới đúng nhà cung cấp đó: câu hỏi và các đoạn liên quan khi
  hỏi đáp / Studio, trang scan khi AI đọc chữ, văn bản các đoạn khi đọc hiểu bằng API của một hãng.
  **Bộ đọc hiểu chạy trên máy** chỉ xử lý phần tìm kiếm. Nếu cần giữ tài liệu trên máy, hãy tránh gửi nội dung
  tới dịch vụ AI bên ngoài qua chat, Studio, OCR hoặc API nhúng. Giao diện chỉ hiện 4 ký tự
  cuối của key; key lưu cho cổng tuỳ chỉnh chỉ được gửi tới đúng địa chỉ đã lưu.
- Mật khẩu notebook bảo vệ thao tác trong ứng dụng, **không mã hoá** tệp dữ liệu. Bản sao lưu `.zip` chứa cả nội dung
  notebook có mật khẩu: hãy cất giữ cẩn thận, và bảo vệ thư mục dữ liệu bằng tài khoản máy riêng / mã hoá ổ đĩa.
- ResearchBook chỉ mở cho chính máy tính đó (`127.0.0.1`); điện thoại chỉ truy cập được khi bạn bật **Mở từ điện thoại**
  và nhập mật khẩu. Bản sao lưu không mang theo phiên đăng nhập của điện thoại.
- Trang web làm nguồn: chỉ địa chỉ Internet công khai. Máy chủ tài liệu nội bộ tin cậy thì khai báo trong
  `URL_ALLOW_HOSTS` (tệp `.env`, vd. `URL_ALLOW_HOSTS=wiki.congty.local,192.168.1.10:8080`).
- Không cần tài khoản, không quảng cáo. Ngoài hãng AI bạn chọn, ResearchBook chỉ dùng Internet để: tải Python ở lần chạy
  đầu, kiểm tra và tải bản mới, tải các mục bạn cài trong **Bộ cài**, và đọc trang web bạn thêm làm nguồn.

## Gặp sự cố?

| Hiện tượng | Cách xử lý |
|---|---|
| PowerShell báo `running scripts is disabled` | Dùng **Command Prompt** (`cmd`) thay cho PowerShell |
| `'npm'` hoặc `'rsbook' is not recognized` | Đóng cửa sổ dòng lệnh rồi mở cửa sổ mới |
| Chưa có model nào để chọn | **Cài đặt → AI & API key**, dán key của một hãng |
| "API key không hợp lệ" / "Hết hạn mức" | Nhập lại key, kiểm tra số dư trên trang của hãng, hoặc bấm **Thử lại bằng model khác** |
| PDF scan / ảnh cần đọc chữ | Cần key Gemini, Claude hoặc OpenAI; rồi bấm **Xử lý lại** ở menu ⋮ của nguồn |
| Trang web không lấy được nội dung | Trang chặn công cụ tự động hoặc cần đăng nhập: sao chép nội dung rồi dùng **Dán văn bản** |
| Điện thoại không mở được | Điện thoại và máy tính phải cùng WiFi; cho phép ResearchBook qua tường lửa (mạng *Riêng tư*) |
| Lỗi khác | **Cài đặt → Giới thiệu → Tạo tệp báo lỗi** (hoặc `rsbook report`) rồi gửi kèm khi báo lỗi |

Báo lỗi hoặc góp ý bằng cách mở một [issue trên GitHub](https://github.com/researchbook-team/ResearchBook/issues).

## English

### Chat with PDFs and check citations

Install **ResearchBook** on Windows, macOS or Linux with [Node.js](https://nodejs.org) 18 or later.

```
npm i -g researchbook
rsbook
```

The first run downloads what it needs and opens the app in your browser.
Click the flag button at the top to switch the interface to English, French, Chinese or Spanish; in a notebook,
**Customize → Answer language** makes the AI answer in English or French. The terminal menu has a **Language** item too
(or run `rsbook lang en`).

1. Add your API key for Gemini, OpenAI, Anthropic or another supported provider.
2. Create a notebook and add two research papers. You can also add Word, PowerPoint, Excel, images, text and web pages.
3. Ask *“How did each study select participants? Cite the methods section of each paper.”* Click a citation
   to check the original passage. Use Studio to turn your sources into summaries, quizzes, flashcards, mind maps or audio overviews.

**Local storage and search.** Notebooks are stored on your computer. ResearchBook combines keyword search
with optional semantic search (local E5 embeddings or an API) for retrieval-augmented generation (RAG).
When you use a cloud AI provider, it receives your question and relevant excerpts. Cloud OCR also sends scanned pages.

### MCP server for Claude Code, Codex and Antigravity

`rsbook mcp` is a local MCP server, so Claude Code / Claude Desktop, OpenAI Codex,
Google Antigravity, Cursor, VS Code or Gemini CLI can list your notebooks, search passages with page numbers, read
sources, add files or URLs and save notes. Run `rsbook mcp config` to print a ready-to-paste config for each app, or configure
`"command": "rsbook", "args": ["mcp"]` yourself (on Windows: `"command": "cmd", "args": ["/c", "rsbook", "mcp"]`).
It can also search all notebooks at once and run Studio (summaries, FAQs, quizzes) — see [the MCP section](#dùng-với-trợ-lý-ai-mcp).

## Dành cho người phát triển

Chạy từ mã nguồn (`start.bat`), cấu hình nâng cao, bảo mật chi tiết, cấu trúc mã, kiểm thử và phát hành:
[docs/development.md](https://github.com/researchbook-team/ResearchBook/blob/main/docs/development.md).
Xem [quy ước đa ngôn ngữ](https://github.com/researchbook-team/ResearchBook/blob/main/docs/i18n.md).

## Giấy phép

ResearchBook là phần mềm mã nguồn mở theo giấy phép [MIT](https://github.com/researchbook-team/ResearchBook/blob/main/LICENSE). Bạn được dùng, sao chép, sửa đổi và phân phối lại
miễn phí (kể cả cho mục đích thương mại), chỉ cần giữ thông báo bản quyền và nội dung giấy phép.
*Open source under the [MIT License](https://github.com/researchbook-team/ResearchBook/blob/main/LICENSE).*
