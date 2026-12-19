"""Cắt bộ từ vựng của mô hình đọc hiểu chạy trên máy (multilingual-e5-small, bản ONNX lượng tử hoá) cho tiếng Việt,
tiếng Anh và tiếng Pháp. Công cụ cho người phát triển - chạy MỘT lần khi đổi mô hình / đổi bộ ký tự, rồi phát hành gói
npm "researchbook-e5-vien" (packages/researchbook-e5-vien, tăng phiên bản) và ghim lại ở local_embed.VARIANTS.

    uv run --no-project --with onnx --with numpy python scripts/prune_vocab.py <thư mục mô hình gốc> <thư mục ra>

Giữ lại:
- token đặc biệt (<s> <pad> </s> <unk> ở đầu, <mask> ở cuối),
- mọi "mảnh từ" chỉ gồm chữ tiếng Việt / tiếng Anh / tiếng Pháp, chữ số, ký tự ASCII và vài ký hiệu thường gặp
  (backend/app/retrieval/vien.py: allowed_chars, thế hệ mới nhất),
- mọi mảnh MỘT ký tự của mọi chữ viết (chữ lạ vẫn được đọc từng chữ, không thành <unk>).

Văn bản chỉ gồm các ký tự trên được tách thành ĐÚNG các mảnh như mô hình gốc (thuật toán Unigram chỉ chọn giữa các
mảnh ghép được từ chính các ký tự của văn bản), nên vector ra GIỐNG HỆT bản gốc. Văn bản có chữ khác (Trung, Nhật,
Nga, Đức...) vẫn đọc được nhưng kém hơn bản gốc. Bảng từ vựng là khối uint8 [250037 x 384] dùng chung một hệ số giải
lượng tử (DequantizeLinear sau Gather) nên chỉ việc bỏ các hàng không giữ.

Đo 12/2026 (thế hệ 2, Việt–Anh–Pháp, gói 1.1.0): giữ 111.868 / 250.002 mảnh; 20.000 chuỗi ngẫu nhiên từ bộ ký tự và
5.000 cụm ghép từ mảnh từ tiếng Pháp tách GIỐNG HỆT bản gốc; câu tiếng Pháp / Anh / Việt cho cosine 1,000000.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import onnx
from onnx import numpy_helper

EMBED = "embeddings.word_embeddings.weight_quantized"
# Bộ ký tự Việt–Anh–Pháp dùng chung với ResearchBook (backend/app/retrieval/vien.py) để hai bên luôn khớp.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend" / "app" / "retrieval"))
from vien import allowed_chars  # noqa: E402


def keep_ids(vocab: list) -> list[int]:
    ok = allowed_chars()
    last = len(vocab) - 1                      # <mask>
    keep = []
    for i, (piece, _score) in enumerate(vocab):
        text = piece.replace("▁", "")
        if i <= 3 or i == last or all(c in ok for c in piece) or len(text) == 1:
            keep.append(i)
    return keep


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    tok = json.loads((src / "tokenizer.json").read_text(encoding="utf-8"))
    vocab = tok["model"]["vocab"]
    keep = keep_ids(vocab)
    new_id = {old: new for new, old in enumerate(keep)}
    assert keep[:4] == [0, 1, 2, 3], "token đặc biệt phải giữ nguyên vị trí"

    tok["model"]["vocab"] = [vocab[i] for i in keep]
    for t in tok.get("added_tokens", []):
        t["id"] = new_id[t["id"]]
    (out / "tokenizer.json").write_text(json.dumps(tok, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    model = onnx.load(str(src / "model_quantized.onnx"))
    for init in model.graph.initializer:
        if init.name == EMBED:
            table = numpy_helper.to_array(init)
            init.CopyFrom(numpy_helper.from_array(np.ascontiguousarray(table[keep]), EMBED))
            break
    else:
        raise SystemExit("không thấy bảng từ vựng trong mô hình")
    onnx.save(model, str(out / "model_quantized.onnx"))

    files = {}
    for name in ("model_quantized.onnx", "tokenizer.json"):
        p = out / name
        files[name] = {"sha256": sha256(p), "size": p.stat().st_size}
    (out / "manifest.json").write_text(json.dumps({"kept": len(keep), "original": len(vocab), "files": files},
                                                  indent=1), encoding="utf-8")
    print(f"giữ {len(keep)}/{len(vocab)} mảnh từ")
    for name, f in files.items():
        print(f"  {name}: {f['size'] / 1048576:.1f} MB  sha256={f['sha256']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
