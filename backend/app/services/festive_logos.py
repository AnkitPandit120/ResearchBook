"""Bộ logo theo dịp lễ (Cài đặt → Bộ cài → Logo theo dịp lễ): 63 hình SVG, chỉ tải khi người dùng bấm cài.

Hình nằm trong gói npm researchbook-festive-logos (packages/researchbook-festive-logos, chuẩn bị bằng
scripts/pack_festive_logos.mjs). Gói có manifest.json ghi SHA-256 từng hình; ở đây chỉ ghim SHA-256 của manifest.json nên
mọi hình đều được kiểm tra. Giải nén vào <dữ liệu>/addons/festive-logos-<phiên bản>/NN.svg.

Máy chủ chỉ giữ và phát hình (GET /holiday-logos/NN.svg). Hôm nay dùng hình nào do giao diện tự tính theo ngày và múi
giờ của máy người xem: frontend/src/lib/holidays.ts.
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
import os
import re
import shutil
import tarfile
from pathlib import Path

import httpx

from ..config import settings

log = logging.getLogger("researchbook.festive_logos")

NPM_PACKAGE = "researchbook-festive-logos"
VERSION = "1.0.0"
MANIFEST_SHA256 = "3ac3bc36c667ed1a90c919effc7654af0ea660a917e7e0a7cc74cd1a05f65959"
REGISTRY = "https://registry.npmjs.org"   # đổi được bằng RESEARCHBOOK_REGISTRY
DOWNLOAD_KB = 27                           # ước tính, hiện ở Bộ cài trước khi tải
DISK_KB = 235
MAX_BYTES = 5 * 1024 * 1024                # gói thật chưa tới 30 KB: lớn hơn hẳn là sai gói
_PREFIX = "festive-logos-"
_NAME = re.compile(r"\d{2}\.svg")


class FestiveLogosError(RuntimeError):
    """Chỉ ghi log; người dùng thấy câu chung ở addons._fetch_data."""


def folder() -> Path:
    return settings.data_dir / "addons" / f"{_PREFIX}{VERSION}"


def folders() -> list[Path]:
    """Mọi thư mục của bộ logo, kể cả phiên bản cũ và phần giải nén dở (đo dung lượng / xoá khi gỡ)."""
    root = settings.data_dir / "addons"
    return sorted(d for d in root.glob(f"{_PREFIX}*") if d.is_dir()) if root.is_dir() else []


def ready() -> bool:
    # Thư mục chỉ xuất hiện khi mọi hình đã kiểm tra xong (download() đổi tên một lần ở bước cuối).
    return (folder() / "00.svg").is_file()


def path(name: str) -> Path | None:
    """Tệp hình theo tên NN.svg; None: tên lạ hoặc chưa cài."""
    if not _NAME.fullmatch(name):
        return None
    p = folder() / name
    return p if p.is_file() else None


def _fetch() -> bytes:
    base = (os.environ.get("RESEARCHBOOK_REGISTRY") or REGISTRY).rstrip("/")
    url = f"{base}/{NPM_PACKAGE}/-/{NPM_PACKAGE}-{VERSION}.tgz"
    data = bytearray()
    with httpx.Client(timeout=30, follow_redirects=True) as client, client.stream("GET", url) as resp:
        if resp.status_code != 200:
            raise FestiveLogosError(f"HTTP {resp.status_code} khi tải {NPM_PACKAGE}")  # i18n-ignore: chỉ ghi log
        for chunk in resp.iter_bytes():
            data += chunk
            if len(data) > MAX_BYTES:
                raise FestiveLogosError("gói lớn bất thường")  # i18n-ignore: chỉ ghi log
    return bytes(data)


def _read(tar: tarfile.TarFile, name: str) -> bytes:
    try:
        member = tar.getmember(f"package/{name}")
    except KeyError:
        raise FestiveLogosError(f"gói thiếu {name}") from None  # i18n-ignore: chỉ ghi log
    if not member.isfile() or member.size > MAX_BYTES:
        raise FestiveLogosError(f"{name} trong gói không hợp lệ")  # i18n-ignore: chỉ ghi log
    return tar.extractfile(member).read()  # type: ignore[union-attr]


def _verified(tgz: bytes) -> dict[str, bytes]:
    """Các hình trong gói, đã đối chiếu SHA-256 với manifest.json (bản thân manifest.json đối chiếu với mã đã ghim)."""
    with tarfile.open(fileobj=io.BytesIO(tgz), mode="r:gz") as tar:
        manifest = _read(tar, "manifest.json")
        if hashlib.sha256(manifest).hexdigest() != MANIFEST_SHA256:
            raise FestiveLogosError("manifest.json không đúng (sai mã SHA-256)")  # i18n-ignore: chỉ ghi log
        out: dict[str, bytes] = {}
        for name, info in json.loads(manifest)["files"].items():
            data = _read(tar, f"logos/{name}")
            if not _NAME.fullmatch(name) or hashlib.sha256(data).hexdigest() != info["sha256"]:
                raise FestiveLogosError(f"{name} tải về không đúng (sai mã SHA-256)")  # i18n-ignore: chỉ ghi log
            out[name] = data
    return out


def download() -> bool:
    """Tải, kiểm tra rồi đặt vào thư mục dữ liệu. False: chưa tải được (lý do ghi trong nhật ký)."""
    try:
        logos = _verified(_fetch())
    except (FestiveLogosError, httpx.HTTPError, tarfile.TarError, OSError, ValueError, KeyError) as exc:
        log.warning("Chưa tải được bộ logo theo dịp lễ: %s", exc)
        return False
    dest = folder()
    part = dest.with_name(dest.name + ".part")
    shutil.rmtree(part, ignore_errors=True)
    part.mkdir(parents=True)
    for name, data in logos.items():
        (part / name).write_bytes(data)
    shutil.rmtree(dest, ignore_errors=True)
    os.replace(part, dest)
    for old in folders():
        if old != dest:
            shutil.rmtree(old, ignore_errors=True)
    return True
