"""Mục "Có gì mới" (thông báo theo phiên bản) và hướng dẫn lần đầu. Xem services/whatsnew.py."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends

from ..db import get_db
from ..providers.registry import ModelRegistry, get_registry
from ..schemas import Onboarding, WhatsNew, WhatsNewAction
from ..services import whatsnew

router = APIRouter(tags=["whatsnew"])


@router.get("/whatsnew", response_model=WhatsNew)
def whats_new(conn: sqlite3.Connection = Depends(get_db)):
    return whatsnew.status(conn)


@router.post("/whatsnew/read", response_model=WhatsNew)
def mark_read(body: WhatsNewAction, conn: sqlite3.Connection = Depends(get_db)):
    whatsnew.mark_read(conn, body.versions)
    return whatsnew.status(conn)


@router.post("/whatsnew/hide", response_model=WhatsNew)
def hide(body: WhatsNewAction, conn: sqlite3.Connection = Depends(get_db)):
    whatsnew.hide(conn, body.versions)
    return whatsnew.status(conn)


@router.post("/whatsnew/restore", response_model=WhatsNew)
def restore(conn: sqlite3.Connection = Depends(get_db)):
    whatsnew.restore(conn)
    return whatsnew.status(conn)


@router.post("/whatsnew/opened", response_model=WhatsNew)
def opened(conn: sqlite3.Connection = Depends(get_db)):
    whatsnew.opened(conn)
    return whatsnew.status(conn)


@router.get("/onboarding", response_model=Onboarding)
def onboarding(conn: sqlite3.Connection = Depends(get_db), registry: ModelRegistry = Depends(get_registry)):
    done = whatsnew.onboarding_done(conn)
    return Onboarding(show=not done and not registry.available_models(), done=done)


@router.post("/onboarding/done", response_model=Onboarding)
def onboarding_done(conn: sqlite3.Connection = Depends(get_db)):
    whatsnew.finish_onboarding(conn)
    return Onboarding(show=False, done=True)

