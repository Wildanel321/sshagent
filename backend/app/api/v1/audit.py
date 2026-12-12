from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_db
from app.models.auth import User
from app.modules.audit.schemas import AuditLogResponse
from app.modules.audit.service import AuditService
from app.modules.auth.dependencies import get_current_user

router = APIRouter(prefix="/audit", tags=["audit"])


def get_audit_service() -> AuditService:
    return AuditService()


@router.get("", response_model=list[AuditLogResponse])
async def list_audit_logs(
    server_id: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    service: AuditService = Depends(get_audit_service),
) -> list[AuditLogResponse]:
    return await service.list_logs(db, current_user.id, server_id=server_id, limit=limit)
