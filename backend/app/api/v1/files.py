from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import ServiceContainer, get_container, get_db
from app.models.auth import User
from app.modules.auth.dependencies import get_current_user
from app.modules.servers.service import ServerService
from app.modules.sftp.schemas import (
    SFTPChmodRequest,
    SFTPDirectoryResponse,
    SFTPFileContentResponse,
    SFTPMoveCopyRequest,
    SFTPOperationResult,
    SFTPPathRequest,
    SFTPWriteRequest,
)
from app.modules.sftp.service import SFTPService

router = APIRouter(prefix="/servers/{server_id}/files", tags=["files"])


def get_sftp_service(container: ServiceContainer = Depends(get_container)) -> SFTPService:
    server_service = ServerService(
        settings=container.settings,
        cipher=container.cipher,
        ssh_manager=container.ssh_manager,
    )
    return SFTPService(
        settings=container.settings,
        ssh_manager=container.ssh_manager,
        server_service=server_service,
    )


@router.get("/list", response_model=SFTPDirectoryResponse)
async def list_directory(
    server_id: str,
    path: str = Query(default="/"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    service: SFTPService = Depends(get_sftp_service),
) -> SFTPDirectoryResponse:
    return await service.list_directory(db, current_user.id, server_id, path)


@router.get("/read", response_model=SFTPFileContentResponse)
async def read_file(
    server_id: str,
    path: str = Query(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    service: SFTPService = Depends(get_sftp_service),
) -> SFTPFileContentResponse:
    return await service.read_file(db, current_user.id, server_id, path)


@router.post("/write", response_model=SFTPOperationResult)
async def write_file(
    server_id: str,
    payload: SFTPWriteRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    service: SFTPService = Depends(get_sftp_service),
) -> SFTPOperationResult:
    return await service.write_file(
        db,
        current_user.id,
        server_id,
        payload.path,
        payload.content,
        create_backup=payload.create_backup,
    )


@router.post("/upload", response_model=SFTPOperationResult)
async def upload_file(
    server_id: str,
    path: str = Form(...),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    service: SFTPService = Depends(get_sftp_service),
) -> SFTPOperationResult:
    data = await file.read()
    return await service.upload_bytes(db, current_user.id, server_id, path, data)


@router.get("/download")
async def download_file(
    server_id: str,
    path: str = Query(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    service: SFTPService = Depends(get_sftp_service),
) -> Response:
    filename, data = await service.download_bytes(db, current_user.id, server_id, path)
    return Response(
        content=data,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/mkdir", response_model=SFTPOperationResult)
async def mkdir(
    server_id: str,
    payload: SFTPPathRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    service: SFTPService = Depends(get_sftp_service),
) -> SFTPOperationResult:
    return await service.mkdir(db, current_user.id, server_id, payload.path)


@router.post("/rename", response_model=SFTPOperationResult)
async def rename_path(
    server_id: str,
    payload: SFTPMoveCopyRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    service: SFTPService = Depends(get_sftp_service),
) -> SFTPOperationResult:
    return await service.rename(
        db, current_user.id, server_id, payload.source_path, payload.target_path
    )


@router.post("/copy", response_model=SFTPOperationResult)
async def copy_path(
    server_id: str,
    payload: SFTPMoveCopyRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    service: SFTPService = Depends(get_sftp_service),
) -> SFTPOperationResult:
    return await service.copy(
        db, current_user.id, server_id, payload.source_path, payload.target_path
    )


@router.post("/chmod", response_model=SFTPOperationResult)
async def chmod_path(
    server_id: str,
    payload: SFTPChmodRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    service: SFTPService = Depends(get_sftp_service),
) -> SFTPOperationResult:
    return await service.chmod(db, current_user.id, server_id, payload.path, payload.mode)


@router.delete("/delete", response_model=SFTPOperationResult)
async def delete_path(
    server_id: str,
    path: str = Query(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    service: SFTPService = Depends(get_sftp_service),
) -> SFTPOperationResult:
    return await service.delete(db, current_user.id, server_id, path)
