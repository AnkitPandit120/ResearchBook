"""Bộ cài thêm (Cài đặt → Bộ cài): các phần NẶNG, tuỳ chọn, để bản cài lõi của ResearchBook nhẹ.

Ba bộ đọc hiểu chạy trên máy KHÁC NHAU + một bộ xếp hạng lại, mỗi bộ người dùng tự bấm cài / gỡ (không gì tự tải):
- E5 Small (multilingual-e5-small, retrieval/local_embed.py): một thẻ, CHỌN MỘT trong hai bản - Cơ bản (Việt–Anh–Pháp,
  ~66 MB, gói npm researchbook-e5-vien) hoặc Nâng cao (đa ngôn ngữ, ~129 MB, gói npm researchbook-e5-multi); cài bản
  này thì mô hình của bản kia được gỡ. Bản Cơ bản cài từ trước (gói Việt–Anh cũ) tự cập nhật: local_embed.ensure_model.
- BGE-M3 · Tốt nhất (~560 MB) và Granite 97M · Nhẹ (~118 MB): retrieval/onnx_models.py, tải từ Hugging Face.
- BGE Reranker v2 M3 (~560 MB): bộ xếp hạng lại chạy trên máy (retrieval/rerank.py), bật ở Cài đặt → Đọc hiểu nguồn.
Mọi bộ dùng chung thư viện chạy mô hình onnxruntime + tokenizers + numpy (requirements-embed.txt, ~85 MB): cài kèm bộ
đầu tiên, chỉ gỡ khi gỡ bộ cuối cùng.

Ngoài ra có bộ logo theo dịp lễ (kind="look", services/festive_logos.py): vài chục KB hình, không cần thư viện nào.

Thêm mục mới: khai báo trong ADDONS (tệp requirements riêng trong backend/ + phần dữ liệu tải thêm trong
_data_dirs / _data_ready / _fetch_data).

Cài: chạy nền (uv nếu có, không thì pip; bản cài npm không có pip thì tải uv rồi xoá ngay khi xong - services/uvtool.py)
vào CHÍNH môi trường Python đang chạy máy chủ, rồi tải phần dữ liệu (model). Cài đúng các thư viện ghi trong tệp requirements (--no-deps): thư viện phụ
mà chúng khai báo (vd. huggingface_hub của tokenizers, protobuf của onnxruntime) không dùng khi chạy, bỏ đi nhẹ hơn
~25 MB. Sau đó cắt thư mục test và công cụ cho người phát triển trong thư viện (_prune, ~14 MB). Giao diện hỏi tiến độ qua GET /api/addons.

Gỡ: xoá đúng các thư viện chỉ add-on đó cần (không đụng thư viện lõi hay của add-on khác đang cài) và phần dữ liệu đã
tải. Thư viện đang được nạp trong máy chủ (Windows khoá file .dll) thì hẹn gỡ ở lần khởi động sau
(process_pending() chạy đầu tiên lúc khởi động, trước khi có gì nạp chúng).
"""

from __future__ import annotations

import importlib
import importlib.util
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import threading
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path
from typing import Any, Callable

from ..config import BACKEND_DIR, settings
from ..i18n import N_, tr

log = logging.getLogger("researchbook.addons")

MB = 1024 * 1024
INSTALL_TIMEOUT = 30 * 60   # giây: mạng chậm vẫn đủ


@dataclass(frozen=True)
class Addon:
    id: str
    title: str
    summary: str                    # "" = mô tả của mô hình ONNX (onnx_models.OnnxModel.note)
    requirements: str               # tệp requirements trong backend/
    modules: tuple[str, ...]        # module cần có (kiểm tra đã cài - không import)
    download_mb: int                # ước tính dung lượng tải về của RIÊNG phần dữ liệu (mô hình), chưa kể thư viện
    disk_mb: int                    # ước tính dung lượng chiếm trên máy của riêng phần dữ liệu
    variant: str | None = None      # bản E5 Small (local_embed.VARIANTS)
    onnx: str | None = None         # mô hình ONNX (onnx_models.MODELS) - dung lượng tính theo tệp của mô hình
    group: str | None = None        # các mục chung MỘT thẻ, chọn một (GROUPS)
    option: str | None = None       # tên ngắn của mục trong thẻ chung
    kind: str = "embed"             # embed: bộ đọc hiểu | rerank: bộ xếp hạng lại | look: giao diện (bộ logo)


