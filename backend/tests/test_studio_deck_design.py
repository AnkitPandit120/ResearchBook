"""Studio: giao diện Bản trình bày (4 mẫu + Tuỳ chỉnh do AI thiết kế), bố cục slide theo cấu trúc, đổi giao diện sau khi
tạo, độ dài Báo cáo (Ngắn hơn / Mặc định / Dài hơn) và gạch chân / gạch ngang khi xuất .docx."""

from __future__ import annotations

import io
import json
import re
import zipfile
from pathlib import Path

import pytest
from lxml import etree
from test_studio import run
from test_studio_report_pptx import DeckProvider, _make, _note, _slides

from app.main import app
from app.providers.base import StreamEvent, Usage
from app.providers.registry import ModelRegistry, get_registry
from app.studio import deck_design
from app.studio.deck_design import THEMES, contrast, fallback_spec, parse_spec, resolve, theme_from_spec
from app.studio.pptx_export import Item, Slide, build_pptx, parse_deck, slide_layout
from app.studio.prompts import REPORT_WORDS, TASKS, task_instructions

P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"

THEME_JSON = {
    "name": "Rừng thông", "base": "editorial", "background": "#0f2a1d", "surface": "#173826", "title": "#0f2a1d",
    "text": "#e9f1ea", "muted": "#9fb7a6", "accent": "#d4a373", "accent2": "#e9c46a",
    "cover_background": "#0b2016", "cover_background2": "#1d4d35", "cover_title": "#fefae0", "cover_text": "#cfe1d3",
    "title_font": "Georgia", "body_font": "Corbel", "corners": "square",
}

LAYOUT_DECK = """# Một bản trình bày đủ kiểu

## Mở đầu
- Ý một [1]
- **Ý hai**: giải thích [1]
- Ý ba

## Phần một

## Hai phía
### Ưu điểm
Nhanh và rẻ [1]
### Nhược điểm
- Khó bảo trì
- Tốn tài nguyên

## Con số
- **62%** người dùng hài lòng [1]
- **x3** tốc độ so với trước

## Quy trình
1. **Thu thập** — gom dữ liệu [1]
2. **Xử lý** — làm sạch
3. **Báo cáo** — trình bày kết quả

## Phần hai

## Thông điệp
"Đo được thì mới cải thiện được." — Một nhà quản lý [1]

## Kết luận
- Ý cuối [1]
"""


class ThemeProvider(DeckProvider):
    """Như DeckProvider; yêu cầu thiết kế giao diện (có <description>) -> trả JSON trong khối ```json."""

    def __init__(self, reply: str | None = None):
        super().__init__()
        self.reply = reply if reply is not None else "```json\n" + json.dumps(THEME_JSON) + "\n```"

    async def _gen_for(self, prompt, n):
        if "<description>" in prompt:
            yield StreamEvent.token(self.reply)
            yield StreamEvent.make_usage(Usage(input_tokens=300, output_tokens=120))
            return
        async for ev in super()._gen_for(prompt, n):
            yield ev


@pytest.fixture()
def studio(client, tmp_path):
    models = tmp_path / "models.json"
    models.write_text(json.dumps({"models": [
        {"provider": "fake", "model": "full", "label": "Full", "cheap": True, "context_window": 1000000,
         "max_output_tokens": 20000, "reasoning_levels": ["off", "low", "medium", "high"]},
    ]}), encoding="utf-8")
    provider = ThemeProvider()
    app.dependency_overrides[get_registry] = lambda: ModelRegistry({"fake": provider}, models)
    yield provider
    app.dependency_overrides.pop(get_registry, None)


@pytest.fixture()
def nb(client):
    from conftest import wait_for_source

    nid = client.post("/api/notebooks", json={"title": "Giao diện"}).json()["id"]
    sid = client.post(f"/api/notebooks/{nid}/sources/text", json={
        "title": "Tài liệu", "text": "Năm 938 Ngô Quyền thắng ở Bạch Đằng. Năm 1010 Lý Thái Tổ dời đô về Thăng Long."
    }).json()["id"]
    wait_for_source(client, sid)
    yield nid, sid
    client.delete(f"/api/notebooks/{nid}")


