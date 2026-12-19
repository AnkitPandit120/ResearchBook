"""Chuẩn bị gói npm `researchbook-e5-multi` (Bộ đọc hiểu Đa ngôn ngữ): chép mô hình gốc đã ghim (Hugging Face, Xenova/
multilingual-e5-small @761b726d) vào packages/researchbook-e5-multi sau khi kiểm tra SHA-256 từng tệp.

    backend\\.venv\\Scripts\\python scripts\\pack_multi_model.py backend\\.models\\multilingual-e5-small

Rồi `npm publish` trong packages/researchbook-e5-multi. Mô hình KHÔNG sửa gì (khác bản Việt–Anh–Pháp, đã cắt từ vựng).
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.retrieval.local_embed import VARIANTS  # noqa: E402

DEST = ROOT / "packages" / "researchbook-e5-multi"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    src = Path(sys.argv[1])
    manifest = {"source": "Xenova/multilingual-e5-small@761b726dd34fb83930e26aab4e9ac3899aa1fa78", "files": {}}
    for name, (_, sha, size) in VARIANTS["multi"].files.items():
        f = src / name
        if not f.is_file() or f.stat().st_size != size or sha256(f) != sha:
            print(f"{f}: không đúng bản đã ghim (kích thước / SHA-256).")
            return 1
        shutil.copyfile(f, DEST / name)
        manifest["files"][name] = {"sha256": sha, "size": size}
    (DEST / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    print(f"Đã chuẩn bị {DEST} - chạy `npm publish` trong thư mục đó.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
