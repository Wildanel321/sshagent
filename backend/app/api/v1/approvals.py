from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_db
from app.models.auth import User
from app.modules.approvals.schemas import ApprovalDecisionRequest, ApprovalResponse
from app.modules.approvals.service import ApprovalService
from app.modules.auth.dependencies import get_current_user

router = APIRouter(prefix="/agent/approvals", tags=["approvals"])


def get_approval_service() -> ApprovalService:
    return ApprovalService()


@router.get("", response_model=list[ApprovalResponse])
async def list_approvals(
    status_filter: str | None = Query(default=None, alias="status"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    service: ApprovalService = Depends(get_approval_service),
) -> list[ApprovalResponse]:
    return await service.list_approvals(db, current_user.id, status_filter=status_filter)


@router.post("/{approval_id}/decide", response_model=ApprovalResponse)
async def decide_approval(
    approval_id: str,
    payload: ApprovalDecisionRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    service: ApprovalService = Depends(get_approval_service),
) -> ApprovalResponse:
    return await service.decide_approval(db, current_user.id, approval_id, payload.decision)
