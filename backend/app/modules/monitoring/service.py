import asyncio
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import SSHConnectionError
from app.models.server import ServerSnapshot
from app.modules.monitoring.schemas import ServerSnapshotResponse
from app.modules.servers.service import ServerService
from app.modules.ssh.pool import SSHConnectionManager

METRIC_COLLECTION_SCRIPT = (
    "echo '==LOAD=='; cat /proc/loadavg 2>/dev/null || true; "
    "echo '==UPTIME=='; cat /proc/uptime 2>/dev/null || true; "
    "echo '==MEM=='; free -m 2>/dev/null || true; "
    "echo '==DISK=='; df -B1 / 2>/dev/null | tail -n 1 || true; "
    "echo '==CPU=='; top -bn1 2>/dev/null | grep -i 'cpu(s)' | head -n 1 || true; "
    "echo '==NET=='; cat /proc/net/dev 2>/dev/null || true; "
    "echo '==SERVICES=='; "
    "systemctl list-units --type=service --state=running --no-pager --plain 2>/dev/null "
    "| head -n 15 || true; "
    "echo '==DOCKER=='; docker ps -q 2>/dev/null | wc -l || echo 0"
)


def parse_monitoring_output(raw: str) -> dict[str, Any]:
    """Parse structured Linux /proc & CLI output into typed telemetry values."""
    sections: dict[str, list[str]] = {}
    current = ""
    for line in raw.splitlines():
        if line.startswith("==") and line.endswith("=="):
            current = line.strip("=")
            sections[current] = []
        elif current:
            sections[current].append(line)

    load_1m = load_5m = load_15m = None
    if sections.get("LOAD"):
        parts = sections["LOAD"][0].split()
        if len(parts) >= 3:
            try:
                load_1m, load_5m, load_15m = float(parts[0]), float(parts[1]), float(parts[2])
            except ValueError:
                pass

    uptime_seconds = None
    if sections.get("UPTIME"):
        try:
            uptime_seconds = int(float(sections["UPTIME"][0].split()[0]))
        except (ValueError, IndexError):
            pass

    ram_total = ram_used = swap_total = swap_used = None
    for line in sections.get("MEM", []):
        parts = line.split()
        if line.lower().startswith("mem:") and len(parts) >= 3:
            try:
                ram_total = int(parts[1])
                ram_used = int(parts[2])
            except ValueError:
                pass
        elif line.lower().startswith("swap:") and len(parts) >= 3:
            try:
                swap_total = int(parts[1])
                swap_used = int(parts[2])
            except ValueError:
                pass

    disk_total_gb = disk_used_gb = None
    if sections.get("DISK"):
        parts = sections["DISK"][0].split()
        if len(parts) >= 4:
            try:
                total_b = int(parts[1])
                used_b = int(parts[2])
                disk_total_gb = round(total_b / (1024**3), 2)
                disk_used_gb = round(used_b / (1024**3), 2)
            except ValueError:
                pass

    cpu_percent = None
    if sections.get("CPU"):
        cpu_line = sections["CPU"][0]
        # e.g. "%Cpu(s):  5.2 us,  1.3 sy,  0.0 ni, 93.1 id, ..."
        for token in cpu_line.replace(",", " ").split():
            if token.endswith("id"):
                continue
        if "id" in cpu_line:
            tokens = cpu_line.replace(",", " ").split()
            for idx, tok in enumerate(tokens):
                if tok.startswith("id") and idx > 0:
                    try:
                        idle = float(tokens[idx - 1])
                        cpu_percent = round(max(0.0, min(100.0, 100.0 - idle)), 2)
                        break
                    except ValueError:
                        pass

    net_rx = net_tx = 0
    for line in sections.get("NET", []):
        if ":" not in line:
            continue
        iface, stats = line.split(":", 1)
        if iface.strip() == "lo":
            continue
        cols = stats.split()
        if len(cols) >= 9:
            try:
                net_rx += int(cols[0])
                net_tx += int(cols[8])
            except ValueError:
                pass

    running_services = [
        line.split()[0]
        for line in sections.get("SERVICES", [])
        if line.strip() and ".service" in line
    ]
    docker_running = 0
    if sections.get("DOCKER"):
        try:
            docker_running = int(sections["DOCKER"][0].strip())
        except ValueError:
            docker_running = 0

    return {
        "cpu_percent": cpu_percent,
        "ram_used_mb": ram_used,
        "ram_total_mb": ram_total,
        "swap_used_mb": swap_used,
        "swap_total_mb": swap_total,
        "disk_used_gb": disk_used_gb,
        "disk_total_gb": disk_total_gb,
        "net_rx_bytes": net_rx,
        "net_tx_bytes": net_tx,
        "load_1m": load_1m,
        "load_5m": load_5m,
        "load_15m": load_15m,
        "uptime_seconds": uptime_seconds,
        "raw_summary": {
            "running_services": running_services,
            "docker_running_containers": docker_running,
        },
    }


