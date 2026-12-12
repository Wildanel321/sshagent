import {
  Activity,
  Bot,
  Box,
  Cpu,
  FileCode2,
  FolderOpen,
  HardDrive,
  LayoutDashboard,
  LogOut,
  MemoryStick,
  Network,
  PanelRightClose,
  PanelRightOpen,
  ScrollText,
  Server,
  Settings,
  ShieldAlert,
  Sliders,
  TerminalSquare,
  User,
} from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { NavLink, useLocation, useNavigate } from "react-router-dom";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { apiFetch } from "@/lib/api";
import { cn } from "@/lib/utils";
import type { ServerSnapshotDto } from "@/pages/MonitoringPage";
import { useAuthStore } from "@/stores/authStore";
import { useWorkspaceStore } from "@/stores/workspaceStore";

interface NavItem {
  label: string;
  to: string;
  icon: ReactNode;
}

const PRIMARY_NAV: NavItem[] = [
  { label: "Dashboard", to: "/", icon: <LayoutDashboard className="h-4 w-4" /> },
  { label: "Servers", to: "/servers", icon: <Server className="h-4 w-4" /> },
  { label: "AI Agent", to: "/agent", icon: <Bot className="h-4 w-4" /> },
  { label: "Terminal", to: "/terminal", icon: <TerminalSquare className="h-4 w-4" /> },
  { label: "File Manager", to: "/files", icon: <FolderOpen className="h-4 w-4" /> },
  { label: "Docker", to: "/docker", icon: <Box className="h-4 w-4" /> },
  { label: "Monitoring", to: "/monitoring", icon: <Activity className="h-4 w-4" /> },
  { label: "System Manager", to: "/system", icon: <Sliders className="h-4 w-4" /> },
  { label: "AI Providers", to: "/providers", icon: <Cpu className="h-4 w-4" /> },
  { label: "Activity Logs", to: "/audit", icon: <ScrollText className="h-4 w-4" /> },
  { label: "Settings", to: "/settings", icon: <Settings className="h-4 w-4" /> },
];

const SECONDARY_NAV: NavItem[] = [
  { label: "Approval Queue", to: "/approvals", icon: <ShieldAlert className="h-4 w-4" /> },
  { label: "Agent Memory", to: "/memory", icon: <FileCode2 className="h-4 w-4" /> },
];

const ROUTE_TITLES: Record<string, string> = {
  "/": "Dashboard",
  "/servers": "Server Management",
  "/servers/new": "Add Server",
  "/agent": "AI Agent Workspace",
  "/terminal": "Interactive Terminal",
  "/files": "Remote File Manager",
  "/docker": "Docker Manager",
  "/monitoring": "Server Monitoring",
  "/system": "Linux System Manager",
  "/providers": "AI Provider Settings",
  "/memory": "Agent Memory",
  "/approvals": "Approval Queue",
  "/audit": "Activity & Audit Logs",
  "/settings": "Application Settings",
};

