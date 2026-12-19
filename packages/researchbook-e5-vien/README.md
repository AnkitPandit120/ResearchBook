# researchbook-e5-vien – Vietnamese, English and French E5 embeddings

Mô hình "Bộ đọc hiểu · Cơ bản" (Việt–Anh–Pháp) của [ResearchBook](https://www.npmjs.com/package/researchbook). ResearchBook tự tải gói này khi người dùng bấm **Tải về** ở *Cài đặt → Bộ cài* (máy đang có bản 1.0.0 thì tự cập nhật); không cần cài tay.

- Gốc: [intfloat/multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small), bản ONNX lượng tử hoá của [Xenova/multilingual-e5-small](https://huggingface.co/Xenova/multilingual-e5-small) (revision `761b726d`). Giấy phép MIT theo mô hình gốc.
- Đã cắt bộ từ vựng: giữ 111.868 / 250.002 mảnh từ (mọi mảnh chỉ gồm chữ tiếng Việt / tiếng Anh / tiếng Pháp, chữ số, ký tự ASCII, vài ký hiệu thường gặp, và mọi mảnh một ký tự). Văn bản tiếng Việt, tiếng Anh, tiếng Pháp cho vector giống hệt mô hình gốc; mô hình nhẹ hơn một nửa (66 MB thay vì 129 MB).
- 1.1.0: thêm tiếng Pháp (æ ç ë î ï œ û ü ÿ, « » ‹ ›...). Bản 1.0.0 chỉ có tiếng Việt và tiếng Anh (109.087 mảnh từ).
- Tạo lại bằng [scripts/prune_vocab.py](https://github.com/researchbook-team/ResearchBook/blob/main/scripts/prune_vocab.py). `manifest.json` ghi mã SHA-256 của từng tệp (ResearchBook kiểm tra khi tải).

---

This data package provides local semantic search for Vietnamese, English and French notebooks in
[ResearchBook](https://github.com/researchbook-team/ResearchBook). It contains multilingual-e5-small
(ONNX, int8) with a smaller vocabulary (111,868 of 250,002 pieces). Download it from **Settings → Add-ons**.
For other languages, use [researchbook-e5-multi](https://www.npmjs.com/package/researchbook-e5-multi).

Le « moteur de compréhension vietnamien–anglais–français » de ResearchBook : multilingual-e5-small (ONNX, int8) au vocabulaire réduit (111 868 pièces sur 250 002). Les textes en vietnamien, anglais et français donnent exactement les mêmes vecteurs que le modèle complet, pour moitié moins de place. Téléchargé automatiquement par ResearchBook (*Paramètres → Modules*) ; licence MIT, comme le modèle d'origine.
