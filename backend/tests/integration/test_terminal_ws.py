import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import suppress
from typing import Any

import asyncssh
import pytest
from httpx import AsyncClient

from app.core.config import Settings
from app.core.database import Base
from app.main import create_app


class _PTYTestSSHServer(asyncssh.SSHServer):
    def __init__(self, expected_pub_key: asyncssh.SSHKey) -> None:
        self._expected_pub_key = expected_pub_key

    def begin_auth(self, username: str) -> bool:
        return username == "ubuntu"

    def public_key_auth_supported(self) -> bool:
        return True

    def validate_public_key(self, username: str, key: asyncssh.SSHKey) -> bool:
        return username == "ubuntu" and key == self._expected_pub_key


async def _handle_pty_process(process: asyncssh.SSHServerProcess[str]) -> None:
    if process.command and "os-release" in process.command:
        process.stdout.write('ID=ubuntu\nNAME="Ubuntu"\nVERSION_ID="24.04"\nx86_64\npty-vm\n')
        process.exit(0)
        return

    process.stdout.write("ubuntu@pty-vm:~$ ")
    await process.stdout.drain()
    buf = ""
    while not process.stdin.at_eof():
        try:
            ch = await process.stdin.read(1)
        except asyncssh.TerminalSizeChanged:
            continue
        if not ch:
            break
        buf += ch
        if ch in ("\n", "\r"):
            stripped = buf.strip()
            buf = ""
            if stripped == "exit":
                break
            if stripped:
                process.stdout.write(f"echo:{stripped}\n")
                await process.stdout.drain()
    process.exit(0)


class _ASGIWebSocketSession:
    """Minimal in-process ASGI WebSocket client for deterministic async testing."""

    def __init__(self, app: Any, path: str, query_string: bytes = b"") -> None:
        self._app = app
        self._in_q: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._out_q: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._scope: dict[str, Any] = {
            "type": "websocket",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "scheme": "ws",
            "path": path,
            "raw_path": path.encode("ascii"),
            "query_string": query_string,
            "headers": [],
            "client": ("127.0.0.1", 55000),
            "server": ("testserver", 80),
            "subprotocols": [],
        }
        self._task: asyncio.Task[None] | None = None

    async def __aenter__(self) -> "_ASGIWebSocketSession":
        await self._in_q.put({"type": "websocket.connect"})
        self._task = asyncio.create_task(self._app(self._scope, self._in_q.get, self._out_q.put))
        first = await asyncio.wait_for(self._out_q.get(), timeout=5.0)
        if first["type"] != "websocket.accept":
            raise RuntimeError(f"WebSocket rejected: {first}")
        return self

    async def __aexit__(self, *_args: object) -> None:
        await self._in_q.put({"type": "websocket.disconnect", "code": 1000})
        if self._task is not None:
            with suppress(asyncio.CancelledError, Exception):
                await asyncio.wait_for(self._task, timeout=3.0)

    async def send_json(self, payload: dict[str, Any]) -> None:
        await self._in_q.put({"type": "websocket.receive", "text": json.dumps(payload)})

    async def receive_json(self) -> dict[str, Any]:
        msg = await asyncio.wait_for(self._out_q.get(), timeout=5.0)
        if msg["type"] == "websocket.close":
            raise RuntimeError(f"WebSocket closed unexpectedly: {msg}")
        return dict(json.loads(msg["text"]))


@pytest.fixture
async def pty_ssh_server() -> AsyncIterator[dict[str, object]]:
    host_key = asyncssh.generate_private_key("ssh-ed25519")
    client_key = asyncssh.generate_private_key("ssh-ed25519")
    client_pub = asyncssh.import_public_key(client_key.export_public_key().decode())
    server = await asyncssh.create_server(
        lambda: _PTYTestSSHServer(client_pub),
        "127.0.0.1",
        0,
        server_host_keys=[host_key],
        process_factory=_handle_pty_process,
    )
    port = server.sockets[0].getsockname()[1]
    try:
        yield {
            "port": port,
            "client_key": client_key.export_private_key().decode(),
        }
    finally:
        server.close()
        await server.wait_closed()


@pytest.mark.asyncio
async def test_interactive_pty_websocket_and_ownership_enforcement(
    pty_ssh_server: dict[str, object],
    test_settings: Settings,
) -> None:
    import fakeredis.aioredis
    from httpx import ASGITransport

    app = create_app(test_settings)
    async with app.router.lifespan_context(app):
        container = app.state.container
        container.redis.set_client(fakeredis.aioredis.FakeRedis(decode_responses=True))
        async with container.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            reg_a = await client.post(
                "/api/v1/auth/register",
                json={
                    "email": "pty-owner@example.com",
                    "full_name": "PTY Owner",
                    "password": "StrongPassword!123",
                },
            )
            assert reg_a.status_code == 201
            token_a = reg_a.json()["access_token"]

            reg_b = await client.post(
                "/api/v1/auth/register",
                json={
                    "email": "pty-intruder@example.com",
                    "full_name": "Intruder",
                    "password": "StrongPassword!123",
                },
            )
            token_b = reg_b.json()["access_token"]

            srv_res = await client.post(
                "/api/v1/servers",
                headers={"Authorization": f"Bearer {token_a}"},
                json={
                    "name": "pty-host",
                    "hostname": "127.0.0.1",
                    "port": pty_ssh_server["port"],
                    "username": "ubuntu",
                    "auth_type": "key",
                    "secret": pty_ssh_server["client_key"],
                    "host_key_policy": "tofu",
                },
            )
            assert srv_res.status_code == 201
            server_id = srv_res.json()["id"]

            sess_res = await client.post(
                "/api/v1/terminal/sessions",
                headers={"Authorization": f"Bearer {token_a}"},
                json={"server_id": server_id, "cols": 100, "rows": 30},
            )
            assert sess_res.status_code == 201
            session_id = sess_res.json()["id"]

            # Intruder cannot connect to owner's WebSocket terminal session
            with pytest.raises(RuntimeError, match="WebSocket rejected"):
                async with _ASGIWebSocketSession(
                    app,
                    f"/api/v1/terminal/ws/{session_id}",
                    query_string=f"token={token_b}".encode(),
                ):
                    pass

            # Owner connects, receives prompt, resizes, sends input, receives real PTY echo
            async with _ASGIWebSocketSession(
                app,
                f"/api/v1/terminal/ws/{session_id}",
                query_string=f"token={token_a}".encode(),
            ) as ws:
                ready = await ws.receive_json()
                assert ready == {"type": "ready", "session_id": session_id}

                prompt = await ws.receive_json()
                assert prompt["type"] == "output"
                assert "ubuntu@pty-vm" in prompt["data"]

                await ws.send_json({"type": "resize", "cols": 132, "rows": 40})
                await ws.send_json({"type": "input", "data": "uname -a\n"})

                collected = ""
                for _ in range(10):
                    msg = await ws.receive_json()
                    if msg["type"] == "output":
                        collected += msg["data"]
                        if "echo:uname -a" in collected:
                            break
                assert "echo:uname -a" in collected
                await ws.send_json({"type": "input", "data": "exit\n"})
