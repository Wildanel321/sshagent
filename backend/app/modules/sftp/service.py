import posixpath
import stat
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import SecurityError
from app.models.operations import FileOperation
from app.modules.audit.service import AuditService
from app.modules.policy.engine import FORBIDDEN_DELETE_PATHS, validate_remote_path
from app.modules.servers.service import ServerService
from app.modules.sftp.schemas import (
    SFTPDirectoryResponse,
    SFTPFileContentResponse,
    SFTPListEntry,
    SFTPOperationResult,
)
from app.modules.ssh.pool import SSHConnectionManager


class SFTPService:
    """Secure SFTP operations with traversal guards, transfer limits, backups, and auditing."""

    def __init__(
        self,
        settings: Settings,
        ssh_manager: SSHConnectionManager,
        server_service: ServerService,
        audit: AuditService | None = None,
    ) -> None:
        self._settings = settings
        self._ssh = ssh_manager
        self._servers = server_service
        self._audit = audit or AuditService()

    async def list_directory(
        self, db: AsyncSession, user_id: str, server_id: str, path: str
    ) -> SFTPDirectoryResponse:
        safe_path = validate_remote_path(path)
        _srv, cfg = await self._servers.build_endpoint_config(db, user_id, server_id)
        async with self._ssh.sftp_client(cfg) as sftp:
            raw_entries = await sftp.readdir(safe_path)
            entries: list[SFTPListEntry] = []
            for entry in raw_entries:
                fname = (
                    entry.filename.decode("utf-8", errors="replace")
                    if isinstance(entry.filename, bytes)
                    else entry.filename
                )
                if fname in {".", ".."}:
                    continue
                perms = getattr(entry.attrs, "permissions", None)
                is_dir = bool(perms is not None and stat.S_ISDIR(perms))
                octal = oct(stat.S_IMODE(perms))[2:].zfill(4) if perms is not None else None
                entries.append(
                    SFTPListEntry(
                        filename=fname,
                        path=posixpath.join(safe_path, fname),
                        is_dir=is_dir,
                        size=getattr(entry.attrs, "size", None),
                        permissions=perms,
                        permissions_octal=octal,
                        mtime=getattr(entry.attrs, "mtime", None),
                    )
                )
        entries.sort(key=lambda e: (not e.is_dir, e.filename.lower()))
        return SFTPDirectoryResponse(path=safe_path, entries=entries)

    async def read_file(
        self, db: AsyncSession, user_id: str, server_id: str, path: str
    ) -> SFTPFileContentResponse:
        safe_path = validate_remote_path(path)
        _srv, cfg = await self._servers.build_endpoint_config(db, user_id, server_id)
        max_preview = min(self._settings.sftp_max_transfer_bytes, 2_097_152)
        async with self._ssh.sftp_client(cfg) as sftp:
            attrs = await sftp.stat(safe_path)
            if attrs.size is not None and attrs.size > max_preview:
                raise SecurityError("File exceeds text preview limit (2 MiB); download instead.")
            async with sftp.open(safe_path, "rb") as f:
                raw = await f.read(max_preview)
        raw_bytes = raw.encode("utf-8") if isinstance(raw, str) else bytes(raw)
        content = raw_bytes.decode("utf-8", errors="replace")
        return SFTPFileContentResponse(path=safe_path, content=content, size=len(raw_bytes))

    async def write_file(
        self,
        db: AsyncSession,
        user_id: str,
        server_id: str,
        path: str,
        content: str,
        create_backup: bool = True,
    ) -> SFTPOperationResult:
        safe_path = validate_remote_path(path)
        encoded = content.encode("utf-8")
        if len(encoded) > self._settings.sftp_max_transfer_bytes:
            raise SecurityError("File content exceeds SFTP transfer size limit.")

        _srv, cfg = await self._servers.build_endpoint_config(db, user_id, server_id)
        backup_path: str | None = None
        async with self._ssh.sftp_client(cfg) as sftp:
            if create_backup and await sftp.exists(safe_path):
                stamp = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
                backup_path = f"{safe_path}.bak.{stamp}"
                async with sftp.open(safe_path, "rb") as src, sftp.open(backup_path, "wb") as dst:
                    await dst.write(await src.read())
            async with sftp.open(safe_path, "wb") as f:
                await f.write(encoded)

        await self._record_file_op(
            db,
            user_id=user_id,
            server_id=server_id,
            operation="write",
            remote_path=safe_path,
            backup_path=backup_path,
            bytes_transferred=len(encoded),
            risk_level=4 if safe_path.startswith("/etc/") else 3,
        )
        return SFTPOperationResult(
            operation="write",
            path=safe_path,
            backup_path=backup_path,
            bytes_transferred=len(encoded),
        )

    async def upload_bytes(
        self,
        db: AsyncSession,
        user_id: str,
        server_id: str,
        path: str,
        data: bytes,
    ) -> SFTPOperationResult:
        safe_path = validate_remote_path(path)
        if len(data) > self._settings.sftp_max_transfer_bytes:
            raise SecurityError("Uploaded file exceeds configured SFTP size limit.")
        _srv, cfg = await self._servers.build_endpoint_config(db, user_id, server_id)
        async with self._ssh.sftp_client(cfg) as sftp:
            async with sftp.open(safe_path, "wb") as f:
                await f.write(data)
        await self._record_file_op(
            db,
            user_id=user_id,
            server_id=server_id,
            operation="upload",
            remote_path=safe_path,
            bytes_transferred=len(data),
            risk_level=3,
        )
        return SFTPOperationResult(operation="upload", path=safe_path, bytes_transferred=len(data))

    async def download_bytes(
        self, db: AsyncSession, user_id: str, server_id: str, path: str
    ) -> tuple[str, bytes]:
        safe_path = validate_remote_path(path)
        _srv, cfg = await self._servers.build_endpoint_config(db, user_id, server_id)
        async with self._ssh.sftp_client(cfg) as sftp:
            attrs = await sftp.stat(safe_path)
            if attrs.size is not None and attrs.size > self._settings.sftp_max_transfer_bytes:
                raise SecurityError("Remote file exceeds configured SFTP download size limit.")
            async with sftp.open(safe_path, "rb") as f:
                raw = await f.read(self._settings.sftp_max_transfer_bytes + 1)
        raw_bytes = raw.encode("utf-8") if isinstance(raw, str) else bytes(raw)
        if len(raw_bytes) > self._settings.sftp_max_transfer_bytes:
            raise SecurityError("Remote file exceeds configured SFTP download size limit.")
        await self._record_file_op(
            db,
            user_id=user_id,
            server_id=server_id,
            operation="download",
            remote_path=safe_path,
            bytes_transferred=len(raw_bytes),
            risk_level=1,
        )
        return posixpath.basename(safe_path), raw_bytes

    async def mkdir(
        self, db: AsyncSession, user_id: str, server_id: str, path: str
    ) -> SFTPOperationResult:
        safe_path = validate_remote_path(path)
        _srv, cfg = await self._servers.build_endpoint_config(db, user_id, server_id)
        async with self._ssh.sftp_client(cfg) as sftp:
            await sftp.makedirs(safe_path, exist_ok=True)
        await self._record_file_op(
            db,
            user_id=user_id,
            server_id=server_id,
            operation="mkdir",
            remote_path=safe_path,
            risk_level=2,
        )
        return SFTPOperationResult(operation="mkdir", path=safe_path)

    async def rename(
        self, db: AsyncSession, user_id: str, server_id: str, source: str, target: str
    ) -> SFTPOperationResult:
        src = validate_remote_path(source)
        dst = validate_remote_path(target)
        _srv, cfg = await self._servers.build_endpoint_config(db, user_id, server_id)
        async with self._ssh.sftp_client(cfg) as sftp:
            await sftp.rename(src, dst)
        await self._record_file_op(
            db,
            user_id=user_id,
            server_id=server_id,
            operation="rename",
            remote_path=src,
            target_path=dst,
            risk_level=3,
        )
        return SFTPOperationResult(operation="rename", path=src, target_path=dst)

    async def copy(
        self, db: AsyncSession, user_id: str, server_id: str, source: str, target: str
    ) -> SFTPOperationResult:
        src = validate_remote_path(source)
        dst = validate_remote_path(target)
        _srv, cfg = await self._servers.build_endpoint_config(db, user_id, server_id)
        async with self._ssh.sftp_client(cfg) as sftp:
            attrs = await sftp.stat(src)
            if attrs.size is not None and attrs.size > self._settings.sftp_max_transfer_bytes:
                raise SecurityError("File exceeds SFTP copy limit.")
            async with sftp.open(src, "rb") as s_file:
                data = await s_file.read()
            raw = data.encode("utf-8") if isinstance(data, str) else bytes(data)
            async with sftp.open(dst, "wb") as d_file:
                await d_file.write(raw)
        await self._record_file_op(
            db,
            user_id=user_id,
            server_id=server_id,
            operation="copy",
            remote_path=src,
            target_path=dst,
            bytes_transferred=len(raw),
            risk_level=2,
        )
        return SFTPOperationResult(
            operation="copy", path=src, target_path=dst, bytes_transferred=len(raw)
        )

    async def chmod(
        self, db: AsyncSession, user_id: str, server_id: str, path: str, mode: str
    ) -> SFTPOperationResult:
        safe_path = validate_remote_path(path)
        mode_int = int(mode, 8)
        _srv, cfg = await self._servers.build_endpoint_config(db, user_id, server_id)
        async with self._ssh.sftp_client(cfg) as sftp:
            await sftp.chmod(safe_path, mode_int)
        await self._record_file_op(
            db,
            user_id=user_id,
            server_id=server_id,
            operation="chmod",
            remote_path=safe_path,
            risk_level=4,
        )
        return SFTPOperationResult(operation="chmod", path=safe_path)

    async def delete(
        self, db: AsyncSession, user_id: str, server_id: str, path: str
    ) -> SFTPOperationResult:
        safe_path = validate_remote_path(path)
        if safe_path in FORBIDDEN_DELETE_PATHS:
            raise SecurityError(f"Deleting protected system directory '{safe_path}' is blocked.")
        _srv, cfg = await self._servers.build_endpoint_config(db, user_id, server_id)
        async with self._ssh.sftp_client(cfg) as sftp:
            if await sftp.isdir(safe_path):
                # Prevent accidental directory-wide deletion: only empty dirs allowed.
                entries = [
                    e for e in await sftp.readdir(safe_path) if e.filename not in {".", ".."}
                ]
                if entries:
                    raise SecurityError(
                        "Recursive directory-wide deletion is blocked; remove contents explicitly."
                    )
                await sftp.rmdir(safe_path)
            else:
                await sftp.remove(safe_path)
        await self._record_file_op(
            db,
            user_id=user_id,
            server_id=server_id,
            operation="delete",
            remote_path=safe_path,
            risk_level=4,
        )
        return SFTPOperationResult(operation="delete", path=safe_path)

    async def _record_file_op(
        self,
        db: AsyncSession,
        *,
        user_id: str,
        server_id: str,
        operation: str,
        remote_path: str,
        target_path: str | None = None,
        backup_path: str | None = None,
        bytes_transferred: int = 0,
        risk_level: int = 2,
    ) -> None:
        db.add(
            FileOperation(
                user_id=user_id,
                server_id=server_id,
                operation=operation,
                remote_path=remote_path,
                target_path=target_path,
                backup_path=backup_path,
                bytes_transferred=bytes_transferred,
                status="success",
            )
        )
        await self._audit.record(
            db,
            user_id=user_id,
            server_id=server_id,
            operation=f"sftp.{operation}",
            args={
                "remote_path": remote_path,
                "target_path": target_path,
                "backup_path": backup_path,
                "bytes": bytes_transferred,
            },
            risk_level=risk_level,
            status="success",
            commit=False,
        )
        await db.commit()