export function AppShell({ children }: { children: ReactNode }) {
  const location = useLocation();
  const navigate = useNavigate();
  const { selectedServer, selectedServerId, selectedModelId, rightPanelOpen, toggleRightPanel } =
    useWorkspaceStore();
  const { accessToken, user, logout } = useAuthStore();

  const contextSnapshotQuery = useQuery({
    queryKey: ["metrics-current", selectedServerId],
    queryFn: () =>
      apiFetch<ServerSnapshotDto | null>(
        `/servers/${selectedServerId}/metrics/current`,
        {},
        accessToken,
      ),
    enabled: Boolean(accessToken && selectedServerId),
  });
  const liveSnap = contextSnapshotQuery.data;

  const workspaceTitle =
    ROUTE_TITLES[location.pathname] ??
    (location.pathname.startsWith("/servers/") && location.pathname.endsWith("/edit")
      ? "Edit Server"
      : location.pathname.startsWith("/servers/")
        ? "Server Details"
        : "Workspace");

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-zinc-950 text-zinc-100">
      {/* Left Sidebar */}
      <aside className="flex w-60 shrink-0 flex-col border-r border-zinc-800 bg-[#0d0e11]">
        <div className="flex h-13 items-center gap-2.5 border-b border-zinc-800 px-4">
          <div className="flex h-7 w-7 items-center justify-center rounded border border-emerald-500/40 bg-emerald-500/10 font-mono text-xs font-bold text-emerald-400">
            &gt;_
          </div>
          <div className="min-w-0">
            <div className="truncate text-xs font-semibold tracking-wider text-zinc-100">
              AI SSH AGENT
            </div>
            <div className="truncate text-[10px] text-zinc-500">Ubuntu Control Plane</div>
          </div>
        </div>

        <nav aria-label="Primary Navigation" className="flex-1 overflow-y-auto px-2.5 py-3 space-y-5">
          <div className="space-y-0.5">
            {PRIMARY_NAV.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === "/"}
                className={({ isActive }) =>
                  cn(
                    "flex items-center gap-2.5 rounded-md px-2.5 py-1.5 text-[13px] transition-colors",
                    isActive
                      ? "bg-zinc-800/90 text-zinc-50 font-medium border border-zinc-700/70"
                      : "text-zinc-400 hover:bg-zinc-900 hover:text-zinc-200 border border-transparent",
                  )
                }
              >
                {item.icon}
                <span className="truncate">{item.label}</span>
              </NavLink>
            ))}
          </div>

          <div>
            <div className="px-2.5 pb-1.5 text-[10px] font-semibold uppercase tracking-wider text-zinc-500">
              Governance & Memory
            </div>
            <div className="space-y-0.5">
              {SECONDARY_NAV.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  className={({ isActive }) =>
                    cn(
                      "flex items-center gap-2.5 rounded-md px-2.5 py-1.5 text-[13px] transition-colors",
                      isActive
                        ? "bg-zinc-800/90 text-zinc-50 font-medium border border-zinc-700/70"
                        : "text-zinc-400 hover:bg-zinc-900 hover:text-zinc-200 border border-transparent",
                    )
                  }
                >
                  {item.icon}
                  <span className="truncate">{item.label}</span>
                </NavLink>
              ))}
            </div>
          </div>
        </nav>

        <div className="border-t border-zinc-800 p-3 text-[11px] text-zinc-500">
          <div className="flex items-center justify-between">
            <span>Policy Engine</span>
            <Badge variant="success">Enforced</Badge>
          </div>
        </div>
      </aside>

      {/* Center Column: Topbar + Main + Right Context Panel */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Topbar */}
        <header className="flex h-13 shrink-0 items-center justify-between border-b border-zinc-800 bg-[#0d0e11] px-4 gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <h1 className="truncate text-sm font-semibold text-zinc-100">{workspaceTitle}</h1>
            <span className="text-zinc-700">/</span>
            <button
              type="button"
              onClick={() => navigate("/servers")}
              className="flex items-center gap-2 rounded border border-zinc-800 bg-zinc-900/90 px-2.5 py-1 text-xs text-zinc-300 hover:border-zinc-700"
            >
              <span
                className={cn(
                  "h-1.5 w-1.5 rounded-full",
                  selectedServer?.status === "online" ? "bg-emerald-400" : "bg-zinc-500",
                )}
              />
              <span className="font-mono">
                {selectedServer ? selectedServer.name : "No server selected"}
              </span>
            </button>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => navigate("/providers")}
              className="hidden sm:flex items-center gap-1.5 rounded border border-zinc-800 bg-zinc-900/70 px-2.5 py-1 text-xs text-zinc-300 hover:border-zinc-700"
            >
              <Cpu className="h-3.5 w-3.5 text-zinc-400" />
              <span className="font-mono">{selectedModelId ?? "Configure AI Provider"}</span>
            </button>

            <Button
              variant="ghost"
              size="icon"
              aria-label="Approval notifications"
              onClick={() => navigate("/approvals")}
            >
              <ShieldAlert className="h-4 w-4 text-zinc-400" />
            </Button>

            <Button
              variant="ghost"
              size="icon"
              aria-label="Toggle context panel"
              onClick={toggleRightPanel}
            >
              {rightPanelOpen ? (
                <PanelRightClose className="h-4 w-4 text-zinc-400" />
              ) : (
                <PanelRightOpen className="h-4 w-4 text-zinc-400" />
              )}
            </Button>

            <Button
              variant="outline"
              size="sm"
              onClick={() => navigate("/settings")}
              className="gap-1.5"
            >
              <User className="h-3.5 w-3.5" />
              <span className="hidden md:inline">{user?.full_name ?? "Operator"}</span>
            </Button>

            <Button
              variant="ghost"
              size="icon"
              aria-label="Sign out"
              onClick={() => void logout()}
            >
              <LogOut className="h-4 w-4 text-zinc-400" />
            </Button>
          </div>
        </header>

        {/* Body */}
        <div className="flex min-h-0 flex-1 overflow-hidden">
          <main className="min-w-0 flex-1 overflow-y-auto p-5">{children}</main>

          {rightPanelOpen ? (
            <aside
              aria-label="Server Context Panel"
              className="hidden lg:flex w-72 shrink-0 flex-col border-l border-zinc-800 bg-[#0d0e11] p-4 gap-4 overflow-y-auto"
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
                  Target Context
                </span>
                <Badge variant={selectedServer?.status === "online" ? "success" : "neutral"}>
                  {selectedServer ? selectedServer.status : "unselected"}
                </Badge>
              </div>

              <div className="rounded-md border border-zinc-800 bg-zinc-900/60 p-3 space-y-1">
                <div className="text-xs font-medium text-zinc-200">
                  {selectedServer?.name ?? "No target selected"}
                </div>
                <div className="font-mono text-[11px] text-zinc-400">
                  {selectedServer?.hostname ?? "Select or register an Ubuntu server"}
                </div>
                {selectedServer?.osLabel ? (
                  <div className="text-[11px] text-zinc-500">{selectedServer.osLabel}</div>
                ) : null}
              </div>

              <div className="space-y-2">
                <div className="text-[11px] font-medium uppercase tracking-wider text-zinc-500">
                  Live Telemetry
                </div>
                <div className="grid grid-cols-2 gap-2 text-xs">
                  <div className="rounded border border-zinc-800/90 bg-zinc-900/40 p-2.5">
                    <div className="flex items-center gap-1.5 text-zinc-400">
                      <Cpu className="h-3.5 w-3.5" />
                      <span>CPU</span>
                    </div>
                    <div className="mt-1 font-mono text-sm text-zinc-200">
                      {liveSnap?.cpu_percent !== null && liveSnap?.cpu_percent !== undefined
                        ? `${liveSnap.cpu_percent}%`
                        : "—"}
                    </div>
                  </div>
                  <div className="rounded border border-zinc-800/90 bg-zinc-900/40 p-2.5">
                    <div className="flex items-center gap-1.5 text-zinc-400">
                      <MemoryStick className="h-3.5 w-3.5" />
                      <span>RAM</span>
                    </div>
                    <div className="mt-1 font-mono text-sm text-zinc-200">
                      {liveSnap?.ram_used_mb !== null && liveSnap?.ram_used_mb !== undefined
                        ? `${liveSnap.ram_used_mb}M`
                        : "—"}
                    </div>
                  </div>
                  <div className="rounded border border-zinc-800/90 bg-zinc-900/40 p-2.5">
                    <div className="flex items-center gap-1.5 text-zinc-400">
                      <HardDrive className="h-3.5 w-3.5" />
                      <span>Disk</span>
                    </div>
                    <div className="mt-1 font-mono text-sm text-zinc-200">
                      {liveSnap?.disk_used_gb !== null && liveSnap?.disk_used_gb !== undefined
                        ? `${liveSnap.disk_used_gb}G`
                        : "—"}
                    </div>
                  </div>
                  <div className="rounded border border-zinc-800/90 bg-zinc-900/40 p-2.5">
                    <div className="flex items-center gap-1.5 text-zinc-400">
                      <Network className="h-3.5 w-3.5" />
                      <span>Load</span>
                    </div>
                    <div className="mt-1 font-mono text-sm text-zinc-200">
                      {liveSnap?.load_1m !== null && liveSnap?.load_1m !== undefined
                        ? `${liveSnap.load_1m}`
                        : "—"}
                    </div>
                  </div>
                </div>
                <p className="text-[11px] text-zinc-500">
                  Real metrics stream automatically once an SSH server is connected.
                </p>
              </div>

              <div className="space-y-2 border-t border-zinc-800 pt-3">
                <div className="text-[11px] font-medium uppercase tracking-wider text-zinc-500">
                  Active AI Task
                </div>
                <div className="rounded border border-zinc-800 bg-zinc-900/40 p-2.5 text-xs text-zinc-400">
                  No active execution task.
                </div>
              </div>
            </aside>
          ) : null}
        </div>
      </div>
    </div>
  );
}
