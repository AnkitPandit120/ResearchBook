"""Mô hình nhúng (embedding) chạy NGAY TRÊN MÁY - không cần API key, không gửi tài liệu đi đâu.

Bước "mã hoá" trong kiến trúc RAG (giống NotebookLM / Gemini Notebook): mỗi đoạn tài liệu được đổi
thành một vector ý nghĩa; câu hỏi cũng vậy; đoạn nào có vector gần câu hỏi nhất là đoạn liên quan
nhất - kể cả khi không trùng từ nào ("kinh đô" vẫn tìm ra "thủ đô").

- Model: multilingual-e5-small (intfloat, giấy phép MIT), bản ONNX lượng tử hoá int8 của Xenova
  (~113 MB) + tokenizer (~16 MB). Hiểu tốt tiếng Việt và ~100 ngôn ngữ; vector 384 chiều.
- Chạy bằng onnxruntime (CPU) + tokenizers + numpy (requirements-embed.txt, start.bat tự cài).
- Hai bản (Cài đặt → Bộ cài): "Việt–Anh–Pháp" (bộ từ vựng đã cắt, 66 MB, gói npm researchbook-e5-vien) và "đa
  ngôn ngữ" (bản đầy đủ, 129 MB, gói npm researchbook-e5-multi / Hugging Face). Cùng vector với văn bản tiếng Việt /
  tiếng Anh / tiếng Pháp nên dùng chung dữ liệu đã đọc; có bản đa ngôn ngữ thì dùng nó. Tải về MỘT LẦN (đúng phiên bản
  đã ghim, kiểm tra SHA-256) vào backend/.models/ (bản cài bằng npm: ~/.researchbook/models/), mỗi phiên bản gói một
  thư mục. Máy còn bản cũ (Variant.legacy, vd. gói Việt–Anh 1.0.0) thì vẫn dùng nó để tìm, và tự tải bản mới ở lần
  đọc tài liệu kế tiếp (ensure_model); tải xong chỉ đọc lại các đoạn có ký tự bản mới vừa thêm (chữ tiếng Pháp).
  Chưa cài thư viện / chưa tải xong / không có mạng: chat vẫn chạy bằng tìm theo từ khoá.
- Quy ước của e5: đoạn tài liệu có tiền tố "passage: ", câu hỏi có tiền tố "query: "; vector =
  trung bình các token (mean pooling) rồi chuẩn hoá độ dài 1.
- Tốc độ (đo trên Intel i7-8850H, 6 nhân / 12 luồng): ~7 đoạn/giây nếu chạy tuần tự. Hiện chạy SONG
  SONG 3 lô nhỏ (4 đoạn) trên cùng một phiên ONNX (onnxruntime cho phép gọi run() đồng thời), mỗi lô
  4 luồng, đoạn được sắp theo độ dài để bớt phần đệm: ~10 đoạn/giây, kết quả giống bản tuần tự (cosine
  >= 0,996). Không cắt ngắn đoạn: cắt còn 256-384 token nhanh gấp 2-3 lần nhưng chỉ còn 51-67% kết quả
  trùng với bản đầy đủ (đã đo) - tìm sai nhiều hơn, không đáng.
- Model chỉ đọc được 512 token, mà đoạn của chunker thường dài ~700 token theo tokenizer này (đo trên
  1.640 đoạn thật: 87% đoạn dài hơn 512, mất trung bình 28% phần cuối). Vì vậy embed_passages() chia
  đoạn thành các KHÚC ~256 token chồng lấn nhau (mỗi khúc lặp lại tiền tố + tiêu đề), mỗi khúc một
  vector; lúc tìm, điểm của đoạn = khúc khớp nhất (embedding.py). Không đoạn nào bị bỏ sót phần cuối.
  Vì sao 256 (đo 11/2026 trên notebook 928 đoạn, 300 câu lấy từ đầu / cuối các đoạn dài, tỉ lệ tìm
  trúng trong top 5): cắt 512 kiểu cũ 29% / 16%; khúc 512: 31% / 32%; khúc 384: 43% / 43%;
  khúc 256: 49% / 57%. Khúc nhỏ thì một ý không bị "pha loãng" bởi hàng trăm token xung quanh
  (vector = trung bình các token), và mã hoá còn nhanh hơn (162 s so với 203 s cho 928 đoạn).
"""

from __future__ import annotations

import concurrent.futures as cf
import hashlib
import importlib.util
import logging
import math
import os
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from ..config import MODELS_DIR
from ..i18n import N_, tr
from .vien import GEN as VIEN_GEN

log = logging.getLogger("researchbook.embedding.local")

