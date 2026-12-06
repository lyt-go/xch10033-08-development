"""章节退改联专属路由：分章节补证、逐处复核、最终关闭与原方案号核准范围查询。

通用资源路由 /api/chapter_revision 仍提供列表与详情（工作台视图使用），
本路由承载必须携带章节标识的领域动作，路由层只做参数解析，业务判断全部在服务内。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.schemas import ActionResult
from app.services import service_for
from app.services.chapter_revision import ChapterRevisionService

router = APIRouter(prefix="/api/chapter-revision", tags=["章节退改联"])


def chapter_service() -> ChapterRevisionService:
    service = service_for("chapter_revision")
    assert isinstance(service, ChapterRevisionService)
    return service


class SectionInput(BaseModel):
    section_key: str
    section_name: str
    history_evidence: str = ""


class IssuePayload(BaseModel):
    关联评审: str
    关联方案: str
    原意见摘要: str
    原章节位置: str
    sections: list[SectionInput]
    开立日期: str = ""
    备注说明: str = ""


class SupplementPayload(BaseModel):
    section_key: str
    evidence: str
    round_no: int | None = None
    submitter: str = ""


class ReviewPayload(BaseModel):
    section_keys: list[str] = Field(default_factory=list)
    passed: bool
    reviewer: str = ""
    comment: str = ""
    scope: str = ""


class ClosePayload(BaseModel):
    closer: str = ""
    comment: str = ""


def _result(entry: dict[str, Any] | None, message: str) -> ActionResult:
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/tickets", response_model=ActionResult, summary="开立章节退改联")
def issue_ticket(payload: IssuePayload) -> ActionResult:
    entry, message = chapter_service().issue_ticket(payload.model_dump())
    return _result(entry, message)


@router.post("/tickets/{ticket_id}/supplement", response_model=ActionResult, summary="章节部分补证")
def supplement(ticket_id: int, payload: SupplementPayload) -> ActionResult:
    entry, message = chapter_service().submit_evidence(
        ticket_id,
        payload.section_key.strip(),
        payload.evidence,
        round_no=payload.round_no,
        submitter=payload.submitter,
    )
    return _result(entry, message)


@router.post("/tickets/{ticket_id}/review", response_model=ActionResult, summary="逐处复核（可一次覆盖多部分）")
def review(ticket_id: int, payload: ReviewPayload) -> ActionResult:
    entry, message = chapter_service().review_section(
        ticket_id,
        [key.strip() for key in payload.section_keys if key.strip()],
        payload.passed,
        reviewer=payload.reviewer,
        comment=payload.comment,
        scope=payload.scope,
    )
    return _result(entry, message)


@router.post("/tickets/{ticket_id}/close", response_model=ActionResult, summary="最终关闭退改联")
def close(ticket_id: int, payload: ClosePayload) -> ActionResult:
    entry, message = chapter_service().close_ticket(
        ticket_id, closer=payload.closer, comment=payload.comment
    )
    return _result(entry, message)


@router.get("/plan-scope", summary="按原方案号查询实际核准工作范围")
def plan_scope(plan_ref: str) -> dict[str, Any]:
    return chapter_service().plan_scope(plan_ref.strip())


@router.get("/todos", summary="章节退改联待办（同条意见仅一件）")
def todos() -> dict[str, Any]:
    items = chapter_service().open_todos()
    return {"items": items, "total": len(items)}
