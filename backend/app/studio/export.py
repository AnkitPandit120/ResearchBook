"""Xuất ghi chú ra Markdown (.md): giữ [n] trong bài và thêm mục "Nguồn trích dẫn" ở cuối.

Phần khung của file (loại ghi chú, "Cập nhật", "Nguồn trích dẫn", "Xuất từ ResearchBook") viết cùng ngôn ngữ với
NỘI DUNG ghi chú (vi / en / fr / zh / es / de), không theo ngôn ngữ giao diện: xem export_lang().
"""

from __future__ import annotations

# i18n-ignore-file: nội dung file Markdown xuất ra (như nội dung ghi chú), tên file mặc định - không phải chữ giao diện.

import re
import unicodedata
from collections.abc import Sequence

from ..services.langdetect import detect

LANGS = ("vi", "en", "fr", "zh", "es", "de")

KIND_LABELS: dict[str, dict[str, str]] = {
    "vi": {
        "manual": "Ghi chú",
        "chat": "Câu trả lời đã lưu",
        "summary": "Tóm tắt nguồn",
        "faq": "Câu hỏi thường gặp",
        "outline": "Mục lục chủ đề",
        "timeline": "Dòng thời gian",
        "study_guide": "Hướng dẫn học",
        "briefing": "Bản tóm lược",
        "quiz": "Bài kiểm tra",
        "mindmap": "Sơ đồ tư duy",
        "flashcards": "Thẻ ghi nhớ",
        "audio": "Tóm tắt âm thanh",
    },
    "en": {
        "manual": "Note",
        "chat": "Saved answer",
        "summary": "Source summary",
        "faq": "FAQ",
        "outline": "Topic outline",
        "timeline": "Timeline",
        "study_guide": "Study guide",
        "briefing": "Briefing",
        "quiz": "Quiz",
        "mindmap": "Mind map",
        "flashcards": "Flashcards",
        "audio": "Audio overview",
    },
    "fr": {
        "manual": "Note",
        "chat": "Réponse enregistrée",
        "summary": "Résumé des sources",
        "faq": "FAQ",
        "outline": "Plan thématique",
        "timeline": "Chronologie",
        "study_guide": "Guide d'étude",
        "briefing": "Note de synthèse",
        "quiz": "Quiz",
        "mindmap": "Carte mentale",
        "flashcards": "Fiches de révision",
        "audio": "Résumé audio",
    },
    "zh": {
        "manual": "笔记",
        "chat": "已保存的回答",
        "summary": "来源摘要",
        "faq": "常见问题",
        "outline": "主题大纲",
        "timeline": "时间线",
        "study_guide": "学习指南",
        "briefing": "简报",
        "quiz": "测验",
        "mindmap": "思维导图",
        "flashcards": "抽认卡",
        "audio": "音频概览",
    },
    "es": {
        "manual": "Nota",
        "chat": "Respuesta guardada",
        "summary": "Resumen de las fuentes",
        "faq": "Preguntas frecuentes",
        "outline": "Índice temático",
        "timeline": "Cronología",
        "study_guide": "Guía de estudio",
        "briefing": "Informe breve",
        "quiz": "Cuestionario",
        "mindmap": "Mapa mental",
        "flashcards": "Tarjetas de estudio",
        "audio": "Resumen en audio",
    },
    "de": {
        "manual": "Notiz",
        "chat": "Gespeicherte Antwort",
        "summary": "Quellenzusammenfassung",
        "faq": "Häufige Fragen",
        "outline": "Themenübersicht",
        "timeline": "Zeitleiste",
        "study_guide": "Lernhilfe",
        "briefing": "Kurzbericht",
        "quiz": "Quiz",
        "mindmap": "Mindmap",
        "flashcards": "Lernkarten",
        "audio": "Audio-Zusammenfassung",
    },
}

