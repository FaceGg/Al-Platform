"""Knowledge center API (spec v0.9 §16, AutoML Agent Task A6.1).

Bindings configuration surface + experience partition operations (the RSI
human-review gate's formal UI backend).
"""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.api.auth import get_current_user
from app.api.users import get_current_admin
from app.database import get_db
from app.models.experience_entry import ExperienceEntry
from app.models.kb_binding import KBBinding
from app.models.knowledge import Document, KnowledgeBase
from app.models.user import User
from app.services.knowledge_center import (
    get_or_create_binding,
    get_system_partition,
    update_binding,
)

router = APIRouter(prefix="/api/knowledge-center", tags=["knowledge-center"])

BINDING_FIELDS = (
    "enabled",
    "scope_projects",
    "scope_agent_tasks",
    "scope_agent_task_ids",
    "scope_chat",
    "scope_agent_s1",
    "retrieval_top_k",
    "retrieval_max_total_chars",
    "retrieval_min_score",
    "retrieval_trigger",
    "sync_receive_experience",
    "sync_experience_min_confidence",
    "sync_human_review",
)


class BindingUpdate(BaseModel):
    enabled: bool | None = None
    scope_projects: list[str] | None = None
    scope_agent_tasks: str | None = None
    scope_agent_task_ids: list[str] | None = None
    scope_chat: bool | None = None
    scope_agent_s1: bool | None = None
    retrieval_top_k: int | None = None
    retrieval_max_total_chars: int | None = None
    retrieval_min_score: float | None = None
    retrieval_trigger: str | None = None
    sync_receive_experience: bool | None = None
    sync_experience_min_confidence: float | None = None
    sync_human_review: str | None = None


def _binding_out(db: Session, binding: KBBinding) -> dict:
    kb = db.get(KnowledgeBase, binding.kb_id)
    doc_count = (
        db.query(Document).filter(Document.kb_id == binding.kb_id).count()
    )
    return {
        "id": str(binding.id),
        "kb_id": str(binding.kb_id),
        "kb_name": kb.name if kb else "",
        "is_system": binding.is_system,
        "enabled": binding.enabled,
        "scope_projects": binding.scope_projects or [],
        "scope_chat": binding.scope_chat,
        "scope_agent_s1": binding.scope_agent_s1,
        "retrieval_top_k": binding.retrieval_top_k,
        "retrieval_min_score": binding.retrieval_min_score,
        "retrieval_trigger": binding.retrieval_trigger,
        "sync_receive_experience": binding.sync_receive_experience,
        "sync_experience_min_confidence": binding.sync_experience_min_confidence,
        "sync_human_review": binding.sync_human_review,
        "doc_count": doc_count,
    }