EMBED_MODULES = ("onnxruntime", "tokenizers", "numpy")
EMBED_REQUIREMENTS = "requirements-embed.txt"
# Thư viện dùng chung của mọi bộ chạy trên máy (cài kèm bộ đầu tiên). Đo 12/2026 trên Windows 64-bit (Python 3.12):
# tải ~26 MB, chiếm ~85 MB sau khi cắt (_prune).
LIBS_DOWNLOAD_MB = 26
LIBS_DISK_MB = 85
# Thẻ chung: (tên, mô tả).
GROUPS: dict[str, tuple[str, str]] = {
    "e5": (N_("E5 Small"),
           N_("AI hiểu nghĩa câu hỏi ngay trên máy: miễn phí, không cần API key, tài liệu không rời khỏi máy. Nhẹ và "
              "nhanh, chạy tốt cả trên máy yếu. Chọn một trong hai bản; đổi bản thì bản kia được gỡ.")),
}
# E5 Small: hai bản CHỌN MỘT (cài bản này thì mô hình của bản kia được gỡ, thư viện dùng chung giữ nguyên). Cùng vector
# với tài liệu tiếng Việt / tiếng Anh / tiếng Pháp nên chuyển qua lại không phải đọc lại; lên bản đa ngôn ngữ thì chỉ
# đọc lại các đoạn có chữ nước ngoài (local_embed.purge_foreign_vectors). Mô hình 66 / 129 MB trên máy (gói npm
# Việt–Anh–Pháp 1.1.0: tải ~44 MB; gói đa ngôn ngữ: ~82 MB).
# BGE-M3 / Granite / bộ xếp hạng lại: mỗi bộ một mục, cài thêm được cùng E5 Small (khác vector: mỗi sổ tay tự chọn).
ADDONS: tuple[Addon, ...] = (
    Addon("local-embed", N_("E5 Small · Cơ bản"),
          N_("Đọc hiểu tài liệu tiếng Việt, tiếng Anh và tiếng Pháp. Bản nhẹ, đủ cho hầu hết tài liệu."),
          EMBED_REQUIREMENTS, EMBED_MODULES, 44, 66, variant="vien", group="e5", option=N_("Cơ bản")),
    Addon("local-embed-multi", N_("E5 Small · Nâng cao"),
          N_("Đọc hiểu cả tài liệu tiếng Trung, Tây Ban Nha, Đức, Nhật, Hàn, Nga, Ả Rập… kể cả khi bạn hỏi bằng ngôn ngữ "
             "khác. Nên chọn nếu tài liệu của bạn có tiếng Trung, tiếng Tây Ban Nha hoặc tiếng Đức."),
          EMBED_REQUIREMENTS, EMBED_MODULES, 84, 130, variant="multi", group="e5", option=N_("Nâng cao")),
    Addon("onnx-bge-m3", N_("BGE-M3 · Tốt nhất"), "", EMBED_REQUIREMENTS, EMBED_MODULES, 0, 0, onnx="bge-m3"),
    Addon("onnx-granite-97m-r2", N_("Granite 97M · Nhẹ"), "", EMBED_REQUIREMENTS, EMBED_MODULES, 0, 0,
          onnx="granite-97m-r2"),
    Addon("onnx-bge-reranker-v2-m3", N_("BGE Reranker v2 M3"),
          N_("Đọc lại các đoạn tìm được cùng câu hỏi rồi đưa đoạn sát ý nhất lên đầu, ngay trên máy: miễn phí, không "
             "cần key, hỗ trợ tiếng Việt. Mỗi câu hỏi chờ thêm khoảng 5-10 giây. Cài xong, bật ở Cài đặt → Đọc hiểu "
             "nguồn."),
          EMBED_REQUIREMENTS, EMBED_MODULES, 0, 0, onnx="bge-reranker-v2-m3", kind="rerank"),
    Addon("festive-logos", N_("Logo theo dịp lễ"),
          N_("Logo ResearchBook đổi hình vào các ngày lễ quốc tế và ngày lễ của nước bạn. Ngày lễ được tính ngay trên "
             "máy, không gọi mạng."),
          "", (), 0, 0, kind="look"),
)

# Phần không dùng khi chạy, cắt sau khi cài (đường dẫn trong site-packages). Thư mục tên "tests" của mọi thư viện
# của add-on cũng bị cắt. KHÔNG cắt numpy/testing (là API công khai của numpy).
PRUNE = ("onnxruntime/transformers", "onnxruntime/quantization", "onnxruntime/tools", "onnxruntime/datasets",
         "numpy/f2py", "numpy/_core/include", "numpy/doc")


def find(addon_id: str) -> Addon | None:
    return next((a for a in ADDONS if a.id == addon_id), None)


def _onnx_model(addon: Addon):
    from ..retrieval import onnx_models

    return onnx_models.BY_ID[addon.onnx] if addon.onnx else None


def _own_mb(addon: Addon) -> tuple[int, int]:
    """(tải về, chiếm trên máy) của riêng phần dữ liệu, MB - chưa kể thư viện dùng chung."""
    m = _onnx_model(addon)
    if m is not None:   # tệp tải nguyên bản từ Hugging Face: tải bao nhiêu chiếm bấy nhiêu
        mb = round(m.size / MB)
        return mb, mb
    return addon.download_mb, addon.disk_mb


def download_mb(addon_id: str) -> int:
    """Dung lượng phải tải để cài mục này lúc này (kèm thư viện dùng chung nếu máy chưa có), MB."""
    addon = find(addon_id)
    if addon is None:
        return 0
    return _own_mb(addon)[0] + (0 if _packages_ready(addon) else LIBS_DOWNLOAD_MB)


def _state_dir() -> Path:
    d = settings.data_dir / "addons"
    d.mkdir(parents=True, exist_ok=True)
    return d


# ------------------------------------------------------------------ thư viện Python


def _norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


_SPEC = re.compile(r"\s*([A-Za-z0-9._-]+)\s*(?:\[([^\]]*)\])?")
_EXTRA_MARKER = re.compile(r"""\bextra\s*==\s*["']([^"']+)["']""")


