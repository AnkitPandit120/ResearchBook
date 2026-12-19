"""Cấu hình model do người dùng chọn trong trang Cài đặt (lưu trong database, bảng app_settings):

- "provider_models": {provider: [model_id, ...]} - các model người dùng TICK chọn cho mỗi nhà cung cấp: bộ chọn
  model trong notebook hiện đúng các model này (model đầu tiên theo thứ tự danh mục là model "đại diện"). Bản cũ
  lưu một model dạng chuỗi - vẫn đọc được.
- "custom_models": [{provider, model, label, ...}] - model tuỳ chỉnh (cùng định dạng một mục
  trong models.json), đã được kiểm tra tên với nhà cung cấp trước khi lưu.
- "hidden_models": [model_id] - model có sẵn trong models.json mà người dùng đã bấm xoá.
- "custom_providers": [{id, kind, label, base_url}] - nhà cung cấp tuỳ chỉnh (cổng API bên thứ 3
  kiểu Anthropic / OpenAI). Key nằm trong backend/.env (CUSTOM_<MÃ>_API_KEY), không trong database.
- "disabled_providers": [provider_id] - nhà cung cấp người dùng gạt TẮT TẠM (vẫn giữ key): model của
  hãng đó không hiện trong notebook và không được gọi cho tới khi bật lại.
- "embedding_new_notebooks": mã bộ đọc hiểu (embedding) gán sẵn cho sổ tay MỚI tạo ("" = bộ mặc định).
  Sổ tay đã có không bị đổi theo (không phát sinh phí đọc lại bất ngờ).
- "rerank_model": bộ xếp hạng lại đoạn tìm được, vd. "voyage:rerank-3" ("" = tắt). Áp dụng cho mọi sổ tay.

Registry đọc lại khi version() đổi (mọi thay đổi đều đi qua module này).
"""

from __future__ import annotations

import json
import sqlite3
import threading
from typing import Any

from ..db import connect, now_iso
from ..i18n import tr

SELECTED = "provider_models"
CUSTOM = "custom_models"
HIDDEN = "hidden_models"          # id model có sẵn (models.json) người dùng đã bấm xoá
PROVIDERS = "custom_providers"    # nhà cung cấp tuỳ chỉnh (Anthropic / OpenAI Compatible)
DISABLED = "disabled_providers"   # nhà cung cấp đang tắt tạm (vẫn giữ key)
EMBED_NEW = "embedding_new_notebooks"  # bộ đọc hiểu cho sổ tay mới ("" = bộ mặc định)
RERANK = "rerank_model"           # bộ xếp hạng lại ("" = tắt)
MAX_CUSTOM_PER_PROVIDER = 10

_lock = threading.Lock()
_version = 0


def version() -> int:
    return _version


def _bump() -> None:
    global _version
    _version += 1


def _get(conn: sqlite3.Connection, key: str, default: Any) -> Any:
    try:
        row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
    except sqlite3.OperationalError:  # bảng chưa có (migration chưa chạy)
        return default
    if row is None:
        return default
    try:
        value = json.loads(row["value"])
    except ValueError:
        return default
    return value if isinstance(value, type(default)) else default


def _set(conn: sqlite3.Connection, key: str, value: Any) -> None:
    conn.execute(
        "INSERT INTO app_settings (key, value, updated_at) VALUES (?, ?, ?)"
        " ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
        (key, json.dumps(value, ensure_ascii=False), now_iso()),
    )


def _picked(selected: dict, provider: str) -> list[str]:
    """Các model đã tick của một hãng (bản cũ lưu một chuỗi)."""
    value = selected.get(provider)
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [x for x in value if isinstance(x, str)]
    return []


def load() -> tuple[dict[str, list[str]], list[dict[str, Any]]]:
    """(các model đã tick theo nhà cung cấp, danh sách model tuỳ chỉnh)."""
    conn = connect()
    try:
        raw = _get(conn, SELECTED, {})
        selected = {str(k): ids for k in raw if (ids := _picked(raw, k))}
        custom = [c for c in _get(conn, CUSTOM, []) if isinstance(c, dict)]
        return selected, custom
    finally:
        conn.close()


