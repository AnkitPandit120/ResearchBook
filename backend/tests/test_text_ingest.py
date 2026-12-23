import pytest

from app.ingest.base import IngestError
from app.ingest.text import decode_bytes, extract_text_bytes


def test_recovers_one_damaged_byte_in_utf8():
    prefix = "Chương một: Tài liệu nghiên cứu"
    suffix = "Nguồn tiếng Việt vẫn đọc được."
    data = prefix.encode() + b"\xff" + suffix.encode()

    assert extract_text_bytes(data).text == prefix + "\ufffd" + suffix


@pytest.mark.parametrize("byte_index", [0, 1, 2])
def test_recovers_when_an_accented_character_is_damaged(byte_index):
    prefix = "Chương một: Tài liệu nghiên cứu. Thông tin trong ví dụ này vẫn đầy đủ: "
    suffix = " Nguồn tiếng Việt vẫn đọc được sau vị trí lỗi."
    damaged = bytearray("ế".encode())
    damaged[byte_index] = 0xff
    data = prefix.encode() + damaged + suffix.encode()

    assert extract_text_bytes(data).text == prefix + damaged.decode("utf-8", errors="replace") + suffix


def test_recovers_a_file_cut_in_the_middle_of_a_character():
    prefix = "Chương một: Tài liệu nghiên cứu. Thông tin trong ví dụ này vẫn đầy đủ: "
    data = prefix.encode() + "ế".encode()[:2]

    assert extract_text_bytes(data).text == prefix + "\ufffd"


def test_legacy_encoding_still_uses_detection():
    text = "日本語の研究資料を読み込みます。これは文字コードの検出を確認するための文章です。" * 8
    assert decode_bytes(text.encode("cp932")) == text


def test_damaged_utf8_does_not_hide_binary_data():
    data = "Chương một: Tài liệu nghiên cứu".encode() + b"\xff\x00"
    with pytest.raises(IngestError):
        decode_bytes(data)