# ------------------------------------------------------------------ theme

def test_presets_are_readable_and_use_vietnamese_safe_fonts():
    assert set(THEMES) == set(deck_design.PRESETS)
    for th in THEMES.values():
        assert contrast(th.title, th.bg) >= 4.5 and contrast(th.text, th.bg) >= 4.5, th.id
        assert contrast(th.text, th.surface) >= 4.5 and contrast(th.accent, th.bg) >= 3, th.id
        assert contrast(th.cover_title, th.cover_bg) >= 4.5, th.id
        if th.cover_bg2:
            assert contrast(th.cover_title, th.cover_bg2) >= 4.5, th.id
        assert th.title_font in deck_design.SAFE_FONTS and th.body_font in deck_design.SAFE_FONTS
    assert resolve(None).id == resolve({"id": "lạ"}).id == resolve("clean").id == "clean"
    assert resolve({"id": "midnight"}) is THEMES["midnight"]


def test_custom_spec_is_normalised():
    th = theme_from_spec(THEME_JSON, "rừng thông")
    # Chữ tiêu đề trùng màu nền -> được pha cho đủ tương phản; phông thiếu dấu tiếng Việt (Georgia) -> phông của mẫu.
    assert th.id == "custom" and th.base == "editorial" and th.bg == "0F2A1D"
    assert contrast(th.title, th.bg) >= 4.5 and contrast(th.title, th.surface) >= 4.5
    assert th.title_font == THEMES["editorial"].title_font and th.body_font == "Corbel"
    assert th.rounded is False and th.cover_bg2 == "1D4D35" and th.name == "Rừng thông"
    junk = theme_from_spec({"base": "???", "background": "red", "accent": "#12", "title_font": "Comic Sans MS"})
    assert junk.base == "clean" and junk.bg == THEMES["clean"].bg and junk.accent == THEMES["clean"].accent
    assert parse_spec("Đây:\n```json\n{\"base\": \"vivid\"}\n```") == {"base": "vivid"}
    assert parse_spec("không có json") is None and parse_spec("{hỏng") is None
    assert fallback_spec("tông tối, sang trọng")["base"] == "midnight"
    assert fallback_spec("phong cách tạp chí cổ điển")["base"] == "editorial"
    assert fallback_spec("trẻ trung, năng động")["base"] == "vivid"
    assert fallback_spec("bất kỳ")["base"] == "clean"


def test_frontend_presets_match_backend():
    """Bản xem trước ở giao diện (frontend/src/components/studio/deckTheme.ts) dùng đúng màu / phông của tệp .pptx."""
    ts = (Path(__file__).resolve().parents[2] / "frontend" / "src" / "components" / "studio" / "deckTheme.ts"
          ).read_text(encoding="utf-8")
    presets = ts.split("export const DECK_PRESETS", 1)[1]
    for tid, th in THEMES.items():
        block = re.search(rf"\n  {tid}: \{{(.*?)\n  \}},", presets, re.S).group(1)
        for key, value in th.as_dict().items():
            if key == "name":
                continue
            expected = str(value).lower() if isinstance(value, bool) else json.dumps(value)
            assert f"{key}: {expected}" in block, (tid, key)


# ------------------------------------------------------------------ bố cục

