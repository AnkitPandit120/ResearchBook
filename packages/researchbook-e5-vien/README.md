# researchbook-e5-vien

Mô hình "Bộ đọc hiểu Việt–Anh" của [ResearchBook](https://www.npmjs.com/package/researchbook). ResearchBook tự tải gói này khi người dùng bấm **Tải về** ở *Cài đặt → Bộ cài*; không cần cài tay.

- Gốc: [intfloat/multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small), bản ONNX lượng tử hoá của [Xenova/multilingual-e5-small](https://huggingface.co/Xenova/multilingual-e5-small) (revision `761b726d`). Giấy phép MIT theo mô hình gốc.
- Đã cắt bộ từ vựng: giữ 109.087 / 250.002 mảnh từ (mọi mảnh chỉ gồm chữ tiếng Việt / tiếng Anh, chữ số, ký tự ASCII, vài ký hiệu thường gặp, và mọi mảnh một ký tự). Văn bản tiếng Việt / tiếng Anh cho vector giống hệt mô hình gốc; mô hình nhẹ hơn một nửa (65 MB thay vì 129 MB).
- Tạo lại: `scripts/prune_vocab.py` trong mã nguồn ResearchBook. `manifest.json` ghi mã SHA-256 của từng tệp (ResearchBook kiểm tra khi tải).
