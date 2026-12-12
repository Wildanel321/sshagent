from collections.abc import AsyncIterator
from pathlib import Path

import asyncssh
import pytest
from httpx import AsyncClient

from app.modules.monitoring.service import parse_monitoring_output


class _SFTPTestSSHServer(asyncssh.SSHServer):
    def __init__(self, expected_pub_key: asyncssh.SSHKey) -> None:
        self._expected_pub_key = expected_pub_key

    def begin_auth(self, username: str) -> bool:
        return username == "ubuntu"

    def public_key_auth_supported(self) -> bool:
        return True

    def validate_public_key(self, username: str, key: asyncssh.SSHKey) -> bool:
        return username == "ubuntu" and key == self._expected_pub_key


async def _handle_mon_exec(process: asyncssh.SSHServerProcess[str]) -> None:
    cmd = process.command or ""
    if "==LOAD==" in cmd:
        process.stdout.write(
            "==LOAD==\n0.42 0.31 0.25 1/180 1234\n"
            "==UPTIME==\n86400.5 170000.0\n"
            "==MEM==\n              total        used        free\n"
            "Mem:           8192        2048        6144\n"
            "Swap:          2048         128        1920\n"
            "==DISK==\n/dev/sda1 53687091200 10737418240 42949672960 20% /\n"
            "==CPU==\n%Cpu(s):  4.0 us,  1.5 sy,  0.0 ni, 94.5 id,  0.0 wa\n"
            "==NET==\neth0: 1048576 100 0 0 0 0 0 0 2097152 120 0 0 0 0 0 0\n"
            "==SERVICES==\nnginx.service loaded active running Nginx\n"
            "==DOCKER==\n3\n"
        )
    else:
        process.stdout.write("ok\n")
    process.exit(0)


@pytest.fixture
async def sftp_and_mon_server(tmp_path: Path) -> AsyncIterator[dict[str, object]]:
    host_key = asyncssh.generate_private_key("ssh-ed25519")
    client_key = asyncssh.generate_private_key("ssh-ed25519")
    client_pub = asyncssh.import_public_key(client_key.export_public_key().decode())
    root_dir = tmp_path / "remote_root"
    root_dir.mkdir()
    (root_dir / "hello.txt").write_text("initial content", encoding="utf-8")

    server = await asyncssh.create_server(
        lambda: _SFTPTestSSHServer(client_pub),
        "127.0.0.1",
        0,
        server_host_keys=[host_key],
        process_factory=_handle_mon_exec,
        sftp_factory=lambda chan: asyncssh.SFTPServer(chan, chroot=str(root_dir)),
    )
    port = server.sockets[0].getsockname()[1]
    try:
        yield {
            "port": port,
            "client_key": client_key.export_private_key().decode(),
            "root_dir": root_dir,
        }
    finally:
        server.close()
        await server.wait_closed()


def test_parse_monitoring_output_extracts_real_telemetry() -> None:
    sample = (
        "==LOAD==\n1.25 0.90 0.75 2/200 999\n"
        "==UPTIME==\n3600.0 7000.0\n"
        "==MEM==\nMem: 4096 1024 3072\nSwap: 1024 64 960\n"
        "==DISK==\n/dev/vda1 107374182400 53687091200 53687091200 50% /\n"
        "==CPU==\n%Cpu(s): 10.0 us, 5.0 sy, 0.0 ni, 85.0 id\n"
        "==NET==\nlo: 999 0 0 0 0 0 0 0 999 0\nens3: 5000 0 0 0 0 0 0 0 8000 0\n"
        "==SERVICES==\nssh.service loaded active running OpenSSH\n"
        "==DOCKER==\n2\n"
    )
    parsed = parse_monitoring_output(sample)
    assert parsed["cpu_percent"] == 15.0
    assert parsed["ram_used_mb"] == 1024
    assert parsed["ram_total_mb"] == 4096
    assert parsed["disk_total_gb"] == 100.0
    assert parsed["disk_used_gb"] == 50.0
    assert parsed["net_rx_bytes"] == 5000
    assert parsed["net_tx_bytes"] == 8000
    assert parsed["load_1m"] == 1.25
    assert parsed["uptime_seconds"] == 3600
    assert parsed["raw_summary"]["docker_running_containers"] == 2
    assert "ssh.service" in parsed["raw_summary"]["running_services"]


@pytest.mark.asyncio
async def test_sftp_operations_backups_traversal_and_monitoring_poll(
    sftp_and_mon_server: dict[str, object],
    client: AsyncClient,
) -> None:
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "sftp-mon@example.com",
            "full_name": "SFTP Operator",
            "password": "StrongPassword!123",
        },
    )
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    srv = await client.post(
        "/api/v1/servers",
        headers=headers,
        json={
            "name": "sftp-host",
            "hostname": "127.0.0.1",
            "port": sftp_and_mon_server["port"],
            "username": "ubuntu",
            "auth_type": "key",
            "secret": sftp_and_mon_server["client_key"],
            "host_key_policy": "tofu",
        },
    )
    server_id = srv.json()["id"]

    # List root
    lst = await client.get(f"/api/v1/servers/{server_id}/files/list?path=/", headers=headers)
    assert lst.status_code == 200
    names = [e["filename"] for e in lst.json()["entries"]]
    assert "hello.txt" in names

    # Write with automatic backup
    wr = await client.post(
        f"/api/v1/servers/{server_id}/files/write",
        headers=headers,
        json={"path": "/hello.txt", "content": "updated content", "create_backup": True},
    )
    assert wr.status_code == 200
    assert wr.json()["backup_path"] is not None

    # Read updated content
    rd = await client.get(
        f"/api/v1/servers/{server_id}/files/read?path=/hello.txt", headers=headers
    )
    assert rd.status_code == 200
    assert rd.json()["content"] == "updated content"

    # Relative path traversal rejected
    bad_path = await client.get(
        f"/api/v1/servers/{server_id}/files/read?path=etc/passwd", headers=headers
    )
    assert bad_path.status_code == 403

    # Root delete blocked
    bad_del = await client.delete(
        f"/api/v1/servers/{server_id}/files/delete?path=/etc", headers=headers
    )
    assert bad_del.status_code == 403

    # Upload & download
    up = await client.post(
        f"/api/v1/servers/{server_id}/files/upload",
        headers=headers,
        data={"path": "/uploaded.txt"},
        files={"file": ("uploaded.txt", b"binary-payload", "text/plain")},
    )
    assert up.status_code == 200
    dl = await client.get(
        f"/api/v1/servers/{server_id}/files/download?path=/uploaded.txt", headers=headers
    )
    assert dl.status_code == 200
    assert dl.content == b"binary-payload"

    # Poll real monitoring snapshot
    poll = await client.post(f"/api/v1/servers/{server_id}/metrics/poll", headers=headers)
    assert poll.status_code == 200
    snap = poll.json()
    assert snap["cpu_percent"] == 5.5
    assert snap["ram_used_mb"] == 2048
    assert snap["ram_total_mb"] == 8192
    assert snap["disk_total_gb"] == 50.0
    assert snap["raw_summary"]["docker_running_containers"] == 3

    hist = await client.get(f"/api/v1/servers/{server_id}/metrics/history", headers=headers)
    assert hist.status_code == 200
    assert len(hist.json()) == 1
