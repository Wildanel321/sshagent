import base64
import shlex
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.modules.ai_providers.base import ToolDefinitionSpec
from app.modules.policy.engine import RiskLevel, validate_remote_path
from app.modules.ssh.pool import SSHConnectionManager, SSHEndpointConfig


class EmptyInput(BaseModel):
    pass


class ExecuteCommandInput(BaseModel):
    command: str = Field(min_length=1, max_length=4096)
    timeout_seconds: int = Field(default=30, ge=1, le=120)


class CheckCommandInput(BaseModel):
    binary_name: str = Field(min_length=1, max_length=120, pattern=r"^[A-Za-z0-9._-]+$")


class PathInput(BaseModel):
    path: str = Field(min_length=1, max_length=1024)


class WriteFileInput(BaseModel):
    path: str = Field(min_length=1, max_length=1024)
    content: str = Field(max_length=1_048_576)
    create_backup: bool = True


class UploadFileInput(BaseModel):
    path: str = Field(min_length=1, max_length=1024)
    content_base64: str = Field(min_length=1)


class RenameFileInput(BaseModel):
    source_path: str = Field(min_length=1, max_length=1024)
    target_path: str = Field(min_length=1, max_length=1024)


class ContainerInput(BaseModel):
    container_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.-]+$")


class ContainerLogsInput(BaseModel):
    container_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.-]+$")
    tail: int = Field(default=100, ge=1, le=1000)


class ComposeProjectInput(BaseModel):
    project_dir: str = Field(min_length=1, max_length=1024)
    action: Literal["ps", "up", "down", "restart", "pull", "logs"]


class ServiceInput(BaseModel):
    service_name: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.@-]+$")


class PackageInstallInput(BaseModel):
    package_name: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9.+_-]+$")


class InspectLogsInput(BaseModel):
    unit: str | None = Field(default=None, max_length=128, pattern=r"^[A-Za-z0-9_.@-]+$")
    lines: int = Field(default=100, ge=1, le=500)


class ToolExecutionOutput(BaseModel):
    ok: bool
    exit_status: int = 0
    data: Any = None
    stdout: str = ""
    stderr: str = ""


ToolHandler = Callable[
    [SSHConnectionManager, SSHEndpointConfig, BaseModel], Awaitable[ToolExecutionOutput]
]


@dataclass(frozen=True)
class RegisteredTool:
    name: str
    category: str
    description: str
    input_model: type[BaseModel]
    risk_level: RiskLevel
    timeout_seconds: int
    permission: str
    handler: ToolHandler


async def _run_ssh(
    ssh: SSHConnectionManager,
    cfg: SSHEndpointConfig,
    cmd: str,
    timeout_seconds: int = 30,
) -> ToolExecutionOutput:
    res = await ssh.run_command(cfg, cmd, timeout_seconds=timeout_seconds)
    return ToolExecutionOutput(
        ok=res.exit_status == 0,
        exit_status=res.exit_status,
        stdout=res.stdout,
        stderr=res.stderr,
        data={"truncated": res.truncated, "duration_ms": res.duration_ms},
    )


async def _list_dir(
    ssh: SSHConnectionManager, cfg: SSHEndpointConfig, args: BaseModel
) -> ToolExecutionOutput:
    inp = PathInput.model_validate(args)
    safe_path = validate_remote_path(inp.path)
    async with ssh.sftp_client(cfg) as sftp:
        entries = await sftp.readdir(safe_path)
        items = [
            {
                "filename": e.filename,
                "size": getattr(e.attrs, "size", None),
                "permissions": getattr(e.attrs, "permissions", None),
                "mtime": getattr(e.attrs, "mtime", None),
            }
            for e in entries
            if e.filename not in {".", ".."}
        ]
    return ToolExecutionOutput(ok=True, data={"path": safe_path, "entries": items})