def _split_spec(spec: str) -> tuple[str, frozenset[str]] | None:
    """'pypdf[crypto]>=5 ; python_version > "3"' -> ('pypdf', {'crypto'}). Tên và extra đều chuẩn hoá (PEP 503 / 685)."""
    m = _SPEC.match(spec)
    if not m:
        return None
    extras = frozenset(_norm(e.strip()) for e in (m.group(2) or "").split(",") if e.strip())
    return _norm(m.group(1)), extras


def _requirement_specs(path: Path) -> list[str]:
    """Các dòng của tệp requirements dạng 'tên' hoặc 'tên[extra,...]' (bỏ phiên bản, điều kiện máy, chú thích).
    GIỮ extra: thư viện kéo vào qua extra (vd. cryptography của pypdf[crypto]) cũng là thư viện cần dùng."""
    specs = []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return specs
    for line in lines:
        line = line.split("#", 1)[0].strip()
        if line and not line.startswith("-"):
            parsed = _split_spec(line)
            if parsed:
                name, extras = parsed
                specs.append(f"{name}[{','.join(sorted(extras))}]" if extras else name)
    return list(dict.fromkeys(specs))   # một thư viện có thể ghi nhiều dòng (theo máy)


def _requirement_names(path: Path) -> list[str]:
    return list(dict.fromkeys(s.split("[", 1)[0] for s in _requirement_specs(path)))


def _requires(name: str, extras: frozenset[str] = frozenset()) -> list[str]:
    """Thư viện mà `name` (cài kèm các extra `extras`) khai báo cần, dạng 'tên' / 'tên[extra]'.
    Dòng có điều kiện `extra == "x"` chỉ tính khi x nằm trong extras; điều kiện khác (hệ điều hành, phiên bản
    Python) không xét - giữ thừa an toàn hơn gỡ nhầm."""
    try:
        reqs = metadata.distribution(name).requires or []
    except metadata.PackageNotFoundError:
        return []
    out = []
    for r in reqs:
        spec, _, marker = r.partition(";")
        wanted = {_norm(e) for e in _EXTRA_MARKER.findall(marker)}
        if wanted and not wanted & extras:
            continue
        parsed = _split_spec(spec)
        if parsed:
            dep, dep_extras = parsed
            out.append(f"{dep}[{','.join(sorted(dep_extras))}]" if dep_extras else dep)
    return out


def _closure(roots: list[str]) -> set[str]:
    """Tên các thư viện ĐÃ CÀI mà roots cần (gồm cả roots). roots dạng 'tên' hoặc 'tên[extra,...]': phụ thuộc
    của extra được tính (pypdf[crypto] -> cryptography -> cffi -> pycparser)."""
    seen: set[tuple[str, str]] = set()   # (thư viện, extra; "" = phần chính) đã duyệt
    found: set[str] = set()
    stack = list(roots)
    while stack:
        parsed = _split_spec(stack.pop())
        if parsed is None:
            continue
        name, extras = parsed
        todo = [e for e in ("", *sorted(extras)) if (name, e) not in seen]
        if not todo:
            continue
        try:
            metadata.distribution(name)
        except metadata.PackageNotFoundError:
            continue
        seen.update((name, e) for e in todo)
        found.add(name)
        stack.extend(_requires(name, frozenset(e for e in todo if e)))
    return found


def _installed_names() -> set[str]:
    return {_norm(d.metadata["Name"]) for d in metadata.distributions() if d.metadata["Name"]}


def _removable(addon: Addon) -> list[str]:
    """Thư viện gỡ được khi gỡ add-on: thuộc add-on này và KHÔNG thư viện nào khác đang cài cần tới (thư viện lõi,
    add-on khác, bộ công cụ kiểm thử...)."""
    if not addon.requirements:
        return []
    mine = _closure(_requirement_specs(BACKEND_DIR / addon.requirements))
    if any(o.id != addon.id and o.requirements == addon.requirements and installed(o) for o in ADDONS):
        return []   # bộ cài khác dùng chung thư viện vẫn đang cài
    others = [n for n in _installed_names() if n not in mine]
    # requirements-dev.txt chỉ có ở thư mục mã nguồn (bộ kiểm thử dùng trực tiếp httpx2...), không có trong bản npm.
    keep = _closure(others + _requirement_specs(BACKEND_DIR / "requirements.txt")
                    + _requirement_specs(BACKEND_DIR / "requirements-dev.txt") + ["pip", "setuptools", "wheel"])
    return sorted(mine - keep)


def _dist_size(name: str) -> int:
    try:
        dist = metadata.distribution(name)
    except metadata.PackageNotFoundError:
        return 0
    total = 0
    for f in dist.files or []:
        try:
            total += Path(dist.locate_file(f)).stat().st_size
        except OSError:
            pass
    return total


def _dir_size(path: Path) -> int:
    total = 0
    if path.is_dir():
        for p in path.rglob("*"):
            try:
                if p.is_file():
                    total += p.stat().st_size
            except OSError:
                pass
    return total


_import_lock = threading.Lock()


