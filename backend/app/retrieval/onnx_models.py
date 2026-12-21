"""Các bộ chạy trên máy dạng ONNX tải từ Hugging Face (ghim phiên bản, kiểm tra SHA-256): BGE-M3, Granite 97M (đọc
hiểu) và BGE Reranker v2 M3 (xếp hạng lại).

Mỗi bộ là MỘT mục riêng ở Cài đặt → Bộ cài (services/addons.py): chỉ tải khi người dùng bấm cài, gỡ thì xoá thư mục
mô hình. KHÔNG BAO GIỜ tự tải (kể cả khi chọn bộ chưa cài cho sổ tay / xếp hạng lại: bộ đó báo "Chưa cài" kèm dung
lượng, sổ tay dùng bộ mặc định). Bản 1.9.10 từng tự tải BGE-M3 + Granite lúc khởi động: bản sau dọn một lần các mô
hình không ai dùng (services/cleanup.py, drop_unused_onnx_models).
"""

from __future__ import annotations

import hashlib
import importlib.util
import logging
import math
import os
import shutil
import threading
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from ..config import MODELS_DIR
from ..i18n import N_, tr

log = logging.getLogger("researchbook.onnx")

ONNX = "onnx"
BATCH = 8
FREE_SPACE_MARGIN = 512 * 1024 * 1024
HF = "https://huggingface.co"


@dataclass(frozen=True)
class RemoteFile:
    path: str
    sha256: str
    size: int


@dataclass(frozen=True)
class OnnxModel:
    id: str
    kind: str
    label: str
    note: str
    repo: str
    revision: str
    files: dict[str, RemoteFile]
    license: str
    dim: int = 0
    max_tokens: int = 512
    context_tokens: int = 512

    @property
    def dirname(self) -> str:
        return f"{self.id}-{self.revision[:8]}"

    @property
    def size(self) -> int:
        return sum(f.size for f in self.files.values())

    @property
    def addon(self) -> str:
        """Mã mục ở Cài đặt → Bộ cài (services/addons.py) cài / gỡ mô hình này."""
        return f"onnx-{self.id}"

    def url(self, name: str) -> str:
        return f"{HF}/{self.repo}/resolve/{self.revision}/{self.files[name].path}"


# note: mô tả hiện ở thẻ của mục trong Cài đặt → Bộ cài (bộ đọc hiểu) / ở danh sách xếp hạng lại (bộ xếp hạng lại).
MODELS: tuple[OnnxModel, ...] = (
    OnnxModel(
        "bge-m3", "embed", N_("BGE-M3 · Tốt nhất (chạy trên máy)"),
        N_("Đọc hiểu tiếng Việt và hơn 100 ngôn ngữ tốt nhất trong các bộ chạy trên máy, đọc trọn cả đoạn dài. Nặng: "
           "đọc tài liệu chậm hơn bộ nhẹ khoảng 3 lần."),
        "Xenova/bge-m3", "4de13258303883538bd53b696b452bf8099f0858",
        {"model.onnx": RemoteFile("onnx/model_quantized.onnx",
                                  "0826f8c1ab9edf1801db86c61919d4d108e8bfc0b809ec823ad366882ff0b77d", 569694530),
         "tokenizer.json": RemoteFile("tokenizer.json",
                                      "6710678b12670bc442b99edc952c4d996ae309a7020c1fa0096dd245c2faf790", 17082821)},
        "MIT", dim=1024, max_tokens=1024, context_tokens=8192,
    ),
    OnnxModel(
        "granite-97m-r2", "embed", N_("Granite 97M · Nhẹ (chạy trên máy)"),
        N_("Nhẹ và nhanh, có hỗ trợ tiếng Việt và nhiều ngôn ngữ khác; tìm tốt hơn bộ E5 Small cùng cỡ."),
        "ibm-granite/granite-embedding-97m-multilingual-r2", "d0638e6c9b1f30388df3fd3187951b547c422883",
        {"model.onnx": RemoteFile("onnx/model_quint8_avx2.onnx",
                                  "a6022dd8220ea6f6595562a1328ee216f4a94faa55362f2f4747c80f1e78772e", 98247878),
         "tokenizer.json": RemoteFile("tokenizer.json",
                                      "4f2842d568e2724370aec203652a42ac783c7937f8347a1a2cc7506d71f1582f", 25301672)},
        "Apache-2.0", dim=384, max_tokens=1024, context_tokens=32768,
    ),
    OnnxModel(
        "bge-reranker-v2-m3", "rerank", N_("BGE Reranker v2 M3 (chạy trên máy)"),
        N_("Miễn phí, không cần key, hỗ trợ tiếng Việt. Xếp lại 12 đoạn đầu nên mỗi câu hỏi chờ thêm khoảng 5-10 "
           "giây."),
        "onnx-community/bge-reranker-v2-m3-ONNX", "6f5ff65298512715a1e669753bc754d2bc8f367b",
        {"model.onnx": RemoteFile("onnx/model_quantized.onnx",
                                  "912fc1215c2dbff6499700534bd8d31253af01573861abbfc43afd1fab6cce5d", 570727094),
         "tokenizer.json": RemoteFile("tokenizer.json",
                                      "8bf8afbfd11306bd872018c53bfdf2e160a56f8edbcf49933324404791c148d3", 17082900)},
        "Apache-2.0", max_tokens=512, context_tokens=8192,
    ),
)
BY_ID = {m.id: m for m in MODELS}