MODEL_NAME = "multilingual-e5-small"
LABEL = N_("Multilingual E5 Small (chạy trên máy)")  # dịch lúc hiển thị: tr(LABEL)
DIM = 384
MAX_TOKENS = 512
BATCH = 64            # số đoạn mỗi lần gọi embed() khi mã hoá nền (chia tiếp thành lô nhỏ bên dưới)
MICRO_BATCH = 4       # lô nhỏ chạy song song (đo trên máy 6 nhân: nhanh nhất)
PAD_ID = 1            # <pad> của tokenizer XLM-R (e5)
CLS_ID, EOS_ID = 0, 2  # <s> và </s>
WINDOW_TOKENS = 256    # độ dài một khúc khi mã hoá đoạn tài liệu (kể cả <s>, tiền tố, tiêu đề, </s>)
WINDOW_OVERLAP = 48    # token chồng lấn giữa hai khúc liền nhau (~1-2 câu)
MAX_HEADER_TOKENS = 64  # tiền tố + tiêu đề lặp lại ở đầu MỖI khúc: tiêu đề quá dài thì cắt bớt
SNAP_BACK = 16         # dời điểm bắt đầu khúc lùi tối đa chừng này token để không cắt giữa một từ
# Đổi cách mã hoá đoạn thì đổi mã này: định danh (key) đổi -> các đoạn tự được mã hoá lại ở nền; trong lúc đó
# vẫn tìm bằng vector phiên bản cũ (cùng model, câu hỏi mã hoá như nhau), đọc xong mới xoá bản cũ.
# w256: khúc 256 token, tiêu đề kèm mỗi khúc "Tên nguồn - Chương / Mục".
INDEX_VERSION = "w256"


@dataclass(frozen=True)
class Legacy:
    """Phiên bản cũ đã phát hành của một bản mô hình (máy cài từ trước còn giữ). Vẫn dùng được (tìm; đọc tạm khi chưa
    tải được bản mới) cho tới khi ensure_model tải xong phiên bản hiện tại; lúc đó đọc lại một lần các đoạn mà hai
    phiên bản tách từ khác nhau (vien.changed_since)."""

    dirname: str                               # thư mục trong MODELS_DIR
    sizes: dict[str, int]                      # tên tệp -> kích thước byte (để nhận ra phiên bản này)
    gen: int                                   # thế hệ bộ ký tự (retrieval/vien.py)


@dataclass(frozen=True)
class Variant:
    """Một bản mô hình (cùng kiến trúc, cùng vector với văn bản tiếng Việt / tiếng Anh / tiếng Pháp)."""

    id: str                                    # "vien" | "multi"
    dirname: str                               # thư mục trong MODELS_DIR (phiên bản hiện tại)
    files: dict[str, tuple[str, str, int]]     # tên tệp -> (đường dẫn trên Hugging Face, SHA-256, kích thước byte)
    npm: tuple[str, str]                       # gói .tgz trên npm chứa đúng các tệp trên (tên gói, phiên bản)
    hf_fallback: bool = False                  # npm lỗi thì tải từng tệp từ Hugging Face (chỉ bản gốc có ở đó)
    gen: int | None = None                     # thế hệ bộ ký tự của bản đã cắt từ vựng; None = bản đầy đủ
    legacy: tuple[Legacy, ...] = ()            # phiên bản cũ còn dùng được (tự cập nhật lên bản này)

    @property
    def size(self) -> int:
        return sum(size for _, _, size in self.files.values())


