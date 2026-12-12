from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import AuthorizationError, NotFoundError, SecurityError
from app.core.security import CredentialCipher
from app.models.operations import AuditLog
from app.models.server import Server, ServerCredential
from app.modules.servers.schemas import (
    ServerConnectResponse,
    ServerCreateRequest,
    ServerResponse,
    ServerUpdateRequest,
)
from app.modules.ssh.pool import SSHConnectionManager, SSHEndpointConfig


def _to_response(server: Server) -> ServerResponse:
    return ServerResponse(
        id=server.id,
        name=server.name,
        hostname=server.hostname,
        port=server.port,
        username=server.username,
        auth_type=server.auth_type,
        host_key_fingerprint=server.host_key_fingerprint,
        host_key_policy=server.host_key_policy,
        os_name=server.os_name,
        os_version=server.os_version,
        is_supported_os=server.is_supported_os,
        status=server.status,
        last_seen_at=server.last_seen_at,
        metadata=server.metadata_json,
        created_at=server.created_at,
        updated_at=server.updated_at,
    )


class ServerService:
    """Manages server profiles, AES-256-GCM credentials, ownership, and SSH discovery."""

    def __init__(
        self,
        settings: Settings,
        cipher: CredentialCipher,
        ssh_manager: SSHConnectionManager,
    ) -> None:
        self._settings = settings
        self._cipher = cipher
        self._ssh = ssh_manager

    async def list_servers(self, db: AsyncSession, user_id: str) -> list[ServerResponse]:
        rows = (
            await db.scalars(
                select(Server).where(Server.user_id == user_id).order_by(Server.created_at.desc())
            )
        ).all()
        return [_to_response(row) for row in rows]

    async def get_owned_server(self, db: AsyncSession, user_id: str, server_id: str) -> Server:
        server = await db.get(Server, server_id)
        if server is None:
            raise NotFoundError("Server not found.")
        if server.user_id != user_id:
            raise AuthorizationError("You do not have access to this server.")
        return server

    async def get_server(self, db: AsyncSession, user_id: str, server_id: str) -> ServerResponse:
        server = await self.get_owned_server(db, user_id, server_id)
        return _to_response(server)

    async def create_server(
        self, db: AsyncSession, user_id: str, payload: ServerCreateRequest
    ) -> ServerResponse:
        if payload.host_key_policy == "strict" and not payload.host_key_fingerprint:
            raise SecurityError("Strict host-key policy requires a host_key_fingerprint.")

        server = Server(
            user_id=user_id,
            name=payload.name.strip(),
            hostname=payload.hostname.strip(),
            port=payload.port,
            username=payload.username.strip(),
            auth_type=payload.auth_type,
            host_key_fingerprint=payload.host_key_fingerprint,
            host_key_policy=payload.host_key_policy,
            status="unknown",
            metadata_json={},
        )
        db.add(server)
        await db.flush()

        aad = server.id.encode("utf-8")
        enc_secret, nonce = self._cipher.encrypt(payload.secret, associated_data=aad)
        pass_enc, pass_nonce = (None, None)
        if payload.passphrase:
            pass_enc, pass_nonce = self._cipher.encrypt(payload.passphrase, associated_data=aad)

        db.add(
            ServerCredential(
                server_id=server.id,
                encrypted_secret=enc_secret,
                nonce=nonce,
                passphrase_encrypted=pass_enc,
                passphrase_nonce=pass_nonce,
                key_version=self._cipher.key_version,
            )
        )
        db.add(
            AuditLog(
                user_id=user_id,
                server_id=server.id,
                operation="server.create",
                sanitized_args={
                    "name": server.name,
                    "hostname": server.hostname,
                    "port": server.port,
                    "auth_type": server.auth_type,
                },
                risk_level=2,
                status="success",
            )
        )
        await db.commit()
        await db.refresh(server)
        return _to_response(server)

    async def update_server(
        self,
        db: AsyncSession,
        user_id: str,
        server_id: str,
        payload: ServerUpdateRequest,
    ) -> ServerResponse:
        server = await self.get_owned_server(db, user_id, server_id)
        if payload.name is not None:
            server.name = payload.name.strip()
        if payload.hostname is not None:
            server.hostname = payload.hostname.strip()
        if payload.port is not None:
            server.port = payload.port
        if payload.username is not None:
            server.username = payload.username.strip()
        if payload.auth_type is not None:
            server.auth_type = payload.auth_type
        if payload.host_key_policy is not None:
            server.host_key_policy = payload.host_key_policy
        if payload.host_key_fingerprint is not None:
            server.host_key_fingerprint = payload.host_key_fingerprint

        if payload.secret is not None or payload.passphrase is not None:
            cred = await db.scalar(
                select(ServerCredential).where(ServerCredential.server_id == server.id)
            )
            aad = server.id.encode("utf-8")
            if cred is None and payload.secret is not None:
                enc_secret, nonce = self._cipher.encrypt(payload.secret, associated_data=aad)
                cred = ServerCredential(
                    server_id=server.id,
                    encrypted_secret=enc_secret,
                    nonce=nonce,
                    key_version=self._cipher.key_version,
                )
                db.add(cred)
            elif cred is not None:
                if payload.secret is not None:
                    enc_secret, nonce = self._cipher.encrypt(payload.secret, associated_data=aad)
                    cred.encrypted_secret = enc_secret
                    cred.nonce = nonce
                    cred.key_version = self._cipher.key_version
                if payload.passphrase is not None:
                    pass_enc, pass_nonce = self._cipher.encrypt(
                        payload.passphrase, associated_data=aad
                    )
                    cred.passphrase_encrypted = pass_enc
                    cred.passphrase_nonce = pass_nonce

        await self._ssh.disconnect(server.id)
        await db.commit()
        await db.refresh(server)
        return _to_response(server)

    async def delete_server(self, db: AsyncSession, user_id: str, server_id: str) -> None:
        server = await self.get_owned_server(db, user_id, server_id)
        await self._ssh.disconnect(server.id)
        db.add(
            AuditLog(
                user_id=user_id,
                server_id=None,
                operation="server.delete",
                sanitized_args={"deleted_server_id": server.id, "name": server.name},
                risk_level=3,
                status="success",
            )
        )
        await db.delete(server)
        await db.commit()

    async def build_endpoint_config(
        self, db: AsyncSession, user_id: str, server_id: str
    ) -> tuple[Server, SSHEndpointConfig]:
        server = await self.get_owned_server(db, user_id, server_id)
        cred = await db.scalar(
            select(ServerCredential).where(ServerCredential.server_id == server.id)
        )
        if cred is None:
            raise SecurityError("No SSH credentials stored for this server.")
        aad = server.id.encode("utf-8")
        secret = self._cipher.decrypt(cred.encrypted_secret, cred.nonce, associated_data=aad)
        passphrase = None
        if cred.passphrase_encrypted and cred.passphrase_nonce:
            passphrase = self._cipher.decrypt(
                cred.passphrase_encrypted, cred.passphrase_nonce, associated_data=aad
            )
        config = SSHEndpointConfig(
            server_id=server.id,
            hostname=server.hostname,
            port=server.port,
            username=server.username,
            auth_type=server.auth_type,
            secret=secret,
            passphrase=passphrase,
            host_key_fingerprint=server.host_key_fingerprint,
            host_key_policy=server.host_key_policy,
            connect_timeout=self._settings.ssh_connect_timeout_seconds,
            keepalive_interval=self._settings.ssh_keepalive_interval_seconds,
            max_concurrent=self._settings.ssh_max_concurrent_per_server,
        )
        return server, config

    async def connect_and_discover(
        self, db: AsyncSession, user_id: str, server_id: str
    ) -> ServerConnectResponse:
        server, config = await self.build_endpoint_config(db, user_id, server_id)
        try:
            os_name, os_version, is_supported, fp, extra = await self._ssh.test_and_discover(config)
        except Exception as exc:
            server.status = "offline"
            db.add(
                AuditLog(
                    user_id=user_id,
                    server_id=server.id,
                    operation="server.connect",
                    sanitized_args={"hostname": server.hostname, "port": server.port},
                    risk_level=1,
                    status="failed",
                    error_details=str(exc),
                )
            )
            await db.commit()
            raise

        if not server.host_key_fingerprint and fp:
            server.host_key_fingerprint = fp
        server.os_name = os_name
        server.os_version = os_version
        server.is_supported_os = is_supported
        server.status = "online"
        server.last_seen_at = datetime.now(UTC)
        server.metadata_json = {**server.metadata_json, **extra}

        db.add(
            AuditLog(
                user_id=user_id,
                server_id=server.id,
                operation="server.connect",
                sanitized_args={
                    "hostname": server.hostname,
                    "os_name": os_name,
                    "os_version": os_version,
                },
                risk_level=1,
                status="success",
            )
        )
        await db.commit()
        await db.refresh(server)

        msg = (
            f"Connected to {server.hostname} ({os_name or 'Linux'} {os_version or ''}).".strip()
            if is_supported
            else (
                f"Connected, but OS ({os_name or 'Unknown'} {os_version or ''}) "
                "is outside supported Ubuntu LTS versions; degraded mode active."
            )
        )
        return ServerConnectResponse(
            server=_to_response(server),
            connected=True,
            pinned_fingerprint=server.host_key_fingerprint,
            message=msg,
        )

    async def disconnect_server(
        self, db: AsyncSession, user_id: str, server_id: str
    ) -> ServerResponse:
        server = await self.get_owned_server(db, user_id, server_id)
        await self._ssh.disconnect(server.id)
        server.status = "offline"
        await db.commit()
        await db.refresh(server)
        return _to_response(server)
