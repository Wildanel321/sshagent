import asyncio
import json
from contextlib import suppress

import asyncssh
from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import ServiceContainer, get_container, get_db
from app.core.exceptions import AppError
from app.models.auth import User
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.service import AuthService
from app.modules.servers.service import ServerService
from app.modules.terminal.schemas import TerminalCreateRequest, TerminalSessionResponse
from app.modules.terminal.service import TerminalService

router = APIRouter(prefix="/terminal", tags=["terminal"])


def _build_terminal_service(container: ServiceContainer) -> TerminalService:
    server_service = ServerService(
        settings=container.settings,
        cipher=container.cipher,
        ssh_manager=container.ssh_manager,
    )
    return TerminalService(ssh_manager=container.ssh_manager, server_service=server_service)


def get_terminal_service(container: ServiceContainer = Depends(get_container)) -> TerminalService:
    return _build_terminal_service(container)


@router.get("/sessions", response_model=list[TerminalSessionResponse])
async def list_terminal_sessions(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    service: TerminalService = Depends(get_terminal_service),
) -> list[TerminalSessionResponse]:
    return await service.list_sessions(db, current_user.id)


@router.post(
    "/sessions",
    response_model=TerminalSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_terminal_session(
    payload: TerminalCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    service: TerminalService = Depends(get_terminal_service),
) -> TerminalSessionResponse:
    return await service.create_session(db, current_user.id, payload)


@router.delete("/sessions/{session_id}", response_model=TerminalSessionResponse)
async def close_terminal_session(
    session_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    service: TerminalService = Depends(get_terminal_service),
) -> TerminalSessionResponse:
    return await service.close_session(db, current_user.id, session_id)


@router.websocket("/ws/{session_id}")
async def terminal_websocket(
    websocket: WebSocket,
    session_id: str,
    token: str | None = Query(default=None),
) -> None:
    container: ServiceContainer = websocket.app.state.container
    auth_header = websocket.headers.get("authorization")
    bearer = (
        auth_header.split(" ", 1)[1].strip()
        if auth_header and auth_header.lower().startswith("bearer ")
        else token
    )
    if not bearer:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Missing auth token")
        return

    auth_service = AuthService(container.settings)
    terminal_service = _build_terminal_service(container)

    async with container.session_factory() as db:
        try:
            user = await auth_service.get_user_from_access_token(db, bearer)
            session, process = await terminal_service.open_pty(db, user.id, session_id)
        except AppError as exc:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason=exc.message[:120])
            return

        await websocket.accept()
        await websocket.send_json({"type": "ready", "session_id": session.id})

        async def _send_output(chunk: str) -> None:
            await websocket.send_json({"type": "output", "data": chunk})

        async def _pump_and_close() -> None:
            await terminal_service.read_pty_stream(process, _send_output)
            with suppress(Exception):
                await websocket.send_json({"type": "closed"})
                await websocket.close(code=status.WS_1000_NORMAL_CLOSURE)

        async def _receive_ws() -> None:
            while True:
                raw = await websocket.receive_text()
                try:
                    msg = json.loads(raw)
                except json.JSONDecodeError:
                    continue

                msg_type = msg.get("type")
                if msg_type == "input":
                    data = msg.get("data")
                    if isinstance(data, str) and data:
                        try:
                            process.stdin.write(data)
                        except (BrokenPipeError, OSError, asyncssh.Error):
                            break
                elif msg_type == "resize":
                    cols = msg.get("cols")
                    rows = msg.get("rows")
                    if isinstance(cols, int) and isinstance(rows, int):
                        await terminal_service.resize_pty(db, session, process, cols, rows)
                elif msg_type == "ping":
                    await websocket.send_json({"type": "pong"})

        pump_task = asyncio.create_task(_pump_and_close())
        recv_task = asyncio.create_task(_receive_ws())

        try:
            done, pending = await asyncio.wait(
                {pump_task, recv_task},
                return_when=asyncio.FIRST_COMPLETED,
            )
            for task in pending:
                task.cancel()
                with suppress(asyncio.CancelledError, WebSocketDisconnect, Exception):
                    await task
            for task in done:
                with suppress(WebSocketDisconnect, asyncio.CancelledError):
                    task.result()
        finally:
            process.close()
            await terminal_service.mark_closed(db, session)