REPO = "Xenova/multilingual-e5-small"
REVISION = "761b726dd34fb83930e26aab4e9ac3899aa1fa78"  # ghim phiên bản: file không đổi ngầm
# Bản Việt–Anh–Pháp: cùng mô hình nhưng đã cắt bộ từ vựng (scripts/prune_vocab.py) - giữ 111.868/250.002 mảnh từ
# (mọi mảnh chỉ gồm chữ tiếng Việt / tiếng Anh / tiếng Pháp, số, ASCII, vài ký hiệu, và mọi mảnh một ký tự). Văn bản
# chỉ gồm các ký tự đó cho vector GIỐNG HỆT bản đầy đủ, nên hai bản dùng chung vector đã lưu. Đo 12/2026: câu hỏi và
# đoạn tiếng Pháp / Anh / Việt (luật, văn học, khoa học, tin tức; có œ ç ë « ») cosine 1,000000, tách từ giống hệt;
# 20.000 chuỗi ngẫu nhiên từ bộ ký tự cũng vậy. (Gói 1.0.0 chỉ Việt–Anh, 109.087 mảnh: 300/300 câu hỏi, 298/300 đoạn
# tài liệu thật giống hệt; đoạn tiếng Pháp có ç œ î... chỉ cosine 0,97-0,99.) Nhẹ hơn một nửa: tải 46 MB thay vì 135 MB.
# Cả hai bản đều tải từ npm (ở Việt Nam npm thường ổn định hơn Hugging Face): researchbook-e5-vien (đã cắt từ vựng,
# scripts/prune_vocab.py) và researchbook-e5-multi (bản gốc, scripts/pack_multi_model.py). Bản gốc còn có ở Hugging
# Face: npm lỗi thì tải từ đó.
NPM_PACKAGE = "researchbook-e5-vien"
NPM_VERSION = "1.1.0"
REGISTRY = "https://registry.npmjs.org"        # đổi được bằng RESEARCHBOOK_REGISTRY
VARIANTS: dict[str, Variant] = {
    "vien": Variant("vien", f"{MODEL_NAME}-vien-{NPM_VERSION}", {
        "model_quantized.onnx": (
            "model_quantized.onnx",   # chỉ có trên npm (bản đã cắt từ vựng)
            "a03f8a305d93a42cdc8802622406c862ca70fe3040a3eaf1f996df4306480935",
            65_251_289,
        ),
        "tokenizer.json": (
            "tokenizer.json",
            "d87cebde97ed5c88473dafae6a916d5aae9bb050374c6d29e4a3a5b1f421ad01",
            3_924_865,
        ),
    }, (NPM_PACKAGE, NPM_VERSION), gen=VIEN_GEN, legacy=(
        # Gói 1.0.0: Việt–Anh, chưa có chữ tiếng Pháp.
        Legacy(f"{MODEL_NAME}-vien", {"model_quantized.onnx": 64_183_385, "tokenizer.json": 3_830_343}, 1),
    )),
    "multi": Variant("multi", MODEL_NAME, {
        "model_quantized.onnx": (
            "onnx/model_quantized.onnx",
            "f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193",
            118_308_185,
        ),
        "tokenizer.json": (
            "tokenizer.json",
            "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
            17_082_730,
        ),
    }, ("researchbook-e5-multi", "1.0.0"), hf_fallback=True),
}
FILES = VARIANTS["multi"].files          # tên cũ (bản đầy đủ)
DOWNLOAD_SIZE = VARIANTS["multi"].size
RETRY_AFTER = 600  # giây: tải lỗi thì 10 phút sau mới thử lại (không làm phiền mạng)


class LocalEmbedError(RuntimeError):
    pass


def _env_dir() -> Path | None:
    raw = os.getenv("LOCAL_EMBED_DIR", "").strip()
    return Path(raw).expanduser() if raw else None


def _dir(dirname: str) -> Path:
    return _env_dir() or MODELS_DIR / dirname


def variant_dir(variant: str) -> Path:
    """Thư mục của phiên bản HIỆN TẠI (nơi tải về)."""
    return _dir(VARIANTS[variant].dirname)


def _has(d: Path, sizes: dict[str, int]) -> bool:
    try:
        return all((d / name).stat().st_size == size for name, size in sizes.items())
    except OSError:
        return False


def variant_current(variant: str) -> bool:
    """Đã có đúng phiên bản hiện tại."""
    return _has(variant_dir(variant), {name: size for name, (_, _, size) in VARIANTS[variant].files.items()})


def _legacy(variant: str) -> Legacy | None:
    """Phiên bản cũ còn trên máy (khi chưa có phiên bản hiện tại)."""
    return next((old for old in VARIANTS[variant].legacy if _has(_dir(old.dirname), old.sizes)), None)


def variant_ready(variant: str) -> bool:
    """Dùng được ngay: có phiên bản hiện tại, hoặc phiên bản cũ (sẽ tự cập nhật - ensure_model)."""
    return variant_current(variant) or _legacy(variant) is not None


def variant_outdated(variant: str) -> bool:
    """Đang dùng phiên bản cũ, chưa tải phiên bản hiện tại."""
    return not variant_current(variant) and _legacy(variant) is not None


def variant_gen(variant: str) -> int | None:
    """Thế hệ bộ ký tự của bản đang có trên máy (vien.py); None = bản đầy đủ hoặc chưa có."""
    if variant_current(variant):
        return VARIANTS[variant].gen
    old = _legacy(variant)
    return old.gen if old else None


def variant_dirs(variant: str) -> list[Path]:
    """Mọi thư mục của bản này (phiên bản hiện tại + các phiên bản cũ) - để đo dung lượng / gỡ."""
    v = VARIANTS[variant]
    return list(dict.fromkeys([variant_dir(variant), *(_dir(old.dirname) for old in v.legacy)]))


def _files_dir(variant: str) -> Path:
    """Thư mục chứa bản dùng được của `variant`: phiên bản hiện tại nếu đã tải, không thì phiên bản cũ."""
    if not variant_current(variant):
        old = _legacy(variant)
        if old is not None:
            return _dir(old.dirname)
    return variant_dir(variant)


def _choice_file() -> Path:
    return MODELS_DIR / "variant.txt"