async def _read_file(
    ssh: SSHConnectionManager, cfg: SSHEndpointConfig, args: BaseModel
) -> ToolExecutionOutput:
    inp = PathInput.model_validate(args)
    safe_path = validate_remote_path(inp.path)
    async with ssh.sftp_client(cfg) as sftp:
        async with sftp.open(safe_path, "r", encoding="utf-8", errors="replace") as f:
            content = await f.read(262_144)
    return ToolExecutionOutput(ok=True, stdout=str(content), data={"path": safe_path})


async def _write_file(
    ssh: SSHConnectionManager, cfg: SSHEndpointConfig, args: BaseModel
) -> ToolExecutionOutput:
    inp = WriteFileInput.model_validate(args)
    safe_path = validate_remote_path(inp.path)
    backup_path: str | None = None
    async with ssh.sftp_client(cfg) as sftp:
        if inp.create_backup and await sftp.exists(safe_path):
            backup_path = f"{safe_path}.bak"
            async with sftp.open(safe_path, "rb") as src, sftp.open(backup_path, "wb") as dst:
                await dst.write(await src.read())
        async with sftp.open(safe_path, "w", encoding="utf-8") as f:
            await f.write(inp.content)
    return ToolExecutionOutput(
        ok=True, data={"path": safe_path, "backup_path": backup_path, "bytes": len(inp.content)}
    )


async def _upload_file(
    ssh: SSHConnectionManager, cfg: SSHEndpointConfig, args: BaseModel
) -> ToolExecutionOutput:
    inp = UploadFileInput.model_validate(args)
    safe_path = validate_remote_path(inp.path)
    raw_bytes = base64.b64decode(inp.content_base64.encode("ascii"))
    async with ssh.sftp_client(cfg) as sftp:
        async with sftp.open(safe_path, "wb") as f:
            await f.write(raw_bytes)
    return ToolExecutionOutput(ok=True, data={"path": safe_path, "bytes": len(raw_bytes)})


async def _download_file(
    ssh: SSHConnectionManager, cfg: SSHEndpointConfig, args: BaseModel
) -> ToolExecutionOutput:
    inp = PathInput.model_validate(args)
    safe_path = validate_remote_path(inp.path)
    async with ssh.sftp_client(cfg) as sftp:
        async with sftp.open(safe_path, "rb") as f:
            data = await f.read(1_048_576)
    raw = data.encode("utf-8") if isinstance(data, str) else bytes(data)
    encoded = base64.b64encode(raw).decode("ascii")
    return ToolExecutionOutput(
        ok=True, data={"path": safe_path, "bytes": len(raw), "content_base64": encoded}
    )


async def _mkdir(
    ssh: SSHConnectionManager, cfg: SSHEndpointConfig, args: BaseModel
) -> ToolExecutionOutput:
    inp = PathInput.model_validate(args)
    safe_path = validate_remote_path(inp.path)
    async with ssh.sftp_client(cfg) as sftp:
        await sftp.makedirs(safe_path, exist_ok=True)
    return ToolExecutionOutput(ok=True, data={"path": safe_path})


async def _rename_file(
    ssh: SSHConnectionManager, cfg: SSHEndpointConfig, args: BaseModel
) -> ToolExecutionOutput:
    inp = RenameFileInput.model_validate(args)
    src = validate_remote_path(inp.source_path)
    dst = validate_remote_path(inp.target_path)
    async with ssh.sftp_client(cfg) as sftp:
        await sftp.rename(src, dst)
    return ToolExecutionOutput(ok=True, data={"source": src, "target": dst})


async def _delete_file(
    ssh: SSHConnectionManager, cfg: SSHEndpointConfig, args: BaseModel
) -> ToolExecutionOutput:
    inp = PathInput.model_validate(args)
    safe_path = validate_remote_path(inp.path)
    async with ssh.sftp_client(cfg) as sftp:
        if await sftp.isdir(safe_path):
            await sftp.rmdir(safe_path)
        else:
            await sftp.remove(safe_path)
    return ToolExecutionOutput(ok=True, data={"deleted": safe_path})


