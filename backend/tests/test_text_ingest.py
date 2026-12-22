import pytest

from app.ingest.base import IngestError
from app.ingest.text import decode_bytes, extract_text_bytes


def test_recovers_one_damaged_byte_in_utf8():
    prefix = "Chương một: Tài liệu nghiên cứu"
    suffix = "Nguồn tiếng Việt vẫn đọc được."
    data = prefix.encode() + b"\xff" + suffix.encode()

    assert extract_text_bytes(data).text == prefix + "\ufffd" + suffix


def test_legacy_encoding_still_uses_detection():
    text = "日本語の研究資料を読み込みます。これは文字コードの検出を確認するための文章です。" * 8
    assert decode_bytes(text.encode("cp932")) == text


def test_damaged_utf8_does_not_hide_binary_data():
    data = "Chương một: Tài liệu nghiên cứu".encode() + b"\xff\x00"
    with pytest.raises(IngestError):
        decode_bytes(data)