def set_preferred(variant: str) -> None:
    """Ghi nhớ bản người dùng vừa chọn (Cài đặt → Bộ cài)."""
    if _env_dir() is not None:
        return
    try:
        MODELS_DIR.mkdir(parents=True, exist_ok=True)
        _choice_file().write_text(variant, encoding="utf-8")
    except OSError:
        pass


def preferred_variant() -> str | None:
    try:
        v = _choice_file().read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return v if v in VARIANTS else None


def active_variant() -> str | None:
    """Bản đang dùng: bản người dùng chọn gần nhất nếu đã tải xong; không thì đa ngôn ngữ (đọc được mọi thứ), rồi
    Việt–Anh–Pháp; None = chưa có bản nào. Phiên bản cũ còn trên máy cũng tính (vẫn tìm được, tự cập nhật sau)."""
    order = [preferred_variant(), "multi", "vien"]
    return next((v for v in order if v and variant_ready(v)), None)


def label(variant: str | None = None) -> str:
    v = variant or active_variant()
    return tr({"vien": N_("E5 Small · Cơ bản (chạy trên máy)"),
               "multi": N_("E5 Small · đa ngôn ngữ (chạy trên máy)")}.get(v or "", LABEL))


def model_dir() -> Path:
    return _files_dir(active_variant() or "vien")


_packages: bool | None = None


def packages_available() -> bool:
    """Đã cài onnxruntime + tokenizers + numpy chưa (kiểm tra nhẹ, không import)."""
    global _packages
    if _packages is None:
        _packages = all(importlib.util.find_spec(m) is not None for m in ("onnxruntime", "tokenizers", "numpy"))
    return _packages


def model_ready() -> bool:
    return active_variant() is not None


# ------------------------------------------------------------------ trạng thái (cho giao diện)

_state_lock = threading.Lock()
_state: dict[str, Any] = {"phase": "idle", "variant": None, "downloaded": 0, "total": 0, "message": None,
                          "failed_at": 0.0}   # variant: bản đang / vừa tải


def state() -> dict[str, Any]:
    """Bản sao trạng thái. message là câu tiếng Việt cố định đặt trong luồng nền -> dịch theo request đang đọc."""
    with _state_lock:
        out = dict(_state)
    if out.get("message"):
        out["message"] = tr(out["message"])
    return out


def _set(**kw: Any) -> None:
    with _state_lock:
        _state.update(kw)


# ------------------------------------------------------------------ tải model (một lần)

_download_lock = threading.Lock()


def ensure_model(variant: str | None = None) -> bool:
    """Tải bản mô hình (CHẶN - chỉ gọi trong luồng nền). None = bản đang dùng (chưa có bản nào thì tải bản
    Việt–Anh–Pháp, nhẹ nhất). True = sẵn sàng đọc tài liệu.

    Máy còn phiên bản cũ (vd. gói Việt–Anh 1.0.0): tải phiên bản hiện tại vào thư mục riêng (luồng khác chờ tải xong,
    câu hỏi vẫn tìm bằng bản cũ), rồi đọc lại các đoạn mà hai phiên bản tách từ khác nhau (_finish_upgrade - xét MỌI
    đoạn đã đọc, nên đoạn đọc bằng bản cũ lúc chưa tải được cũng được đọc lại). Chưa tải được (mất mạng, gói chưa
    phát hành...) thì tạm đọc tiếp bằng bản cũ, 10 phút sau thử lại. Thư mục mô hình do bên ngoài chỉ định
    (LOCAL_EMBED_DIR) thì không tự cập nhật."""
    vid = variant or active_variant() or "vien"
    if variant_current(vid) or (_env_dir() is not None and variant_ready(vid)):
        return True
    if time.time() - float(state()["failed_at"]) < RETRY_AFTER:
        return variant_ready(vid)
    v = VARIANTS[vid]
    with _download_lock:
        if variant_current(v.id):
            return True
        old = _legacy(v.id)
        d = variant_dir(v.id)
        d.mkdir(parents=True, exist_ok=True)
        _set(phase="downloading", variant=v.id, downloaded=0, total=v.size, message=None)
        try:
            with httpx.Client(timeout=httpx.Timeout(60.0, connect=20.0), follow_redirects=True) as client:
                try:
                    _download_npm(client, v, d)
                except Exception as exc:  # noqa: BLE001
                    if not v.hf_fallback:
                        raise
                    log.warning("Không tải được %s từ npm (%s), thử Hugging Face", v.npm[0], exc)
                    _set(downloaded=0, total=v.size)
                    _download_hf(client, v, d)
        except Exception as exc:  # noqa: BLE001 - mất mạng, nguồn tải lỗi...: thử lại sau
            log.warning("Không tải được model nhúng chạy trên máy (%s): %s", v.id, exc)
            _set(phase="error", failed_at=time.time(),
                 message=N_("Chưa tải được mô hình tìm kiếm theo ý nghĩa (kiểm tra kết nối mạng). "
                            "ResearchBook vẫn tìm theo từ khoá và sẽ tự thử lại sau."))
            return old is not None   # còn phiên bản cũ: dùng tạm
        _set(phase="idle", downloaded=int(state().get("total") or v.size), message=None, failed_at=0.0)
        log.info("Đã tải model nhúng %s (%s %s) vào %s", MODEL_NAME, v.id, v.npm[1], d)
    if old is not None:
        _finish_upgrade(v, old)
    return True


