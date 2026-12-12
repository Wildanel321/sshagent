from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import AuthorizationError, NotFoundError, ProviderError
from app.core.security import CredentialCipher
from app.models.ai import AIModel, AIProvider
from app.models.operations import AuditLog
from app.modules.ai_providers.adapters import (
    DEFAULT_BASE_URLS,
    DEFAULT_MODELS,
    build_provider_adapter,
)
from app.modules.ai_providers.base import AICompletionResult, ToolDefinitionSpec
from app.modules.ai_providers.schemas import (
    AIModelCreateRequest,
    AIModelResponse,
    AIProviderCreateRequest,
    AIProviderResponse,
    AIProviderTestResponse,
    AIProviderUpdateRequest,
)


def _to_response(provider: AIProvider) -> AIProviderResponse:
    return AIProviderResponse(
        id=provider.id,
        name=provider.name,
        provider_type=provider.provider_type,
        base_url=provider.base_url,
        has_api_key=bool(provider.api_key_encrypted),
        is_default=provider.is_default,
        is_enabled=provider.is_enabled,
        timeout_seconds=provider.timeout_seconds,
        max_retries=provider.max_retries,
        health_status=provider.health_status,
        last_checked_at=provider.last_checked_at,
        models=[AIModelResponse.model_validate(m) for m in provider.models],
        created_at=provider.created_at,
    )


