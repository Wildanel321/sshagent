import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, Cpu, HardDrive, MemoryStick, Network, RefreshCw } from "lucide-react";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { StatePanel } from "@/components/ui/state-panel";
import { apiFetch } from "@/lib/api";
import type { ServerDto } from "@/pages/ServersPages";
import { useAuthStore } from "@/stores/authStore";
import { useWorkspaceStore } from "@/stores/workspaceStore";

export interface ServerSnapshotDto {
  id: string;
  server_id: string;
  cpu_percent: number | null;
  ram_used_mb: number | null;
  ram_total_mb: number | null;
  swap_used_mb: number | null;
  swap_total_mb: number | null;
  disk_used_gb: number | null;
  disk_total_gb: number | null;
  net_rx_bytes: number | null;
  net_tx_bytes: number | null;
  load_1m: number | null;
  load_5m: number | null;
  load_15m: number | null;
  uptime_seconds: number | null;
  status: string;
  raw_summary: {
    running_services?: string[];
    docker_running_containers?: number;
    error?: string;
  };
  collected_at: string;
}

export function MonitoringPage() {
  const queryClient = useQueryClient();
  const accessToken = useAuthStore((s) => s.accessToken);
  const { selectedServerId } = useWorkspaceStore();
  const [serverId, setServerId] = useState(selectedServerId ?? "");

  const serversQuery = useQuery({
    queryKey: ["servers"],
    queryFn: () => apiFetch<ServerDto[]>("/servers", {}, accessToken),
    enabled: Boolean(accessToken),
  });

  const activeServerId = serverId || selectedServerId || serversQuery.data?.[0]?.id || "";

  const currentQuery = useQuery({
    queryKey: ["metrics-current", activeServerId],
    queryFn: () =>
      apiFetch<ServerSnapshotDto | null>(`/servers/${activeServerId}/metrics/current`, {}, accessToken),
    enabled: Boolean(accessToken && activeServerId),
  });

  const historyQuery = useQuery({
    queryKey: ["metrics-history", activeServerId],
    queryFn: () =>
      apiFetch<ServerSnapshotDto[]>(`/servers/${activeServerId}/metrics/history?limit=20`, {}, accessToken),
    enabled: Boolean(accessToken && activeServerId),
  });

  const pollMutation = useMutation({
    mutationFn: () =>
      apiFetch<ServerSnapshotDto>(
        `/servers/${activeServerId}/metrics/poll`,
        { method: "POST" },
        accessToken,
      ),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["metrics-current", activeServerId] });
      void queryClient.invalidateQueries({ queryKey: ["metrics-history", activeServerId] });
    },
  });

  const snap = currentQuery.data;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold tracking-tight text-zinc-100">Server Monitoring</h2>
          <p className="text-xs text-zinc-400">
            Agentless telemetry collected directly over SSH without installing remote agents.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <select
            aria-label="Monitoring target server"
            value={activeServerId}
            onChange={(e) => setServerId(e.target.value)}
            className="h-8 rounded-md border border-zinc-800 bg-zinc-900 px-2.5 text-xs text-zinc-200"
          >
            <option value="">Select server...</option>
            {serversQuery.data?.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name} ({s.hostname})
              </option>
            ))}
          </select>

          <Button
            size="sm"
            disabled={!activeServerId || pollMutation.isPending}
            onClick={() => pollMutation.mutate()}
          >
            <RefreshCw className={`h-3.5 w-3.5 ${pollMutation.isPending ? "animate-spin" : ""}`} />
            Collect Snapshot
          </Button>
        </div>
      </div>

      {!activeServerId ? (
        <StatePanel mode="empty" title="No server selected" description="Select a registered server to poll real telemetry." />
      ) : !snap ? (
        <StatePanel
          mode="empty"
          title="No monitoring snapshots collected yet"
          description="Click Collect Snapshot above to fetch live CPU, RAM, disk, network, and service telemetry via SSH."
        />
      ) : (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="flex items-center gap-2 text-xs text-zinc-400">
                  <Cpu className="h-3.5 w-3.5" /> CPU Utilization
                </CardTitle>
              </CardHeader>
              <CardContent className="font-mono text-2xl font-semibold text-zinc-100">
                {snap.cpu_percent !== null ? `${snap.cpu_percent}%` : "N/A"}
              </CardContent>
            </Card>
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="flex items-center gap-2 text-xs text-zinc-400">
                  <MemoryStick className="h-3.5 w-3.5" /> Memory
                </CardTitle>
              </CardHeader>
              <CardContent className="font-mono text-lg font-semibold text-zinc-100">
                {snap.ram_used_mb !== null && snap.ram_total_mb !== null
                  ? `${snap.ram_used_mb} / ${snap.ram_total_mb} MB`
                  : "N/A"}
              </CardContent>
            </Card>
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="flex items-center gap-2 text-xs text-zinc-400">
                  <HardDrive className="h-3.5 w-3.5" /> Root Disk
                </CardTitle>
              </CardHeader>
              <CardContent className="font-mono text-lg font-semibold text-zinc-100">
                {snap.disk_used_gb !== null && snap.disk_total_gb !== null
                  ? `${snap.disk_used_gb} / ${snap.disk_total_gb} GB`
                  : "N/A"}
              </CardContent>
            </Card>
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="flex items-center gap-2 text-xs text-zinc-400">
                  <Network className="h-3.5 w-3.5" /> Load Avg (1m/5m/15m)
                </CardTitle>
              </CardHeader>
              <CardContent className="font-mono text-sm font-semibold text-zinc-100">
                {snap.load_1m !== null ? `${snap.load_1m} · ${snap.load_5m} · ${snap.load_15m}` : "N/A"}
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center justify-between">
                <span className="flex items-center gap-2">
                  <Activity className="h-4 w-4 text-emerald-400" />
                  Recent Snapshots
                </span>
                <Badge variant={snap.status === "online" ? "success" : "danger"}>{snap.status}</Badge>
              </CardTitle>
            </CardHeader>
            <CardContent className="p-0">
              <div className="divide-y divide-zinc-800/80 text-xs">
                {historyQuery.data?.map((item) => (
                  <div key={item.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-2 font-mono">
                    <span className="text-zinc-400">{new Date(item.collected_at).toLocaleString()}</span>
                    <span className="text-zinc-200">
                      CPU {item.cpu_percent ?? "-"}% · RAM {item.ram_used_mb ?? "-"}/{item.ram_total_mb ?? "-"}MB · Load {item.load_1m ?? "-"}
                    </span>
                    <Badge variant={item.status === "online" ? "success" : "danger"}>{item.status}</Badge>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}
