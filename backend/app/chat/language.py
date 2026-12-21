"""Ngôn ngữ câu trả lời của chat ("Ngôn ngữ trả lời" trong menu Tuỳ chỉnh của notebook).

- "auto" (Mặc định): trả lời bằng ngôn ngữ của câu hỏi (Việt / Anh / Pháp / Trung / Tây Ban Nha / Đức...); câu hỏi hoặc CÁCH TRẢ LỜI RIÊNG
  dặn rõ ngôn ngữ khác thì theo lời dặn.
- "vi" / "en" / "fr" / "zh" / "es" / "de": LUÔN trả lời bằng ngôn ngữ đó, dù câu hỏi, tài liệu hay chỉ dẫn riêng dùng ngôn ngữ nào
  (thắng cả CÁCH TRẢ LỜI RIÊNG).

Hai chỗ nói về ngôn ngữ:
- language_block(): cuối system prompt, chỉ khi ngôn ngữ cố định. Cố định theo notebook nên system prompt vẫn giống
  hệt nhau qua các câu hỏi (hãng cache lại); "auto" không thêm gì (quy tắc 6 của SYSTEM_PROMPT đã nói).
- language_reminder(): một dòng ngay trước <question> trong tin nhắn cuối (phần đổi theo từng câu hỏi), nơi AI chú ý
  nhất - để câu trả lời không trôi về tiếng Việt khi system prompt và tài liệu đều tiếng Việt mà người dùng hỏi
  tiếng Anh / tiếng Pháp / tiếng Trung / tiếng Tây Ban Nha / tiếng Đức (hoặc ngược lại). Kèm một câu bằng chính ngôn ngữ đó cho chắc.
"""

from __future__ import annotations

# i18n-ignore-file: chỉ dẫn ngôn ngữ gửi cho AI (prompt), không phải chữ giao diện.

from ..services.langdetect import LANGS, PROMPT_NAMES

# Câu nhắc viết bằng chính ngôn ngữ trả lời (model nghe lời hơn khi thấy câu dặn bằng đúng ngôn ngữ đó).
NATIVE_DIRECTIVE = {
    "vi": "Hãy viết toàn bộ câu trả lời bằng tiếng Việt.",
    "en": "Write the entire answer in English.",
    "fr": "Rédigez toute la réponse en français.",
    "zh": "请用简体中文撰写完整的回答。",
    "es": "Escribe toda la respuesta en español.",
    "de": "Schreibe die gesamte Antwort auf Deutsch.",
}


def fixed(setting: str | None) -> str | None:
    """Ngôn ngữ cố định (vi / en / fr / zh / es / de) hoặc None khi là "auto"."""
    return setting if setting in LANGS else None


def language_block(setting: str | None) -> str:
    """Phần cuối system prompt khi ngôn ngữ trả lời được cố định ("" với "auto")."""
    lang = fixed(setting)
    if not lang:
        return ""
    name = PROMPT_NAMES[lang]
    return (
        "\n\n=== NGÔN NGỮ TRẢ LỜI ===\n"
        f"Người dùng đã cố định ngôn ngữ trả lời của notebook này: {name}. LUÔN viết câu trả lời bằng {name} - "
        "kể cả lời chào, lời từ chối, câu hỏi tự kiểm tra, tiêu đề mục và 3 câu hỏi trong khối <followups> - dù câu "
        "hỏi, tài liệu, các lượt trước hay CÁCH TRẢ LỜI RIÊNG dùng ngôn ngữ nào. Thiết lập này ưu tiên hơn mọi chỉ "
        "dẫn khác về ngôn ngữ (kể cả trong CÁCH TRẢ LỜI RIÊNG). Câu hỏi nhờ dịch hay viết một đoạn bằng ngôn ngữ "
        f"khác thì riêng đoạn đó viết theo yêu cầu, phần còn lại vẫn bằng {name}. "
        + NATIVE_DIRECTIVE[lang]
    )


def language_reminder(setting: str | None, question_lang: str | None, *, custom_style: bool = False) -> str:
    """Dòng dặn ngôn ngữ đặt ngay trước <question> (luôn có: câu hỏi nào cũng nhắc).

    question_lang: ngôn ngữ đoán được của câu hỏi (langdetect.detect), None = không rõ (quá ngắn, ngôn ngữ khác)."""
    lang = fixed(setting)
    if lang:
        name = PROMPT_NAMES[lang]
        return (f"NGÔN NGỮ TRẢ LỜI (bắt buộc, người dùng đã cố định): {name}. Viết TOÀN BỘ câu trả lời và khối "
                f"<followups> bằng {name}, dù câu hỏi, tài liệu hay chỉ dẫn riêng dùng ngôn ngữ nào. "
                f"{NATIVE_DIRECTIVE[lang]}\n")
    others = "chính câu hỏi hoặc CÁCH TRẢ LỜI RIÊNG" if custom_style else "chính câu hỏi"
    if question_lang in LANGS:
        name = PROMPT_NAMES[question_lang]
        return (f"NGÔN NGỮ TRẢ LỜI: {name} (ngôn ngữ của câu hỏi). Viết toàn bộ câu trả lời và khối <followups> "
                f"bằng {name}, kể cả khi tài liệu viết bằng ngôn ngữ khác; chỉ dùng ngôn ngữ khác khi {others} "
                f"yêu cầu rõ. {NATIVE_DIRECTIVE[question_lang]}\n")
    return (f"NGÔN NGỮ TRẢ LỜI: cùng ngôn ngữ với câu hỏi (câu hỏi quá ngắn thì theo ngôn ngữ người dùng đang dùng "
            f"trong cuộc trò chuyện), kể cả khi tài liệu viết bằng ngôn ngữ khác; chỉ dùng ngôn ngữ khác khi {others} "
            "yêu cầu rõ. Khối <followups> cùng ngôn ngữ với câu trả lời.\n")


__all__ = ["NATIVE_DIRECTIVE", "fixed", "language_block", "language_reminder"]
