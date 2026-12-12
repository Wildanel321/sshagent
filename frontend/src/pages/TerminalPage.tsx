import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FitAddon } from "@xterm/addon-fit";
import { WebLinksAddon } from "@xterm/addon-web-links";
import { Terminal } from "@xterm/xterm";
import "@xterm/xterm/css/xterm.css";
import { Plus, RefreshCw, TerminalSquare, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { StatePanel } from "@/components/ui/state-panel";
import { apiFetch } from "@/lib/api";
import type { ServerDto } from "@/pages/ServersPages";
import { useAuthStore } from "@/stores/authStore";
import { useWorkspaceStore } from "@/stores/workspaceStore";

interface TerminalSessionDto {
  id: string;
  server_id: string;
  cols: number;
  rows: number;
  status: string;
  started_at: string;
}

function XTermInstance({
  sessionId,
  accessToken,
  onStatusChange,
}: {
  sessionId: string;
  accessToken: string;
  onStatusChange: (status: "connecting" | "connected" | "disconnected" | "error") => void;
}) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [reconnectNonce, setReconnectNonce] = useState(0);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const term = new Terminal({
      cursorBlink: true,
      scrollback: 5000,
      fontFamily: '"JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, monospace',
      fontSize: 13,
      theme: {
        background: "#09090b",
        foreground: "#e4e4e7",
        cursor: "#10b981",
        selectionBackground: "#10b98144",
      },
    });
    const fitAddon = new FitAddon();
    term.loadAddon(fitAddon);
    term.loadAddon(new WebLinksAddon());
    term.open(el);
    fitAddon.fit();

    onStatusChange("connecting");
    const wsBase =
      import.meta.env.VITE_WS_BASE_URL ||
      `${window.location.protocol === "https:" ? "wss:" : "ws:"}//${window.location.host}/api/v1`;
    const ws = new WebSocket(
      `${wsBase}/terminal/ws/${sessionId}?token=${encodeURIComponent(accessToken)}`,
    );

    ws.onopen = () => {
      onStatusChange("connected");
      ws.send(JSON.stringify({ type: "resize", cols: term.cols, rows: term.rows }));
    };

    ws.onmessage = (event) => {
      try {
        const msg = JSON.parse(String(event.data)) as { type?: string; data?: string };
        if (msg.type === "output" && typeof msg.data === "string") {
          term.write(msg.data);
        }
      } catch {
        // Ignore malformed frame
      }
    };

    ws.onerror = () => {
      onStatusChange("error");
    };

    ws.onclose = () => {
      onStatusChange("disconnected");
      term.writeln("\r\n\x1b[33m[PTY session disconnected]\x1b[0m");
    };

    const dataDispose = term.onData((data) => {
      if (ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({ type: "input", data }));
      }
    });

    const observer = new ResizeObserver(() => {
      fitAddon.fit();
      if (ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({ type: "resize", cols: term.cols, rows: term.rows }));
      }
    });
    observer.observe(el);

    return () => {
      observer.disconnect();
      dataDispose.dispose();
      ws.close();
      term.dispose();
    };
  }, [sessionId, accessToken, reconnectNonce, onStatusChange]);

  return (
    <div className="flex flex-col flex-1 min-h-0">
      <div className="flex items-center justify-end gap-2 border-b border-zinc-800 bg-zinc-950 px-3 py-1.5">
        <Button
          size="sm"
          variant="ghost"
          onClick={() => setReconnectNonce((n) => n + 1)}
          className="h-7 text-xs"
        >
          <RefreshCw className="h-3 w-3" />
          Reconnect
        </Button>
      </div>
      <div ref={containerRef} className="flex-1 min-h-[420px] w-full bg-zinc-950 p-2" />
    </div>
  );
}