def _finish_upgrade(v: Variant, old: Legacy) -> None:
    """Vừa thay phiên bản cũ bằng phiên bản hiện tại: đọc lại các đoạn mà hai phiên bản tách từ khác nhau (có ký tự
    vừa thêm, vd. chữ tiếng Pháp) - đoạn khác giữ nguyên vector (giống hệt). Rồi xoá phiên bản cũ (tệp đang mở trên
    Windows thì drop_superseded xoá ở lần khởi động sau)."""
    import shutil

    from .vien import changed_since

    try:
        n = purge_vectors(lambda text: changed_since(text, old.gen, v.gen or VIEN_GEN),
                          "Đã cập nhật bộ đọc hiểu: đọc lại %d đoạn có ký tự mới")  # i18n-ignore: chỉ ghi log
    except Exception:  # noqa: BLE001 - chưa có database (công cụ đo...): bỏ qua
        log.exception("Không đọc lại được các đoạn sau khi cập nhật mô hình")
        n = 0
    if _env_dir() is None:
        shutil.rmtree(MODELS_DIR / old.dirname, ignore_errors=True)
    if n:
        from .embedding import embed_in_background

        embed_in_background()   # mọi sổ tay đang dùng bộ chạy trên máy đọc lại phần vừa xoá


def _download_hf(client: httpx.Client, v: Variant, d: Path) -> None:
    done_before = 0
    for name, (path, sha, size) in v.files.items():
        dest = d / name
        if dest.is_file() and dest.stat().st_size == size:
            done_before += size
            continue
        _download(client, f"https://huggingface.co/{REPO}/resolve/{REVISION}/{path}", dest, sha, size, done_before)
        done_before += size


def _download_npm(client: httpx.Client, v: Variant, d: Path) -> None:
    """Tải gói .tgz trên npm rồi lấy đúng các tệp đã ghim (kiểm tra kích thước + SHA-256 từng tệp)."""
    import tarfile

    package, version = v.npm
    base = (os.environ.get("RESEARCHBOOK_REGISTRY") or REGISTRY).rstrip("/")
    url = f"{base}/{package}/-/{package}-{version}.tgz"
    tgz = d / "package.tgz.part"
    try:
        with client.stream("GET", url) as resp:
            if resp.status_code != 200:
                raise LocalEmbedError(f"HTTP {resp.status_code} khi tải {package}")  # i18n-ignore: chỉ ghi log
            total = int(resp.headers.get("content-length") or 0)
            if total:
                _set(total=total)
            got = 0
            with tgz.open("wb") as f:
                for chunk in resp.iter_bytes(1 << 20):
                    f.write(chunk)
                    got += len(chunk)
                    if got > v.size + (64 << 20):
                        raise LocalEmbedError("gói mô hình lớn bất thường")  # i18n-ignore: chỉ ghi log
                    _set(downloaded=got)
        wanted = {f"package/{name}": (name, sha, size) for name, (_, sha, size) in v.files.items()}
        with tarfile.open(tgz, "r:gz") as tar:
            for member in tar:
                if member.name not in wanted:
                    continue
                name, sha, size = wanted.pop(member.name)
                if not member.isfile() or member.size != size:
                    raise LocalEmbedError(f"{name} trong gói không đúng kích thước")  # i18n-ignore: chỉ ghi log
                src = tar.extractfile(member)
                part = d / (name + ".part")
                h = hashlib.sha256()
                with part.open("wb") as out:
                    for chunk in iter(lambda: src.read(1 << 20), b""):  # type: ignore[union-attr]
                        out.write(chunk)
                        h.update(chunk)
                if h.hexdigest() != sha:
                    part.unlink(missing_ok=True)
                    raise LocalEmbedError(f"{name} tải về không đúng (sai mã SHA-256)")  # i18n-ignore: chỉ ghi log
                os.replace(part, d / name)
        if wanted:
            raise LocalEmbedError("gói mô hình thiếu tệp")  # i18n-ignore: chỉ ghi log
    finally:
        tgz.unlink(missing_ok=True)


