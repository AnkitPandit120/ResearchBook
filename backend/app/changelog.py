"""Nhật ký phiên bản cho mục "Có gì mới" (biểu tượng chuông ở trang danh sách notebook).

Mỗi bản phát hành thêm MỘT mục ở ĐẦU danh sách: version đúng như backend/app/__init__.py, title ngắn, items là
các câu ngắn viết cho người dùng (không nhắc tên file, lệnh hay cấu hình). Chỉ hiện các bản <= bản đang chạy.
"""

from __future__ import annotations

RELEASES: list[dict] = [
    {
        "version": "1.9.4",
        "title": "Thêm Mistral, Perplexity, Command Code, Microsoft AI; logo màu",
        "items": [
            "Thêm Mistral AI: Mistral 5 Flash và Nano, Mistral Large 4, Mistral Small 4.",
            "Thêm Perplexity: một key gọi được model của nhiều hãng.",
            "Thêm Command Code: một key gọi được model của nhiều hãng với giá gốc của hãng. Cần gói có API của Command Code hoặc nạp tín dụng.",
            "Thêm Microsoft AI (MAI): MAI-Code-2-Flash và MAI-Thinking-1.",
            "Sửa một số lỗi và tối ưu hóa trải nghiệm người dùng.",
        ],
    },
    {
        "version": "1.9.3",
        "title": "Quản lý lưu trữ, dọn dẹp, nén dữ liệu",
        "items": [
            "Cài đặt → Lưu trữ: xem ResearchBook chiếm bao nhiêu trên máy, chia theo tài liệu gốc, nội dung, dữ liệu đọc "
            "hiểu, mô hình AI, bản sao lưu. Bấm Phân tích dung lượng để xem chi tiết theo từng notebook.",
            "Nút Dọn dẹp: xoá tệp tạm và nén dữ liệu sổ tay. Với dữ liệu mẫu, phần dữ liệu sổ tay nhỏ đi "
            "khoảng một phần ba.",
            "Bỏ file gốc (PDF, Word, ảnh) của nguồn đã xử lý xong để tiết kiệm chỗ: nội dung, trích dẫn và số trang vẫn giữ "
            "nguyên, Xử lý lại vẫn dùng được. Làm từng nguồn (menu ⋮), cả notebook, hoặc bật tự động.",
            "Nén dữ liệu đọc hiểu (tuỳ chọn): phần này chỉ còn một nửa dung lượng, kết quả tìm gần như không đổi; tắt đi là "
            "về như cũ.",
        ],
    },
    {
        "version": "1.9.2",
        "title": "Ghim notebook, thư mục nguồn, thẻ ghi nhớ, tóm tắt âm thanh",
        "items": [
            "Ghim notebook hay dùng lên đầu danh sách (biểu tượng ghim trên thẻ hoặc menu ⋮).",
            "Thư mục cho nguồn: tạo thư mục, kéo thả nguồn vào, tick một thư mục để bật / tắt cả thư mục; một nguồn "
            "có thể nằm ở nhiều thư mục. Chuyển qua lại giữa xem theo thư mục và xem danh sách; có ô tìm và sắp xếp.",
            "Studio → Thẻ ghi nhớ: 5-50 thẻ hỏi - đáp theo yêu cầu, lật thẻ để học.",
            "Studio → Tóm tắt âm thanh: nghe nội dung nguồn như podcast (2 người trò chuyện hoặc 1 người đọc), dài "
            "2, 5 hoặc 10 phút, tệp MP3 tải về được. Cần API key Google Gemini.",
            "Phím tắt: N tạo notebook, A thêm nguồn, C tới ô hỏi, / tìm, [ ] ẩn / hiện cột, ? xem tất cả.",
            "Kéo tệp thả vào bất kỳ đâu trong notebook để thêm nguồn.",
        ],
    },
    {
        "version": "1.9.1",
        "title": "Mở từ điện thoại, tệp báo lỗi, chạy trên Mac và Linux",
        "items": [
            "Mở ResearchBook từ điện thoại, máy tính bảng trong cùng WiFi: bật ở Cài đặt → Điện thoại, quét mã QR, nhập "
            "mật khẩu. Kết nối được mã hoá; trên điện thoại không xem được API key hay bản sao lưu.",
            "Nút Tạo tệp báo lỗi (Cài đặt → Giới thiệu) và lệnh rsbook report: gom phiên bản và nhật ký, tự xoá API "
            "key, để gửi cho người hỗ trợ.",
            "Cài và chạy được trên máy Mac và Linux.",
        ],
    },
    {
        "version": "1.9",
        "title": "Hướng dẫn lần đầu, tự sao lưu, tiết kiệm token",
        "items": [
            "Lần đầu mở ResearchBook có hướng dẫn từng bước: nhập API key, chọn model, cài bộ đọc hiểu trên máy.",
            "Tự sao lưu dữ liệu ngay trước khi chạy bản mới. Bản sao nằm ở Cài đặt → Chi phí & sao lưu.",
            "Tiết kiệm token: bản đồ chương / mục và lịch sử trò chuyện dài được hãng AI lưu đệm, các câu hỏi sau rẻ hơn.",
            "Trích dẫn liền nhau gộp gọn thành một ô (ví dụ 67–99), bấm để xem từng đoạn; không còn nhầm với khoảng số "
            "như [18, 60].",
            "Dán nguyên một câu trong tài liệu để hỏi: đoạn chứa đúng câu đó luôn được tìm thấy đầu tiên.",
            "Ước tính chi phí sát hơn: app học dần từ số token thật mà từng hãng tính.",
            "Bản cài nhẹ hơn.",
        ],
    },
    {
        "version": "1.8.6",
        "title": "Hai bộ đọc hiểu trên máy",
        "items": [
            "Bộ đọc hiểu trên máy có hai lựa chọn ở Cài đặt → Bộ cài: Việt – Anh (nhẹ) và Đa ngôn ngữ.",
            "App gợi ý bộ hợp với tài liệu của bạn, ví dụ có nguồn tiếng Nhật, tiếng Trung thì nên dùng Đa ngôn ngữ.",
            "Chuyển qua lại giữa hai bộ không phải đọc lại tài liệu tiếng Việt và tiếng Anh.",
        ],
    },
    {
        "version": "1.8.5",
        "title": "Bám sát tài liệu, chọn nhiều model",
        "items": [
            "AI từ chối ngắn gọn câu hỏi không liên quan tới tài liệu của notebook.",
            "Mỗi hãng tick được nhiều model; mọi model đã tick đều hiện trong ô chọn model khi chat.",
            "Bản cài gọn hơn nhiều; sau khi cập nhật, app tự dọn file thừa của bản cũ.",
        ],
    },
    {
        "version": "1.8.2",
        "title": "Sửa lỗi và tối ưu trải nghiệm người dùng",
        "items": [
            "Sửa một số lỗi và tối ưu hóa trải nghiệm người dùng.",
        ],
    },
    {
        "version": "1.8.1",
        "title": "Gỡ cài đặt sạch hơn",
        "items": [
            "Python riêng của ResearchBook không ghi gì ra ngoài thư mục dữ liệu; gỡ cài đặt dọn sạch.",
            "Sửa một số lỗi và tối ưu hóa trải nghiệm người dùng.",
        ],
    },
    {
        "version": "1.8",
        "title": "Tìm đoạn chính xác hơn, cài bằng một lệnh",
        "items": [
            "Cài bằng npm và mở bằng một lệnh rsbook; có thông báo và nút cập nhật khi có bản mới.",
            "Tab Cài đặt → Bộ cài: tải thêm thành phần khi cần, giữ bản cài gốc nhẹ.",
            "Tìm đoạn liên quan chính xác hơn: hiểu tên nguồn, chương, mục; gom đoạn theo chương khi gửi cho AI.",
            "Tuỳ chọn xếp hạng lại kết quả tìm (rerank) cho tài liệu dài, ở Cài đặt → Đọc hiểu nguồn.",
        ],
    },
    {
        "version": "1.7.5",
        "title": "Tuỳ chỉnh chat, giao diện gọn hơn",
        "items": [
            "Độ dài câu trả lời có thêm mức Linh hoạt: AI tự viết ngắn hay dài theo từng câu hỏi.",
            "Chỉ dẫn Tuỳ chỉnh (vai trò, xưng hô, giọng văn) được giữ ở mọi câu trả lời.",
        ],
    },
    {
        "version": "1.7",
        "title": "Chọn bộ đọc hiểu cho từng notebook",
        "items": [
            "Mỗi notebook tự chọn bộ đọc hiểu: chạy trên máy (miễn phí) hoặc của Gemini, OpenAI, OpenRouter, "
            "Voyage AI, Cohere, Jina AI.",
            "Đổi qua lại giữa các bộ không phải đọc lại; app báo trước chi phí khi chọn bộ trả phí.",
            "Bộ đọc theo ngữ cảnh hiểu mỗi đoạn thuộc chương nào, hợp với sách nhiều chương.",
        ],
    },
]