export function TerminalPage() {
  const queryClient = useQueryClient();
  const accessToken = useAuthStore((s) => s.accessToken);
  const { selectedServerId } = useWorkspaceStore();
  const [tabs, setTabs] = useState<TerminalSessionDto[]>([]);
  const [activeTabId, setActiveTabId] = useState<string | null>(null);
  const [targetServerId, setTargetServerId] = useState<string>(selectedServerId ?? "");
  const [connStatus, setConnStatus] = useState<"connecting" | "connected" | "disconnected" | "error">(
    "disconnected",
  );

  const serversQuery = useQuery({
    queryKey: ["servers"],
    queryFn: () => apiFetch<ServerDto[]>("/servers", {}, accessToken),
    enabled: Boolean(accessToken),
  });

  const effectiveServerId = targetServerId || selectedServerId || serversQuery.data?.[0]?.id || "";

  const openTabMutation = useMutation({
    mutationFn: (serverId: string) =>
      apiFetch<TerminalSessionDto>(
        "/terminal/sessions",
        {
          method: "POST",
          body: JSON.stringify({ server_id: serverId, cols: 120, rows: 32 }),
        },
        accessToken,
      ),
    onSuccess: (session) => {
      setTabs((prev) => [...prev, session]);
      setActiveTabId(session.id);
      void queryClient.invalidateQueries({ queryKey: ["terminal-sessions"] });
    },
  });

  const closeTabMutation = useMutation({
    mutationFn: (sessionId: string) =>
      apiFetch<TerminalSessionDto>(
        `/terminal/sessions/${sessionId}`,
        { method: "DELETE" },
        accessToken,
      ),
    onSuccess: (_data, closedId) => {
      setTabs((prev) => {
        const remaining = prev.filter((t) => t.id !== closedId);
        if (activeTabId === closedId) {
          setActiveTabId(remaining[0]?.id ?? null);
        }
        return remaining;
      });
    },
  });

  return (
    <div className="flex h-full flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold tracking-tight text-zinc-100">
            Interactive Terminal
          </h2>
          <p className="text-xs text-zinc-400">
            Persistent SSH PTY sessions via xterm.js and authenticated WebSockets.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <select
            aria-label="Target server for terminal"
            value={effectiveServerId}
            onChange={(e) => setTargetServerId(e.target.value)}
            className="h-8 rounded-md border border-zinc-800 bg-zinc-900 px-2.5 text-xs text-zinc-200 focus:border-emerald-500 focus:outline-none"
          >
            <option value="">Select server...</option>
            {serversQuery.data?.map((srv) => (
              <option key={srv.id} value={srv.id}>
                {srv.name} ({srv.hostname})
              </option>
            ))}
          </select>

          <Button
            size="sm"
            disabled={!effectiveServerId || openTabMutation.isPending}
            onClick={() => openTabMutation.mutate(effectiveServerId)}
          >
            <Plus className="h-3.5 w-3.5" />
            New Shell Tab
          </Button>
        </div>
      </div>

      {tabs.length === 0 ? (
        <StatePanel
          mode="empty"
          title="No active terminal tab"
          description="Select a registered Ubuntu server and open a real interactive PTY shell session."
        />
      ) : (
        <div className="flex flex-1 flex-col overflow-hidden rounded-lg border border-zinc-800 bg-zinc-950">
          <div className="flex items-center justify-between border-b border-zinc-800 bg-[#0d0e11] px-2">
            <div className="flex items-center gap-1 overflow-x-auto py-1.5">
              {tabs.map((tab, idx) => (
                <div
                  key={tab.id}
                  className={`flex items-center gap-2 rounded px-2.5 py-1 text-xs ${
                    tab.id === activeTabId
                      ? "bg-zinc-800 text-zinc-100 border border-zinc-700"
                      : "text-zinc-400 hover:bg-zinc-900"
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => setActiveTabId(tab.id)}
                    className="flex items-center gap-1.5"
                  >
                    <TerminalSquare className="h-3.5 w-3.5 text-emerald-400" />
                    <span className="font-mono">pty-{idx + 1}</span>
                  </button>
                  <button
                    type="button"
                    aria-label={`Close tab ${idx + 1}`}
                    onClick={() => closeTabMutation.mutate(tab.id)}
                    className="text-zinc-500 hover:text-zinc-200"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </div>
              ))}
            </div>

            <Badge
              variant={
                connStatus === "connected"
                  ? "success"
                  : connStatus === "error"
                    ? "danger"
                    : "neutral"
              }
            >
              {connStatus}
            </Badge>
          </div>

          {activeTabId && accessToken ? (
            <XTermInstance
              key={activeTabId}
              sessionId={activeTabId}
              accessToken={accessToken}
              onStatusChange={setConnStatus}
            />
          ) : null}
        </div>
      )}
    </div>
  );
}