async def _manage_compose(
    ssh: SSHConnectionManager, cfg: SSHEndpointConfig, args: BaseModel
) -> ToolExecutionOutput:
    inp = ComposeProjectInput.model_validate(args)
    safe_dir = shlex.quote(validate_remote_path(inp.project_dir))
    suffix = " -d" if inp.action == "up" else ""
    return await _run_ssh(
        ssh,
        cfg,
        f"cd {safe_dir} && docker compose {inp.action}{suffix}",
        timeout_seconds=60,
    )


async def _inspect_logs(
    ssh: SSHConnectionManager, cfg: SSHEndpointConfig, args: BaseModel
) -> ToolExecutionOutput:
    inp = InspectLogsInput.model_validate(args)
    cmd = f"journalctl -n {inp.lines} --no-pager"
    if inp.unit:
        cmd += f" -u {shlex.quote(inp.unit)}"
    return await _run_ssh(ssh, cfg, cmd, timeout_seconds=15)


class ToolRegistry:
    """Authoritative registry of all typed AI-callable infrastructure tools."""

    def __init__(self) -> None:
        self._tools: dict[str, RegisteredTool] = {}
        self._register_defaults()

    def register(self, tool: RegisteredTool) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> RegisteredTool | None:
        return self._tools.get(name)

    def list_tools(self) -> list[RegisteredTool]:
        return list(self._tools.values())

    def to_provider_specs(self) -> list[ToolDefinitionSpec]:
        return [
            ToolDefinitionSpec(
                name=t.name,
                description=t.description,
                parameters=t.input_model.model_json_schema(),
            )
            for t in self._tools.values()
        ]

    def _register_defaults(self) -> None:
        # SERVER
        self.register(
            RegisteredTool(
                "get_server_info",
                "SERVER",
                "Inspect Ubuntu OS version, kernel, hostname, and architecture.",
                EmptyInput,
                RiskLevel.READ_ONLY,
                15,
                "server:read",
                lambda s, c, _a: _run_ssh(
                    s, c, "cat /etc/os-release; echo '---'; uname -a; hostname"
                ),
            )
        )
        self.register(
            RegisteredTool(
                "get_system_uptime",
                "SERVER",
                "Get system uptime and load averages.",
                EmptyInput,
                RiskLevel.READ_ONLY,
                10,
                "server:read",
                lambda s, c, _a: _run_ssh(s, c, "uptime && cat /proc/loadavg"),
            )
        )
        self.register(
            RegisteredTool(
                "get_cpu_usage",
                "SERVER",
                "Inspect CPU core count and utilization snapshot.",
                EmptyInput,
                RiskLevel.READ_ONLY,
                15,
                "server:read",
                lambda s, c, _a: _run_ssh(s, c, "nproc && top -bn1 | head -n 5"),
            )
        )
        self.register(
            RegisteredTool(
                "get_memory_usage",
                "SERVER",
                "Inspect RAM and swap usage in megabytes.",
                EmptyInput,
                RiskLevel.READ_ONLY,
                10,
                "server:read",
                lambda s, c, _a: _run_ssh(s, c, "free -m"),
            )
        )
        self.register(
            RegisteredTool(
                "get_disk_usage",
                "SERVER",
                "Inspect mounted filesystem disk usage.",
                EmptyInput,
                RiskLevel.READ_ONLY,
                10,
                "server:read",
                lambda s, c, _a: _run_ssh(s, c, "df -hT -x tmpfs -x devtmpfs"),
            )
        )
        self.register(
            RegisteredTool(
                "get_network_info",
                "SERVER",
                "Inspect network interfaces, addresses, and default routes.",
                EmptyInput,
                RiskLevel.READ_ONLY,
                10,
                "server:read",
                lambda s, c, _a: _run_ssh(s, c, "ip -br addr && ip route"),
            )
        )

        # SSH
        self.register(
            RegisteredTool(
                "execute_command",
                "SSH",
                "Execute a policy-validated command on the remote server.",
                ExecuteCommandInput,
                RiskLevel.LOW_RISK,
                60,
                "ssh:exec",
                lambda s, c, a: _run_ssh(
                    s,
                    c,
                    ExecuteCommandInput.model_validate(a).command,
                    timeout_seconds=ExecuteCommandInput.model_validate(a).timeout_seconds,
                ),
            )
        )
        self.register(
            RegisteredTool(
                "check_command",
                "SSH",
                "Check whether a binary exists in PATH on the remote server.",
                CheckCommandInput,
                RiskLevel.READ_ONLY,
                10,
                "ssh:read",
                lambda s, c, a: _run_ssh(
                    s,
                    c,
                    f"command -v {shlex.quote(CheckCommandInput.model_validate(a).binary_name)}",
                ),
            )
        )
        self.register(
            RegisteredTool(
                "get_command_output",
                "SSH",
                "Re-run a safe diagnostic check or read output from /tmp.",
                PathInput,
                RiskLevel.READ_ONLY,
                15,
                "ssh:read",
                _read_file,
            )
        )

        # FILES
        self.register(
            RegisteredTool(
                "list_directory",
                "FILES",
                "List directory contents via SFTP.",
                PathInput,
                RiskLevel.READ_ONLY,
                15,
                "files:read",
                _list_dir,
            )
        )
        self.register(
            RegisteredTool(
                "read_file",
                "FILES",
                "Read a remote text file safely via SFTP.",
                PathInput,
                RiskLevel.READ_ONLY,
                15,
                "files:read",
                _read_file,
            )
        )
        self.register(
            RegisteredTool(
                "write_file",
                "FILES",
                "Write text file via SFTP with automatic .bak backup.",
                WriteFileInput,
                RiskLevel.MEDIUM_RISK,
                20,
                "files:write",
                _write_file,
            )
        )
        self.register(
            RegisteredTool(
                "upload_file",
                "FILES",
                "Upload base64 file content via SFTP.",
                UploadFileInput,
                RiskLevel.MEDIUM_RISK,
                30,
                "files:write",
                _upload_file,
            )
        )
        self.register(
            RegisteredTool(
                "download_file",
                "FILES",
                "Download file content via SFTP.",
                PathInput,
                RiskLevel.READ_ONLY,
                30,
                "files:read",
                _download_file,
            )
        )
        self.register(
            RegisteredTool(
                "create_directory",
                "FILES",
                "Create a remote directory via SFTP.",
                PathInput,
                RiskLevel.LOW_RISK,
                15,
                "files:write",
                _mkdir,
            )
        )
        self.register(
            RegisteredTool(
                "rename_file",
                "FILES",
                "Rename or move a remote file via SFTP.",
                RenameFileInput,
                RiskLevel.MEDIUM_RISK,
                15,
                "files:write",
                _rename_file,
            )
        )
        self.register(
            RegisteredTool(
                "delete_file",
                "FILES",
                "Delete a remote file or empty directory via SFTP (requires approval).",
                PathInput,
                RiskLevel.HIGH_RISK,
                15,
                "files:delete",
                _delete_file,
            )
        )

        # DOCKER
        self.register(
            RegisteredTool(
                "list_containers",
                "DOCKER",
                "List Docker containers (running and stopped).",
                EmptyInput,
                RiskLevel.READ_ONLY,
                15,
                "docker:read",
                lambda s, c, _a: _run_ssh(s, c, "docker ps -a --format '{{json .}}'"),
            )
        )
        self.register(
            RegisteredTool(
                "inspect_container",
                "DOCKER",
                "Inspect detailed configuration of a Docker container.",
                ContainerInput,
                RiskLevel.READ_ONLY,
                15,
                "docker:read",
                lambda s, c, a: _run_ssh(
                    s,
                    c,
                    f"docker inspect {shlex.quote(ContainerInput.model_validate(a).container_id)}",
                ),
            )
        )
        self.register(
            RegisteredTool(
                "start_container",
                "DOCKER",
                "Start a stopped Docker container.",
                ContainerInput,
                RiskLevel.MEDIUM_RISK,
                20,
                "docker:write",
                lambda s, c, a: _run_ssh(
                    s,
                    c,
                    f"docker start {shlex.quote(ContainerInput.model_validate(a).container_id)}",
                ),
            )
        )
        self.register(
            RegisteredTool(
                "stop_container",
                "DOCKER",
                "Stop a running Docker container.",
                ContainerInput,
                RiskLevel.MEDIUM_RISK,
                20,
                "docker:write",
                lambda s, c, a: _run_ssh(
                    s,
                    c,
                    f"docker stop {shlex.quote(ContainerInput.model_validate(a).container_id)}",
                ),
            )
        )
        self.register(
            RegisteredTool(
                "restart_container",
                "DOCKER",
                "Restart a Docker container.",
                ContainerInput,
                RiskLevel.MEDIUM_RISK,
                25,
                "docker:write",
                lambda s, c, a: _run_ssh(
                    s,
                    c,
                    f"docker restart {shlex.quote(ContainerInput.model_validate(a).container_id)}",
                ),
            )
        )
        self.register(
            RegisteredTool(
                "get_container_logs",
                "DOCKER",
                "Fetch recent logs from a Docker container.",
                ContainerLogsInput,
                RiskLevel.READ_ONLY,
                20,
                "docker:read",
                lambda s, c, a: _run_ssh(
                    s,
                    c,
                    (
                        f"docker logs --tail {ContainerLogsInput.model_validate(a).tail} "
                        f"{shlex.quote(ContainerLogsInput.model_validate(a).container_id)}"
                    ),
                ),
            )
        )
        self.register(
            RegisteredTool(
                "list_images",
                "DOCKER",
                "List Docker images on the server.",
                EmptyInput,
                RiskLevel.READ_ONLY,
                15,
                "docker:read",
                lambda s, c, _a: _run_ssh(s, c, "docker images --format '{{json .}}'"),
            )
        )
        self.register(
            RegisteredTool(
                "list_volumes",
                "DOCKER",
                "List Docker volumes on the server.",
                EmptyInput,
                RiskLevel.READ_ONLY,
                15,
                "docker:read",
                lambda s, c, _a: _run_ssh(s, c, "docker volume ls --format '{{json .}}'"),
            )
        )
        self.register(
            RegisteredTool(
                "manage_compose_project",
                "DOCKER",
                "Run Docker Compose action (ps, up, down, restart, pull, logs) in a project dir.",
                ComposeProjectInput,
                RiskLevel.MEDIUM_RISK,
                60,
                "docker:compose",
                _manage_compose,
            )
        )

        # SYSTEM
        self.register(
            RegisteredTool(
                "list_services",
                "SYSTEM",
                "List systemd service units and their active status.",
                EmptyInput,
                RiskLevel.READ_ONLY,
                15,
                "system:read",
                lambda s, c, _a: _run_ssh(
                    s, c, "systemctl list-units --type=service --no-pager --plain | head -n 100"
                ),
            )
        )
        self.register(
            RegisteredTool(
                "inspect_service",
                "SYSTEM",
                "Inspect status of a specific systemd service.",
                ServiceInput,
                RiskLevel.READ_ONLY,
                15,
                "system:read",
                lambda s, c, a: _run_ssh(
                    s,
                    c,
                    "systemctl status "
                    f"{shlex.quote(ServiceInput.model_validate(a).service_name)} --no-pager",
                ),
            )
        )
        self.register(
            RegisteredTool(
                "start_service",
                "SYSTEM",
                "Start a systemd service.",
                ServiceInput,
                RiskLevel.MEDIUM_RISK,
                20,
                "system:write",
                lambda s, c, a: _run_ssh(
                    s,
                    c,
                    "sudo -n systemctl start "
                    f"{shlex.quote(ServiceInput.model_validate(a).service_name)}",
                ),
            )
        )
        self.register(
            RegisteredTool(
                "stop_service",
                "SYSTEM",
                "Stop a systemd service.",
                ServiceInput,
                RiskLevel.MEDIUM_RISK,
                20,
                "system:write",
                lambda s, c, a: _run_ssh(
                    s,
                    c,
                    "sudo -n systemctl stop "
                    f"{shlex.quote(ServiceInput.model_validate(a).service_name)}",
                ),
            )
        )
        self.register(
            RegisteredTool(
                "restart_service",
                "SYSTEM",
                "Restart a systemd service.",
                ServiceInput,
                RiskLevel.MEDIUM_RISK,
                25,
                "system:write",
                lambda s, c, a: _run_ssh(
                    s,
                    c,
                    "sudo -n systemctl restart "
                    f"{shlex.quote(ServiceInput.model_validate(a).service_name)}",
                ),
            )
        )
        self.register(
            RegisteredTool(
                "list_processes",
                "SYSTEM",
                "List top running processes sorted by CPU/RAM.",
                EmptyInput,
                RiskLevel.READ_ONLY,
                15,
                "system:read",
                lambda s, c, _a: _run_ssh(s, c, "ps aux --sort=-%cpu | head -n 40"),
            )
        )
        self.register(
            RegisteredTool(
                "list_packages",
                "SYSTEM",
                "List installed APT packages.",
                EmptyInput,
                RiskLevel.READ_ONLY,
                20,
                "system:read",
                lambda s, c, _a: _run_ssh(
                    s, c, "dpkg-query -W -f='${Package}\t${Version}\t${Status}\n' | head -n 150"
                ),
            )
        )
        self.register(
            RegisteredTool(
                "install_package",
                "SYSTEM",
                "Install an APT package non-interactively.",
                PackageInstallInput,
                RiskLevel.MEDIUM_RISK,
                90,
                "system:package",
                lambda s, c, a: _run_ssh(
                    s,
                    c,
                    (
                        "sudo -n DEBIAN_FRONTEND=noninteractive apt-get install -y "
                        f"{shlex.quote(PackageInstallInput.model_validate(a).package_name)}"
                    ),
                    timeout_seconds=90,
                ),
            )
        )
        self.register(
            RegisteredTool(
                "inspect_logs",
                "SYSTEM",
                "Inspect recent systemd journal logs.",
                InspectLogsInput,
                RiskLevel.READ_ONLY,
                15,
                "system:read",
                _inspect_logs,
            )
        )

        # NETWORK
        self.register(
            RegisteredTool(
                "inspect_ports",
                "NETWORK",
                "List listening TCP/UDP sockets.",
                EmptyInput,
                RiskLevel.READ_ONLY,
                10,
                "network:read",
                lambda s, c, _a: _run_ssh(s, c, "ss -tulnp"),
            )
        )
        self.register(
            RegisteredTool(
                "inspect_firewall",
                "NETWORK",
                "Inspect UFW firewall status and rules.",
                EmptyInput,
                RiskLevel.READ_ONLY,
                10,
                "network:read",
                lambda s, c, _a: _run_ssh(
                    s, c, "sudo -n ufw status verbose 2>/dev/null || ufw status"
                ),
            )
        )
        self.register(
            RegisteredTool(
                "inspect_interfaces",
                "NETWORK",
                "Inspect detailed network interface statistics.",
                EmptyInput,
                RiskLevel.READ_ONLY,
                10,
                "network:read",
                lambda s, c, _a: _run_ssh(s, c, "ip -s link"),
            )
        )