def find(model_id: str | None) -> OnnxModel | None:
    return BY_ID.get(model_id or "")


class OnnxError(RuntimeError):
    pass


class NoSpaceError(OnnxError):
    """Ổ đĩa không đủ chỗ để tải mô hình."""


def env_root() -> Path | None:
    """Thư mục mô hình do bên ngoài chỉ định (ONNX_MODELS_DIR - bộ kiểm thử, công cụ đo)."""
    raw = os.getenv("ONNX_MODELS_DIR", "").strip()
    return Path(raw).expanduser() if raw else None


def root() -> Path:
    return env_root() or MODELS_DIR


def model_dir(m: OnnxModel) -> Path:
    return root() / m.dirname


def packages_available() -> bool:
    return all(importlib.util.find_spec(n) is not None for n in ("onnxruntime", "tokenizers", "numpy"))


def downloaded(m: OnnxModel) -> bool:
    d = model_dir(m)
    try:
        return all((d / name).stat().st_size == f.size for name, f in m.files.items())
    except OSError:
        return False


def ready(m: OnnxModel) -> bool:
    """Đã cài (Cài đặt → Bộ cài): có thư viện chạy mô hình và đủ tệp mô hình."""
    return packages_available() and downloaded(m)


_state: dict[str, dict[str, Any]] = {}
_state_lock = threading.Lock()


def state(model_id: str) -> dict[str, Any]:
    with _state_lock:
        return dict(_state.get(model_id, {}))


def _set(model_id: str, **kw: Any) -> None:
    with _state_lock:
        _state.setdefault(model_id, {}).update(kw)


def unavailable_reason(m: OnnxModel) -> str | None:
    """Vì sao chưa dùng được (None = đã cài). Không bao giờ tự tải: chỉ dẫn tới Cài đặt → Bộ cài, kèm dung lượng."""
    if ready(m):
        return None
    st = state(m.id)
    if st.get("phase") == "downloading":
        return tr("Đang tải mô hình về máy ({got}/{total} MB).", got=int(st.get("downloaded") or 0) >> 20,
                  total=m.size >> 20)
    from ..services.addons import download_mb

    return tr("Chưa cài (tải về khoảng {mb} MB): cài ở Cài đặt → Bộ cài.", mb=download_mb(m.addon))


