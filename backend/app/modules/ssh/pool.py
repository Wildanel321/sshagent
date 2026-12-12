import asyncio
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

import asyncssh

from app.core.exceptions import SSHConnectionError

SUPPORTED_UBUNTU_LTS = {"20.04", "22.04", "24.04", "26.04"}


@dataclass(frozen=True)
class SSHEndpointConfig:
    server_id: str
    hostname: str
    port: int
    username: str
    auth_type: str  # "key" | "password"
    secret: str
    passphrase: str | None = None
    host_key_fingerprint: str | None = None
    host_key_policy: str = "tofu"  # "strict" | "tofu"
    connect_timeout: int = 15
    keepalive_interval: int = 30
    max_concurrent: int = 5


@dataclass(frozen=True)
class SSHCommandResult:
    exit_status: int
    stdout: str
    stderr: str
    truncated: bool
    duration_ms: int
    pinned_fingerprint: str | None = None


def parse_os_release(os_release_text: str) -> tuple[str | None, str | None, bool]:
    """Parse /etc/os-release content and return (os_name, os_version, is_supported_ubuntu)."""
    values: dict[str, str] = {}
    for line in os_release_text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        values[k.strip()] = v.strip().strip('"').strip("'")

    os_id = values.get("ID", "").lower()
    os_name = values.get("NAME") or values.get("PRETTY_NAME")
    version_id = values.get("VERSION_ID")

    if os_id != "ubuntu":
        return os_name or (os_id or None), version_id, False

    if version_id in SUPPORTED_UBUNTU_LTS:
        return os_name or "Ubuntu", version_id, True

    # Accept 22.04+ Ubuntu releases as compatible while flagging non-LTS if outside set
    is_supported = False
    if version_id:
        try:
            major = int(version_id.split(".")[0])
            is_supported = major >= 20 and version_id.endswith(".04")
        except ValueError:
            is_supported = False
    return os_name or "Ubuntu", version_id, is_supported


def _decode_output(raw: str | bytes | None) -> str:
    if raw is None:
        return ""
    if isinstance(raw, bytes):
        return raw.decode("utf-8", errors="replace")
    return raw


class _PinnedHostKeyClient(asyncssh.SSHClient):
    """Per-connection AsyncSSH client enforcing strict host-key pinning or TOFU."""

    def __init__(self, expected_fingerprint: str | None, policy: str) -> None:
        self._expected = expected_fingerprint
        self._policy = policy
        self.observed_fingerprint: str | None = None
        self.mismatch_reason: str | None = None

    def validate_host_public_key(
        self, _host: str, _addr: str, _port: int, key: asyncssh.SSHKey
    ) -> bool:
        fingerprint = key.get_fingerprint("sha256")
        self.observed_fingerprint = fingerprint

        if self._expected:
            if fingerprint != self._expected:
                self.mismatch_reason = (
                    f"SSH host key mismatch! Expected {self._expected}, got {fingerprint}."
                )
                return False
            return True

        if self._policy == "tofu":
            return True

        self.mismatch_reason = "Strict host-key verification requires a pinned fingerprint."
        return False


