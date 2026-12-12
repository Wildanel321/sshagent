import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CheckCircle2,
  Loader2,
  Plug,
  PlugZap,
  Plus,
  Server as ServerIcon,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { StatePanel } from "@/components/ui/state-panel";
import { ApiError, apiFetch } from "@/lib/api";
import { useAuthStore } from "@/stores/authStore";
import { useWorkspaceStore } from "@/stores/workspaceStore";

export interface ServerDto {
  id: string;
  name: string;
  hostname: string;
  port: number;
  username: string;
  auth_type: "key" | "password";
  host_key_fingerprint: string | null;
  host_key_policy: "tofu" | "strict";
  os_name: string | null;
  os_version: string | null;
  is_supported_os: boolean;
  status: "online" | "offline" | "connecting" | "unknown";
  last_seen_at: string | null;
  metadata: Record<string, unknown>;
}

interface ConnectResponse {
  server: ServerDto;
  connected: boolean;
  pinned_fingerprint: string | null;
  message: string;
}

function toWorkspaceSummary(s: ServerDto) {
  return {
    id: s.id,
    name: s.name,
    hostname: `${s.username}@${s.hostname}:${s.port}`,
    status: s.status,
    osLabel: s.os_name ? `${s.os_name} ${s.os_version ?? ""}`.trim() : undefined,
  };
}