def test_slide_layout_follows_structure():
    deck = parse_deck(LAYOUT_DECK, {1}, "T")
    kinds = [slide_layout(s) for s in deck.slides]
    assert kinds == ["bullets", "section", "cards", "stats", "steps", "section", "statement", "bullets"]
    # Không đủ điều kiện -> quay về gạch đầu dòng.
    assert slide_layout(Slide("x", [Item("**Không có số** chữ")] * 2)) == "bullets"           # con số phải có chữ số
    assert slide_layout(Slide("x", [Item("a", bullet=False, bold=True), Item("b")])) == "bullets"  # một thẻ
    assert slide_layout(Slide("x", [Item("a", marker="1."), Item("b", marker="2.")])) == "bullets"  # < 3 bước
    assert slide_layout(Slide("x", [Item("Một câu", bullet=False)])) == "statement"


@pytest.mark.parametrize("theme", ["clean", "midnight", "editorial", "vivid", "custom"])
def test_every_theme_builds_a_valid_deck(theme):
    choice = {"id": "custom", "prompt": "rừng", "spec": THEME_JSON} if theme == "custom" else {"id": theme}
    note = {"title": "Deck · 01-01 10h00", "kind": "presentation", "content": LAYOUT_DECK,
            "citations": [{"n": 1, "source_title": "Tài liệu", "page_label": "3", "source_id": "s1"}],
            "meta": {"lang": "vi", "deck_theme": choice}, "created_at": "2026-01-01T12:00:00Z",
            "updated_at": "2026-01-01T12:00:00Z"}
    z = zipfile.ZipFile(io.BytesIO(build_pptx(note, "Sổ")))
    for n in z.namelist():
        etree.fromstring(z.read(n))
    slides = _slides(z)
    assert len(slides) == 1 + 8 + 1                       # bìa + 8 trang + nguồn
    layouts = [re.search(r"slideLayout(\d)", z.read(f"ppt/slides/_rels/{s.rsplit('/', 1)[1]}.rels").decode())
               .group(1) for s in slides]
    assert layouts == ["1", "2", "4", "5", "5", "5", "4", "5", "3", "2"]
    xml = [z.read(s).decode("utf-8") for s in slides]
    assert "Card Title" in xml[3] and "Ưu điểm" in xml[3] and "Khó bảo trì" in xml[3]
    assert "Stat Figure" in xml[4] and ">62%<" in xml[4] and "người dùng hài lòng" in xml[4]
    assert "Step Dot" in xml[5] and "Thu thập" in xml[5]
    assert "Quote Mark" in xml[7] and "Đo được thì mới cải thiện được." in xml[7]
    assert ">01<" in xml[2] and ">02<" in xml[6]          # số thứ tự phần
    # Có hai phần -> tên phần ghi phía trên tiêu đề các trang sau đó (chữ in hoa, trừ kiểu tạp chí).
    label = "Phần hai" if resolve(choice).base == "editorial" else "PHẦN HAI"
    assert label in xml[8] and "PHẦN" not in xml[1].upper().replace("PHẦN MỘT", "")
    th = resolve(choice)
    theme_xml = z.read("ppt/theme/theme1.xml").decode("utf-8")
    assert f'<a:latin typeface="{th.title_font}"/>' in theme_xml and th.accent in theme_xml
    master = z.read("ppt/slideMasters/slideMaster1.xml").decode("utf-8")
    assert ('bg1="dk1"' in master) == (theme in ("midnight", "custom"))   # nền tối: đảo bản đồ màu
    assert "<Slides>10</Slides>" in z.read("docProps/app.xml").decode()


def test_single_section_has_no_label_and_build_accepts_theme_argument():
    content = "# T\n\n## A\n- x\n\n## Phần duy nhất\n\n## B\n- y\n- z\n"
    note = {"title": "T", "kind": "presentation", "content": content, "meta": {"lang": "vi"}}
    z = zipfile.ZipFile(io.BytesIO(build_pptx(note, None, "vi", "vivid")))
    assert "PHẦN DUY NHẤT" not in z.read(_slides(z)[3]).decode("utf-8")
    assert THEMES["vivid"].accent in z.read("ppt/theme/theme1.xml").decode()


# ------------------------------------------------------------------ chạy Studio + đổi giao diện

