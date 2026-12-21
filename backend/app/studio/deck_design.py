"""Giao diện (theme) của Bản trình bày: 4 mẫu có sẵn + "Tuỳ chỉnh" (AI thiết kế màu / phông theo mô tả của người dùng).

Dùng chung cho tệp .pptx (studio/pptx_export.py) và bản xem trước trong giao diện (API trả theme đã chuẩn hoá về dạng
dict qua Theme.as_dict(); frontend/src/components/studio/deckTheme.ts vẽ đúng các màu này).

Ghi chú bản trình bày lưu lựa chọn trong meta["deck_theme"]:
    {"id": "clean" | "midnight" | "editorial" | "vivid"}
    {"id": "custom", "prompt": "<mô tả của người dùng>", "spec": {...màu, phông AI chọn...}}
Không có / lạ -> "clean". Tuỳ chỉnh mà chưa có spec (AI lỗi) -> dùng spec dự phòng theo mẫu gần nhất.

Mọi phông đều có sẵn trên Windows / Office và hiển thị ĐỦ dấu tiếng Việt (đã đo trên bộ phông của Windows 11: Georgia,
Trebuchet MS, Century Gothic, Garamond, Bahnschrift... thiếu ơ / ư / ỷ nên không dùng). Chữ Hán dùng phông "ea" riêng.
Màu do AI chọn được chỉnh lại cho đủ tương phản (chữ >= 4.5:1, màu nhấn >= 3:1 so với nền).
"""

from __future__ import annotations

# i18n-ignore-file: tên phông, mã màu và prompt gửi cho AI - không phải chữ giao diện (tên theme dịch ở frontend).

import json
import re
from dataclasses import asdict, dataclass, replace

PRESETS = ("clean", "midnight", "editorial", "vivid")
DEFAULT_THEME = "clean"
CUSTOM = "custom"
PROMPT_MAX_CHARS = 600

# Phông an toàn cho tiếng Việt (Windows 10/11 + Office cho Mac có bộ ClearType Calibri / Cambria / Candara / Constantia
# / Corbel). Tiêu đề và chữ thường chọn trong danh sách này.
SAFE_FONTS = (
    "Segoe UI", "Segoe UI Semibold", "Segoe UI Light", "Segoe UI Black", "Calibri", "Calibri Light", "Arial",
    "Cambria", "Constantia", "Candara", "Corbel", "Palatino Linotype", "Times New Roman", "Verdana", "Tahoma",
    "Sitka Text",
)
SERIF_FONTS = {"Cambria", "Constantia", "Palatino Linotype", "Times New Roman", "Sitka Text"}


@dataclass(frozen=True)
class Theme:
    id: str                 # clean | midnight | editorial | vivid | custom
    base: str               # kiểu trang trí (một trong PRESETS): bố cục bìa, thanh nhấn, đường kẻ
    bg: str                 # nền trang nội dung
    surface: str            # nền thẻ / cột
    title: str              # chữ tiêu đề
    text: str               # chữ nội dung
    muted: str              # chữ phụ (chân trang, nhãn)
    line: str               # đường kẻ mảnh, viền thẻ
    accent: str             # màu nhấn chính
    accent2: str            # màu nhấn phụ (dải màu, số thứ tự)
    on_accent: str          # chữ trên nền màu nhấn
    cover_bg: str           # nền trang bìa / trang chuyển phần
    cover_bg2: str | None   # cuối dải màu của nền bìa (None = một màu)
    cover_title: str
    cover_text: str
    title_font: str
    body_font: str
    title_bold: bool = True
    rounded: bool = True
    name: str = ""

    def as_dict(self) -> dict:
        return asdict(self)


THEMES: dict[str, Theme] = {
    # Trắng tinh gọn, chữ xanh than, nhấn xanh dương; bìa trắng với khối màu bên phải.
    "clean": Theme(
        id="clean", base="clean", bg="FFFFFF", surface="F4F6FA", title="0F172A", text="334155", muted="64748B",
        line="E2E8F0", accent="2563EB", accent2="0EA5E9", on_accent="FFFFFF", cover_bg="FFFFFF", cover_bg2=None,
        cover_title="0F172A", cover_text="475569", title_font="Segoe UI Semibold", body_font="Segoe UI",
        title_bold=False, rounded=True),
    # Nền xanh than đậm, chữ sáng, nhấn xanh ngọc; bìa dải màu tối có quầng sáng.
    "midnight": Theme(
        id="midnight", base="midnight", bg="0B1220", surface="131C2E", title="F8FAFC", text="CBD5E1", muted="8291A8",
        line="24314B", accent="22D3EE", accent2="818CF8", on_accent="0B1220", cover_bg="070C18", cover_bg2="13234A",
        cover_title="FFFFFF", cover_text="A5B4CC", title_font="Segoe UI Semibold", body_font="Segoe UI",
        title_bold=False, rounded=True),
    # Giấy kem, tiêu đề chữ có chân, nhấn đất nung; đường kẻ mảnh kiểu tạp chí.
    "editorial": Theme(
        id="editorial", base="editorial", bg="F6F1E7", surface="EFE7D8", title="1C1917", text="3F3A36",
        muted="7D7268", line="D6C9B4", accent="B4532A", accent2="1F4E5F", on_accent="FFFFFF", cover_bg="F6F1E7",
        cover_bg2=None, cover_title="1C1917", cover_text="5C534B", title_font="Constantia", body_font="Segoe UI",
        title_bold=True, rounded=False),
    # Bìa dải tím - hồng, nội dung nền trắng, nhấn tím; chữ tiêu đề đậm.
    "vivid": Theme(
        id="vivid", base="vivid", bg="FFFFFF", surface="F5F3FF", title="1E1B4B", text="3F3D56", muted="6B6987",
        line="E9E5F5", accent="7C3AED", accent2="DB2777", on_accent="FFFFFF", cover_bg="6D28D9", cover_bg2="DB2777",
        cover_title="FFFFFF", cover_text="F5E8FF", title_font="Segoe UI Black", body_font="Segoe UI",
        title_bold=False, rounded=True),
}


