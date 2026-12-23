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


@pytest.mark.parametrize("encoding,line", [
    ("gb18030", "这是一个用于检查编码的中文注释，请不要修改这里的内容。系统会自动保存用户的设置并重新启动服务。"),
    ("big5", "這是一個用於檢查編碼的中文註解，請不要修改這裡的內容。系統會自動儲存使用者的設定並重新啟動服務。"),
    ("euc_kr", "이 함수는 설정 파일을 읽고 현재 값을 반환합니다. 값이 없으면 기본값을 사용합니다. 서버는 변경 후 다시 시작됩니다."),
    ("cp932", "この関数は設定ファイルを読み込み、現在の値を返します。値がない場合は既定値を使用します。"),
])
def test_mostly_english_file_in_a_legacy_encoding_is_not_taken_as_damaged_utf8(encoding, line):
    english = "This function reads the configuration file and returns the current value. " * 60
    text = line + "\n" + english

    assert decode_bytes(text.encode(encoding)) == text


def test_damaged_utf8_does_not_hide_binary_data():
    data = "Chương một: Tài liệu nghiên cứu".encode() + b"\xff\x00"
    with pytest.raises(IngestError):
        decode_bytes(data)