export function ServersPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const accessToken = useAuthStore((s) => s.accessToken);
  const { selectedServerId, setSelectedServer } = useWorkspaceStore();
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const serversQuery = useQuery({
    queryKey: ["servers"],
    queryFn: () => apiFetch<ServerDto[]>("/servers", {}, accessToken),
    enabled: Boolean(accessToken),
  });

  const connectMutation = useMutation({
    mutationFn: (serverId: string) =>
      apiFetch<ConnectResponse>(`/servers/${serverId}/connect`, { method: "POST" }, accessToken),
    onSuccess: (data) => {
      setErrorMsg(null);
      setFeedback(data.message);
      setSelectedServer(toWorkspaceSummary(data.server));
      void queryClient.invalidateQueries({ queryKey: ["servers"] });
    },
    onError: (err) => {
      setFeedback(null);
      setErrorMsg(err instanceof ApiError ? err.message : "SSH connection failed.");
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (serverId: string) =>
      apiFetch<void>(`/servers/${serverId}`, { method: "DELETE" }, accessToken),
    onSuccess: (_data, deletedId) => {
      if (selectedServerId === deletedId) {
        setSelectedServer(null);
      }
      void queryClient.invalidateQueries({ queryKey: ["servers"] });
    },
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold tracking-tight text-zinc-100">Server Management</h2>
          <p className="text-xs text-zinc-400">
            Ubuntu LTS hosts with encrypted SSH credentials and pinned host-key verification.
          </p>
        </div>
        <Button size="sm" onClick={() => navigate("/servers/new")}>
          <Plus className="h-3.5 w-3.5" />
          Add Ubuntu Server
        </Button>
      </div>

      {feedback ? (
        <div className="flex items-center gap-2 rounded-md border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-300">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          <span>{feedback}</span>
        </div>
      ) : null}

      {errorMsg ? (
        <div
          role="alert"
          className="rounded-md border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300"
        >
          {errorMsg}
        </div>
      ) : null}

      {serversQuery.isLoading ? (
        <StatePanel
          mode="loading"
          title="Loading servers"
          description="Fetching registered SSH server profiles."
        />
      ) : serversQuery.isError ? (
        <StatePanel
          mode="error"
          title="Failed to load servers"
          description="Could not retrieve server inventory from backend."
        />
      ) : !serversQuery.data?.length ? (
        <StatePanel
          mode="empty"
          title="No Ubuntu servers registered"
          description="Add a server with SSH private key or password authentication to begin managing it."
          action={
            <Button size="sm" onClick={() => navigate("/servers/new")}>
              Add First Server
            </Button>
          }
        />
      ) : (
        <div className="grid gap-3 md:grid-cols-2">
          {serversQuery.data.map((srv) => {
            const isSelected = selectedServerId === srv.id;
            return (
              <Card
                key={srv.id}
                className={isSelected ? "border-emerald-500/50 bg-zinc-900/90" : undefined}
              >
                <CardHeader className="flex-row items-start justify-between space-y-0">
                  <div className="space-y-1 min-w-0">
                    <div className="flex items-center gap-2">
                      <ServerIcon className="h-4 w-4 text-zinc-400" />
                      <CardTitle className="truncate">{srv.name}</CardTitle>
                    </div>
                    <CardDescription className="font-mono truncate">
                      {srv.username}@{srv.hostname}:{srv.port}
                    </CardDescription>
                  </div>
                  <Badge variant={srv.status === "online" ? "success" : "neutral"}>
                    {srv.status}
                  </Badge>
                </CardHeader>
                <CardContent className="space-y-3">
                  <div className="flex flex-wrap gap-2 text-[11px] text-zinc-400">
                    <span className="rounded border border-zinc-800 bg-zinc-950 px-2 py-0.5">
                      Auth: {srv.auth_type}
                    </span>
                    <span className="rounded border border-zinc-800 bg-zinc-950 px-2 py-0.5">
                      Host Key: {srv.host_key_policy}
                    </span>
                    {srv.os_name ? (
                      <span className="rounded border border-zinc-800 bg-zinc-950 px-2 py-0.5">
                        {srv.os_name} {srv.os_version ?? ""}
                      </span>
                    ) : null}
                  </div>

                  {srv.host_key_fingerprint ? (
                    <div className="flex items-center gap-1.5 font-mono text-[11px] text-zinc-500 truncate">
                      <ShieldCheck className="h-3.5 w-3.5 text-emerald-500 shrink-0" />
                      <span className="truncate">{srv.host_key_fingerprint}</span>
                    </div>
                  ) : null}

                  <div className="flex flex-wrap items-center gap-2 pt-1">
                    <Button
                      size="sm"
                      variant={isSelected ? "secondary" : "outline"}
                      onClick={() => setSelectedServer(toWorkspaceSummary(srv))}
                    >
                      {isSelected ? "Selected Target" : "Select Target"}
                    </Button>
                    <Button
                      size="sm"
                      disabled={connectMutation.isPending}
                      onClick={() => connectMutation.mutate(srv.id)}
                    >
                      {connectMutation.isPending ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <PlugZap className="h-3.5 w-3.5" />
                      )}
                      Connect &amp; Test
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => navigate(`/servers/${srv.id}`)}
                    >
                      Details
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      aria-label={`Delete ${srv.name}`}
                      onClick={() => deleteMutation.mutate(srv.id)}
                    >
                      <Trash2 className="h-3.5 w-3.5 text-rose-400" />
                    </Button>
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}

export function AddEditServerPage({ mode }: { mode: "add" | "edit" }) {
  const { serverId } = useParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const accessToken = useAuthStore((s) => s.accessToken);

  const existingQuery = useQuery({
    queryKey: ["server", serverId],
    queryFn: () => apiFetch<ServerDto>(`/servers/${serverId}`, {}, accessToken),
    enabled: mode === "edit" && Boolean(serverId) && Boolean(accessToken),
  });

  const [name, setName] = useState("");
  const [hostname, setHostname] = useState("");
  const [port, setPort] = useState(22);
  const [username, setUsername] = useState("ubuntu");
  const [authType, setAuthType] = useState<"key" | "password">("key");
  const [secret, setSecret] = useState("");
  const [passphrase, setPassphrase] = useState("");
  const [hostKeyPolicy, setHostKeyPolicy] = useState<"tofu" | "strict">("tofu");
  const [hostKeyFingerprint, setHostKeyFingerprint] = useState("");
  const [error, setError] = useState<string | null>(null);

  const existing = existingQuery.data;

  const saveMutation = useMutation({
    mutationFn: async () => {
      if (mode === "add") {
        return apiFetch<ServerDto>(
          "/servers",
          {
            method: "POST",
            body: JSON.stringify({
              name,
              hostname,
              port,
              username,
              auth_type: authType,
              secret,
              passphrase: passphrase || null,
              host_key_policy: hostKeyPolicy,
              host_key_fingerprint: hostKeyFingerprint || null,
            }),
          },
          accessToken,
        );
      }
      return apiFetch<ServerDto>(
        `/servers/${serverId}`,
        {
          method: "PATCH",
          body: JSON.stringify({
            name: name || existing?.name,
            hostname: hostname || existing?.hostname,
            port,
            username: username || existing?.username,
            auth_type: authType,
            secret: secret || undefined,
            passphrase: passphrase || undefined,
            host_key_policy: hostKeyPolicy,
            host_key_fingerprint: hostKeyFingerprint || undefined,
          }),
        },
        accessToken,
      );
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["servers"] });
      navigate("/servers");
    },
    onError: (err) => {
      setError(err instanceof ApiError ? err.message : "Failed to save server profile.");
    },
  });

  return (
    <div className="max-w-2xl space-y-5">
      <div>
        <h2 className="text-lg font-semibold tracking-tight text-zinc-100">
          {mode === "add" ? "Add Ubuntu Server" : `Edit Server (${existing?.name ?? serverId})`}
        </h2>
        <p className="text-xs text-zinc-400">
          Credentials are encrypted with AES-256-GCM on the backend and never exposed to the browser.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>SSH Connection Profile</CardTitle>
          <CardDescription>
            Prefer a dedicated restricted SSH account over unrestricted root access.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              setError(null);
              saveMutation.mutate();
            }}
            className="space-y-4"
          >
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1">
                <label className="text-xs font-medium text-zinc-300">Server Name</label>
                <input
                  required={mode === "add"}
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder={existing?.name ?? "prod-api-01"}
                  className="w-full rounded-md border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 focus:border-emerald-500 focus:outline-none"
                />
              </div>
              <div className="space-y-1">
                <label className="text-xs font-medium text-zinc-300">Hostname or IP</label>
                <input
                  required={mode === "add"}
                  value={hostname}
                  onChange={(e) => setHostname(e.target.value)}
                  placeholder={existing?.hostname ?? "192.168.1.50"}
                  className="w-full rounded-md border border-zinc-800 bg-zinc-950 px-3 py-2 font-mono text-sm text-zinc-100 focus:border-emerald-500 focus:outline-none"
                />
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-3">
              <div className="space-y-1">
                <label className="text-xs font-medium text-zinc-300">SSH Port</label>
                <input
                  type="number"
                  min={1}
                  max={65535}
                  value={port}
                  onChange={(e) => setPort(Number(e.target.value))}
                  className="w-full rounded-md border border-zinc-800 bg-zinc-950 px-3 py-2 font-mono text-sm text-zinc-100 focus:border-emerald-500 focus:outline-none"
                />
              </div>
              <div className="space-y-1">
                <label className="text-xs font-medium text-zinc-300">Username</label>
                <input
                  required={mode === "add"}
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className="w-full rounded-md border border-zinc-800 bg-zinc-950 px-3 py-2 font-mono text-sm text-zinc-100 focus:border-emerald-500 focus:outline-none"
                />
              </div>
              <div className="space-y-1">
                <label className="text-xs font-medium text-zinc-300">Authentication</label>
                <select
                  value={authType}
                  onChange={(e) => setAuthType(e.target.value as "key" | "password")}
                  className="w-full rounded-md border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 focus:border-emerald-500 focus:outline-none"
                >
                  <option value="key">Private Key</option>
                  <option value="password">Password</option>
                </select>
              </div>
            </div>

            <div className="space-y-1">
              <label className="text-xs font-medium text-zinc-300">
                {authType === "key" ? "SSH Private Key (PEM / OpenSSH)" : "SSH Password"}
              </label>
              {authType === "key" ? (
                <textarea
                  required={mode === "add"}
                  rows={4}
                  value={secret}
                  onChange={(e) => setSecret(e.target.value)}
                  placeholder="-----BEGIN OPENSSH PRIVATE KEY-----"
                  className="w-full rounded-md border border-zinc-800 bg-zinc-950 px-3 py-2 font-mono text-xs text-zinc-100 focus:border-emerald-500 focus:outline-none"
                />
              ) : (
                <input
                  type="password"
                  required={mode === "add"}
                  value={secret}
                  onChange={(e) => setSecret(e.target.value)}
                  className="w-full rounded-md border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 focus:border-emerald-500 focus:outline-none"
                />
              )}
            </div>

            {authType === "key" ? (
              <div className="space-y-1">
                <label className="text-xs font-medium text-zinc-300">
                  Key Passphrase (optional)
                </label>
                <input
                  type="password"
                  value={passphrase}
                  onChange={(e) => setPassphrase(e.target.value)}
                  className="w-full rounded-md border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 focus:border-emerald-500 focus:outline-none"
                />
              </div>
            ) : null}

            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1">
                <label className="text-xs font-medium text-zinc-300">Host-Key Verification</label>
                <select
                  value={hostKeyPolicy}
                  onChange={(e) => setHostKeyPolicy(e.target.value as "tofu" | "strict")}
                  className="w-full rounded-md border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 focus:border-emerald-500 focus:outline-none"
                >
                  <option value="tofu">TOFU (Pin on First Connect)</option>
                  <option value="strict">Strict (Require Fingerprint)</option>
                </select>
              </div>
              <div className="space-y-1">
                <label className="text-xs font-medium text-zinc-300">
                  Expected SHA256 Fingerprint
                </label>
                <input
                  required={hostKeyPolicy === "strict"}
                  value={hostKeyFingerprint}
                  onChange={(e) => setHostKeyFingerprint(e.target.value)}
                  placeholder="SHA256:..."
                  className="w-full rounded-md border border-zinc-800 bg-zinc-950 px-3 py-2 font-mono text-xs text-zinc-100 focus:border-emerald-500 focus:outline-none"
                />
              </div>
            </div>

            {error ? (
              <div className="rounded border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
                {error}
              </div>
            ) : null}

            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="outline" size="sm" onClick={() => navigate("/servers")}>
                Cancel
              </Button>
              <Button type="submit" size="sm" disabled={saveMutation.isPending}>
                {saveMutation.isPending ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
                Save Server
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}

export function ServerDetailsPage() {
  const { serverId } = useParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const accessToken = useAuthStore((s) => s.accessToken);
  const { setSelectedServer } = useWorkspaceStore();

  const serverQuery = useQuery({
    queryKey: ["server", serverId],
    queryFn: () => apiFetch<ServerDto>(`/servers/${serverId}`, {}, accessToken),
    enabled: Boolean(serverId) && Boolean(accessToken),
  });

  const connectMutation = useMutation({
    mutationFn: () =>
      apiFetch<ConnectResponse>(`/servers/${serverId}/connect`, { method: "POST" }, accessToken),
    onSuccess: (data) => {
      setSelectedServer(toWorkspaceSummary(data.server));
      void queryClient.invalidateQueries({ queryKey: ["server", serverId] });
      void queryClient.invalidateQueries({ queryKey: ["servers"] });
    },
  });

  const disconnectMutation = useMutation({
    mutationFn: () =>
      apiFetch<ServerDto>(`/servers/${serverId}/disconnect`, { method: "POST" }, accessToken),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["server", serverId] });
      void queryClient.invalidateQueries({ queryKey: ["servers"] });
    },
  });

  if (serverQuery.isLoading) {
    return <StatePanel mode="loading" title="Loading server details" description="Reading server profile." />;
  }

  if (serverQuery.isError || !serverQuery.data) {
    return (
      <StatePanel
        mode="error"
        title="Server unavailable"
        description="Unable to load this server profile."
      />
    );
  }

  const srv = serverQuery.data;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-zinc-100">{srv.name}</h2>
          <p className="font-mono text-xs text-zinc-400">
            {srv.username}@{srv.hostname}:{srv.port}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button size="sm" variant="outline" onClick={() => navigate(`/servers/${srv.id}/edit`)}>
            Edit Profile
          </Button>
          <Button size="sm" onClick={() => connectMutation.mutate()} disabled={connectMutation.isPending}>
            <PlugZap className="h-3.5 w-3.5" />
            Connect
          </Button>
          <Button
            size="sm"
            variant="secondary"
            onClick={() => disconnectMutation.mutate()}
            disabled={disconnectMutation.isPending}
          >
            <Plug className="h-3.5 w-3.5" />
            Disconnect
          </Button>
        </div>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Connection &amp; OS Discovery</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-xs">
            <div className="flex justify-between">
              <span className="text-zinc-400">Status</span>
              <Badge variant={srv.status === "online" ? "success" : "neutral"}>{srv.status}</Badge>
            </div>
            <div className="flex justify-between">
              <span className="text-zinc-400">Detected OS</span>
              <span className="font-mono text-zinc-200">
                {srv.os_name ? `${srv.os_name} ${srv.os_version ?? ""}` : "Not discovered yet"}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-zinc-400">Ubuntu LTS Supported</span>
              <span className="text-zinc-200">{srv.is_supported_os ? "Yes" : "Degraded"}</span>
            </div>
            <div className="flex justify-between gap-2">
              <span className="text-zinc-400">Host Key Policy</span>
              <span className="font-mono text-zinc-200">{srv.host_key_policy}</span>
            </div>
            <div className="space-y-1 pt-1">
              <span className="text-zinc-400">Pinned Fingerprint</span>
              <div className="rounded border border-zinc-800 bg-zinc-950 p-2 font-mono text-[11px] text-zinc-300 break-all">
                {srv.host_key_fingerprint ?? "Pending first verified connection"}
              </div>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Workspaces</CardTitle>
            <CardDescription>Open operational tools bound to this server</CardDescription>
          </CardHeader>
          <CardContent className="grid grid-cols-2 gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                setSelectedServer(toWorkspaceSummary(srv));
                navigate("/terminal");
              }}
            >
              Open Terminal
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                setSelectedServer(toWorkspaceSummary(srv));
                navigate("/agent");
              }}
            >
              Run AI Agent
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                setSelectedServer(toWorkspaceSummary(srv));
                navigate("/files");
              }}
            >
              Browse SFTP
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                setSelectedServer(toWorkspaceSummary(srv));
                navigate("/monitoring");
              }}
            >
              View Telemetry
            </Button>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