def load_hidden() -> set[str]:
    conn = connect()
    try:
        return {str(x) for x in _get(conn, HIDDEN, []) if isinstance(x, str)}
    finally:
        conn.close()


def load_providers() -> list[dict[str, Any]]:
    """Nhà cung cấp tuỳ chỉnh: [{id, kind, label, base_url}]."""
    conn = connect()
    try:
        return [p for p in _get(conn, PROVIDERS, []) if isinstance(p, dict) and p.get("id")]
    finally:
        conn.close()


def load_disabled() -> set[str]:
    conn = connect()
    try:
        return {str(x) for x in _get(conn, DISABLED, []) if isinstance(x, str)}
    finally:
        conn.close()

def set_enabled(provider: str, enabled: bool) -> None:
    """Bật / tắt tạm một nhà cung cấp. Key KHÔNG bị đụng tới."""
    with _lock:
        conn = connect()
        try:
            with conn:
                current = [x for x in _get(conn, DISABLED, []) if isinstance(x, str)]
                if enabled:
                    current = [x for x in current if x != provider]
                elif provider not in current:
                    current.append(provider)
                _set(conn, DISABLED, current)
        finally:
            conn.close()
        _bump()

def load_new_notebook_embedding() -> str | None:
    conn = connect()
    try:
        return _get(conn, EMBED_NEW, "") or None
    finally:
        conn.close()


def set_new_notebook_embedding(spec: str | None) -> None:
    """Bộ đọc hiểu gán cho sổ tay tạo SAU NÀY (None = bộ mặc định). Không đụng tới sổ tay đã có."""
    with _lock:
        conn = connect()
        try:
            with conn:
                _set(conn, EMBED_NEW, spec or "")
        finally:
            conn.close()


def load_rerank() -> str | None:
    conn = connect()
    try:
        return _get(conn, RERANK, "") or None
    finally:
        conn.close()


def set_rerank(spec: str | None) -> None:
    """Bật bộ xếp hạng lại (None = tắt)."""
    with _lock:
        conn = connect()
        try:
            with conn:
                _set(conn, RERANK, spec or "")
        finally:
            conn.close()


def set_hidden(model_id: str, hidden: bool) -> None:
    with _lock:
        conn = connect()
        try:
            with conn:
                current = [x for x in _get(conn, HIDDEN, []) if isinstance(x, str)]
                if hidden and model_id not in current:
                    current.append(model_id)
                elif not hidden:
                    current = [x for x in current if x != model_id]
                _set(conn, HIDDEN, current)
                provider = model_id.split(":", 1)[0]
                selected = _get(conn, SELECTED, {})
                if hidden and model_id in _picked(selected, provider):
                    _store(selected, provider, [x for x in _picked(selected, provider) if x != model_id])
                    _set(conn, SELECTED, selected)
        finally:
            conn.close()
        _bump()


def unhide_provider(provider: str) -> int:
    """Hiện lại mọi model có sẵn đã xoá của một hãng. Trả về số model được hiện lại."""
    with _lock:
        conn = connect()
        try:
            with conn:
                current = [x for x in _get(conn, HIDDEN, []) if isinstance(x, str)]
                kept = [x for x in current if not x.startswith(f"{provider}:")]
                _set(conn, HIDDEN, kept)
        finally:
            conn.close()
        _bump()
        return len(current) - len(kept)


def save_provider(item: dict[str, Any]) -> None:
    """Thêm mới hoặc cập nhật (theo id) một nhà cung cấp tuỳ chỉnh."""
    from ..providers.custom import MAX_CUSTOM_PROVIDERS

    with _lock:
        conn = connect()
        try:
            with conn:
                items = [p for p in _get(conn, PROVIDERS, []) if isinstance(p, dict)]
                idx = next((i for i, p in enumerate(items) if p.get("id") == item["id"]), None)
                if idx is None:
                    if len(items) >= MAX_CUSTOM_PROVIDERS:
                        raise ValueError(tr("Chỉ thêm được tối đa {n} nhà cung cấp tuỳ chỉnh.", n=MAX_CUSTOM_PROVIDERS))
                    items.append(item)
                else:
                    items[idx] = {**items[idx], **item}
                _set(conn, PROVIDERS, items)
        finally:
            conn.close()
        _bump()


