"""Mô hình nhúng (embedding) chạy NGAY TRÊN MÁY - không cần API key, không gửi tài liệu đi đâu.

Bước "mã hoá" trong kiến trúc RAG (giống NotebookLM / Gemini Notebook): mỗi đoạn tài liệu được đổi
thành một vector ý nghĩa; câu hỏi cũng vậy; đoạn nào có vector gần câu hỏi nhất là đoạn liên quan
nhất - kể cả khi không trùng từ nào ("kinh đô" vẫn tìm ra "thủ đô").

- Model: multilingual-e5-small (intfloat, giấy phép MIT), bản ONNX lượng tử hoá int8 của Xenova
  (~113 MB) + tokenizer (~16 MB). Hiểu tốt tiếng Việt và ~100 ngôn ngữ; vector 384 chiều.
- Chạy bằng onnxruntime (CPU) + tokenizers + numpy (requirements-embed.txt, start.bat tự cài).
- Tải về MỘT LẦN từ Hugging Face (đúng phiên bản đã ghim, kiểm tra SHA-256) vào backend/.models/ (bản cài bằng
  npm: ~/.researchbook/models/).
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
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import httpx

from ..config import MODELS_DIR

log = logging.getLogger("researchbook.embedding.local")

MODEL_NAME = "multilingual-e5-small"
LABEL = "Multilingual E5 Small (chạy trên máy)"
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
REPO = "Xenova/multilingual-e5-small"
REVISION = "761b726dd34fb83930e26aab4e9ac3899aa1fa78"  # ghim phiên bản: file không đổi ngầm
# tên file trên máy -> (đường dẫn trong repo, SHA-256, kích thước byte)
FILES: dict[str, tuple[str, str, int]] = {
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
}
DOWNLOAD_SIZE = sum(size for _, _, size in FILES.values())
RETRY_AFTER = 600  # giây: tải lỗi thì 10 phút sau mới thử lại (không làm phiền mạng)


class LocalEmbedError(RuntimeError):
    pass


def model_dir() -> Path:
    raw = os.getenv("LOCAL_EMBED_DIR", "").strip()
    return Path(raw).expanduser() if raw else MODELS_DIR / MODEL_NAME


_packages: bool | None = None


def packages_available() -> bool:
    """Đã cài onnxruntime + tokenizers + numpy chưa (kiểm tra nhẹ, không import)."""
    global _packages
    if _packages is None:
        _packages = all(importlib.util.find_spec(m) is not None for m in ("onnxruntime", "tokenizers", "numpy"))
    return _packages


def model_ready() -> bool:
    d = model_dir()
    try:
        return all((d / name).stat().st_size == size for name, (_, _, size) in FILES.items())
    except OSError:
        return False


# ------------------------------------------------------------------ trạng thái (cho giao diện)

_state_lock = threading.Lock()
_state: dict[str, Any] = {"phase": "idle", "downloaded": 0, "message": None, "failed_at": 0.0}


def state() -> dict[str, Any]:
    with _state_lock:
        return dict(_state)


def _set(**kw: Any) -> None:
    with _state_lock:
        _state.update(kw)


# ------------------------------------------------------------------ tải model (một lần)

_download_lock = threading.Lock()


def ensure_model() -> bool:
    """Tải model nếu chưa có (CHẶN - chỉ gọi trong luồng nền). True = sẵn sàng dùng."""
    if model_ready():
        return True
    if time.time() - float(state()["failed_at"]) < RETRY_AFTER:
        return False
    with _download_lock:
        if model_ready():
            return True
        d = model_dir()
        d.mkdir(parents=True, exist_ok=True)
        _set(phase="downloading", downloaded=0, message=None)
        done_before = 0
        try:
            with httpx.Client(timeout=httpx.Timeout(60.0, connect=20.0), follow_redirects=True) as client:
                for name, (path, sha, size) in FILES.items():
                    dest = d / name
                    if dest.is_file() and dest.stat().st_size == size:
                        done_before += size
                        continue
                    _download(client, f"https://huggingface.co/{REPO}/resolve/{REVISION}/{path}",
                              dest, sha, size, done_before)
                    done_before += size
        except Exception as exc:  # noqa: BLE001 - mất mạng, Hugging Face lỗi...: thử lại sau
            log.warning("Không tải được model nhúng chạy trên máy: %s", exc)
            _set(phase="error", failed_at=time.time(),
                 message="Chưa tải được mô hình tìm kiếm theo ý nghĩa (kiểm tra kết nối mạng). "
                         "ResearchBook vẫn tìm theo từ khoá và sẽ tự thử lại sau.")
            return False
        _set(phase="idle", downloaded=DOWNLOAD_SIZE, message=None, failed_at=0.0)
        log.info("Đã tải model nhúng %s vào %s", MODEL_NAME, d)
        return True


def _download(client: httpx.Client, url: str, dest: Path, sha: str, size: int, offset: int) -> None:
    tmp = dest.with_name(dest.name + ".part")
    h = hashlib.sha256()
    got = 0
    try:
        with client.stream("GET", url) as resp:
            if resp.status_code != 200:
                raise LocalEmbedError(f"HTTP {resp.status_code} khi tải {dest.name}")
            with tmp.open("wb") as f:
                for chunk in resp.iter_bytes(1 << 20):
                    f.write(chunk)
                    h.update(chunk)
                    got += len(chunk)
                    if got > size + (1 << 20):
                        raise LocalEmbedError(f"{dest.name} lớn bất thường")
                    _set(downloaded=offset + got)
        if got != size or h.hexdigest() != sha:
            raise LocalEmbedError(f"{dest.name} tải về không đúng (sai kích thước / mã SHA-256)")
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
    global _runtime
    if _runtime is not None:
        return _runtime
    with _load_lock:
        if _runtime is not None:
            return _runtime
        if not packages_available():
            raise LocalEmbedError("chưa cài onnxruntime / tokenizers / numpy")
        if not model_ready():
            raise LocalEmbedError("chưa tải model")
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
        log.info("Đã nạp model nhúng %s (%d luồng CPU)", MODEL_NAME, _threads())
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