def test_presentation_with_preset_and_custom_theme(client, studio, nb):
    nid, _ = nb
    note = _make(client, nid, "presentation", topic="Hai mốc", count=5, theme="midnight")
    assert note["meta"]["deck_theme"] == {"id": "midnight"}
    assert not any("<description>" in c["messages"][-1].content for c in studio.calls)
    assert _make(client, nid, "presentation", topic="Hai mốc", count=5)["meta"]["deck_theme"] == {"id": "clean"}
    r, _ = run(client, nid, "presentation", topic="x", theme="custom", theme_prompt="   ")
    assert r.status_code == 422 and "giao diện" in r.json()["detail"]
    assert run(client, nid, "presentation", topic="x", theme="neon")[0].status_code == 422

    studio.calls.clear()
    r, ev = run(client, nid, "presentation", topic="Hai mốc", count=5, theme="custom",
                theme_prompt="Rừng thông xanh đậm, sang trọng, cho hội đồng khoa học")
    assert r.status_code == 200 and ev[-1][0] == "done"
    assert [e["stage"] for k, e in ev if k == "progress"][0] == "design"
    design, write = studio.calls[0], studio.calls[-1]
    assert "<description>" in design["messages"][-1].content and design["max_output_tokens"] == 1500
    assert "presentation designer" in design["system"]
    assert "<style>\nRừng thông xanh đậm, sang trọng, cho hội đồng khoa học\n</style>" in write["messages"][-1].content
    theme = _note(client, ev)["meta"]["deck_theme"]
    assert theme["id"] == "custom" and theme["prompt"].startswith("Rừng thông") and "fallback" not in theme
    assert theme["spec"]["base"] == "editorial" and theme["spec"]["body_font"] == "Corbel"
    assert theme["spec"]["title_font"] in deck_design.SAFE_FONTS        # Georgia (thiếu dấu) đã bị thay
    usage = dict(ev)["usage"]
    assert usage["calls"] == 2 and usage["input_tokens"] == 400


def test_custom_theme_falls_back_when_ai_returns_junk(client, studio, nb):
    nid, _ = nb
    studio.reply = "Xin lỗi, tôi không thể."
    note = _make(client, nid, "presentation", topic="x", count=5, theme="custom", theme_prompt="tông tối huyền bí")
    theme = note["meta"]["deck_theme"]
    assert theme["fallback"] is True and theme["spec"]["base"] == "midnight"
    r = client.get(f"/api/notes/{note['id']}/export.pptx")
    assert r.status_code == 200 and THEMES["midnight"].bg in zipfile.ZipFile(io.BytesIO(r.content)).read(
        "ppt/theme/theme1.xml").decode()


def test_change_theme_of_existing_presentation(client, studio, nb):
    nid, _ = nb
    note = _make(client, nid, "presentation", topic="Hai mốc", count=5)
    url = f"/api/notes/{note['id']}/deck-theme"
    r = client.put(url, json={"theme": "editorial"})
    assert r.status_code == 200 and r.json()["meta"]["deck_theme"] == {"id": "editorial"}
    assert r.json()["meta"]["topic"] == "Hai mốc"                   # meta khác giữ nguyên
    pptx = client.get(f"/api/notes/{note['id']}/export.pptx").content
    assert '<a:latin typeface="Constantia"/>' in zipfile.ZipFile(io.BytesIO(pptx)).read("ppt/theme/theme1.xml").decode()

    studio.calls.clear()
    r = client.put(url, json={"theme": "custom", "prompt": "rừng thông"})
    assert r.status_code == 200 and r.json()["meta"]["deck_theme"]["spec"]["base"] == "editorial"
    assert len(studio.calls) == 1 and "<description>" in studio.calls[0]["messages"][-1].content
    assert client.put(url, json={"theme": "custom", "prompt": "  rừng   thông "}).status_code == 200
    assert len(studio.calls) == 1                                  # cùng mô tả: dùng lại thiết kế, không gọi AI
    assert client.put(url, json={"theme": "custom", "prompt": ""}).status_code == 422
    assert client.put(url, json={"theme": "lạ"}).status_code == 422
    other = client.post(f"/api/notebooks/{nid}/notes", json={"content": "Ghi chú"}).json()
    assert client.put(f"/api/notes/{other['id']}/deck-theme", json={"theme": "clean"}).status_code == 400
    themes = client.get("/api/studio/deck-themes").json()
    assert themes["default"] == "clean" and [t["id"] for t in themes["presets"]] == list(deck_design.PRESETS)
    assert themes["presets"][1]["bg"] == THEMES["midnight"].bg and "title_font" in themes["presets"][0]


