from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import ServiceContainer, get_container, get_db
from app.models.auth import User
from app.modules.ai_providers.schemas import (
    AIModelCreateRequest,
    AIModelResponse,
    AIProviderCreateRequest,
    AIProviderResponse,
    AIProviderTestResponse,
    AIProviderUpdateRequest,
)
from app.modules.ai_providers.service import AIProviderService
from app.modules.auth.dependencies import get_current_user

router = APIRouter(prefix="/providers", tags=["providers"])


def get_provider_service(container: ServiceContainer = Depends(get_container)) -> AIProviderService:
    return AIProviderService(container.cipher)


@router.get("", response_model=list[AIProviderResponse])
async def list_providers(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    service: AIProviderService = Depends(get_provider_service),
) -> list[AIProviderResponse]:
    return await service.list_providers(db, current_user.id)


@router.post("", response_model=AIProviderResponse, status_code=status.HTTP_201_CREATED)
async def create_provider(
    payload: AIProviderCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    service: AIProviderService = Depends(get_provider_service),
) -> AIProviderResponse:
    return await service.create_provider(db, current_user.id, payload)


@router.patch("/{provider_id}", response_model=AIProviderResponse)
async def update_provider(
    provider_id: str,
    payload: AIProviderUpdateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    service: AIProviderService = Depends(get_provider_service),
) -> AIProviderResponse:
    return await service.update_provider(db, current_user.id, provider_id, payload)


@router.delete("/{provider_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_provider(
    provider_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    service: AIProviderService = Depends(get_provider_service),
) -> None:
    await service.delete_provider(db, current_user.id, provider_id)


@router.post("/{provider_id}/test", response_model=AIProviderTestResponse)
async def test_provider(
    provider_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    service: AIProviderService = Depends(get_provider_service),
) -> AIProviderTestResponse:
    return await service.test_provider(db, current_user.id, provider_id)


@router.post(
    "/{provider_id}/models",
    response_model=AIModelResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_provider_model(
    provider_id: str,
    payload: AIModelCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    service: AIProviderService = Depends(get_provider_service),
) -> AIModelResponse:
    return await service.add_model(db, current_user.id, provider_id, payload)
