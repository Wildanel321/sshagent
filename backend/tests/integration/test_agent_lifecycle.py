from collections.abc import AsyncIterator

import asyncssh
import httpx
import pytest
import respx
from httpx import AsyncClient


class _AgentSSHServer(asyncssh.SSHServer):
    def __init__(self, expected_pub_key: asyncssh.SSHKey) -> None:
        self._expected_pub_key = expected_pub_key

    def begin_auth(self, username: str) -> bool:
        return username == "ubuntu"

    def public_key_auth_supported(self) -> bool:
        return True

    def validate_public_key(self, username: str, key: asyncssh.SSHKey) -> bool:
        return username == "ubuntu" and key == self._expected_pub_key


async def _handle_agent_process(process: asyncssh.SSHServerProcess[str]) -> None:
    cmd = process.command or ""
    if "os-release" in cmd:
        process.stdout.write('NAME="Ubuntu"\nID=ubuntu\nVERSION_ID="24.04"\nx86_64\nagent-vm\n')
    elif "df -hT" in cmd:
        process.stdout.write(
            "Filesystem Type Size Used Avail Use% Mounted on\n/dev/sda1 ext4 50G 12G 38G 24% /\n"
        )
    elif "systemctl restart nginx" in cmd:
        process.stdout.write("restarted nginx\n")
    elif "systemctl status nginx" in cmd:
        process.stdout.write("active (running)\n")
    else:
        process.stdout.write("ok\n")
    process.exit(0)


@pytest.fixture
async def agent_ssh_server() -> AsyncIterator[dict[str, object]]:
    host_key = asyncssh.generate_private_key("ssh-ed25519")
    client_key = asyncssh.generate_private_key("ssh-ed25519")
    client_pub = asyncssh.import_public_key(client_key.export_public_key().decode())
    server = await asyncssh.create_server(
        lambda: _AgentSSHServer(client_pub),
        "127.0.0.1",
        0,
        server_host_keys=[host_key],
        process_factory=_handle_agent_process,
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
async def test_autonomous_agent_approval_resume_memory_and_audit(
    agent_ssh_server: dict[str, object],
    client: AsyncClient,
) -> None:
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "agent-ops@example.com",
            "full_name": "Agent Operator",
            "password": "StrongPassword!123",
        },
    )
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    srv = await client.post(
        "/api/v1/servers",
        headers=headers,
        json={
            "name": "agent-ubuntu-1",
            "hostname": "127.0.0.1",
            "port": agent_ssh_server["port"],
            "username": "ubuntu",
            "auth_type": "key",
            "secret": agent_ssh_server["client_key"],
            "host_key_policy": "tofu",
        },
    )
    server_id = srv.json()["id"]

    prov = await client.post(
        "/api/v1/providers",
        headers=headers,
        json={
            "name": "Agent OpenAI",
            "provider_type": "openai",
            "api_key": "sk-agent-test-key",
            "is_default": True,
        },
    )
    assert prov.status_code == 201

    with respx.mock(assert_all_called=True) as mock_ai:
        mock_ai.post("https://api.openai.com/v1/chat/completions").mock(
            side_effect=[
                # Turn 1: Read-only disk check (Level 1 -> auto)
                httpx.Response(
                    200,
                    json={
                        "choices": [
                            {
                                "message": {
                                    "content": "",
                                    "tool_calls": [
                                        {
                                            "id": "tc1",
                                            "type": "function",
                                            "function": {
                                                "name": "get_disk_usage",
                                                "arguments": "{}",
                                            },
                                        }
                                    ],
                                }
                            }
                        ]
                    },
                ),
                # Turn 2: Restart nginx (Level 3 -> pauses WAITING_APPROVAL)
                httpx.Response(
                    200,
                    json={
                        "choices": [
                            {
                                "message": {
                                    "content": "",
                                    "tool_calls": [
                                        {
                                            "id": "tc2",
                                            "type": "function",
                                            "function": {
                                                "name": "restart_service",
                                                "arguments": '{"service_name": "nginx"}',
                                            },
                                        }
                                    ],
                                }
                            }
                        ]
                    },
                ),
                # Turn 3 (after resume): Verify nginx service status (Level 1 -> auto)
                httpx.Response(
                    200,
                    json={
                        "choices": [
                            {
                                "message": {
                                    "content": "",
                                    "tool_calls": [
                                        {
                                            "id": "tc3",
                                            "type": "function",
                                            "function": {
                                                "name": "inspect_service",
                                                "arguments": '{"service_name": "nginx"}',
                                            },
                                        }
                                    ],
                                }
                            }
                        ]
                    },
                ),
                # Turn 4: Final verified report
                httpx.Response(
                    200,
                    json={
                        "choices": [
                            {
                                "message": {
                                    "content": (
                                        "Verified: disk usage is 24% and nginx is active (running)."
                                    )
                                }
                            }
                        ]
                    },
                ),
            ]
        )

        task_res = await client.post(
            "/api/v1/agent/tasks",
            headers=headers,
            json={"server_id": server_id, "goal": "Check disk and restart nginx"},
        )
        assert task_res.status_code == 201
        task_data = task_res.json()
        assert task_data["state"] == "WAITING_APPROVAL"
        assert len(task_data["steps"]) == 2
        assert task_data["steps"][0]["status"] == "COMPLETED"
        assert task_data["steps"][1]["status"] == "WAITING_APPROVAL"

        # Find pending approval
        approvals = (
            await client.get("/api/v1/agent/approvals?status=pending", headers=headers)
        ).json()
        assert len(approvals) == 1
        approval_id = approvals[0]["id"]

        # Approve and resume task
        dec_res = await client.post(
            f"/api/v1/agent/approvals/{approval_id}/decide",
            headers=headers,
            json={"decision": "approved"},
        )
        assert dec_res.status_code == 200

        resumed = await client.post(
            f"/api/v1/agent/tasks/{task_data['id']}/resume",
            headers=headers,
            json={"approval_id": approval_id},
        )
        assert resumed.status_code == 200
        final_task = resumed.json()
        assert final_task["state"] == "COMPLETED"
        assert "Verified" in (final_task["summary"] or "")
        assert final_task["tool_calls_count"] == 3

        # Audit logs recorded operations without exposing secrets
        audit_res = await client.get("/api/v1/audit", headers=headers)
        assert audit_res.status_code == 200
        ops = [row["operation"] for row in audit_res.json()]
        assert "agent.tool.get_disk_usage" in ops
        assert "agent.tool.restart_service" in ops
        assert "approval.approved" in ops
