from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AuthorizationError, NotFoundError, SecurityError
from app.models.agent import Approval
from app.modules.approvals.schemas import ApprovalResponse
from app.modules.audit.service import AuditService
from app.modules.policy.engine import canonical_json, compute_action_hash


def _aware(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt


class ApprovalService:
    """Manages bound approvals with exact action-hash verification and single-use consumption."""

    def __init__(self, audit: AuditService | None = None) -> None:
        self._audit = audit or AuditService()

    async def create_approval(
        self,
        db: AsyncSession,
        *,
        user_id: str,
        server_id: str,
        tool_name: str,
        args: dict[str, Any],
        risk_level: int,
        reason: str,
        expected_impact: str,
        ttl_minutes: int = 30,
        task_id: str | None = None,
        step_id: str | None = None,
    ) -> Approval:
        canonical = canonical_json(args)
        action_hash = compute_action_hash(user_id, server_id, tool_name, args)
        approval = Approval(
            task_id=task_id,
            step_id=step_id,
            user_id=user_id,
            server_id=server_id,
            tool_name=tool_name,
            canonical_args_json=canonical,
            action_hash=action_hash,
            risk_level=risk_level,
            reason=reason,
            expected_impact=expected_impact,
            status="pending",
            expires_at=datetime.now(UTC) + timedelta(minutes=ttl_minutes),
        )
        db.add(approval)
        await db.flush()
        await self._audit.record(
            db,
            user_id=user_id,
            server_id=server_id,
            operation="approval.request",
            tool_name=tool_name,
            args=args,
            risk_level=risk_level,
            approval_id=approval.id,
            status="pending",
            commit=False,
        )
        await db.commit()
        await db.refresh(approval)
        return approval

    async def list_approvals(
        self, db: AsyncSession, user_id: str, status_filter: str | None = None
    ) -> list[ApprovalResponse]:
        stmt = select(Approval).where(Approval.user_id == user_id)
        if status_filter:
            stmt = stmt.where(Approval.status == status_filter)
        stmt = stmt.order_by(Approval.created_at.desc()).limit(100)
        rows = (await db.scalars(stmt)).all()
        return [ApprovalResponse.model_validate(r) for r in rows]

    async def decide_approval(
        self, db: AsyncSession, user_id: str, approval_id: str, decision: str
    ) -> ApprovalResponse:
        approval = await db.get(Approval, approval_id)
        if approval is None:
            raise NotFoundError("Approval request not found.")
        if approval.user_id != user_id:
            raise AuthorizationError("You cannot decide another user's approval request.")
        if approval.status != "pending":
            raise SecurityError(
                f"Approval is already in terminal/decided state '{approval.status}'."
            )
        if _aware(approval.expires_at) <= datetime.now(UTC):
            approval.status = "expired"
            await db.commit()
            raise SecurityError("Approval request has expired.")

        approval.status = decision
        approval.decided_by = user_id
        approval.decided_at = datetime.now(UTC)

        await self._audit.record(
            db,
            user_id=user_id,
            server_id=approval.server_id,
            operation=f"approval.{decision}",
            tool_name=approval.tool_name,
            args={"approval_id": approval.id},
            risk_level=approval.risk_level,
            approval_id=approval.id,
            status="success",
            commit=False,
        )
        await db.commit()
        await db.refresh(approval)
        return ApprovalResponse.model_validate(approval)

    async def verify_and_consume(
        self,
        db: AsyncSession,
        *,
        approval_id: str,
        user_id: str,
        server_id: str,
        tool_name: str,
        args: dict[str, Any],
    ) -> Approval:
        """Verify bound action hash, ownership, expiration, and consume single-use approval."""
        approval = await db.get(Approval, approval_id)
        if approval is None:
            raise NotFoundError("Referenced approval does not exist.")
        if approval.user_id != user_id or approval.server_id != server_id:
            raise AuthorizationError("Approval ownership or target server mismatch.")
        if approval.status != "approved":
            raise SecurityError(
                f"Approval '{approval_id}' is not executable (status={approval.status})."
            )
        if _aware(approval.expires_at) <= datetime.now(UTC):
            approval.status = "expired"
            await db.commit()
            raise SecurityError("Approval has expired and cannot be executed.")

        expected_hash = compute_action_hash(user_id, server_id, tool_name, args)
        if approval.action_hash != expected_hash or approval.tool_name != tool_name:
            raise SecurityError(
                "Approval invalidated: operation or arguments changed after approval."
            )

        approval.status = "consumed"
        await db.commit()
        return approval