class MonitoringBroker:
    def __init__(self) -> None:
        self._subs: dict[str, set[asyncio.Queue[dict[str, Any]]]] = defaultdict(set)

    def subscribe(self, server_id: str) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=64)
        self._subs[server_id].add(q)
        return q

    def unsubscribe(self, server_id: str, q: asyncio.Queue[dict[str, Any]]) -> None:
        subs = self._subs.get(server_id)
        if subs:
            subs.discard(q)

    async def publish(self, server_id: str, payload: dict[str, Any]) -> None:
        for q in list(self._subs.get(server_id, ())):
            if q.full():
                try:
                    q.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            await q.put(payload)


class MonitoringService:
    """Collects real server telemetry via agentless SSH and stores historical snapshots."""

    def __init__(
        self,
        ssh_manager: SSHConnectionManager,
        server_service: ServerService,
        broker: MonitoringBroker | None = None,
    ) -> None:
        self._ssh = ssh_manager
        self._servers = server_service
        self._broker = broker or MonitoringBroker()

    async def collect_snapshot(
        self, db: AsyncSession, user_id: str, server_id: str
    ) -> ServerSnapshotResponse:
        server, cfg = await self._servers.build_endpoint_config(db, user_id, server_id)
        try:
            res = await self._ssh.run_command(cfg, METRIC_COLLECTION_SCRIPT, timeout_seconds=15)
            parsed = parse_monitoring_output(res.stdout)
            status = "online"
            server.status = "online"
            server.last_seen_at = datetime.now(UTC)
        except SSHConnectionError as exc:
            parsed = {"raw_summary": {"error": exc.message}}
            status = "offline"
            server.status = "offline"

        snap = ServerSnapshot(
            server_id=server.id,
            cpu_percent=parsed.get("cpu_percent"),
            ram_used_mb=parsed.get("ram_used_mb"),
            ram_total_mb=parsed.get("ram_total_mb"),
            swap_used_mb=parsed.get("swap_used_mb"),
            swap_total_mb=parsed.get("swap_total_mb"),
            disk_used_gb=parsed.get("disk_used_gb"),
            disk_total_gb=parsed.get("disk_total_gb"),
            net_rx_bytes=parsed.get("net_rx_bytes"),
            net_tx_bytes=parsed.get("net_tx_bytes"),
            load_1m=parsed.get("load_1m"),
            load_5m=parsed.get("load_5m"),
            load_15m=parsed.get("load_15m"),
            uptime_seconds=parsed.get("uptime_seconds"),
            status=status,
            raw_summary=parsed.get("raw_summary", {}),
        )
        db.add(snap)
        await db.commit()
        await db.refresh(snap)
        resp = ServerSnapshotResponse.model_validate(snap)
        await self._broker.publish(
            server.id, {"type": "snapshot", "data": resp.model_dump(mode="json")}
        )
        return resp

    async def get_current(
        self, db: AsyncSession, user_id: str, server_id: str
    ) -> ServerSnapshotResponse | None:
        await self._servers.get_owned_server(db, user_id, server_id)
        row = await db.scalar(
            select(ServerSnapshot)
            .where(ServerSnapshot.server_id == server_id)
            .order_by(ServerSnapshot.collected_at.desc())
            .limit(1)
        )
        return ServerSnapshotResponse.model_validate(row) if row else None

    async def get_history(
        self, db: AsyncSession, user_id: str, server_id: str, limit: int = 60
    ) -> list[ServerSnapshotResponse]:
        await self._servers.get_owned_server(db, user_id, server_id)
        rows = (
            await db.scalars(
                select(ServerSnapshot)
                .where(ServerSnapshot.server_id == server_id)
                .order_by(ServerSnapshot.collected_at.desc())
                .limit(min(limit, 500))
            )
        ).all()
        return [ServerSnapshotResponse.model_validate(r) for r in rows]