class SSHConnectionManager:
    """Manages pooled AsyncSSH connections, per-server concurrency limits, and health."""

    def __init__(self) -> None:
        self._connections: dict[str, asyncssh.SSHClientConnection] = {}
        self._fingerprints: dict[str, str] = {}
        self._semaphores: dict[str, asyncio.Semaphore] = {}
        self._connect_locks: dict[str, asyncio.Lock] = {}

    def _get_semaphore(self, server_id: str, max_concurrent: int) -> asyncio.Semaphore:
        sem = self._semaphores.get(server_id)
        if sem is None:
            sem = asyncio.Semaphore(max(1, max_concurrent))
            self._semaphores[server_id] = sem
        return sem

    def _get_lock(self, server_id: str) -> asyncio.Lock:
        lock = self._connect_locks.get(server_id)
        if lock is None:
            lock = asyncio.Lock()
            self._connect_locks[server_id] = lock
        return lock

    async def get_connection(
        self, config: SSHEndpointConfig
    ) -> tuple[asyncssh.SSHClientConnection, str | None]:
        """Return a healthy pooled connection and any newly observed TOFU fingerprint."""
        lock = self._get_lock(config.server_id)
        async with lock:
            existing = self._connections.get(config.server_id)
            if existing is not None and not existing.is_closed():
                return existing, self._fingerprints.get(config.server_id)

            client_holder: list[_PinnedHostKeyClient] = []

            def client_factory() -> _PinnedHostKeyClient:
                c = _PinnedHostKeyClient(config.host_key_fingerprint, config.host_key_policy)
                client_holder.append(c)
                return c

            connect_kwargs: dict[str, Any] = {
                "host": config.hostname,
                "port": config.port,
                "username": config.username,
                # Empty known_hosts forces AsyncSSH to call _PinnedHostKeyClient.
                "known_hosts": asyncssh.import_known_hosts(""),
                "client_factory": client_factory,
                "connect_timeout": config.connect_timeout,
                "keepalive_interval": config.keepalive_interval,
            }

            if config.auth_type == "key":
                try:
                    pkey = asyncssh.import_private_key(config.secret, passphrase=config.passphrase)
                except Exception as exc:
                    raise SSHConnectionError("Invalid SSH private key or passphrase.") from exc
                connect_kwargs["client_keys"] = [pkey]
                connect_kwargs["password"] = None
            else:
                connect_kwargs["password"] = config.secret
                connect_kwargs["client_keys"] = []

            try:
                conn = await asyncssh.connect(**connect_kwargs)
            except asyncssh.HostKeyNotVerifiable as exc:
                reason = (
                    client_holder[0].mismatch_reason
                    if client_holder and client_holder[0].mismatch_reason
                    else "SSH host key verification failed."
                )
                raise SSHConnectionError(reason) from exc
            except asyncssh.PermissionDenied as exc:
                raise SSHConnectionError("SSH authentication rejected by remote host.") from exc
            except (OSError, asyncssh.Error, TimeoutError) as exc:
                raise SSHConnectionError(
                    f"Failed to connect to {config.hostname}:{config.port}: {exc}"
                ) from exc

            observed_fp = client_holder[0].observed_fingerprint if client_holder else None
            self._connections[config.server_id] = conn
            if observed_fp:
                self._fingerprints[config.server_id] = observed_fp
            return conn, observed_fp

    async def disconnect(self, server_id: str) -> None:
        conn = self._connections.pop(server_id, None)
        self._fingerprints.pop(server_id, None)
        if conn is not None and not conn.is_closed():
            conn.close()
            try:
                await asyncio.wait_for(conn.wait_closed(), timeout=2.0)
            except TimeoutError:
                conn.abort()

    async def close_all(self) -> None:
        for server_id in list(self._connections.keys()):
            await self.disconnect(server_id)

    async def run_command(
        self,
        config: SSHEndpointConfig,
        command: str,
        timeout_seconds: int = 30,
        max_output_bytes: int = 262_144,
    ) -> SSHCommandResult:
        sem = self._get_semaphore(config.server_id, config.max_concurrent)
        async with sem:
            conn, observed_fp = await self.get_connection(config)
            start = time.monotonic()
            try:
                proc = await asyncio.wait_for(
                    conn.run(command, check=False),
                    timeout=timeout_seconds,
                )
            except TimeoutError as exc:
                raise SSHConnectionError(
                    f"SSH command timed out after {timeout_seconds}s."
                ) from exc
            except asyncssh.Error as exc:
                await self.disconnect(config.server_id)
                raise SSHConnectionError(f"SSH execution failed: {exc}") from exc

            duration_ms = int((time.monotonic() - start) * 1000)
            stdout = _decode_output(proc.stdout)
            stderr = _decode_output(proc.stderr)
            truncated = False
            if len(stdout.encode("utf-8", errors="replace")) > max_output_bytes:
                stdout = stdout.encode("utf-8", errors="replace")[:max_output_bytes].decode(
                    "utf-8", errors="ignore"
                )
                truncated = True
            if len(stderr.encode("utf-8", errors="replace")) > max_output_bytes:
                stderr = stderr.encode("utf-8", errors="replace")[:max_output_bytes].decode(
                    "utf-8", errors="ignore"
                )
                truncated = True

            return SSHCommandResult(
                exit_status=proc.exit_status if proc.exit_status is not None else -1,
                stdout=stdout,
                stderr=stderr,
                truncated=truncated,
                duration_ms=duration_ms,
                pinned_fingerprint=observed_fp,
            )

    @asynccontextmanager
    async def sftp_client(self, config: SSHEndpointConfig) -> AsyncIterator[asyncssh.SFTPClient]:
        sem = self._get_semaphore(config.server_id, config.max_concurrent)
        async with sem:
            conn, _ = await self.get_connection(config)
            async with conn.start_sftp_client() as sftp:
                yield sftp

    async def test_and_discover(
        self, config: SSHEndpointConfig
    ) -> tuple[str | None, str | None, bool, str | None, dict[str, str]]:
        """Test connectivity, enforce/pin host key, and detect Ubuntu OS details."""
        res = await self.run_command(
            config,
            "cat /etc/os-release 2>/dev/null || uname -sr; uname -m; hostname",
            timeout_seconds=config.connect_timeout,
        )
        if res.exit_status != 0 and not res.stdout.strip():
            raise SSHConnectionError(
                "Remote SSH session closed without returning OS discovery output."
            )
        lines = [line for line in res.stdout.splitlines() if line.strip()]
        os_name, os_version, is_supported = parse_os_release(res.stdout)
        arch = lines[-2] if len(lines) >= 2 else ""
        remote_host = lines[-1] if lines else ""
        return (
            os_name,
            os_version,
            is_supported,
            res.pinned_fingerprint,
            {"arch": arch, "remote_hostname": remote_host},
        )