@router.get("/bindings")
def list_bindings(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # 系统分区随列表惰性创建，保证任何部署下经验分区都存在且可检索。
    get_system_partition(db, current_user.id if _is_admin(db, current_user) else _first_admin(db))
    # 惰性回收孤儿投影（历史版本删条目未清理投影）；失败不影响列表返回
    from app.services.knowledge_center import (
        rebuild_missing_projections,
        reconcile_system_partition,
    )

    try:
        reconcile_system_partition(db)
        # 正向自愈：真源达标但投影丢失（数据库清理/文档误删）的条目重建——
        # 否则「文档 0」与真源条目数长期不一致（2026-11-17 用户实测）
        rebuild_missing_projections(
            db, current_user.id if _is_admin(db, current_user) else _first_admin(db)
        )
    except Exception:  # noqa: BLE001
        db.rollback()
    # 组内按创建时间稳定排序：仅 is_system 一个排序键时组内顺序是 PG 堆序
    # （无定义），开关 PATCH 更新行后 MVCC 堆序变化导致列表位置跳变
    # （用户实测：切换总开关后行跑到末尾/上下乱动）。
    bindings = db.query(KBBinding).order_by(
        KBBinding.is_system.desc(), KBBinding.created_at.asc()
    ).all()
    return [_binding_out(db, binding) for binding in bindings]


class CreateBindingRequest(BaseModel):
    kb_id: str


@router.post("/bindings", status_code=201)
def create_binding(
    payload: CreateBindingRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    """为已有知识库创建检索绑定（幂等：同库重复创建返回既有绑定）。"""
    try:
        kb_uuid = UUID(str(payload.kb_id))
    except (TypeError, ValueError) as error:
        raise HTTPException(422, detail={"code": "IDENTIFIER_INVALID"}) from error
    kb = db.get(KnowledgeBase, kb_uuid)
    if kb is None:
        raise HTTPException(404, detail={"code": "KNOWLEDGE_BASE_NOT_FOUND"})
    binding = get_or_create_binding(db, kb.id)
    return _binding_out(db, binding)


@router.patch("/bindings/{binding_id}")
def patch_binding(
    binding_id: str,
    payload: BindingUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    binding = db.get(KBBinding, _uuid(binding_id))
    if binding is None:
        raise HTTPException(404, detail={"code": "KB_BINDING_NOT_FOUND"})
    try:
        updated = update_binding(db, binding, payload.model_dump(exclude_none=True))
    except ValueError as error:
        raise HTTPException(409, detail={"code": "KB_BINDING_IMMUTABLE",
                                         "message": str(error)}) from error
    return _binding_out(db, updated)


@router.get("/experience")
def list_experience(
    status: str | None = None,
    domain: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(ExperienceEntry)
    if status:
        query = query.filter(ExperienceEntry.status == status)
    if domain:
        query = query.filter(
            ExperienceEntry.domain.in_([domain, "cross-domain"])
        )
    entries = query.order_by(ExperienceEntry.confidence.desc()).limit(200).all()
    return [
        {
            "id": str(entry.id),
            "domain": entry.domain,
            "situation": entry.situation,
            "lesson": entry.lesson,
            "action": entry.action,
            "confidence": entry.confidence,
            "origin": entry.origin,
            "status": entry.status,
            "hit_count": entry.hit_count,
            "success_count": entry.success_count or 0,
            "fail_count": entry.fail_count or 0,
            "human_note": entry.human_note,
            "source_tasks": entry.source_tasks or [],
        }
        for entry in entries
    ]


@router.post("/experience/{entry_id}/retire")
def retire_experience(
    entry_id: str,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    from app.services.agent.experience import retire_entry

    try:
        entry = retire_entry(db, _uuid(entry_id))
    except LookupError as error:
        raise HTTPException(404, detail={"code": "EXPERIENCE_NOT_FOUND"}) from error
    return {"id": str(entry.id), "status": entry.status}


@router.post("/experience/{entry_id}/note")
def annotate_experience(
    entry_id: str,
    payload: dict,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    from app.services.agent.experience import annotate_entry

    note = str((payload or {}).get("note") or "").strip()
    if not note:
        raise HTTPException(422, detail={"code": "EXPERIENCE_NOTE_REQUIRED"})
    try:
        entry = annotate_entry(db, _uuid(entry_id), note)
    except LookupError as error:
        raise HTTPException(404, detail={"code": "EXPERIENCE_NOT_FOUND"}) from error
    return {"id": str(entry.id), "human_note": entry.human_note}


@router.delete("/experience/{entry_id}")
def delete_experience(
    entry_id: str,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    """物理删除单条经验（管理员；真源不可逆操作，界面入口均带确认）。"""
    entry = db.get(ExperienceEntry, _uuid(entry_id))
    if entry is None:
        raise HTTPException(404, detail={"code": "EXPERIENCE_NOT_FOUND"})
    from app.services.knowledge_center import remove_experience_projection

    db.delete(entry)
    db.commit()
    try:
        remove_experience_projection(db, _uuid(entry_id))
    except Exception:  # noqa: BLE001 - 投影清理失败不影响删除主流程
        db.rollback()
    return {"id": str(entry_id)}


class ExperienceBatchDeleteRequest(BaseModel):
    ids: list[str] = Field(min_length=1)


@router.post("/experience/batch-delete")
def batch_delete_experience(
    payload: ExperienceBatchDeleteRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    ids = []
    for raw in payload.ids[:200]:
        try:
            ids.append(_uuid(raw))
        except HTTPException:
            continue
    from app.services.knowledge_center import remove_experience_projection

    deleted = 0
    for entry_id in ids:
        entry = db.get(ExperienceEntry, entry_id)
        if entry is not None:
            db.delete(entry)
            deleted += 1
            remove_experience_projection(db, entry_id)
    db.commit()
    return {"deleted": deleted}


def _uuid(value: str) -> UUID:
    try:
        return UUID(str(value))
    except (TypeError, ValueError, AttributeError) as error:
        raise HTTPException(422, detail={"code": "IDENTIFIER_INVALID"}) from error


def _is_admin(db: Session, user: User) -> bool:
    return user.role == "admin"


def _first_admin(db: Session):
    admin = db.query(User).filter(User.role == "admin").first()
    return admin.id if admin else None