# ------------------------------------------------------------------ độ dài báo cáo

def test_report_length_prompt_and_tokens(client, studio, nb):
    for length, marker in (("short", "NGẮN GỌN"), ("long", "DÀI và CHI TIẾT")):
        text = task_instructions(TASKS["report"], topic="x", lang="vi", length=length)
        lo, hi = REPORT_WORDS[length]
        assert marker in text and f"{lo:,}-{hi:,} từ".replace(",", ".") in text
    zh = task_instructions(TASKS["report"], topic="x", lang="zh", length="short")
    assert "800-1.440 chữ Hán" in zh
    default = task_instructions(TASKS["report"], topic="x", lang="vi")
    assert default == task_instructions(TASKS["report"], topic="x", lang="vi", length="default")
    assert "3-7 phần" in default and "2-4 phần" in task_instructions(TASKS["report"], topic="x", length="short")

    nid, _ = nb
    note = _make(client, nid, "report", topic="Hai mốc", length="long")
    assert note["meta"]["length"] == "long" and "DÀI và CHI TIẾT" in studio.calls[-1]["messages"][-1].content
    assert studio.calls[-1]["max_output_tokens"] == 20000          # 24.000 nhưng model chỉ cho 20.000
    note = _make(client, nid, "report", topic="Hai mốc", length="short")
    assert note["meta"]["length"] == "short" and studio.calls[-1]["max_output_tokens"] == 16000
    assert run(client, nid, "report", topic="x", length="huge")[0].status_code == 422
    _make(client, nid, "summary", length="long")                    # tác vụ khác: bỏ qua độ dài
    assert "ĐỘ DÀI" not in studio.calls[-1]["messages"][-1].content


# ------------------------------------------------------------------ gạch chân / gạch ngang khi xuất

def test_underline_and_strike_survive_docx_and_md(client, nb):
    nid, _ = nb
    content = "Chữ **đậm**, *nghiêng*, <u>gạch chân</u> và ~~gạch ngang~~ [link](https://example.com)."
    note = client.post(f"/api/notebooks/{nid}/notes", json={"content": content}).json()
    docx = client.get(f"/api/notes/{note['id']}/export.docx").content
    body = zipfile.ZipFile(io.BytesIO(docx)).read("word/document.xml").decode("utf-8")
    assert re.search(r'<w:u w:val="single"/>.*?<w:t[^>]*>gạch chân</w:t>', body, re.S)
    assert re.search(r"<w:strike/>.*?<w:t[^>]*>gạch ngang</w:t>", body, re.S)
    assert "&lt;u&gt;" not in body and "~~" not in body
    md = client.get(f"/api/notes/{note['id']}/export.md").text
    assert "<u>gạch chân</u> và ~~gạch ngang~~" in md
    txt = client.get(f"/api/notes/{note['id']}/export.txt").text
    assert "gạch chân và gạch ngang" in txt and "<u>" not in txt
    # Tiêu đề tự động bỏ thẻ định dạng.
    titled = client.post(f"/api/notebooks/{nid}/notes", json={"content": "<u>Tiêu đề gạch chân</u>\nNội dung"}).json()
    assert titled["title"] == "Tiêu đề gạch chân"