def _fetch(client: httpx.Client, m: OnnxModel, name: str, dest: Path, offset: int) -> None:
    f = m.files[name]
    tmp = dest.with_name(dest.name + ".part")
    h = hashlib.sha256()
    got = 0
    try:
        with client.stream("GET", m.url(name)) as resp:
            if resp.status_code != 200:
                raise OnnxError(f"HTTP {resp.status_code} ({name})")
            with tmp.open("wb") as out:
                for chunk in resp.iter_bytes(1 << 20):
                    out.write(chunk)
                    h.update(chunk)
                    got += len(chunk)
                    if got > f.size:
                        raise OnnxError(f"{name}: size")
                    _set(m.id, downloaded=offset + got)
        if got != f.size or h.hexdigest() != f.sha256:
            raise OnnxError(f"{name}: sha256")
        os.replace(tmp, dest)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def ensure(m: OnnxModel, transport: httpx.BaseTransport | None = None) -> bool:
    """Tải mô hình (CHẶN). CHỈ gọi khi người dùng bấm cài ở Cài đặt → Bộ cài (services/addons.py, luồng nền).
    Tệp đã tải đúng thì giữ (tải tiếp phần còn thiếu); sai SHA-256 thì bỏ."""
    if downloaded(m):
        _set(m.id, phase="ready", error=None, no_space=False)
        return True
    d = model_dir(m)
    try:
        d.mkdir(parents=True, exist_ok=True)
        missing = [n for n, f in m.files.items() if not ((d / n).is_file() and (d / n).stat().st_size == f.size)]
        need = sum(m.files[n].size for n in missing)
        if shutil.disk_usage(d).free < need + FREE_SPACE_MARGIN:
            raise NoSpaceError(tr("không đủ dung lượng ổ đĩa (cần ~{mb} MB).", mb=need >> 20))
        offset = sum(f.size for n, f in m.files.items() if n not in missing)
        _set(m.id, phase="downloading", downloaded=offset, total=m.size, error=None, no_space=False)
        with httpx.Client(timeout=httpx.Timeout(60, read=120), follow_redirects=True, transport=transport) as client:
            for name in missing:
                _fetch(client, m, name, d / name, offset)
                offset += m.files[name].size
    except (OnnxError, OSError, httpx.HTTPError) as exc:
        message = str(exc) if isinstance(exc, OnnxError) else tr("kiểm tra kết nối mạng rồi thử lại.")
        log.warning("Không tải được mô hình %s: %s", m.id, exc)
        _set(m.id, phase="error", error=message, no_space=isinstance(exc, NoSpaceError))
        return False
    _set(m.id, phase="ready", error=None, no_space=False)
    log.info("Đã tải mô hình %s vào %s", m.id, d)
    return True


def forget(m: OnnxModel) -> None:
    """Sắp gỡ mô hình: bỏ phiên chạy đang giữ trong bộ nhớ (để xoá được tệp) và trạng thái tải cũ."""
    with _load_lock:
        _runtime.pop(m.id, None)
    with _state_lock:
        _state.pop(m.id, None)


_runtime: dict[str, tuple[Any, Any, tuple[str, ...]]] = {}
_load_lock = threading.Lock()
_run_lock = threading.Lock()