def _refresh_imports() -> None:
    """Báo Python có thư viện mới cài / vừa gỡ. importlib.invalidate_caches() KHÔNG an toàn khi hai luồng gọi cùng
    lúc (KeyError khi cùng xoá một mục của sys.path_importer_cache) nên có khoá; chỉ gọi sau khi cài / gỡ."""
    with _import_lock:
        try:
            importlib.invalidate_caches()
        except (KeyError, RuntimeError):
            pass


def _packages_ready(addon: Addon) -> bool:
    # Không làm mới bộ nhớ đệm import ở đây (giao diện hỏi trạng thái mỗi giây): FileFinder tự nhận thư mục mới
    # theo thời điểm sửa; sau khi cài / gỡ đã có _refresh_imports().
    return all(importlib.util.find_spec(m) is not None for m in addon.modules)


def _loaded(addon: Addon) -> bool:
    """Máy chủ đang nạp thư viện của add-on (Windows khoá file -> chưa gỡ được ngay)."""
    return any(m in sys.modules for m in addon.modules)


def _installer(download: bool) -> list[str] | None:
    """Công cụ cài thư viện: uv nếu có, không thì pip của môi trường; bản cài npm (môi trường không có pip) thì tải uv
    khi cần cài (download=True). None: không có công cụ nào (gỡ thì tự xoá tệp, xem _remove_dists)."""
    from . import uvtool

    uv = uvtool.find()
    if uv:
        return [uv, "pip"]
    if importlib.util.find_spec("pip") is not None:
        return [sys.executable, "-m", "pip"]
    if download:
        try:
            uv = uvtool.ensure()
        except uvtool.UvError as exc:
            raise AddonError(str(exc)) from exc
        if uv:
            return [uv, "pip"]
    return None

def _pip(args: list[str]) -> None:
    cmd = _installer(download=args[0] == "install")
    if cmd is None:
        if args[0] == "uninstall":
            _remove_dists(args[1:])
            return
        raise AddonError(tr("Không tìm thấy công cụ cài thư viện. Hãy khởi động lại ResearchBook rồi thử lại."))
    if cmd[0] == sys.executable:
        full = cmd + args[:1] + ["--disable-pip-version-check"] + (["-y"] if args[0] == "uninstall" else []) + args[1:]
    else:
        full = cmd + args[:1] + ["--python", sys.executable] + args[1:]
    env = {**os.environ, "PYTHONUTF8": "1", "UV_LINK_MODE": "copy"}
    proc = subprocess.run(full, cwd=BACKEND_DIR, env=env, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=INSTALL_TIMEOUT, check=False)
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-5:]
        log.warning("Lệnh cài đặt lỗi (%s): %s", proc.returncode, " | ".join(tail))
        raise AddonError(tr("Không cài được thư viện. Kiểm tra kết nối mạng rồi thử lại."))

def _remove_dists(names: list[str]) -> None:
    """Gỡ thư viện mà không cần công cụ cài (bản cài npm đã xoá uv): xoá đúng các tệp ghi trong RECORD của thư viện -
    như pip uninstall - rồi xoá thư mục rỗng / __pycache__ còn lại. Không bao giờ xoá gì ngoài môi trường Python."""
    prefix = Path(sys.prefix).resolve()
    stop = {prefix, _site_packages().resolve()}
    for name in names:
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            continue
        files = dist.files
        if not files:
            log.warning("Không gỡ được %s: thiếu danh sách tệp (RECORD)", name)
            continue
        dirs: set[Path] = set()
        for f in files:
            p = Path(dist.locate_file(f)).resolve()
            if p in stop or not p.is_relative_to(prefix):
                continue
            if f.parts and f.parts[0].endswith(".dist-info"):
                dirs.add(Path(dist.locate_file(f.parts[0])).resolve())
            try:
                p.unlink(missing_ok=True)
            except OSError as exc:
                raise AddonError(tr("Thư viện đang được dùng. Hãy khởi động lại ResearchBook rồi gỡ lại.")) from exc
            dirs.add(p.parent)
        for d in sorted(dirs, key=lambda x: len(x.parts), reverse=True):
            cur = d
            while cur not in stop and cur.is_relative_to(prefix):
                shutil.rmtree(cur / "__pycache__", ignore_errors=True)
                if cur.name.endswith(".dist-info"):
                    shutil.rmtree(cur, ignore_errors=True)
                else:
                    try:
                        cur.rmdir()
                    except OSError:
                        break   # còn tệp của thư viện khác
                cur = cur.parent

class AddonError(RuntimeError):
    """Lỗi hiện cho người dùng. Câu luôn bọc tr(): trong luồng nền tr() trả câu tiếng Việt gốc, status() dịch lại
    lúc trả API."""


# ------------------------------------------------------------------ phần dữ liệu tải thêm


def _data_dirs(addon: Addon) -> list[Path]:
    """Thư mục dữ liệu riêng của add-on (để đo dung lượng / xoá khi gỡ). Thư mục mô hình E5 do bên ngoài chỉ định
    (LOCAL_EMBED_DIR - bộ kiểm thử, công cụ đo) KHÔNG bao giờ thuộc về add-on: không xoá. Mô hình ONNX luôn nằm trong
    thư mục riêng do ResearchBook tạo (onnx_models.model_dir), kể cả khi đặt ONNX_MODELS_DIR."""
    if addon.variant:
        from ..retrieval import local_embed

        if local_embed._env_dir() is not None:
            return []
        return local_embed.variant_dirs(addon.variant)   # kể cả phiên bản cũ chưa cập nhật
    m = _onnx_model(addon)
    if m is not None:
        from ..retrieval import onnx_models

        return [onnx_models.model_dir(m)]
    if addon.kind == "look":
        from . import festive_logos

        return festive_logos.folders()
    return []


