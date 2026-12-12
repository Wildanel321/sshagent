from collections.abc import AsyncIterator

import asyncssh
import pytest
from httpx import AsyncClient

from app.modules.ssh.pool import parse_os_release


class _FakeUbuntuSSHServer(asyncssh.SSHServer):
    def __init__(self, expected_pub_key: asyncssh.SSHKey) -> None:
        self._expected_pub_key = expected_pub_key

    def begin_auth(self, username: str) -> bool:
        return username == "ubuntu"

    def public_key_auth_supported(self) -> bool:
        return True

    def validate_public_key(self, username: str, key: asyncssh.SSHKey) -> bool:
        return username == "ubuntu" and key == self._expected_pub_key


async def _handle_ssh_process(process: asyncssh.SSHServerProcess[str]) -> None:
    cmd = process.command or ""
    if "os-release" in cmd:
        process.stdout.write(
            'NAME="Ubuntu"\nID=ubuntu\nVERSION_ID="24.04"\nPRETTY_NAME="Ubuntu 24.04.1 LTS"\n'
            "x86_64\n"
            "ubuntu-test-vm\n"
        )
    else:
        process.stdout.write("ok\n")
    process.exit(0)


@pytest.fixture
async def ssh_test_server() -> AsyncIterator[dict[str, object]]:
    host_key = asyncssh.generate_private_key("ssh-ed25519")
    client_key = asyncssh.generate_private_key("ssh-ed25519")
    client_pub = asyncssh.import_public_key(client_key.export_public_key().decode())

    server = await asyncssh.create_server(
        lambda: _FakeUbuntuSSHServer(client_pub),
        "127.0.0.1",
        0,
        server_host_keys=[host_key],
        process_factory=_handle_ssh_process,
    )
    port = server.sockets[0].getsockname()[1]
    try:
        yield {
            "host": "127.0.0.1",
            "port": port,
            "client_private_key": client_key.export_private_key().decode(),
            "host_fingerprint": host_key.get_fingerprint("sha256"),
        }
    finally:
        server.close()
        await server.wait_closed()


def test_parse_os_release_ubuntu_and_non_ubuntu() -> None:
    name, ver, supported = parse_os_release('ID=ubuntu\nNAME="Ubuntu"\nVERSION_ID="24.04"\n')
    assert name == "Ubuntu"
    assert ver == "24.04"
    assert supported is True

    d_name, d_ver, d_sup = parse_os_release('ID=debian\nNAME="Debian GNU/Linux"\nVERSION_ID="12"\n')
    assert d_name == "Debian GNU/Linux"
    assert d_ver == "12"
    assert d_sup is False


async def _register_user(client: AsyncClient, email: str) -> str:
    res = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Test Operator", "password": "StrongPassword!123"},
    )
    assert res.status_code == 201
    return str(res.json()["access_token"])


@pytest.mark.asyncio
async def test_server_crud_connect_tofu_hostkey_and_isolation(
    ssh_test_server: dict[str, object], client: AsyncClient
) -> None:
    token_a = await _register_user(client, "owner-a@example.com")
    token_b = await _register_user(client, "owner-b@example.com")

    create_res = await client.post(
        "/api/v1/servers",
        headers={"Authorization": f"Bearer {token_a}"},
        json={
            "name": "ubuntu-prod-1",
            "hostname": ssh_test_server["host"],
            "port": ssh_test_server["port"],
            "username": "ubuntu",
            "auth_type": "key",
            "secret": ssh_test_server["client_private_key"],
            "host_key_policy": "tofu",
        },
    )
    assert create_res.status_code == 201
    server_data = create_res.json()
    assert "secret" not in server_data
    assert "encrypted_secret" not in server_data
    server_id = server_data["id"]

    # Cross-user access blocked
    other_get = await client.get(
        f"/api/v1/servers/{server_id}",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert other_get.status_code == 403

    # Connect & discover via real AsyncSSH
    conn_res = await client.post(
        f"/api/v1/servers/{server_id}/connect",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert conn_res.status_code == 200
    conn_data = conn_res.json()
    assert conn_data["connected"] is True
    assert conn_data["pinned_fingerprint"] == ssh_test_server["host_fingerprint"]
    assert conn_data["server"]["os_name"] == "Ubuntu"
    assert conn_data["server"]["os_version"] == "24.04"
    assert conn_data["server"]["is_supported_os"] is True
    assert conn_data["server"]["status"] == "online"

    # Tampered fingerprint triggers strict mismatch failure
    tamper_res = await client.patch(
        f"/api/v1/servers/{server_id}",
        headers={"Authorization": f"Bearer {token_a}"},
        json={
            "host_key_fingerprint": "SHA256:tampered-fingerprint-value",
            "host_key_policy": "strict",
        },
    )
    assert tamper_res.status_code == 200

    mismatch_res = await client.post(
        f"/api/v1/servers/{server_id}/connect",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert mismatch_res.status_code == 502
    assert "mismatch" in mismatch_res.json()["detail"].lower()