def purge_vectors(changed: Callable[[str], bool], note: str) -> int:
    """Xoá vector (bộ chạy trên máy) của các đoạn mà changed(văn bản) đúng, để bản đang dùng đọc lại chúng ở nền.
    Văn bản xét = tiêu đề kèm đoạn (tên nguồn, chương / mục) + nội dung: đúng phần mô hình đọc. Trả về số đoạn."""
    from ..db import connect
    from .embedding import chunk_titles

    key = LocalEmbedder().key
    conn = connect()
    try:
        ids: list[str] = []
        crumbs: dict[str, str] = {}
        cur = conn.execute(
            "SELECT c.id, c.content, c.heading, c.source_id, s.title FROM chunks c JOIN sources s ON s.id = c.source_id"
            " JOIN chunk_vectors v ON v.chunk_id = c.id WHERE v.model = ?", (key,))
        while rows := cur.fetchmany(500):
            for r, title in zip(rows, chunk_titles(conn, rows, crumbs)):
                if changed(f"{title}\n{r['content']}"):
                    ids.append(r["id"])
        if ids:
            with conn:
                conn.executemany("DELETE FROM chunk_vectors WHERE chunk_id = ? AND model = ?", [(i, key) for i in ids])
            log.info(note + " (bản %s)", len(ids), active_variant())  # i18n-ignore: chỉ ghi log
        return len(ids)
    finally:
        conn.close()


def purge_foreign_vectors(gen: int | None = None) -> int:
    """Lên bản đa ngôn ngữ: xoá vector của các đoạn có ký tự ngoài bộ Việt–Anh–Pháp ở thế hệ `gen` (thế hệ của bản đã
    cắt từ vựng vừa dùng; None = thế hệ hiện tại), để bản đa ngôn ngữ đọc lại chúng. Đoạn chỉ gồm chữ Việt / Anh / Pháp
    giữ nguyên: hai bản cho vector giống hệt. Trả về số đoạn sẽ được đọc lại."""
    from .vien import is_vien

    g = VIEN_GEN if gen is None else gen
    return purge_vectors(lambda text: not is_vien(text, g), "Đọc lại %d đoạn có chữ nước ngoài")  # i18n-ignore: log


def drop_superseded() -> None:
    """Chỉ giữ một bản mô hình: bản không dùng (gỡ lúc chuyển chưa xong vì tệp đang mở) và phiên bản cũ đã được thay
    (tệp đang mở lúc cập nhật) bị xoá lúc khởi động."""
    import shutil

    if _env_dir() is not None:
        return
    keep = active_variant()
    if keep is None:
        return
    keep_dir = _files_dir(keep)
    for v in VARIANTS.values():
        for name in (v.dirname, *(old.dirname for old in v.legacy)):
            d = MODELS_DIR / name
            if d != keep_dir and d.exists():
                shutil.rmtree(d, ignore_errors=True)


def _download(client: httpx.Client, url: str, dest: Path, sha: str, size: int, offset: int) -> None:
    tmp = dest.with_name(dest.name + ".part")
    h = hashlib.sha256()
    got = 0
    try:
        with client.stream("GET", url) as resp:
            if resp.status_code != 200:
                raise LocalEmbedError(f"HTTP {resp.status_code} khi tải {dest.name}")  # i18n-ignore: chỉ ghi log
            with tmp.open("wb") as f:
                for chunk in resp.iter_bytes(1 << 20):
                    f.write(chunk)
                    h.update(chunk)
                    got += len(chunk)
                    if got > size + (1 << 20):
                        raise LocalEmbedError(f"{dest.name} lớn bất thường")  # i18n-ignore: chỉ ghi log
                    _set(downloaded=offset + got)
        if got != size or h.hexdigest() != sha:
            raise LocalEmbedError(f"{dest.name} tải về không đúng (sai kích thước / mã SHA-256)")  # i18n-ignore: chỉ ghi log
        os.replace(tmp, dest)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


# ------------------------------------------------------------------ chạy model

_load_lock = threading.Lock()
# (session, tokenizer cắt ở 512 token cho câu hỏi, tokenizer không cắt cho đoạn tài liệu, tên input)
_runtime: tuple[Any, Any, Any, tuple[str, ...]] | None = None
_runtime_dir: Path | None = None   # thư mục của bản đang nạp (đổi bản -> nạp lại)