def delete_provider(provider_id: str) -> bool:
    """Xoá nhà cung cấp tuỳ chỉnh cùng model và lựa chọn đại diện của nó."""
    with _lock:
        conn = connect()
        try:
            with conn:
                items = [p for p in _get(conn, PROVIDERS, []) if isinstance(p, dict)]
                kept = [p for p in items if p.get("id") != provider_id]
                if len(kept) == len(items):
                    return False
                _set(conn, PROVIDERS, kept)
                custom = [c for c in _get(conn, CUSTOM, []) if isinstance(c, dict) and c.get("provider") != provider_id]
                _set(conn, CUSTOM, custom)
                selected = _get(conn, SELECTED, {})
                selected.pop(provider_id, None)
                _set(conn, SELECTED, selected)
                disabled = [x for x in _get(conn, DISABLED, []) if isinstance(x, str) and x != provider_id]
                _set(conn, DISABLED, disabled)
        finally:
            conn.close()
        _bump()
        return True


def _store(selected: dict, provider: str, ids: list[str]) -> None:
    if ids:
        selected[provider] = list(dict.fromkeys(ids))
    else:
        selected.pop(provider, None)


def set_selected(provider: str, model_id: str | None) -> None:
    """Chỉ giữ ĐÚNG một model cho hãng (None = về mặc định: model đầu tiên của danh mục)."""
    set_picked(provider, [model_id] if model_id else [])


def set_picked(provider: str, model_ids: list[str]) -> None:
    """Các model hiện trong bộ chọn của notebook cho hãng này ([] = về mặc định)."""
    with _lock:
        conn = connect()
        try:
            with conn:
                selected = _get(conn, SELECTED, {})
                _store(selected, provider, model_ids)
                _set(conn, SELECTED, selected)
        finally:
            conn.close()
        _bump()


def add_custom(item: dict[str, Any]) -> None:
    with _lock:
        conn = connect()
        try:
            with conn:
                custom = [c for c in _get(conn, CUSTOM, []) if isinstance(c, dict)]
                same = [c for c in custom if c.get("provider") == item["provider"]]
                if any(c.get("model") == item["model"] for c in same):
                    raise ValueError(tr('Model "{model}" đã có trong danh sách tuỳ chỉnh.', model=item["model"]))
                if len(same) >= MAX_CUSTOM_PER_PROVIDER:
                    raise ValueError(tr("Mỗi nhà cung cấp chỉ thêm được tối đa {n} model tuỳ chỉnh.",
                                        n=MAX_CUSTOM_PER_PROVIDER))
                custom.append(item)
                _set(conn, CUSTOM, custom)
        finally:
            conn.close()
        _bump()


def remove_custom(provider: str, model: str) -> bool:
    with _lock:
        conn = connect()
        try:
            with conn:
                custom = [c for c in _get(conn, CUSTOM, []) if isinstance(c, dict)]
                kept = [c for c in custom if not (c.get("provider") == provider and c.get("model") == model)]
                if len(kept) == len(custom):
                    return False
                _set(conn, CUSTOM, kept)
                selected = _get(conn, SELECTED, {})
                mid = f"{provider}:{model}"
                if mid in _picked(selected, provider):
                    _store(selected, provider, [x for x in _picked(selected, provider) if x != mid])
                    _set(conn, SELECTED, selected)
        finally:
            conn.close()
        _bump()
        return True


class DbConfigStore:
    """Nguồn cấu hình cho ModelRegistry (tách riêng để test dùng bản giả)."""

    def version(self) -> int:
        return version()

    def load(self) -> tuple[dict[str, list[str]], list[dict[str, Any]]]:
        return load()

    def load_hidden(self) -> set[str]:
        return load_hidden()

    def load_providers(self) -> list[dict[str, Any]]:
        return load_providers()

    def load_disabled(self) -> set[str]:
        return load_disabled()


__all__ = ["DbConfigStore", "MAX_CUSTOM_PER_PROVIDER", "add_custom", "delete_provider", "load", "load_disabled",
           "load_hidden", "load_providers", "remove_custom", "save_provider", "set_enabled", "set_hidden",
           "set_picked", "set_selected", "unhide_provider", "version"]
