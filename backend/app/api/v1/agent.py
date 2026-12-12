import asyncio
from contextlib import suppress

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import ServiceContainer, get_container, get_db
from app.core.exceptions import AppError
from app.models.auth import User
from app.modules.agent.orchestrator import AgentOrchestrator
from app.modules.agent.schemas import (
    AgentTaskCreateRequest,
    AgentTaskResponse,
    AgentTaskResumeRequest,
    ConversationCreateRequest,
    ConversationResponse,
)
from app.modules.ai_providers.service import AIProviderService
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.service import AuthService
from app.modules.servers.service import ServerService

router = APIRouter(prefix="/agent", tags=["agent"])


def build_agent_orchestrator(container: ServiceContainer) -> AgentOrchestrator:
    server_service = ServerService(
        settings=container.settings,
        cipher=container.cipher,
        ssh_manager=container.ssh_manager,
    )
    provider_service = AIProviderService(container.cipher)
    return AgentOrchestrator(
        settings=container.settings,
        server_service=server_service,
        provider_service=provider_service,
        ssh_manager=container.ssh_manager,
        broker=container.agent_broker,
    )


def get_agent_orchestrator(
    container: ServiceContainer = Depends(get_container),
) -> AgentOrchestrator:
    return build_agent_orchestrator(container)


@router.get("/conversations", response_model=list[ConversationResponse])
async def list_conversations(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    orchestrator: AgentOrchestrator = Depends(get_agent_orchestrator),
) -> list[ConversationResponse]:
    return await orchestrator.list_conversations(db, current_user.id)


@router.post(
    "/conversations",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_conversation(
    payload: ConversationCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    orchestrator: AgentOrchestrator = Depends(get_agent_orchestrator),
) -> ConversationResponse:
    return await orchestrator.create_conversation(db, current_user.id, payload)


@router.get("/conversations/{conversation_id}", response_model=ConversationResponse)
async def get_conversation(
    conversation_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    orchestrator: AgentOrchestrator = Depends(get_agent_orchestrator),
) -> ConversationResponse:
    return await orchestrator.get_conversation(db, current_user.id, conversation_id)


@router.get("/tasks", response_model=list[AgentTaskResponse])
async def list_tasks(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    orchestrator: AgentOrchestrator = Depends(get_agent_orchestrator),
) -> list[AgentTaskResponse]:
    return await orchestrator.list_tasks(db, current_user.id)


@router.post("/tasks", response_model=AgentTaskResponse, status_code=status.HTTP_201_CREATED)
async def create_and_run_task(
    payload: AgentTaskCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    orchestrator: AgentOrchestrator = Depends(get_agent_orchestrator),
) -> AgentTaskResponse:
    return await orchestrator.run_task(db, current_user, payload)


@router.get("/tasks/{task_id}", response_model=AgentTaskResponse)
async def get_task(
    task_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    orchestrator: AgentOrchestrator = Depends(get_agent_orchestrator),
) -> AgentTaskResponse:
    return await orchestrator.get_task(db, current_user.id, task_id)


@router.post("/tasks/{task_id}/resume", response_model=AgentTaskResponse)
async def resume_task(
    task_id: str,
    payload: AgentTaskResumeRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    orchestrator: AgentOrchestrator = Depends(get_agent_orchestrator),
) -> AgentTaskResponse:
    return await orchestrator.resume_task(db, current_user, task_id, payload.approval_id)


@router.post("/tasks/{task_id}/cancel", response_model=AgentTaskResponse)
async def cancel_task(
    task_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    orchestrator: AgentOrchestrator = Depends(get_agent_orchestrator),
) -> AgentTaskResponse:
    return await orchestrator.cancel_task(db, current_user.id, task_id)


@router.websocket("/ws/{task_id}")
async def agent_task_websocket(
    websocket: WebSocket,
    task_id: str,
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
    orchestrator = build_agent_orchestrator(container)

    async with container.session_factory() as db:
        try:
            user = await auth_service.get_user_from_access_token(db, bearer)
            task = await orchestrator.get_task(db, user.id, task_id)
        except AppError as exc:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason=exc.message[:120])
            return

    await websocket.accept()
    await websocket.send_json({"type": "snapshot", "task": task.model_dump(mode="json")})
    queue = orchestrator.broker.subscribe(task_id)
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
                # Client sent message or disconnected
                recv_task.result()
            if event_task in done:
                await websocket.send_json(event_task.result())
    except WebSocketDisconnect:
        pass
    finally:
        orchestrator.broker.unsubscribe(task_id, queue)
