import asyncio
from datetime import UTC, datetime
from typing import Any

import asyncssh
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AuthorizationError, NotFoundError
from app.models.operations import AuditLog, TerminalSession
from app.modules.servers.service import ServerService
from app.modules.ssh.pool import SSHConnectionManager
from app.modules.terminal.schemas import TerminalCreateRequest, TerminalSessionResponse


class TerminalService:
    """Manages persistent interactive SSH PTY sessions and lifecycle cleanup."""

    def __init__(
        self,
        ssh_manager: SSHConnectionManager,
        server_service: ServerService,
    ) -> None:
        self._ssh = ssh_manager
        self._servers = server_service
        self._active_processes: dict[str, asyncssh.SSHClientProcess[str]] = {}

    async def list_sessions(self, db: AsyncSession, user_id: str) -> list[TerminalSessionResponse]:
        rows = (
            await db.scalars(
                select(TerminalSession)
                .where(TerminalSession.user_id == user_id)
                .order_by(TerminalSession.started_at.desc())
                .limit(50)
            )
        ).all()
        return [TerminalSessionResponse.model_validate(r) for r in rows]

    async def create_session(
        self, db: AsyncSession, user_id: str, payload: TerminalCreateRequest
    ) -> TerminalSessionResponse:
        server = await self._servers.get_owned_server(db, user_id, payload.server_id)
        session = TerminalSession(
            user_id=user_id,
            server_id=server.id,
            cols=payload.cols,
            rows=payload.rows,
            status="active",
        )
        db.add(session)
        await db.flush()
        db.add(
            AuditLog(
                user_id=user_id,
                server_id=server.id,
                operation="terminal.open",
                sanitized_args={
                    "session_id": session.id,
                    "cols": payload.cols,
                    "rows": payload.rows,
                },
                risk_level=2,
                status="success",
            )
        )
        await db.commit()
        await db.refresh(session)
        return TerminalSessionResponse.model_validate(session)

    async def get_owned_session(
        self, db: AsyncSession, user_id: str, session_id: str
    ) -> TerminalSession:
        session = await db.get(TerminalSession, session_id)
        if session is None:
            raise NotFoundError("Terminal session not found.")
        if session.user_id != user_id:
            raise AuthorizationError("You do not own this terminal session.")
        return session

    async def close_session(
        self, db: AsyncSession, user_id: str, session_id: str
    ) -> TerminalSessionResponse:
        session = await self.get_owned_session(db, user_id, session_id)
        proc = self._active_processes.pop(session.id, None)
        if proc is not None:
            proc.close()
        if session.status == "active":
            session.status = "closed"
            session.closed_at = datetime.now(UTC)
            db.add(
                AuditLog(
                    user_id=user_id,
                    server_id=session.server_id,
                    operation="terminal.close",
                    sanitized_args={"session_id": session.id},
                    risk_level=1,
                    status="success",
                )
            )
            await db.commit()
            await db.refresh(session)
        return TerminalSessionResponse.model_validate(session)

    async def open_pty(
        self, db: AsyncSession, user_id: str, session_id: str
    ) -> tuple[TerminalSession, asyncssh.SSHClientProcess[str]]:
        session = await self.get_owned_session(db, user_id, session_id)
        if session.status != "active":
            raise AuthorizationError("Terminal session is closed.")

        _server, config = await self._servers.build_endpoint_config(db, user_id, session.server_id)
        conn, _fp = await self._ssh.get_connection(config)
        process: asyncssh.SSHClientProcess[str] = await conn.create_process(
            term_type="xterm-256color",
            term_size=(session.cols, session.rows),
            encoding="utf-8",
            errors="replace",
        )
        self._active_processes[session.id] = process
        return session, process

    async def resize_pty(
        self,
        db: AsyncSession,
        session: TerminalSession,
        process: asyncssh.SSHClientProcess[Any],
        cols: int,
        rows: int,
    ) -> None:
        safe_cols = max(20, min(500, cols))
        safe_rows = max(5, min(200, rows))
        process.change_terminal_size(safe_cols, safe_rows)
        session.cols = safe_cols
        session.rows = safe_rows
        await db.commit()

    async def mark_closed(self, db: AsyncSession, session: TerminalSession) -> None:
        self._active_processes.pop(session.id, None)
        if session.status == "active":
            session.status = "closed"
            session.closed_at = datetime.now(UTC)
            db.add(
                AuditLog(
                    user_id=session.user_id,
                    server_id=session.server_id,
                    operation="terminal.close",
                    sanitized_args={"session_id": session.id},
                    risk_level=1,
                    status="success",
                )
            )
            await db.commit()

    @staticmethod
    async def read_pty_stream(
        process: asyncssh.SSHClientProcess[str],
        send_text: Any,
    ) -> None:
        """Pump PTY stdout and stderr to the WebSocket callback."""

        async def _pump(stream: asyncssh.SSHReader[str]) -> None:
            while True:
                chunk = await stream.read(4096)
                if not chunk:
                    break
                await send_text(chunk)

        await asyncio.gather(_pump(process.stdout), _pump(process.stderr))
