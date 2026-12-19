"""Cài đặt → Bộ cài: các phần nặng tuỳ chọn (bộ đọc hiểu chạy trên máy). Xem services/addons.py."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ..i18n import tr
from ..schemas import AddonAction, AddonStatus
from ..services import addons

router = APIRouter(prefix="/addons", tags=["addons"])


@router.get("", response_model=list[AddonStatus])
def list_addons():
    return [AddonStatus(**x) for x in addons.all_status()]


@router.post("/{addon_id}/install", response_model=AddonAction, status_code=202)
def install_addon(addon_id: str):
    try:
        addons.install(addon_id)
    except addons.AddonError as exc:
        raise HTTPException(409 if addons.find(addon_id) else 404, str(exc)) from exc
    addon = addons.find(addon_id)
    return AddonAction(message=tr("Đang cài {name}.", name=tr(addon.title)),  # type: ignore[union-attr]
                       addon=AddonStatus(**addons.status(addon)))  # type: ignore[arg-type]


@router.post("/{addon_id}/uninstall", response_model=AddonAction, status_code=202)
def uninstall_addon(addon_id: str):
    try:
        message = addons.uninstall(addon_id)
    except addons.AddonError as exc:
        raise HTTPException(409 if addons.find(addon_id) else 404, str(exc)) from exc
    return AddonAction(message=message, addon=AddonStatus(**addons.status(addons.find(addon_id))))  # type: ignore[arg-type]
