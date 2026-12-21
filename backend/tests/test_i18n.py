"""Đa ngôn ngữ phía máy chủ: tr(), chọn ngôn ngữ theo header X-RB-Lang, và tính hợp lệ của các tệp bản dịch."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from app import i18n

ROOT = Path(__file__).resolve().parents[2]
VAR = re.compile(r"\{([A-Za-z0-9_]+)\}")
TAG = re.compile(r"<(/?)([A-Za-z0-9]+)\s*/?>")


@pytest.fixture
def fake_catalog(monkeypatch):
    data = {
        "en": {
            "Xin chào": "Hello",
            "{n} nguồn": {"one": "{n} source", "other": "{n} sources"},
            "Mở {name}": "Open {name}",
        },
        "fr": {"{n} nguồn": {"one": "{n} source", "other": "{n} sources"}},
        "de": {"{n} nguồn": {"one": "{n} Quelle", "other": "{n} Quellen"}},
    }
    monkeypatch.setattr(i18n, "_catalog", lambda lang: data.get(lang, {}))
    return data


def test_default_is_vietnamese_source_text(fake_catalog):
    assert i18n.current() == "vi"
    assert i18n.tr("Xin chào") == "Xin chào"
    assert i18n.tr("{n} nguồn", n=3) == "3 nguồn"


def test_translate_fill_and_plural(fake_catalog):
    with i18n.use("en"):
        assert i18n.tr("Xin chào") == "Hello"
        assert i18n.tr("Mở {name}", name="Cài đặt") == "Open Cài đặt"
        assert i18n.tr("{n} nguồn", n=1) == "1 source"
        assert i18n.tr("{n} nguồn", n=2) == "2 sources"
        assert i18n.tr("Chưa dịch {x}", x=5) == "Chưa dịch 5"  # thiếu bản dịch: giữ tiếng Việt
    with i18n.use("fr"):
        assert i18n.tr("{n} nguồn", n=0) == "0 source"  # tiếng Pháp: 0 cũng là số ít
    with i18n.use("de"):
        assert i18n.tr("{n} nguồn", n=1) == "1 Quelle"  # tiếng Đức: số ít / số nhiều như tiếng Anh
        assert i18n.tr("{n} nguồn", n=0) == "0 Quellen"
        assert i18n.fmt_num(1234567) == "1.234.567"
    assert i18n.current() == "vi"  # ra khỏi khối use() là trả lại ngôn ngữ cũ


def test_unknown_placeholders_and_codes_are_safe(fake_catalog):
    assert i18n.tr("Giữ {nguyen} {x}", x=None) == "Giữ {nguyen} {x}"
    assert i18n.normalize("FR-fr") == "fr"
    assert i18n.normalize("de-AT") == "de"
    assert i18n.normalize("it") == "vi"
    assert i18n.normalize(None) == "vi"


def test_header_selects_language(client, fake_catalog, monkeypatch):
    from app.routers import notebooks  # noqa: F401 - bảo đảm router đã nạp

    vi_detail = client.get("/api/notebooks/khong-ton-tai").json()["detail"]
    fake_catalog["en"][vi_detail] = "This notebook doesn't exist."
    r = client.get("/api/notebooks/khong-ton-tai", headers={"X-RB-Lang": "en"})
    assert r.status_code == 404
    assert r.json()["detail"] == "This notebook doesn't exist."
    # Tham số ?lang= (link tải file không gửi được header) cũng được.
    r = client.get("/api/notebooks/khong-ton-tai?lang=en")
    assert r.json()["detail"] == "This notebook doesn't exist."
    # Không gửi gì: tiếng Việt.
    assert client.get("/api/notebooks/khong-ton-tai").json()["detail"] == vi_detail


def _forms(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    assert isinstance(value, dict) and "other" in value, value
    return list(value.values())


@pytest.mark.parametrize("side", ["backend/app/locales", "frontend/src/i18n/locales"])
@pytest.mark.parametrize("lang", ["en", "fr", "zh", "es", "de"])
def test_catalog_files_are_valid(side, lang):
    """Bản dịch giữ đúng {biến} và <thẻ> của câu gốc, không có ô rỗng."""
    data = json.loads((ROOT / side / f"{lang}.json").read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    for key, value in data.items():
        for form in _forms(value):
            assert form.strip(), key
            assert set(VAR.findall(form)) == set(VAR.findall(key)), (key, form)
            assert {m[2] for m in TAG.finditer(form)} == {m[2] for m in TAG.finditer(key)}, (key, form)