class AIProviderService:
    """Manages encrypted AI provider configs, model registry, health tests, and fallback."""

    def __init__(self, cipher: CredentialCipher) -> None:
        self._cipher = cipher

    async def list_providers(self, db: AsyncSession, user_id: str) -> list[AIProviderResponse]:
        rows = (
            await db.scalars(
                select(AIProvider)
                .options(selectinload(AIProvider.models))
                .where(AIProvider.user_id == user_id)
                .order_by(AIProvider.is_default.desc(), AIProvider.created_at.desc())
            )
        ).all()
        return [_to_response(r) for r in rows]

    async def get_owned_provider(
        self, db: AsyncSession, user_id: str, provider_id: str
    ) -> AIProvider:
        provider = await db.scalar(
            select(AIProvider)
            .options(selectinload(AIProvider.models))
            .where(AIProvider.id == provider_id)
        )
        if provider is None:
            raise NotFoundError("AI provider not found.")
        if provider.user_id != user_id:
            raise AuthorizationError("You do not have access to this AI provider.")
        return provider

    async def create_provider(
        self, db: AsyncSession, user_id: str, payload: AIProviderCreateRequest
    ) -> AIProviderResponse:
        if payload.provider_type == "openai_compatible" and not payload.base_url:
            raise ProviderError("Custom base_url is required for openai_compatible providers.")

        if payload.is_default:
            existing = (
                await db.scalars(select(AIProvider).where(AIProvider.user_id == user_id))
            ).all()
            for p in existing:
                p.is_default = False

        provider = AIProvider(
            user_id=user_id,
            name=payload.name.strip(),
            provider_type=payload.provider_type,
            base_url=payload.base_url or DEFAULT_BASE_URLS.get(payload.provider_type),
            is_default=payload.is_default,
            is_enabled=payload.is_enabled,
            timeout_seconds=payload.timeout_seconds,
            max_retries=payload.max_retries,
        )
        db.add(provider)
        await db.flush()

        if payload.api_key:
            enc, nonce = self._cipher.encrypt(
                payload.api_key, associated_data=provider.id.encode("utf-8")
            )
            provider.api_key_encrypted = enc
            provider.nonce = nonce

        defaults = DEFAULT_MODELS.get(payload.provider_type, [])
        for idx, (model_id, display, ctx, tools) in enumerate(defaults):
            db.add(
                AIModel(
                    provider_id=provider.id,
                    model_id=model_id,
                    display_name=display,
                    context_window=ctx,
                    supports_tools=tools,
                    supports_streaming=True,
                    is_default=idx == 0,
                    is_enabled=True,
                )
            )

        db.add(
            AuditLog(
                user_id=user_id,
                operation="provider.create",
                sanitized_args={"name": provider.name, "provider_type": provider.provider_type},
                risk_level=2,
                status="success",
            )
        )
        await db.commit()
        return _to_response(await self.get_owned_provider(db, user_id, provider.id))

    async def update_provider(
        self,
        db: AsyncSession,
        user_id: str,
        provider_id: str,
        payload: AIProviderUpdateRequest,
    ) -> AIProviderResponse:
        provider = await self.get_owned_provider(db, user_id, provider_id)
        if payload.is_default:
            others = (
                await db.scalars(select(AIProvider).where(AIProvider.user_id == user_id))
            ).all()
            for p in others:
                p.is_default = False

        if payload.name is not None:
            provider.name = payload.name.strip()
        if payload.base_url is not None:
            provider.base_url = payload.base_url.strip()
        if payload.is_default is not None:
            provider.is_default = payload.is_default
        if payload.is_enabled is not None:
            provider.is_enabled = payload.is_enabled
        if payload.timeout_seconds is not None:
            provider.timeout_seconds = payload.timeout_seconds
        if payload.max_retries is not None:
            provider.max_retries = payload.max_retries
        if payload.api_key:
            enc, nonce = self._cipher.encrypt(
                payload.api_key, associated_data=provider.id.encode("utf-8")
            )
            provider.api_key_encrypted = enc
            provider.nonce = nonce

        await db.commit()
        return _to_response(await self.get_owned_provider(db, user_id, provider.id))

    async def delete_provider(self, db: AsyncSession, user_id: str, provider_id: str) -> None:
        provider = await self.get_owned_provider(db, user_id, provider_id)
        await db.delete(provider)
        await db.commit()

    async def add_model(
        self, db: AsyncSession, user_id: str, provider_id: str, payload: AIModelCreateRequest
    ) -> AIModelResponse:
        provider = await self.get_owned_provider(db, user_id, provider_id)
        if payload.is_default:
            for m in provider.models:
                m.is_default = False
        model = AIModel(
            provider_id=provider.id,
            model_id=payload.model_id.strip(),
            display_name=payload.display_name.strip(),
            context_window=payload.context_window,
            supports_tools=payload.supports_tools,
            supports_streaming=payload.supports_streaming,
            is_default=payload.is_default,
            is_enabled=True,
        )
        db.add(model)
        await db.commit()
        await db.refresh(model)
        return AIModelResponse.model_validate(model)

    def _decrypt_key(self, provider: AIProvider) -> str | None:
        if provider.api_key_encrypted and provider.nonce:
            return self._cipher.decrypt(
                provider.api_key_encrypted,
                provider.nonce,
                associated_data=provider.id.encode("utf-8"),
            )
        return None

    async def test_provider(
        self, db: AsyncSession, user_id: str, provider_id: str
    ) -> AIProviderTestResponse:
        provider = await self.get_owned_provider(db, user_id, provider_id)
        api_key = self._decrypt_key(provider)
        default_model = next((m for m in provider.models if m.is_default), None)
        adapter = build_provider_adapter(
            provider_type=provider.provider_type,
            base_url=provider.base_url,
            api_key=api_key,
            timeout_seconds=provider.timeout_seconds,
            max_retries=provider.max_retries,
            supports_tools=default_model.supports_tools if default_model else True,
        )
        healthy, msg = await adapter.health_check(
            model=default_model.model_id if default_model else None
        )
        provider.health_status = "healthy" if healthy else "unhealthy"
        provider.last_checked_at = datetime.now(UTC)
        await db.commit()
        caps = adapter.capabilities()
        return AIProviderTestResponse(
            healthy=healthy,
            health_status=provider.health_status,
            message=msg,
            capabilities={
                "native_tools": caps.native_tools,
                "streaming": caps.streaming,
                "json_mode": caps.json_mode,
            },
        )

    async def complete_with_fallback(
        self,
        db: AsyncSession,
        user_id: str,
        messages: list[dict[str, Any]],
        tools: list[ToolDefinitionSpec] | None = None,
        preferred_provider_id: str | None = None,
        preferred_model_id: str | None = None,
    ) -> AICompletionResult:
        """Run completion using preferred/default provider and fall back to backups on failure."""
        providers = list(
            (
                await db.scalars(
                    select(AIProvider)
                    .options(selectinload(AIProvider.models))
                    .where(AIProvider.user_id == user_id, AIProvider.is_enabled.is_(True))
                    .order_by(AIProvider.is_default.desc(), AIProvider.created_at.asc())
                )
            ).all()
        )
        if not providers:
            raise ProviderError("No enabled AI providers configured for this user.")

        if preferred_provider_id:
            providers.sort(key=lambda p: 0 if p.id == preferred_provider_id else 1)

        errors: list[str] = []
        for idx, provider in enumerate(providers):
            model_obj = next(
                (m for m in provider.models if m.is_enabled and m.is_default),
                next((m for m in provider.models if m.is_enabled), None),
            )
            model_id = (
                preferred_model_id
                if idx == 0 and preferred_model_id
                else (model_obj.model_id if model_obj else "gpt-4o-mini")
            )
            supports_tools = model_obj.supports_tools if model_obj else True
            try:
                adapter = build_provider_adapter(
                    provider_type=provider.provider_type,
                    base_url=provider.base_url,
                    api_key=self._decrypt_key(provider),
                    timeout_seconds=provider.timeout_seconds,
                    max_retries=provider.max_retries,
                    supports_tools=supports_tools,
                )
                return await adapter.complete(messages=messages, model=model_id, tools=tools)
            except ProviderError as exc:
                errors.append(f"{provider.name}: {exc.message}")
                continue

        raise ProviderError("All configured AI providers failed: " + " | ".join(errors))
