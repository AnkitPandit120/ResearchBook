"""Tạo lại các file PDF mẫu trong tests/fixtures (cần fpdf2 + font Arial của Windows).

    .venv\\Scripts\\python tests\\make_fixtures.py

Các file kết quả đã được lưu sẵn, test KHÔNG cần chạy script này.
"""

from __future__ import annotations

import sys
from pathlib import Path

from fpdf import FPDF

FIXTURES = Path(__file__).resolve().parent / "fixtures"
FONT_DIRS = [Path("C:/Windows/Fonts"), Path("/usr/share/fonts/truetype/dejavu")]

# Mỗi trang có một từ khoá riêng để test kiểm tra số trang của chunk.
PAGES = [
    (
        "Chương 1. Khởi nghĩa Hai Bà Trưng",
        "Năm 40, Hai Bà Trưng phất cờ khởi nghĩa ở Mê Linh chống lại ách đô hộ của nhà Đông Hán. "
        "Cuộc khởi nghĩa nhanh chóng giành thắng lợi, Trưng Trắc lên ngôi vua, đóng đô ở Mê Linh. "
        "Từ khoá trang một: TRỐNGĐỒNG.",
    ),
    (
        "Chương 2. Chiến thắng Bạch Đằng năm 938",
        "Năm 938, Ngô Quyền đánh tan quân Nam Hán trên sông Bạch Đằng bằng trận địa cọc ngầm. "
        "Chiến thắng này chấm dứt hơn một nghìn năm Bắc thuộc, mở ra thời kỳ độc lập lâu dài. "
        "Từ khoá trang hai: CỌCNGẦM.",
    ),
    (
        "Chương 3. Nhà Lý dời đô về Thăng Long",
        "Năm 1010, vua Lý Thái Tổ ban Chiếu dời đô từ Hoa Lư về Đại La và đổi tên thành Thăng Long. "
        "Thăng Long trở thành trung tâm chính trị, kinh tế và văn hoá của đất nước trong nhiều thế kỷ. "
        "Từ khoá trang ba: CHIẾUDỜIĐÔ.",
    ),
]


def find_font() -> tuple[Path, Path]:
    for d in FONT_DIRS:
        for regular, bold in (("arial.ttf", "arialbd.ttf"), ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf")):
            if (d / regular).is_file() and (d / bold).is_file():
                return d / regular, d / bold
    sys.exit("Không tìm thấy font Unicode (Arial hoặc DejaVu).")


def new_pdf() -> FPDF:
    regular, bold = find_font()
    pdf = FPDF()
    pdf.set_auto_page_break(auto=False)
    pdf.add_font("U", "", str(regular))
    pdf.add_font("U", "B", str(bold))
    pdf.set_title("Lịch sử Việt Nam - tài liệu mẫu")
    return pdf


def make_sample() -> None:
    pdf = new_pdf()
    for title, body in PAGES:
        pdf.add_page()
        pdf.set_font("U", "B", 16)
        pdf.multi_cell(0, 10, title)
        pdf.ln(4)
        pdf.set_font("U", "", 12)
        pdf.multi_cell(0, 7, body)
    pdf.output(str(FIXTURES / "sample.pdf"))


def make_scanned() -> None:
    """PDF chỉ có hình vẽ, không có lớp chữ (giống bản scan)."""
    pdf = FPDF()
    pdf.add_page()
    pdf.set_fill_color(200, 200, 200)
    pdf.rect(20, 20, 170, 250, style="F")
    pdf.output(str(FIXTURES / "scanned.pdf"))


def make_encrypted() -> None:
    pdf = new_pdf()
    pdf.set_encryption(owner_password="chu-so-huu", user_password="matkhau")
    pdf.add_page()
    pdf.set_font("U", "", 12)
    pdf.multi_cell(0, 7, "Nội dung bí mật.")
    pdf.output(str(FIXTURES / "encrypted.pdf"))


if __name__ == "__main__":
    FIXTURES.mkdir(exist_ok=True)
    make_sample()
    make_scanned()
    make_encrypted()
    print("Đã tạo:", ", ".join(p.name for p in sorted(FIXTURES.glob("*.pdf"))))