# ------------------------------------------------------------------ màu & tương phản

_HEX = re.compile(r"^#?([0-9a-fA-F]{6})$")


def hex6(value, fallback: str) -> str:
    m = _HEX.match(str(value or "").strip())
    return m.group(1).upper() if m else fallback


def _rgb(c: str) -> tuple[float, float, float]:
    return int(c[0:2], 16) / 255, int(c[2:4], 16) / 255, int(c[4:6], 16) / 255


def luminance(c: str) -> float:
    def ch(v: float) -> float:
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = _rgb(c)
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast(a: str, b: str) -> float:
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def mix(a: str, b: str, t: float) -> str:
    """Pha màu a với b theo tỉ lệ t (0 = a, 1 = b)."""
    ra, ga, ba = _rgb(a)
    rb, gb, bb = _rgb(b)
    return "".join(f"{round((x + (y - x) * t) * 255):02X}" for x, y in ((ra, rb), (ga, gb), (ba, bb)))


def readable(fg: str, bgs: list[str], ratio: float) -> str:
    """fg đủ tương phản với MỌI nền trong bgs; không đủ thì pha dần về đen / trắng (giữ sắc màu càng nhiều càng tốt)."""
    if all(contrast(fg, b) >= ratio for b in bgs):
        return fg
    light_bg = sum(luminance(b) for b in bgs) / len(bgs) > 0.35
    target = "000000" if light_bg else "FFFFFF"
    for step in range(1, 11):
        c = mix(fg, target, step / 10)
        if all(contrast(c, b) >= ratio for b in bgs):
            return c
    return target


def on_color(bg: str) -> str:
    return "FFFFFF" if contrast("FFFFFF", bg) >= contrast("111111", bg) else "111111"


# ------------------------------------------------------------------ theme tuỳ chỉnh

def theme_from_spec(spec: dict | None, prompt: str = "") -> Theme:
    """Spec AI trả về (hoặc đã lưu) -> Theme hợp lệ: màu sai định dạng lấy theo mẫu gốc, phông ngoài danh sách an toàn
    bị thay, chữ / màu nhấn được chỉnh cho đủ tương phản."""
    spec = spec if isinstance(spec, dict) else {}
    base_id = spec.get("base") if spec.get("base") in PRESETS else DEFAULT_THEME
    b = THEMES[base_id]
    bg = hex6(spec.get("background"), b.bg)
    surface = hex6(spec.get("surface"), b.surface if bg == b.bg else mix(bg, "808080", 0.08))
    cover_bg = hex6(spec.get("cover_background"), b.cover_bg)
    cover_bg2 = spec.get("cover_background2")
    cover_bg2 = hex6(cover_bg2, "") or None if cover_bg2 else None
    covers = [cover_bg] + ([cover_bg2] if cover_bg2 else [])
    title = readable(hex6(spec.get("title"), b.title), [bg, surface], 4.5)
    text = readable(hex6(spec.get("text"), b.text), [bg, surface], 4.5)
    muted = readable(hex6(spec.get("muted"), b.muted), [bg], 3.0)
    accent = readable(hex6(spec.get("accent"), b.accent), [bg], 3.0)
    accent2 = readable(hex6(spec.get("accent2"), b.accent2), [bg], 3.0)
    line = hex6(spec.get("line"), mix(bg, text, 0.16))
    cover_title = readable(hex6(spec.get("cover_title"), on_color(cover_bg)), covers, 4.5)
    cover_text = readable(hex6(spec.get("cover_text"), mix(cover_title, cover_bg, 0.3)), covers, 3.0)

    def font(key: str, fallback: str) -> str:
        want = str(spec.get(key) or "").strip().lower()
        return next((f for f in SAFE_FONTS if f.lower() == want), fallback)

    title_font = font("title_font", b.title_font)
    corners = str(spec.get("corners") or "").lower()
    name = " ".join(str(spec.get("name") or "").split())[:40]
    return replace(
        b, id=CUSTOM, base=base_id, bg=bg, surface=surface, title=title, text=text, muted=muted, line=line,
        accent=accent, accent2=accent2, on_accent=on_color(accent), cover_bg=cover_bg, cover_bg2=cover_bg2,
        cover_title=cover_title, cover_text=cover_text, title_font=title_font, body_font=font("body_font", b.body_font),
        title_bold=title_font not in ("Segoe UI Semibold", "Segoe UI Black", "Segoe UI Light", "Calibri Light"),
        rounded=b.rounded if corners not in ("rounded", "square") else corners == "rounded",
        name=name or prompt[:40])


