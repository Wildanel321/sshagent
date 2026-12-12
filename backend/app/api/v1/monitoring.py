import asyncio
from contextlib import suppress

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import ServiceContainer, get_container, get_db
from app.core.exceptions import AppError
from app.models.auth import User
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.service import AuthService
from app.modules.monitoring.schemas import ServerSnapshotResponse
from app.modules.monitoring.service import MonitoringService
from app.modules.servers.service import ServerService

router = APIRouter(prefix="/servers/{server_id}/metrics", tags=["monitoring"])


def build_monitoring_service(container: ServiceContainer) -> MonitoringService:
    server_service = ServerService(
        settings=container.settings,
        cipher=container.cipher,
        ssh_manager=container.ssh_manager,
    )
    return MonitoringService(
        ssh_manager=container.ssh_manager,
        server_service=server_service,
        broker=container.monitoring_broker,
    )


def get_monitoring_service(
    container: ServiceContainer = Depends(get_container),
) -> MonitoringService:
    return build_monitoring_service(container)


@router.post("/poll", response_model=ServerSnapshotResponse)
async def poll_metrics(
    server_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    service: MonitoringService = Depends(get_monitoring_service),
) -> ServerSnapshotResponse:
    return await service.collect_snapshot(db, current_user.id, server_id)


@router.get("/current", response_model=ServerSnapshotResponse | None)
async def get_current_metrics(
    server_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    service: MonitoringService = Depends(get_monitoring_service),
) -> ServerSnapshotResponse | None:
    return await service.get_current(db, current_user.id, server_id)


@router.get("/history", response_model=list[ServerSnapshotResponse])
async def get_metric_history(
    server_id: str,
    limit: int = Query(default=60, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    service: MonitoringService = Depends(get_monitoring_service),
) -> list[ServerSnapshotResponse]:
    return await service.get_history(db, current_user.id, server_id, limit=limit)


@router.websocket("/ws")
async def metrics_websocket(
    websocket: WebSocket,
    server_id: str,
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
    monitoring_service = build_monitoring_service(container)
    async with container.session_factory() as db:
        try:
            user = await auth_service.get_user_from_access_token(db, bearer)
            current = await monitoring_service.get_current(db, user.id, server_id)
        except AppError as exc:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason=exc.message[:120])
            return

    await websocket.accept()
    if current is not None:
        await websocket.send_json({"type": "snapshot", "data": current.model_dump(mode="json")})

    queue = container.monitoring_broker.subscribe(server_id)
    try:
        while True:
            recv_task = asyncio.create_task(websocket.receive_text())
            event_task = asyncio.create_task(queue.get())
            done, pending = await asyncio.wait(
                {recv_task, event_task}, return_when=asyncio.FIRST_COMPLETED
            )
            for p in pending:
                p.cancel()
                with suppress(asyncio.CancelledError):
                    await p
            if recv_task in done:
                recv_task.result()
            if event_task in done:
                await websocket.send_json(event_task.result())
    except WebSocketDisconnect:
        pass
    finally:
        container.monitoring_broker.unsubscribe(server_id, queue)