def _threads() -> int:
    return max(2, min(8, (os.cpu_count() or 4) // 2))


def _load(m: OnnxModel) -> tuple[Any, Any, tuple[str, ...]]:
    rt = _runtime.get(m.id)
    if rt is not None:
        return rt
    with _load_lock:
        rt = _runtime.get(m.id)
        if rt is not None:
            return rt
        if not ready(m):
            raise OnnxError(f"{m.id} not ready")
        import onnxruntime as ort  # noqa: PLC0415
        from tokenizers import Tokenizer  # noqa: PLC0415

        d = model_dir(m)
        tok = Tokenizer.from_file(str(d / "tokenizer.json"))
        tok.enable_truncation(max_length=m.max_tokens)
        tok.no_padding()
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = _threads()
        opts.inter_op_num_threads = 1
        session = ort.InferenceSession(str(d / "model.onnx"), opts, providers=["CPUExecutionProvider"])
        names = tuple(i.name for i in session.get_inputs())
        rt = (session, tok, names)
        _runtime[m.id] = rt
        return rt


def _run(m: OnnxModel, encodings: list) -> Any:
    import numpy as np  # noqa: PLC0415

    session, _, names = _load(m)
    width = max(len(e.ids) for e in encodings)
    ids = np.full((len(encodings), width), _pad_id(m), dtype=np.int64)
    mask = np.zeros((len(encodings), width), dtype=np.int64)
    for i, e in enumerate(encodings):
        ids[i, :len(e.ids)] = e.ids
        mask[i, :len(e.ids)] = 1
    feed = {"input_ids": ids, "attention_mask": mask}
    if "token_type_ids" in names:
        feed["token_type_ids"] = np.zeros_like(ids)
    with _run_lock:
        return session.run(None, {k: v for k, v in feed.items() if k in names})[0]


def _pad_id(m: OnnxModel) -> int:
    _, tok, _ = _load(m)
    for token in ("<pad>", "[PAD]", "<|pad|>"):
        pid = tok.token_to_id(token)
        if pid is not None:
            return pid
    return 0


def _batches(lengths: Sequence[int]) -> list[list[int]]:
    order = sorted(range(len(lengths)), key=lambda i: lengths[i])
    return [order[i:i + BATCH] for i in range(0, len(order), BATCH)]


def embed_texts(m: OnnxModel, texts: Sequence[str]) -> tuple[list[list[float]], int]:
    import numpy as np  # noqa: PLC0415

    _, tok, _ = _load(m)
    encodings = tok.encode_batch(list(texts))
    tokens = sum(len(e.ids) for e in encodings)
    out: list[list[float] | None] = [None] * len(texts)
    for group in _batches([len(e.ids) for e in encodings]):
        hidden = _run(m, [encodings[i] for i in group])
        vecs = hidden[:, 0, :] if hidden.ndim == 3 else hidden
        norms = np.linalg.norm(vecs, axis=1, keepdims=True)
        vecs = vecs / np.maximum(norms, 1e-12)
        for row, i in enumerate(group):
            out[i] = vecs[row].astype(float).tolist()
    return [v for v in out if v is not None], tokens


def rerank_scores(m: OnnxModel, query: str, docs: Sequence[str]) -> tuple[list[float], int]:
    _, tok, _ = _load(m)
    encodings = tok.encode_batch([(query, d) for d in docs])
    tokens = sum(len(e.ids) for e in encodings)
    scores = [0.0] * len(docs)
    for group in _batches([len(e.ids) for e in encodings]):
        logits = _run(m, [encodings[i] for i in group]).reshape(len(group), -1)[:, 0]
        for row, i in enumerate(group):
            scores[i] = 1.0 / (1.0 + math.exp(-float(logits[row])))
    return scores, tokens


@dataclass
class OnnxEmbedder:
    spec_model: OnnxModel
    provider: str = ONNX
    price_per_m: float | None = None
    truncate: bool = False
    contextual: bool = False
    batch: int = BATCH * 2
    base_url: str = field(default="", repr=False)

    @property
    def model(self) -> str:
        return self.spec_model.id

    @property
    def dim(self) -> int:
        return self.spec_model.dim

    @property
    def key(self) -> str:
        return f"{ONNX}:{self.spec_model.id}:{self.spec_model.dim}"

    @property
    def who(self) -> str:
        return tr(self.spec_model.label)

    def ready(self) -> bool:
        return ready(self.spec_model)

    def prepare(self) -> bool:
        """Không bao giờ tải: chưa cài (Cài đặt → Bộ cài) thì sổ tay chưa đọc được bằng bộ này."""
        return ready(self.spec_model)

    def embed(self, texts: Sequence[str], *, query: bool, titles: Sequence[str | None] | None = None,
              client: Any = None) -> tuple[list[list[float]], int]:
        docs = [f"{titles[i]}\n\n{t}" if titles and titles[i] else t for i, t in enumerate(texts)]
        return embed_texts(self.spec_model, docs)


__all__ = ["BY_ID", "MODELS", "ONNX", "NoSpaceError", "OnnxEmbedder", "OnnxError", "OnnxModel", "downloaded",
           "embed_texts", "ensure", "env_root", "find", "forget", "model_dir", "packages_available", "ready",
           "rerank_scores", "root", "state", "unavailable_reason"]