# Chữ khung của file xuất theo ngôn ngữ.
CHROME: dict[str, dict[str, str]] = {
    "vi": {"updated": "Cập nhật: {when} (UTC)", "sources": "Nguồn trích dẫn", "page": ", tr. {page}",
           "footer": "_Xuất từ ResearchBook._"},
    "en": {"updated": "Updated: {when} (UTC)", "sources": "Cited sources", "page": ", p. {page}",
           "footer": "_Exported from ResearchBook._"},
    "fr": {"updated": "Mis à jour : {when} (UTC)", "sources": "Sources citées", "page": ", p. {page}",
           "footer": "_Exporté depuis ResearchBook._"},
    "zh": {"updated": "更新于：{when}（UTC）", "sources": "引用来源", "page": "，第 {page} 页",
           "footer": "_导出自 ResearchBook。_"},
    "es": {"updated": "Actualizado: {when} (UTC)", "sources": "Fuentes citadas", "page": ", p. {page}",
           "footer": "_Exportado desde ResearchBook._"},
    "de": {"updated": "Aktualisiert: {when} (UTC)", "sources": "Zitierte Quellen", "page": ", S. {page}",
           "footer": "_Exportiert aus ResearchBook._"},
}

# [n] trích dẫn còn lại trong bài nhưng nguồn đã bị xoá -> bỏ khỏi bản xuất.
_CITE = re.compile(r"\[(\s*\d{1,3}(?:\s*(?:[,;]|[-–])\s*\d{1,3})*\s*)\](?!\()")

def _drop_dangling(content: str, valid: set[int]) -> str:
    def repl(m: re.Match) -> str:
        nums = [int(x) for x in re.findall(r"\d{1,3}", m.group(1))]
        keep = [n for n in nums if n in valid]
        return "".join(f"[{n}]" for n in keep)
    return _CITE.sub(repl, content)

def export_lang(note: dict, setting: str | None = None) -> str:
    """Ngôn ngữ khung file xuất: ngôn ngữ Studio đã viết (meta "lang") -> ngôn ngữ đoán từ nội dung ghi chú ->
    "Ngôn ngữ trả lời" cố định của notebook (`setting`) -> tiếng Việt."""
    meta = note.get("meta") or {}
    lang = meta.get("lang") if isinstance(meta, dict) else None
    if lang in LANGS:
        return lang
    lang = detect(f"{note.get('title') or ''}\n{(note.get('content') or '')[:4000]}")
    if lang in LANGS:
        return lang
    return setting if setting in LANGS else "vi"

def note_to_markdown(note: dict, notebook_title: str | None = None, lang: str | None = None) -> str:
    """lang: vi / en / fr / zh / es / de cho phần khung; None -> export_lang(note)."""
    lang = lang if lang in LANGS else export_lang(note)
    words, kinds = CHROME[lang], KIND_LABELS[lang]
    citations: Sequence[dict] = note.get("citations") or []
    valid = {int(c["n"]) for c in citations if isinstance(c.get("n"), int)}
    body = _drop_dangling(note["content"], valid).rstrip()

    lines = [f"# {note['title']}", ""]
    meta = [kinds.get(note.get("kind", ""), kinds["manual"])]
    if notebook_title:
        meta.append(f"Notebook: {notebook_title}")
    meta.append(words["updated"].format(when=note["updated_at"][:16].replace("T", " ")))
    lines += [f"_{' · '.join(meta)}_", "", body, ""]

    if citations:
        lines += ["---", "", f"## {words['sources']}", ""]
        for c in sorted(citations, key=lambda c: c["n"]):
            page = words["page"].format(page=c["page_label"]) if c.get("page_label") else ""
            quote = " ".join(str(c.get("quote", "")).split())
            if len(quote) > 200:
                quote = quote[:200].rsplit(" ", 1)[0] + "…"
            lines.append(f"[{c['n']}] **{c.get('source_title', '?')}**{page} — “{quote}”")
            lines.append("")
    lines.append(words["footer"])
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
