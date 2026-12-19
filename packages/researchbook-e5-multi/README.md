# researchbook-e5-multi – Multilingual E5 embeddings for ResearchBook

This data package contains the quantized ONNX model and full tokenizer for local semantic search in
[ResearchBook](https://github.com/researchbook-team/ResearchBook). Download it from **Settings → Add-ons**
for multilingual notebooks. For Vietnamese, English and French only, try the smaller
[researchbook-e5-vien](https://www.npmjs.com/package/researchbook-e5-vien) model.

Mô hình "Bộ đọc hiểu Đa ngôn ngữ" của [ResearchBook](https://www.npmjs.com/package/researchbook). ResearchBook tự tải gói này khi người dùng bấm **Tải về** ở *Cài đặt → Bộ cài*; không cần cài tay.

- Gốc: [intfloat/multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small), bản ONNX lượng tử hoá của [Xenova/multilingual-e5-small](https://huggingface.co/Xenova/multilingual-e5-small) (revision `761b726d`), giữ nguyên không sửa. Giấy phép MIT theo mô hình gốc.
- Đọc hiểu được hơn 100 ngôn ngữ (Việt, Anh, Trung, Nhật, Hàn, Nga, Ả Rập...).
- Đưa lên npm vì tải từ npm ổn định hơn Hugging Face ở một số nơi; ResearchBook vẫn thử Hugging Face nếu npm lỗi.
- Tạo lại bằng [scripts/pack_multi_model.py](https://github.com/researchbook-team/ResearchBook/blob/main/scripts/pack_multi_model.py). `manifest.json` ghi mã SHA-256 của từng tệp (ResearchBook kiểm tra khi tải).
