"""Bộ cài thêm (Cài đặt → Bộ cài): các phần NẶNG, tuỳ chọn, để bản cài lõi của ResearchBook nhẹ.

- Bộ đọc hiểu chạy trên máy: onnxruntime + tokenizers + numpy (và thư viện phụ của chúng) + model
  multilingual-e5-small, bản Việt–Anh–Pháp (~66 MB) hoặc đa ngôn ngữ (~129 MB), tải từ npm (kiểm tra SHA-256).
  Bản Việt–Anh–Pháp cài từ trước (gói Việt–Anh cũ) tự cập nhật: retrieval/local_embed.py (ensure_model).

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
    summary: str
    requirements: str               # tệp requirements trong backend/
    modules: tuple[str, ...]        # module cần có (kiểm tra đã cài - không import)
    download_mb: int                # ước tính dung lượng tải về
    disk_mb: int                    # ước tính dung lượng chiếm trên máy
    variant: str | None = None      # bản mô hình đọc hiểu (local_embed.VARIANTS)


EMBED_MODULES = ("onnxruntime", "tokenizers", "numpy")
# Hai bộ đọc hiểu chạy trên máy: CHỌN MỘT (cài bộ này thì mô hình của bộ kia được gỡ, thư viện dùng chung giữ nguyên).
# Cùng vector với tài liệu tiếng Việt / tiếng Anh / tiếng Pháp nên chuyển qua lại không phải đọc lại; lên bản đa ngôn
# ngữ thì chỉ đọc lại các đoạn có chữ nước ngoài (local_embed.purge_foreign_vectors).
# Dung lượng đo 12/2026 trên Windows 64-bit (Python 3.12): thư viện ~85 MB (sau khi cắt) + mô hình 66 / 129 MB
# (gói npm Việt–Anh–Pháp 1.1.0: tải ~44 MB).
ADDONS: tuple[Addon, ...] = (
    Addon("local-embed", N_("Bộ đọc hiểu chạy trên máy · Cơ bản"),
          N_("AI hiểu nghĩa câu hỏi ngay trên máy với tài liệu tiếng Việt, tiếng Anh và tiếng Pháp: miễn phí, không cần "
             "API key, tài liệu không rời khỏi máy. Bản nhẹ, đủ cho hầu hết tài liệu."),
          "requirements-embed.txt", EMBED_MODULES, 70, 150, variant="vien"),
    Addon("local-embed-multi", N_("Bộ đọc hiểu chạy trên máy · Nâng cao"),
          N_("Như bộ Cơ bản nhưng đọc hiểu cả tài liệu tiếng Trung, Tây Ban Nha, Đức, Nhật, Hàn, Nga, Ả Rập… kể cả khi "
             "bạn hỏi bằng ngôn ngữ khác. Nên cài nếu tài liệu của bạn có tiếng Trung, tiếng Tây Ban Nha hoặc tiếng "
             "Đức. Chỉ cần một trong hai bộ."),
          "requirements-embed.txt", EMBED_MODULES, 110, 215, variant="multi"),
)

# Phần không dùng khi chạy, cắt sau khi cài (đường dẫn trong site-packages). Thư mục tên "tests" của mọi thư viện
# của add-on cũng bị cắt. KHÔNG cắt numpy/testing (là API công khai của numpy).
PRUNE = ("onnxruntime/transformers", "onnxruntime/quantization", "onnxruntime/tools", "onnxruntime/datasets",
         "numpy/f2py", "numpy/_core/include", "numpy/doc")


def find(addon_id: str) -> Addon | None:
    return next((a for a in ADDONS if a.id == addon_id), None)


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
    """Thư mục dữ liệu riêng của add-on (để đo dung lượng / xoá khi gỡ). Thư mục mô hình do bên ngoài chỉ định
    (LOCAL_EMBED_DIR - bộ kiểm thử, công cụ đo) KHÔNG bao giờ thuộc về add-on: không xoá."""
    if addon.variant:
        from ..retrieval import local_embed

        if local_embed._env_dir() is not None:
            return []
        return local_embed.variant_dirs(addon.variant)   # kể cả phiên bản cũ chưa cập nhật
    return []


def _data_ready(addon: Addon) -> bool:
    if addon.variant:
        from ..retrieval import local_embed

        return local_embed.variant_ready(addon.variant)
    return True


def _fetch_data(addon: Addon, report: Callable[[str, float | None], None]) -> None:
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
    """Các bộ cài thay thế cho nhau (cùng thư viện, khác bản mô hình): chỉ giữ một."""
    return [o for o in ADDONS if o.id != addon.id and o.variant and addon.variant
            and o.requirements == addon.requirements]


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


def status(addon: Addon, foreign: list[dict] | None = None, states: dict[str, bool] | None = None) -> dict[str, Any]:
    job = _jobs.get(addon.id)
    states = states if states is not None else {a.id: installed(a) for a in ADDONS}
    is_installed = states[addon.id]
    switch_from = next((tr(o.title) for o in _alternatives(addon) if states[o.id]), None) if not is_installed else None
    size = 0
    if is_installed:
        size = sum(_dist_size(n) for n in _closure(_requirement_specs(BACKEND_DIR / addon.requirements)))
        size += sum(_dir_size(d) for d in _data_dirs(addon))
    return {
        "id": addon.id,
        "title": tr(addon.title),
        "summary": tr(addon.summary),
        "download_mb": addon.download_mb,
        "disk_mb": addon.disk_mb,
        "installed": is_installed,
        "size_mb": round(size / MB) if size else None,
        "pending_removal": addon.id in _pending(),
        "busy": job["action"] if job and job.get("running") else None,
        "step": tr(job["step"], **(job.get("step_args") or {})) if job and job.get("step") else None,
        "progress": job.get("progress") if job else None,
        "error": tr(job["error"]) if job and job.get("error") else None,
        "switch_from": switch_from,
        "hint": _hint(addon, foreign or [], states) if foreign is not None else None,
    }


def all_status() -> list[dict[str, Any]]:
    from ..db import connect
    from .doclang import foreign_sources

    conn = connect()
    try:
        foreign = foreign_sources(conn)
    except Exception:  # noqa: BLE001 - gợi ý không được làm hỏng trang
        foreign = []
    finally:
        conn.close()
    states = {a.id: installed(a) for a in ADDONS}
    return [status(a, foreign, states) for a in ADDONS]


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
        _after_change(addon)

    _start(addon, "uninstall", work)
    return tr("Đang gỡ {name}.", name=tr(addon.title))


def _remove(addon: Addon) -> None:
    names = _removable(addon)
    if names:
        _pip(["uninstall", *names])
    for d in _data_dirs(addon):
        shutil.rmtree(d, ignore_errors=True)
    _refresh_imports()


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
    """exact_gen: thế hệ ký tự của bản Việt–Anh–Pháp vừa được thay (None = thế hệ hiện tại)."""
    if addon.variant:
        from ..retrieval import local_embed

        local_embed._packages = None
        if addon.variant == "multi" and installed(addon):
            # Lên bản đa ngôn ngữ: đọc lại các đoạn có chữ nước ngoài (bản Việt–Anh–Pháp đọc chúng kém hơn).
            local_embed.purge_foreign_vectors(exact_gen)
        from ..retrieval.embedding import embed_in_background

        embed_in_background()   # sổ tay đang dùng bộ chạy trên máy đọc tiếp ngay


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


__all__ = ["ADDONS", "Addon", "AddonError", "all_status", "find", "install", "installed", "process_pending",
           "status", "uninstall"]
