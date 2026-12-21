from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..db import get_db, new_id, now_iso
from ..i18n import tr
from ..studio.templates import BUILTIN_PREFIX, DESCRIPTION_MAX, NAME_MAX, PROMPT_MAX, get_template, list_templates

router = APIRouter(tags=["prompt-templates"])


class PromptTemplateOut(BaseModel):
    id: str
    name: str
    description: str
    prompt: str
    builtin: bool
    created_at: str | None = None
    updated_at: str | None = None


def _clean_line(v: str | None) -> str:
    return " ".join((v or "").split())


class PromptTemplateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(max_length=NAME_MAX * 2)
    description: str | None = Field(default=None, max_length=DESCRIPTION_MAX * 2)
    prompt: str = Field(max_length=PROMPT_MAX)

    @field_validator("name")
    @classmethod
    def _v_name(cls, v: str) -> str:
        v = _clean_line(v)[:NAME_MAX]
        if not v:
            raise ValueError(tr("Hãy đặt tên cho mẫu."))
        return v

    @field_validator("description")
    @classmethod
    def _v_description(cls, v: str | None) -> str:
        return _clean_line(v)[:DESCRIPTION_MAX]

    @field_validator("prompt")
    @classmethod
    def _v_prompt(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError(tr("Hãy viết yêu cầu cho AI trong mẫu."))
        return v


def _out(t) -> PromptTemplateOut:
    return PromptTemplateOut(**t.as_dict())


def _own(db: sqlite3.Connection, template_id: str):
    if template_id.startswith(BUILTIN_PREFIX):
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            tr("Mẫu có sẵn không sửa hay xoá được. Hãy tạo bản sao rồi sửa bản sao."))
    t = get_template(db, template_id)
    if t is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, tr("Không tìm thấy mẫu này"))
    return t


@router.get("/prompt-templates", response_model=list[PromptTemplateOut])
def get_templates(db: sqlite3.Connection = Depends(get_db)):
    return [_out(t) for t in list_templates(db)]


@router.post("/prompt-templates", response_model=PromptTemplateOut, status_code=201)
def create_template(body: PromptTemplateIn, db: sqlite3.Connection = Depends(get_db)):
    tid, ts = new_id(), now_iso()
    with db:
        db.execute(
            "INSERT INTO prompt_templates (id, name, description, prompt, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (tid, body.name, body.description or None, body.prompt, ts, ts),
        )
    return _out(get_template(db, tid))


@router.put("/prompt-templates/{template_id}", response_model=PromptTemplateOut)
def update_template(template_id: str, body: PromptTemplateIn, db: sqlite3.Connection = Depends(get_db)):
    _own(db, template_id)
    with db:
        db.execute(
            "UPDATE prompt_templates SET name = ?, description = ?, prompt = ?, updated_at = ? WHERE id = ?",
            (body.name, body.description or None, body.prompt, now_iso(), template_id),
        )
    return _out(get_template(db, template_id))


@router.delete("/prompt-templates/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_template(template_id: str, db: sqlite3.Connection = Depends(get_db)):
    _own(db, template_id)
    with db:
        db.execute("DELETE FROM prompt_templates WHERE id = ?", (template_id,))
        db.execute("UPDATE notebooks SET auto_template_id = NULL WHERE auto_template_id = ?", (template_id,))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


class AutoTemplateOut(BaseModel):
    template_id: str | None
    template_name: str | None
    running: int
    last_error: str | None = None


class AutoTemplateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    template_id: str | None = Field(default=None, max_length=64)


def _auto_out(db: sqlite3.Connection, notebook_id: str) -> AutoTemplateOut:
    from ..studio.auto import last_error, pending

    row = db.execute("SELECT auto_template_id FROM notebooks WHERE id = ?", (notebook_id,)).fetchone()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, tr("Không tìm thấy notebook"))
    t = get_template(db, row["auto_template_id"]) if row["auto_template_id"] else None
    return AutoTemplateOut(template_id=t.id if t else None, template_name=t.display_name() if t else None,
                           running=pending(notebook_id), last_error=last_error(notebook_id) if t else None)


@router.get("/notebooks/{notebook_id}/auto-template", response_model=AutoTemplateOut)
def get_auto_template(notebook_id: str, db: sqlite3.Connection = Depends(get_db)):
    return _auto_out(db, notebook_id)


@router.put("/notebooks/{notebook_id}/auto-template", response_model=AutoTemplateOut)
def set_auto_template(notebook_id: str, body: AutoTemplateIn, db: sqlite3.Connection = Depends(get_db)):
    if db.execute("SELECT 1 FROM notebooks WHERE id = ?", (notebook_id,)).fetchone() is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, tr("Không tìm thấy notebook"))
    if body.template_id and get_template(db, body.template_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, tr("Không tìm thấy mẫu này"))
    with db:
        db.execute("UPDATE notebooks SET auto_template_id = ? WHERE id = ?", (body.template_id, notebook_id))
    from ..studio.auto import clear_error

    clear_error(notebook_id)
    return _auto_out(db, notebook_id)
