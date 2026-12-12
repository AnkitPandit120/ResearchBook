"""Xuất ghi chú ra Markdown (.md): giữ [n] trong bài và thêm mục "Nguồn trích dẫn" ở cuối."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence

KIND_LABELS = {
    "manual": "Ghi chú",
    "chat": "Câu trả lời đã lưu",
    "summary": "Tóm tắt nguồn",
    "faq": "Câu hỏi thường gặp",
    "outline": "Mục lục chủ đề",
    "timeline": "Dòng thời gian",
    "study_guide": "Hướng dẫn học",
    "briefing": "Bản tóm lược",
}

# [n] trích dẫn còn lại trong bài nhưng nguồn đã bị xoá -> bỏ khỏi bản xuất.
_CITE = re.compile(r"\[(\s*\d{1,3}(?:\s*(?:[,;]|[-–])\s*\d{1,3})*\s*)\](?!\()")


def _drop_dangling(content: str, valid: set[int]) -> str:
    def repl(m: re.Match) -> str:
        nums = [int(x) for x in re.findall(r"\d{1,3}", m.group(1))]
        keep = [n for n in nums if n in valid]
        return "".join(f"[{n}]" for n in keep)
    return _CITE.sub(repl, content)


def note_to_markdown(note: dict, notebook_title: str | None = None) -> str:
    citations: Sequence[dict] = note.get("citations") or []
    valid = {int(c["n"]) for c in citations if isinstance(c.get("n"), int)}
    body = _drop_dangling(note["content"], valid).rstrip()

    lines = [f"# {note['title']}", ""]
    meta = [KIND_LABELS.get(note.get("kind", ""), "Ghi chú")]
    if notebook_title:
        meta.append(f"Notebook: {notebook_title}")
    meta.append(f"Cập nhật: {note['updated_at'][:16].replace('T', ' ')} (UTC)")
    lines += [f"_{' · '.join(meta)}_", "", body, ""]

    if citations:
        lines += ["---", "", "## Nguồn trích dẫn", ""]
        for c in sorted(citations, key=lambda c: c["n"]):
            page = f", tr. {c['page_label']}" if c.get("page_label") else ""
            quote = " ".join(str(c.get("quote", "")).split())
            if len(quote) > 200:
                quote = quote[:200].rsplit(" ", 1)[0] + "…"
            lines.append(f"[{c['n']}] **{c.get('source_title', '?')}**{page} — “{quote}”")
            lines.append("")
    lines.append("_Xuất từ ResearchBook._")
    return "\n".join(lines).rstrip() + "\n"


def safe_filename(title: str, ext: str = ".md") -> str:
    """Tên file từ tiêu đề: giữ tiếng Việt, bỏ ký tự Windows cấm."""
    name = unicodedata.normalize("NFC", title)
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', " ", name)
    name = " ".join(name.split()).strip(" .")[:80] or "ghi-chu"
    return name + ext


def ascii_filename(title: str, ext: str = ".md") -> str:
    """Tên file chỉ ASCII cho header Content-Disposition (trình duyệt cũ)."""
    base = unicodedata.normalize("NFKD", title.replace("đ", "d").replace("Đ", "D"))
    base = "".join(ch for ch in base if not unicodedata.combining(ch))
    base = re.sub(r"[^A-Za-z0-9._-]+", "-", base).strip("-.")[:80] or "ghi-chu"
    return base + ext