def _data_ready(addon: Addon) -> bool:
    if addon.variant:
        from ..retrieval import local_embed

        return local_embed.variant_ready(addon.variant)
    m = _onnx_model(addon)
    if m is not None:
        from ..retrieval import onnx_models

        return onnx_models.downloaded(m)
    if addon.kind == "look":
        from . import festive_logos

        return festive_logos.ready()
    return True


def _fetch_onnx(addon: Addon, report: Callable[[str, float | None], None]) -> None:
    """Tải mô hình ONNX (Hugging Face, kiểm tra SHA-256), báo tiến độ cho thẻ ở Bộ cài."""
    from ..retrieval import onnx_models

    m = _onnx_model(addon)
    done = threading.Event()

    def watch() -> None:
        while not done.wait(0.5):
            got = int(onnx_models.state(m.id).get("downloaded") or 0)
            report(N_("Đang tải mô hình ({got}/{total} MB)"), min(1.0, got / m.size), got=got // MB,
                   total=m.size // MB)

    threading.Thread(target=watch, daemon=True).start()
    try:
        ok = onnx_models.ensure(m)
    finally:
        done.set()
    if not ok:
        if onnx_models.state(m.id).get("no_space"):
            raise AddonError(tr("Ổ đĩa không đủ chỗ trống để tải mô hình. Hãy dọn bớt rồi thử lại."))
        raise AddonError(tr("Chưa tải được mô hình. Kiểm tra kết nối mạng rồi thử lại."))


def _fetch_data(addon: Addon, report: Callable[[str, float | None], None]) -> None:
    if addon.kind == "look":
        from . import festive_logos

        report(N_("Đang tải bộ logo"), None)
        if not festive_logos.download():
            raise AddonError(tr("Chưa tải được bộ logo. Kiểm tra kết nối mạng rồi thử lại."))
        return
    if addon.onnx:
        _fetch_onnx(addon, report)
        return
    if addon.variant:
        from ..retrieval import local_embed

        local_embed._packages = None   # vừa cài thư viện: kiểm tra lại
        local_embed._set(failed_at=0.0, downloaded=0, total=0)
        done = threading.Event()

        def watch() -> None:
            while not done.wait(0.5):
                st = local_embed.state()
                got = int(st.get("downloaded") or 0)
                total = int(st.get("total") or 0) or local_embed.VARIANTS[addon.variant].size
                report(N_("Đang tải mô hình ({got}/{total} MB)"), min(1.0, got / total),
                       got=got // MB, total=total // MB)

        threading.Thread(target=watch, daemon=True).start()
        try:
            ok = local_embed.ensure_model(addon.variant)
        finally:
            done.set()
        if not ok:
            raise AddonError(tr("Chưa tải được mô hình. Kiểm tra kết nối mạng rồi thử lại."))


def _alternatives(addon: Addon) -> list[Addon]:
    """Các bản thay thế cho nhau trong cùng một thẻ (E5 Small: Cơ bản / Nâng cao): chỉ giữ một."""
    return [o for o in ADDONS if o.id != addon.id and addon.group and o.group == addon.group]


def _update_hint(variant: str) -> str | None:
    """Bộ Việt–Anh–Pháp cài từ trước còn phiên bản cũ (chưa có chữ tiếng Pháp): tự cập nhật ở lần đọc tài liệu kế tiếp
    (local_embed.ensure_model) - báo cho người dùng biết, kèm tiến độ khi đang tải."""
    from ..retrieval import local_embed

    if not local_embed.variant_outdated(variant):
        return None
    st = local_embed.state()
    if st.get("variant") == variant and st.get("phase") == "downloading":
        total = int(st.get("total") or 0) or local_embed.VARIANTS[variant].size
        return tr("Đang cập nhật lên bản mới, đọc hiểu cả tài liệu tiếng Pháp ({got}/{total} MB).",
                  got=int(st.get("downloaded") or 0) // MB, total=total // MB)
    if st.get("variant") == variant and st.get("phase") == "error":
        return tr("Chưa tải được bản mới (đọc hiểu cả tài liệu tiếng Pháp). Bản đang có vẫn dùng để tìm; ResearchBook "
                  "sẽ tự thử lại.")
    return tr("Có bản mới đọc hiểu cả tài liệu tiếng Pháp: ResearchBook tự tải về và cập nhật khi cần dùng.")


def _hint(addon: Addon, foreign: list[dict], states: dict[str, bool]) -> str | None:
    """Gợi ý theo tài liệu thật của người dùng (tài liệu có chữ nước ngoài hay chỉ tiếng Việt / Anh / Pháp)."""
    if addon.variant == "multi":
        if foreign and not states[addon.id]:
            first = foreign[0]
            more = len({f["notebook_id"] for f in foreign}) - 1
            lang = tr(first["lang"])   # sources.lang_note: nhãn tiếng Việt (retrieval/vien.py LABELS)
            if more > 0:
                return tr("Nên cài: sổ tay “{title}” và {n} sổ tay khác có tài liệu {lang}. Bộ Cơ bản đọc loại "
                          "tài liệu này kém hơn.", title=first["notebook_title"], n=more, lang=lang)
            return tr("Nên cài: sổ tay “{title}” có tài liệu {lang}. Bộ Cơ bản đọc loại tài liệu này kém hơn.",
                      title=first["notebook_title"], lang=lang)
        if not foreign and states[addon.id]:
            from ..retrieval import local_embed

            lighter = (local_embed.VARIANTS["multi"].size - local_embed.VARIANTS["vien"].size) / MB
            return tr("Tài liệu của bạn đều là tiếng Việt, tiếng Anh hoặc tiếng Pháp: bộ Cơ bản là đủ và nhẹ "
                      "hơn khoảng {size} MB.", size=round(lighter))
    if addon.variant == "vien":
        if states[addon.id]:
            return _update_hint(addon.variant)
        if foreign:
            return tr("Một số tài liệu có {lang}: nên dùng bộ Nâng cao.", lang=tr(foreign[0]["lang"]))
    return None


# ------------------------------------------------------------------ trạng thái + cài / gỡ

_lock = threading.Lock()
_jobs: dict[str, dict[str, Any]] = {}   # add-on -> {"action", "step", "step_args", "progress", "error"}
# step / error lưu câu tiếng Việt gốc (luồng nền không biết ngôn ngữ của request), dịch bằng tr() ở status().


def _pending_file() -> Path:
    return _state_dir() / "pending.json"


def _pending() -> list[str]:
    try:
        data = json.loads(_pending_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [x for x in data.get("remove", []) if isinstance(x, str)] if isinstance(data, dict) else []


def _set_pending(ids: list[str]) -> None:
    path = _pending_file()
    if ids:
        path.write_text(json.dumps({"remove": sorted(set(ids))}), encoding="utf-8")
    elif path.exists():
        path.unlink()


def installed(addon: Addon) -> bool:
    return _packages_ready(addon) and _data_ready(addon)


def _shares_libs(addon: Addon, states: dict[str, bool]) -> bool:
    """Còn mục khác đã cài dùng chung thư viện (gỡ mục này thì thư viện ở lại)."""
    return any(o.id != addon.id and o.requirements == addon.requirements and states[o.id] for o in ADDONS)


def _used_by(conn: Any, states: dict[str, bool]) -> dict[str, list[str]]:
    """Mã mục -> tên các sổ tay đang đọc / tìm bằng bộ đọc hiểu của mục đó lúc này (để hỏi lại trước khi gỡ)."""
    from ..retrieval import choice, local_embed, onnx_models
    from ..retrieval.local_embed import LocalEmbedder

    by_key: dict[str, str] = {}   # định danh vector -> mã mục
    active = local_embed.active_variant()
    for a in ADDONS:
        if not states[a.id] or a.kind != "embed":
            continue
        if a.variant and a.variant == active:
            by_key[LocalEmbedder().key] = a.id
        elif a.onnx:
            by_key[onnx_models.OnnxEmbedder(onnx_models.BY_ID[a.onnx]).key] = a.id
    if not by_key:
        return {}
    titles = {r[0]: r[1] for r in conn.execute("SELECT id, title FROM notebooks")}
    out: dict[str, list[str]] = {}
    for vkey, notebook_ids in choice.in_use(conn).items():
        if vkey in by_key:
            out[by_key[vkey]] = sorted(titles.get(n) or "" for n in notebook_ids)
    return out


def _context(full: bool = True) -> dict[str, Any]:
    """Thông tin chung cho trạng thái các mục: đã cài chưa; với full: gợi ý theo tài liệu, sổ tay đang dùng từng bộ,
    bộ xếp hạng lại đang bật."""
    # Chụp việc đang chạy TRƯỚC khi xem đã cài chưa: việc xong ở giữa hai bước thì lần này vẫn báo "đang cài" và giao diện
    # hỏi lại. Làm ngược lại sẽ có lúc báo "chưa cài, không bận" dù vừa cài xong, và giao diện thôi không hỏi nữa.
    with _lock:
        jobs = {k: dict(v) for k, v in _jobs.items()}
    ctx: dict[str, Any] = {"jobs": jobs, "states": {a.id: installed(a) for a in ADDONS}, "foreign": None, "used": {},
                           "rerank": None, "libs": {}}
    if not full:
        return ctx
    from ..db import connect
    from .ai_config import load_rerank
    from .doclang import foreign_sources

    conn = connect()
    try:
        try:
            ctx["foreign"] = foreign_sources(conn)
        except Exception:  # noqa: BLE001 - gợi ý không được làm hỏng trang
            ctx["foreign"] = []
        try:
            ctx["used"] = _used_by(conn, ctx["states"])
        except Exception:  # noqa: BLE001
            log.debug("Không đọc được sổ tay đang dùng bộ đọc hiểu", exc_info=True)
    finally:
        conn.close()
    try:
        ctx["rerank"] = load_rerank()
    except Exception:  # noqa: BLE001
        pass
    return ctx


def _libs_size(addon: Addon, ctx: dict[str, Any]) -> int:
    cache = ctx["libs"]
    if addon.requirements not in cache:
        cache[addon.requirements] = sum(_dist_size(n) for n in
                                        _closure(_requirement_specs(BACKEND_DIR / addon.requirements)))
    return cache[addon.requirements]


def status(addon: Addon, ctx: dict[str, Any] | None = None) -> dict[str, Any]:
    ctx = ctx or _context(full=False)
    states = ctx["states"]
    job = ctx["jobs"].get(addon.id)
    is_installed = states[addon.id]
    switch_from = next((tr(o.title) for o in _alternatives(addon) if states[o.id]), None) if not is_installed else None
    size = 0
    if is_installed:
        # Dung lượng lấy lại được khi gỡ: mô hình, cộng thư viện dùng chung nếu không còn mục nào khác cần.
        size = sum(_dir_size(d) for d in _data_dirs(addon))
        if not _shares_libs(addon, states):
            size += _libs_size(addon, ctx)
    own_download, own_disk = _own_mb(addon)
    libs = _packages_ready(addon)
    m = _onnx_model(addon)
    kb: tuple[int, int] | None = None   # bộ rất nhẹ: hiện dung lượng theo KB
    if addon.kind == "look":
        from . import festive_logos

        kb = (festive_logos.DOWNLOAD_KB, round(size / 1024) if size else festive_logos.DISK_KB)
    group = GROUPS.get(addon.group or "")
    return {
        "id": addon.id,
        "title": tr(addon.title),
        "summary": tr(addon.summary or (m.note if m else "")),
        "download_mb": own_download + (0 if libs else LIBS_DOWNLOAD_MB),
        "disk_mb": own_disk + (0 if libs else LIBS_DISK_MB),
        "installed": is_installed,
        "size_mb": round(size / MB) if size else None,
        "download_kb": kb[0] if kb else None,
        "disk_kb": kb[1] if kb else None,
        "pending_removal": addon.id in _pending(),
        "busy": job["action"] if job and job.get("running") else None,
        "step": tr(job["step"], **(job.get("step_args") or {})) if job and job.get("step") else None,
        "progress": job.get("progress") if job else None,
        "error": tr(job["error"]) if job and job.get("error") else None,
        "switch_from": switch_from,
        "hint": _hint(addon, ctx["foreign"], states) if ctx["foreign"] is not None else None,
        "kind": addon.kind,
        "group": addon.group,
        "group_title": tr(group[0]) if group else None,
        "group_summary": tr(group[1]) if group else None,
        "option": tr(addon.option) if addon.option else None,
        "used_by": ctx["used"].get(addon.id, []),
        "rerank_on": bool(m is not None and addon.kind == "rerank" and ctx["rerank"] == f"onnx:{m.id}"),
    }


def all_status() -> list[dict[str, Any]]:
    ctx = _context()
    return [status(a, ctx) for a in ADDONS]


def _run_job(addon: Addon, action: str, work: Callable[[Callable[[str, float | None], None]], None]) -> None:
    def report(step: str, progress: float | None, **args: Any) -> None:
        with _lock:
            _jobs[addon.id].update(step=step, step_args=args, progress=progress)

    try:
        work(report)
        with _lock:
            _jobs[addon.id] = {"action": action, "running": False, "step": None, "progress": None, "error": None}
    except AddonError as exc:
        with _lock:
            _jobs[addon.id] = {"action": action, "running": False, "step": None, "progress": None,
                               "error": str(exc)}
    except Exception:  # noqa: BLE001
        log.exception("Lỗi khi %s %s", action, addon.id)
        with _lock:
            _jobs[addon.id] = {"action": action, "running": False, "step": None, "progress": None,
                               "error": N_("Có lỗi khi cài đặt. Hãy thử lại.")}


def _start(addon: Addon, action: str, work: Callable[[Callable[[str, float | None], None]], None]) -> None:
    with _lock:
        if any(j.get("running") for j in _jobs.values()):
            raise AddonError(tr("Đang cài / gỡ một mục khác, hãy đợi xong."))
        _jobs[addon.id] = {"action": action, "running": True, "step": N_("Đang chuẩn bị"), "progress": None,
                           "error": None}
    threading.Thread(target=_run_job, args=(addon, action, work), daemon=True, name=f"addon-{addon.id}").start()


def install(addon_id: str) -> None:
    addon = find(addon_id)
    if addon is None:
        raise AddonError(tr("Không có mục này."))
    pending = _pending()
    if addon.id in pending:  # đổi ý: bỏ hẹn gỡ
        _set_pending([x for x in pending if x != addon.id])
        if installed(addon):
            return

    def work(report: Callable[[str, float | None], None]) -> None:
        if not _packages_ready(addon):
            report(N_("Đang tải và cài thư viện"), None)
            try:
                _pip(["install", "--no-deps", "-r", str(BACKEND_DIR / addon.requirements)])
            finally:
                from . import uvtool

                uvtool.release()   # công cụ cài tự tải: xoá ngay, lần sau cần thì tải lại
            _refresh_imports()
            _prune(addon)
            if not _packages_ready(addon):
                raise AddonError(tr("Đã cài nhưng chưa dùng được. Hãy khởi động lại ResearchBook rồi thử lại."))
            _libraries_changed()
        if not _data_ready(addon):
            _fetch_data(addon, report)
        exact_gen = None
        if addon.variant:
            from ..retrieval import local_embed

            local_embed.set_preferred(addon.variant)
            # Bộ vừa dùng (sắp gỡ) đọc giống hệt bản đầy đủ tới thế hệ ký tự nào (gói Việt–Anh cũ: chưa có tiếng Pháp).
            exact_gen = next((local_embed.variant_gen(o.variant) for o in _alternatives(addon)
                              if o.variant and local_embed.variant_ready(o.variant)), None)
        for other in _alternatives(addon):   # chỉ giữ một bộ: gỡ mô hình của bộ kia (thư viện dùng chung giữ nguyên)
            for d in _data_dirs(other):
                shutil.rmtree(d, ignore_errors=True)
        _after_change(addon, exact_gen=exact_gen)

    _start(addon, "install", work)


def uninstall(addon_id: str) -> str:
    """Gỡ ngay nếu được; thư viện đang được dùng thì hẹn gỡ ở lần khởi động sau. Trả về thông báo."""
    addon = find(addon_id)
    if addon is None:
        raise AddonError(tr("Không có mục này."))
    if _removable(addon) and _loaded(addon):
        _set_pending(_pending() + [addon.id])
        return tr("{name} đang được dùng: sẽ gỡ khi ResearchBook khởi động lại.", name=tr(addon.title))

    def work(report: Callable[[str, float | None], None]) -> None:
        report(N_("Đang gỡ"), None)
        _remove(addon)
        if addon.onnx and any(d.exists() for d in _data_dirs(addon)):
            # Tệp mô hình đang mở (Windows khoá tệp khi đang đọc tài liệu / xếp hạng): xoá nốt lúc khởi động lại.
            _set_pending(_pending() + [addon.id])
        _after_change(addon)

    _start(addon, "uninstall", work)
    return tr("Đang gỡ {name}.", name=tr(addon.title))


def _libraries_changed() -> None:
    """Vừa cài / gỡ thư viện dùng chung: các phần nhớ sẵn "đã cài thư viện chưa" phải kiểm tra lại."""
    from ..retrieval import local_embed

    local_embed._packages = None


def _remove(addon: Addon) -> None:
    names = _removable(addon)
    if names:
        _pip(["uninstall", *names])
    m = _onnx_model(addon)
    if m is not None:
        from ..retrieval import onnx_models

        onnx_models.forget(m)   # bỏ phiên chạy trong bộ nhớ để xoá được tệp mô hình
    for d in _data_dirs(addon):
        shutil.rmtree(d, ignore_errors=True)
    _refresh_imports()
    if names:
        _libraries_changed()


def _site_packages() -> Path:
    import sysconfig

    return Path(sysconfig.get_paths()["purelib"])


def _prune(addon: Addon) -> int:
    """Cắt thư mục test / công cụ cho người phát triển của các thư viện add-on (không dùng khi chạy). Trả về số byte."""
    sp = _site_packages()
    freed = 0
    targets = [sp / x for x in PRUNE]
    for mod in addon.modules:
        root = sp / mod
        if root.is_dir():
            targets += [d for d in root.rglob("tests") if d.is_dir()]
    for d in targets:
        if d.is_dir():
            freed += _dir_size(d)
            shutil.rmtree(d, ignore_errors=True)
    return freed


def _after_change(addon: Addon, exact_gen: int | None = None) -> None:
    """Sau khi cài / gỡ. exact_gen: thế hệ ký tự của bản Việt–Anh–Pháp vừa được thay (None = thế hệ hiện tại)."""
    _libraries_changed()
    if addon.variant == "multi" and installed(addon):
        from ..retrieval import local_embed

        # Lên bản đa ngôn ngữ: đọc lại các đoạn có chữ nước ngoài (bản Việt–Anh–Pháp đọc chúng kém hơn).
        local_embed.purge_foreign_vectors(exact_gen)
    if addon.kind == "embed":
        from ..retrieval.embedding import embed_in_background

        # Sổ tay chọn bộ vừa cài đọc tiếp ngay; sổ tay đang dùng bộ vừa gỡ chuyển sang bộ mặc định và đọc bằng nó.
        embed_in_background()


def process_pending() -> None:
    """Chạy lúc máy chủ khởi động (trước khi có gì nạp thư viện của add-on): gỡ các mục đã hẹn."""
    from ..retrieval import local_embed

    local_embed.drop_superseded()
    ids = _pending()
    if not ids:
        return
    left = []
    for addon_id in ids:
        addon = find(addon_id)
        if addon is None:
            continue
        if _loaded(addon):
            left.append(addon_id)
            continue
        try:
            _remove(addon)
            log.info("Đã gỡ %s (hẹn từ lần trước)", addon.title)
        except AddonError as exc:
            log.warning("Chưa gỡ được %s: %s", addon.title, exc)
            left.append(addon_id)
    _set_pending(left)


__all__ = ["ADDONS", "Addon", "AddonError", "GROUPS", "all_status", "download_mb", "find", "install", "installed",
           "process_pending", "status", "uninstall"]
