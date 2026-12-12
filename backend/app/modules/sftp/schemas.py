from pydantic import BaseModel, Field


class SFTPListEntry(BaseModel):
    filename: str
    path: str
    is_dir: bool
    size: int | None = None
    permissions: int | None = None
    permissions_octal: str | None = None
    mtime: int | None = None


class SFTPDirectoryResponse(BaseModel):
    path: str
    entries: list[SFTPListEntry]


class SFTPFileContentResponse(BaseModel):
    path: str
    content: str
    size: int


class SFTPWriteRequest(BaseModel):
    path: str = Field(min_length=1, max_length=1024)
    content: str = Field(max_length=2_097_152)
    create_backup: bool = True


class SFTPPathRequest(BaseModel):
    path: str = Field(min_length=1, max_length=1024)


class SFTPMoveCopyRequest(BaseModel):
    source_path: str = Field(min_length=1, max_length=1024)
    target_path: str = Field(min_length=1, max_length=1024)


class SFTPChmodRequest(BaseModel):
    path: str = Field(min_length=1, max_length=1024)
    mode: str = Field(pattern=r"^0?[0-7]{3,4}$")


class SFTPOperationResult(BaseModel):
    operation: str
    path: str
    target_path: str | None = None
    backup_path: str | None = None
    bytes_transferred: int = 0
    status: str = "success"
