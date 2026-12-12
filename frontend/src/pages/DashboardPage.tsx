import { useQuery } from "@tanstack/react-query";
import { Activity, Bot, FolderOpen, Plus, Server, ShieldAlert, TerminalSquare } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { StatePanel } from "@/components/ui/state-panel";
import { fetchHealth } from "@/lib/api";

export function DashboardPage() {
  const navigate = useNavigate();
  const healthQuery = useQuery({
    queryKey: ["system-health"],
    queryFn: fetchHealth,
    retry: 1,
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold tracking-tight text-zinc-100">
            Control Plane Overview
          </h2>
          <p className="text-xs text-zinc-400">
            Manage Your Servers. Just Tell AI What to Do.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={() => navigate("/agent")}>
            <Bot className="h-3.5 w-3.5" />
            Launch AI Agent
          </Button>
          <Button size="sm" onClick={() => navigate("/servers/new")}>
            <Plus className="h-3.5 w-3.5" />
            Add Ubuntu Server
          </Button>
        </div>
      </div>

      {/* Live Backend Infrastructure Status */}
      <div className="grid gap-4 md:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle>Backend API</CardTitle>
            <CardDescription>FastAPI + AsyncSSH Core</CardDescription>
          </CardHeader>
          <CardContent className="flex items-center justify-between">
            <span className="font-mono text-xs text-zinc-400">/api/v1/health</span>
            {healthQuery.isLoading ? (
              <Badge variant="neutral">Checking</Badge>
            ) : healthQuery.isError ? (
              <Badge variant="danger">Offline</Badge>
            ) : (
              <Badge variant={healthQuery.data?.status === "ok" ? "success" : "warning"}>
                {healthQuery.data?.status ?? "unknown"}
              </Badge>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>PostgreSQL</CardTitle>
            <CardDescription>Primary State & Audit Store</CardDescription>
          </CardHeader>
          <CardContent className="flex items-center justify-between">
            <span className="font-mono text-xs text-zinc-400">16 schema entities</span>
            <Badge variant={healthQuery.data?.database === "ok" ? "success" : "neutral"}>
              {healthQuery.data?.database ?? "pending"}
            </Badge>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Redis & Worker</CardTitle>
            <CardDescription>Queue & WebSocket PubSub</CardDescription>
          </CardHeader>
          <CardContent className="flex items-center justify-between">
            <span className="font-mono text-xs text-zinc-400">ARQ task engine</span>
            <Badge variant={healthQuery.data?.redis === "ok" ? "success" : "neutral"}>
              {healthQuery.data?.redis ?? "pending"}
            </Badge>
          </CardContent>
        </Card>
      </div>

      {healthQuery.isError ? (
        <StatePanel
          mode="offline"
          title="Backend service unreachable"
          description="Start the FastAPI backend to load live server connections, telemetry snapshots, and pending approvals."
        />
      ) : (
        <StatePanel
          mode="empty"
          title="No Ubuntu servers registered yet"
          description="Register your first Ubuntu LTS host with SSH key or password authentication to unlock terminal, SFTP, monitoring, Docker, and autonomous agent execution."
          action={
            <div className="flex flex-wrap justify-center gap-2">
              <Button size="sm" onClick={() => navigate("/servers/new")}>
                <Server className="h-3.5 w-3.5" />
                Register Server
              </Button>
              <Button variant="outline" size="sm" onClick={() => navigate("/providers")}>
                Configure AI Provider
              </Button>
            </div>
          }
        />
      )}

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <button
          type="button"
          onClick={() => navigate("/terminal")}
          className="flex items-center gap-3 rounded-lg border border-zinc-800 bg-zinc-900/50 p-3.5 text-left hover:border-zinc-700"
        >
          <TerminalSquare className="h-4 w-4 text-emerald-400" />
          <div>
            <div className="text-xs font-medium text-zinc-200">Interactive PTY</div>
            <div className="text-[11px] text-zinc-500">xterm.js multi-tab shell</div>
          </div>
        </button>
        <button
          type="button"
          onClick={() => navigate("/files")}
          className="flex items-center gap-3 rounded-lg border border-zinc-800 bg-zinc-900/50 p-3.5 text-left hover:border-zinc-700"
        >
          <FolderOpen className="h-4 w-4 text-emerald-400" />
          <div>
            <div className="text-xs font-medium text-zinc-200">SFTP Explorer</div>
            <div className="text-[11px] text-zinc-500">Safe edits with backups</div>
          </div>
        </button>
        <button
          type="button"
          onClick={() => navigate("/monitoring")}
          className="flex items-center gap-3 rounded-lg border border-zinc-800 bg-zinc-900/50 p-3.5 text-left hover:border-zinc-700"
        >
          <Activity className="h-4 w-4 text-emerald-400" />
          <div>
            <div className="text-xs font-medium text-zinc-200">Live Telemetry</div>
            <div className="text-[11px] text-zinc-500">Agentless SSH metrics</div>
          </div>
        </button>
        <button
          type="button"
          onClick={() => navigate("/approvals")}
          className="flex items-center gap-3 rounded-lg border border-zinc-800 bg-zinc-900/50 p-3.5 text-left hover:border-zinc-700"
        >
          <ShieldAlert className="h-4 w-4 text-amber-400" />
          <div>
            <div className="text-xs font-medium text-zinc-200">Approval Queue</div>
            <div className="text-[11px] text-zinc-500">Bound action verification</div>
          </div>
        </button>
      </div>
    </div>
  );
}
