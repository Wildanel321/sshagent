from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import ServiceContainer, get_container, get_db
from app.models.auth import User
from app.modules.auth.dependencies import get_current_user
from app.modules.servers.schemas import (
    ServerConnectResponse,
    ServerCreateRequest,
    ServerResponse,
    ServerUpdateRequest,
)
from app.modules.servers.service import ServerService

router = APIRouter(prefix="/servers", tags=["servers"])


def get_server_service(container: ServiceContainer = Depends(get_container)) -> ServerService:
    return ServerService(
        settings=container.settings,
        cipher=container.cipher,
        ssh_manager=container.ssh_manager,
    )


@router.get("", response_model=list[ServerResponse])
async def list_servers(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    service: ServerService = Depends(get_server_service),
) -> list[ServerResponse]:
    return await service.list_servers(db, current_user.id)


@router.post("", response_model=ServerResponse, status_code=status.HTTP_201_CREATED)
async def create_server(
    payload: ServerCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    service: ServerService = Depends(get_server_service),
) -> ServerResponse:
    return await service.create_server(db, current_user.id, payload)


@router.get("/{server_id}", response_model=ServerResponse)
async def get_server(
    server_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    service: ServerService = Depends(get_server_service),
) -> ServerResponse:
    return await service.get_server(db, current_user.id, server_id)


@router.patch("/{server_id}", response_model=ServerResponse)
async def update_server(
    server_id: str,
    payload: ServerUpdateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    service: ServerService = Depends(get_server_service),
) -> ServerResponse:
    return await service.update_server(db, current_user.id, server_id, payload)


@router.delete("/{server_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_server(
    server_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    service: ServerService = Depends(get_server_service),
) -> None:
    await service.delete_server(db, current_user.id, server_id)


@router.post("/{server_id}/connect", response_model=ServerConnectResponse)
async def connect_server(
    server_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    service: ServerService = Depends(get_server_service),
) -> ServerConnectResponse:
    return await service.connect_and_discover(db, current_user.id, server_id)


@router.post("/{server_id}/disconnect", response_model=ServerResponse)
async def disconnect_server(
    server_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    service: ServerService = Depends(get_server_service),
) -> ServerResponse:
    return await service.disconnect_server(db, current_user.id, server_id)
