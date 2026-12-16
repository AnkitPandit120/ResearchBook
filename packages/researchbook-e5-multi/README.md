# researchbook-e5-multi

Mô hình "Bộ đọc hiểu Đa ngôn ngữ" của [ResearchBook](https://www.npmjs.com/package/researchbook). ResearchBook tự tải gói này khi người dùng bấm **Tải về** ở *Cài đặt → Bộ cài*; không cần cài tay.

- Gốc: [intfloat/multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small), bản ONNX lượng tử hoá của [Xenova/multilingual-e5-small](https://huggingface.co/Xenova/multilingual-e5-small) (revision `761b726d`), giữ nguyên không sửa. Giấy phép MIT theo mô hình gốc.
- Đọc hiểu được hơn 100 ngôn ngữ (Việt, Anh, Trung, Nhật, Hàn, Nga, Ả Rập...).
- Đưa lên npm vì tải từ npm ổn định hơn Hugging Face ở một số nơi; ResearchBook vẫn thử Hugging Face nếu npm lỗi.
- Tạo lại: `scripts/pack_multi_model.py` trong mã nguồn ResearchBook. `manifest.json` ghi mã SHA-256 của từng tệp (ResearchBook kiểm tra khi tải).