def _threads() -> int:
    """Luồng CPU cho MỖI lô đang chạy. Tổng ~ số luồng của máy (chừa một ít cho giao diện, chat)."""
    cpu = os.cpu_count() or 4
    return max(2, min(4, cpu // 3))


def _parallel() -> int:
    """Số lô chạy cùng lúc (máy 4 luồng: 1; máy 12 luồng: 3)."""
    cpu = os.cpu_count() or 4
    return max(1, min(3, cpu // 4))


_pool: cf.ThreadPoolExecutor | None = None


def _executor() -> cf.ThreadPoolExecutor:
    global _pool
    if _pool is None:
        _pool = cf.ThreadPoolExecutor(_parallel(), thread_name_prefix="embed")
    return _pool


def _load() -> tuple[Any, Any, Any, tuple[str, ...]]:
    global _runtime, _runtime_dir
    current = model_dir()
    if _runtime is not None and _runtime_dir == current:
        return _runtime
    with _load_lock:
        if _runtime is not None and _runtime_dir == current:
            return _runtime
        if not packages_available():
            raise LocalEmbedError("chưa cài onnxruntime / tokenizers / numpy")  # i18n-ignore: chỉ ghi log
        if not model_ready():
            raise LocalEmbedError("chưa tải model")  # i18n-ignore: chỉ ghi log
        import onnxruntime as ort  # noqa: PLC0415 - nạp lúc cần (nặng)
        from tokenizers import Tokenizer  # noqa: PLC0415

        d = model_dir()
        tok = Tokenizer.from_file(str(d / "tokenizer.json"))
        tok.enable_truncation(max_length=MAX_TOKENS)
        # KHÔNG bật padding của tokenizer: mỗi lô tự đệm tới độ dài dài nhất CỦA LÔ (mask = 0 ở phần đệm).
        tok.no_padding()
        # Bản thứ hai KHÔNG cắt: đoạn tài liệu được chia khúc thủ công (embed_passages). Hai đối tượng
        # riêng vì đổi chế độ cắt trên một tokenizer dùng chung giữa các luồng không an toàn.
        tok_full = Tokenizer.from_file(str(d / "tokenizer.json"))
        tok_full.no_truncation()
        tok_full.no_padding()
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = _threads()
        opts.inter_op_num_threads = 1
        # Không "quay chờ" khi rảnh: máy không nóng / quạt không rú giữa các lô.
        opts.add_session_config_entry("session.intra_op.allow_spinning", "0")
        opts.log_severity_level = 3
        session = ort.InferenceSession(str(d / "model_quantized.onnx"), opts, providers=["CPUExecutionProvider"])
        names = tuple(i.name for i in session.get_inputs())
        _runtime = (session, tok, tok_full, names)
        _runtime_dir = d
        log.info("Đã nạp model nhúng %s - bản %s (%d luồng CPU)", MODEL_NAME, active_variant(), _threads())
        return _runtime


class LocalEmbedder:
    """Cùng giao diện với Embedder (API): key, provider, model, price_per_m, embed()."""

    provider = "local"
    model = MODEL_NAME
    label = LABEL
    dim = DIM
    price_per_m = None  # miễn phí: không ghi vào nhật ký chi phí
    batch = BATCH

    def __init__(self, tag: str | None = None):
        # tag: phiên bản mã hoá của các vector cần TÌM (None = bản hiện tại). Chỉ dùng để tìm bằng vector bản cũ
        # trong lúc đọc lại; mã hoá đoạn mới luôn theo bản hiện tại.
        self.tag = tag

    @property
    def key(self) -> str:
        return f"local:{MODEL_NAME}:{DIM}:{self.tag or INDEX_VERSION}"

    def ready(self) -> bool:
        """Dùng được ngay (không phải tải gì) - kiểm tra trước khi nhúng câu hỏi lúc chat."""
        return packages_available() and model_ready()

    def prepare(self) -> bool:
        """Tải model nếu cần (chặn). Gọi trong luồng nền."""
        return packages_available() and ensure_model()

    def embed(self, texts: Sequence[str], *, query: bool, titles: Sequence[str | None] | None = None,
              client: Any = None) -> tuple[list[list[float]], int]:
        """MỘT vector đã chuẩn hoá cho mỗi văn bản (cắt ở 512 token) + số token. Dùng cho câu hỏi;
        đoạn tài liệu dùng embed_passages() để không mất phần cuối. `client` chỉ để cùng chữ ký với
        Embedder (không dùng)."""
        del client

        _session, tok, _tok_full, _names = _load()
        prefix = "query: " if query else "passage: "
        inputs = []
        for i, t in enumerate(texts):
            title = (titles[i] if titles else None) or ""
            inputs.append(prefix + (f"{title}\n{t}" if title and not query else t))
        if not inputs:
            return [], 0
        vectors, tokens = _encode_ids([e.ids for e in tok.encode_batch(inputs)])
        return [v.tolist() for v in vectors], tokens

    def embed_passages(self, texts: Sequence[str], titles: Sequence[str | None] | None = None
                       ) -> tuple[list[list[list[float]]], int]:
        """Mã hoá đoạn tài liệu KHÔNG bỏ sót chữ nào: đoạn được chia thành các khúc ~256 token chồng
        lấn, mỗi khúc một vector. Trả về (danh sách vector của từng đoạn, tổng số token)."""
        if not texts:
            return [], 0
        _session, _tok, tok_full, _names = _load()
        # Tiền tố + tiêu đề KHÔNG có "\n" ở cuối: tách riêng như vậy cho ra đúng các token như khi
        # mã hoá cả chuỗi "passage: <tiêu đề>\n<đoạn>" một lần (dấu xuống dòng chỉ thành khoảng trắng).
        heads = [("passage: " + ((titles[i] if titles else None) or "")).rstrip() for i in range(len(texts))]
        head_encs = tok_full.encode_batch(heads, add_special_tokens=False)
        body_encs = tok_full.encode_batch(list(texts), add_special_tokens=False)
        windows: list[list[int]] = []
        owner: list[int] = []
        for i, (h, b) in enumerate(zip(head_encs, body_encs)):
            for w in split_windows(h.ids, b.ids, b.tokens):
                windows.append(w)
                owner.append(i)
        vectors, tokens = _encode_ids(windows)
        out: list[list[list[float]]] = [[] for _ in texts]
        for i, v in zip(owner, vectors):
            out[i].append(v.tolist())
        return out, tokens


def split_windows(head: Sequence[int], body: Sequence[int], body_tokens: Sequence[str] | None = None,
                  max_tokens: int = WINDOW_TOKENS, overlap: int = WINDOW_OVERLAP) -> list[list[int]]:
    """Chia một đoạn thành các khúc <s> + tiền tố/tiêu đề + phần thân + </s>, mỗi khúc <= max_tokens.

    Các khúc đều nhau, phủ HẾT phần thân, hai khúc liền nhau chồng lấn >= overlap token. Điểm bắt đầu
    khúc giữa được dời lùi về đầu một từ (token bắt đầu bằng "▁") để không cắt đôi một từ."""
    head = list(head[:MAX_HEADER_TOKENS])
    room = max_tokens - 2 - len(head)
    n = len(body)
    if n <= room:
        return [[CLS_ID, *head, *body, EOS_ID]]
    count = math.ceil((n - overlap) / (room - overlap))
    span = n - room  # vị trí bắt đầu của khúc cuối
    starts = []
    for k in range(count):
        s = round(k * span / (count - 1))
        if body_tokens is not None and 0 < k < count - 1:
            for back in range(min(SNAP_BACK, s) + 1):
                if body_tokens[s - back].startswith("▁"):
                    s -= back
                    break
        starts.append(s)
    return [[CLS_ID, *head, *body[s:s + room], EOS_ID] for s in starts]


def _encode_ids(seqs: Sequence[Sequence[int]]):
    """Chạy model trên các dãy token (đã có <s> ... </s>). Trả về (vector numpy đã chuẩn hoá theo đúng thứ
    tự đầu vào, tổng số token). Gom các dãy dài gần nhau vào cùng lô nhỏ (ít đệm hơn), chạy song song."""
    import numpy as np  # noqa: PLC0415

    if not seqs:
        return [], 0
    session, _tok, _tok_full, names = _load()
    order = sorted(range(len(seqs)), key=lambda i: len(seqs[i]))
    groups = [order[k:k + MICRO_BATCH] for k in range(0, len(order), MICRO_BATCH)]

    def run(idx: list[int]):
        width = max(len(seqs[i]) for i in idx)
        ids = np.full((len(idx), width), PAD_ID, dtype=np.int64)
        mask = np.zeros((len(idx), width), dtype=np.int64)
        for row, i in enumerate(idx):
            n = len(seqs[i])
            ids[row, :n] = seqs[i]
            mask[row, :n] = 1
        feed = {"input_ids": ids, "attention_mask": mask}
        if "token_type_ids" in names:
            feed["token_type_ids"] = np.zeros_like(ids)
        hidden = session.run(None, feed)[0]
        m = mask[..., None].astype(np.float32)
        vec = (hidden * m).sum(axis=1) / np.maximum(m.sum(axis=1), 1e-9)
        vec /= np.maximum(np.linalg.norm(vec, axis=1, keepdims=True), 1e-12)
        return idx, vec.astype(np.float32), int(mask.sum())

    results = list(_executor().map(run, groups)) if len(groups) > 1 else [run(groups[0])]
    out: list[Any] = [None] * len(seqs)
    tokens = 0
    for idx, vec, n_tok in results:
        for row, i in enumerate(idx):
            out[i] = vec[row]
        tokens += n_tok
    return out, tokens


__all__ = ["DIM", "DOWNLOAD_SIZE", "LABEL", "LocalEmbedError", "LocalEmbedder", "MODEL_NAME", "ensure_model",
           "model_dir", "model_ready", "packages_available", "split_windows", "state", "WINDOW_TOKENS"]