def resolve(choice: dict | str | None) -> Theme:
    """meta["deck_theme"] (hoặc mã mẫu) -> Theme để vẽ."""
    if isinstance(choice, str):
        choice = {"id": choice}
    if not isinstance(choice, dict):
        return THEMES[DEFAULT_THEME]
    tid = choice.get("id")
    if tid == CUSTOM:
        return theme_from_spec(choice.get("spec"), str(choice.get("prompt") or ""))
    return THEMES.get(str(tid), THEMES[DEFAULT_THEME])


def clean_prompt(text: str | None) -> str:
    return " ".join((text or "").split())[:PROMPT_MAX_CHARS]


# ------------------------------------------------------------------ AI thiết kế theme tuỳ chỉnh

THEME_SYSTEM = (
    "You are a senior presentation designer. You turn a short description into a cohesive, modern, professional "
    "slide theme (2024+ design: generous whitespace, restrained palette, one strong accent). Reply with ONE JSON "
    "object only, no prose, no code fence."
)


def theme_prompt(description: str) -> str:
    fonts = ", ".join(SAFE_FONTS)
    return (
        "Design a PowerPoint theme that follows this description as closely as possible (colours, mood, audience, "
        "brand). The description may be in any language.\n"
        f"<description>\n{clean_prompt(description).replace('<', '&lt;')}\n</description>\n\n"
        "Return JSON with exactly these keys:\n"
        "{\n"
        '  "name": "short theme name (max 4 words)",\n'
        '  "base": "clean | midnight | editorial | vivid",\n'
        '  "background": "#RRGGBB", "surface": "#RRGGBB", "title": "#RRGGBB", "text": "#RRGGBB",\n'
        '  "muted": "#RRGGBB", "line": "#RRGGBB", "accent": "#RRGGBB", "accent2": "#RRGGBB",\n'
        '  "cover_background": "#RRGGBB", "cover_background2": "#RRGGBB or null", "cover_title": "#RRGGBB",\n'
        '  "cover_text": "#RRGGBB", "title_font": "...", "body_font": "...", "corners": "rounded | square"\n'
        "}\n"
        "Rules:\n"
        "- base = decoration style: clean (light, minimal, colour block on the cover), midnight (dark, glowing "
        "accents), editorial (paper tones, thin rules, magazine feel), vivid (bold gradient cover, punchy).\n"
        "- background/surface are the content-slide background and card fill (surface a subtle shift of background). "
        "title/text must be highly readable on both. accent is the main highlight; accent2 a harmonious second colour.\n"
        "- cover_background(2) is the cover and section-divider background; set cover_background2 for a two-colour "
        "gradient or null for a flat cover.\n"
        f"- title_font and body_font must be chosen from: {fonts}. Serif titles (Constantia, Cambria, Palatino "
        "Linotype, Sitka Text) suit formal / literary / academic looks; Segoe UI Black suits bold, energetic looks.\n"
        "- If the description names colours, use them; if it names an audience or mood, reflect it."
    )


_JSON = re.compile(r"\{.*\}", re.S)


def parse_spec(text: str) -> dict | None:
    """Lấy object JSON đầu tiên trong câu trả lời của AI (bỏ khối ``` nếu có). Không đọc được -> None."""
    m = _JSON.search(text or "")
    if not m:
        return None
    try:
        data = json.loads(m.group(0))
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def fallback_spec(description: str) -> dict:
    """Spec dự phòng khi AI không trả được JSON: chọn mẫu theo vài từ khoá sáng / tối / trang trọng / rực rỡ."""
    low = clean_prompt(description).lower()
    base = DEFAULT_THEME
    if any(w in low for w in ("dark", "tối", "đêm", "night", "đen", "sombre", "nuit", "dunkel", "暗", "oscuro")):
        base = "midnight"
    elif any(w in low for w in ("serif", "cổ điển", "tạp chí", "magazine", "academic", "học thuật", "vintage",
                                "giấy", "paper", "classique", "klassisch", "clásico")):
        base = "editorial"
    elif any(w in low for w in ("vivid", "rực", "gradient", "trẻ", "năng động", "vui", "fun", "playful",
                                "energetic", "coloré", "bunt", "colorido")):
        base = "vivid"
    return {"base": base}


__all__ = ["CUSTOM", "DEFAULT_THEME", "PRESETS", "SAFE_FONTS", "SERIF_FONTS", "THEMES", "THEME_SYSTEM", "Theme",
           "clean_prompt", "contrast", "fallback_spec", "hex6", "mix", "on_color", "parse_spec", "readable",
           "resolve", "theme_from_spec", "theme_prompt"]
