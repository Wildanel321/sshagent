import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowUp,
  Download,
  FileText,
  Folder,
  FolderPlus,
  Loader2,
  Save,
  Trash2,
  Upload,
} from "lucide-react";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { StatePanel } from "@/components/ui/state-panel";
import { ApiError, apiFetch } from "@/lib/api";
import type { ServerDto } from "@/pages/ServersPages";
import { useAuthStore } from "@/stores/authStore";
import { useWorkspaceStore } from "@/stores/workspaceStore";

interface SFTPEntry {
  filename: string;
  path: string;
  is_dir: boolean;
  size: number | null;
  permissions_octal: string | null;
}

interface SFTPDirectoryDto {
  path: string;
  entries: SFTPEntry[];
}

export function FileManagerPage() {
  const queryClient = useQueryClient();
  const accessToken = useAuthStore((s) => s.accessToken);
  const { selectedServerId } = useWorkspaceStore();

  const [serverId, setServerId] = useState(selectedServerId ?? "");
  const [currentPath, setCurrentPath] = useState("/");
  const [editingPath, setEditingPath] = useState<string | null>(null);
  const [editorContent, setEditorContent] = useState("");
  const [newDirName, setNewDirName] = useState("");
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const serversQuery = useQuery({
    queryKey: ["servers"],
    queryFn: () => apiFetch<ServerDto[]>("/servers", {}, accessToken),
    enabled: Boolean(accessToken),
  });

  const activeServerId = serverId || selectedServerId || serversQuery.data?.[0]?.id || "";

  const listQuery = useQuery({
    queryKey: ["sftp-list", activeServerId, currentPath],
    queryFn: () =>
      apiFetch<SFTPDirectoryDto>(
        `/servers/${activeServerId}/files/list?path=${encodeURIComponent(currentPath)}`,
        {},
        accessToken,
      ),
    enabled: Boolean(accessToken && activeServerId),
  });

  const openFileMutation = useMutation({
    mutationFn: (path: string) =>
      apiFetch<{ path: string; content: string }>(
        `/servers/${activeServerId}/files/read?path=${encodeURIComponent(path)}`,
        {},
        accessToken,
      ),
    onSuccess: (data) => {
      setErrorMsg(null);
      setEditingPath(data.path);
      setEditorContent(data.content);
    },
    onError: (err) => setErrorMsg(err instanceof ApiError ? err.message : "Failed to open file."),
  });

  const saveFileMutation = useMutation({
    mutationFn: () =>
      apiFetch<{ backup_path: string | null }>(
        `/servers/${activeServerId}/files/write`,
        {
          method: "POST",
          body: JSON.stringify({ path: editingPath, content: editorContent, create_backup: true }),
        },
        accessToken,
      ),
    onSuccess: (res) => {
      setErrorMsg(null);
      setStatusMsg(
        res.backup_path
          ? `Saved ${editingPath} (backup created at ${res.backup_path})`
          : `Saved ${editingPath}`,
      );
      void queryClient.invalidateQueries({ queryKey: ["sftp-list", activeServerId, currentPath] });
    },
    onError: (err) => setErrorMsg(err instanceof ApiError ? err.message : "Save failed."),
  });

  const mkdirMutation = useMutation({
    mutationFn: () => {
      const target =
        currentPath === "/" ? `/${newDirName.trim()}` : `${currentPath}/${newDirName.trim()}`;
      return apiFetch(
        `/servers/${activeServerId}/files/mkdir`,
        { method: "POST", body: JSON.stringify({ path: target }) },
        accessToken,
      );
    },
    onSuccess: () => {
      setNewDirName("");
      void queryClient.invalidateQueries({ queryKey: ["sftp-list", activeServerId, currentPath] });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (path: string) =>
      apiFetch(
        `/servers/${activeServerId}/files/delete?path=${encodeURIComponent(path)}`,
        { method: "DELETE" },
        accessToken,
      ),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["sftp-list", activeServerId, currentPath] });
    },
    onError: (err) => setErrorMsg(err instanceof ApiError ? err.message : "Delete failed."),
  });

  async function handleUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file || !activeServerId) return;
    const form = new FormData();
    const target = currentPath === "/" ? `/${file.name}` : `${currentPath}/${file.name}`;
    form.append("path", target);
    form.append("file", file);
    try {
      await apiFetch(`/servers/${activeServerId}/files/upload`, { method: "POST", body: form }, accessToken);
      setStatusMsg(`Uploaded ${file.name}`);
      void queryClient.invalidateQueries({ queryKey: ["sftp-list", activeServerId, currentPath] });
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Upload failed.");
    }
  }

  function goUp() {
    if (currentPath === "/") return;
    const parts = currentPath.split("/").filter(Boolean);
    parts.pop();
    setCurrentPath(parts.length ? `/${parts.join("/")}` : "/");
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold tracking-tight text-zinc-100">Remote File Manager</h2>
          <p className="text-xs text-zinc-400">
            SFTP explorer with path-traversal protection and automatic configuration backups.
          </p>
        </div>
        <select
          aria-label="SFTP target server"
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
      </div>

      {statusMsg ? (
        <div className="rounded border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-300">
          {statusMsg}
        </div>
      ) : null}
      {errorMsg ? (
        <div className="rounded border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
          {errorMsg}
        </div>
      ) : null}

      {!activeServerId ? (
        <StatePanel mode="empty" title="No server selected" description="Select an Ubuntu server to browse files via SFTP." />
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          <Card>
            <CardHeader className="space-y-2">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Button size="sm" variant="outline" onClick={goUp} disabled={currentPath === "/"}>
                    <ArrowUp className="h-3.5 w-3.5" />
                  </Button>
                  <span className="font-mono text-xs text-zinc-200">{currentPath}</span>
                </div>
                <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-zinc-800 bg-zinc-900 px-2.5 py-1.5 text-xs text-zinc-200 hover:bg-zinc-800">
                  <Upload className="h-3.5 w-3.5" />
                  Upload
                  <input type="file" className="hidden" onChange={(e) => void handleUpload(e)} />
                </label>
              </div>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  if (newDirName.trim()) mkdirMutation.mutate();
                }}
                className="flex gap-2"
              >
                <input
                  value={newDirName}
                  onChange={(e) => setNewDirName(e.target.value)}
                  placeholder="New folder name"
                  className="flex-1 rounded border border-zinc-800 bg-zinc-950 px-2.5 py-1 text-xs text-zinc-100"
                />
                <Button size="sm" variant="secondary" type="submit">
                  <FolderPlus className="h-3.5 w-3.5" />
                  Mkdir
                </Button>
              </form>
            </CardHeader>
            <CardContent className="p-0">
              {listQuery.isLoading ? (
                <div className="p-6 text-center text-xs text-zinc-400">
                  <Loader2 className="mx-auto h-4 w-4 animate-spin mb-1" />
                  Listing directory...
                </div>
              ) : (
                <div className="divide-y divide-zinc-800/80 max-h-[460px] overflow-y-auto">
                  {listQuery.data?.entries.map((entry) => (
                    <div
                      key={entry.path}
                      className="flex items-center justify-between gap-2 px-4 py-2 text-xs hover:bg-zinc-900/50"
                    >
                      <button
                        type="button"
                        onClick={() =>
                          entry.is_dir
                            ? setCurrentPath(entry.path)
                            : openFileMutation.mutate(entry.path)
                        }
                        className="flex items-center gap-2 min-w-0 text-left"
                      >
                        {entry.is_dir ? (
                          <Folder className="h-3.5 w-3.5 text-amber-400 shrink-0" />
                        ) : (
                          <FileText className="h-3.5 w-3.5 text-zinc-400 shrink-0" />
                        )}
                        <span className="truncate font-mono text-zinc-200">{entry.filename}</span>
                      </button>

                      <div className="flex items-center gap-2 shrink-0">
                        {entry.permissions_octal ? (
                          <Badge variant="neutral" className="font-mono text-[10px]">
                            {entry.permissions_octal}
                          </Badge>
                        ) : null}
                        {!entry.is_dir ? (
                          <a
                            href={`${import.meta.env.VITE_API_BASE_URL ?? "/api/v1"}/servers/${activeServerId}/files/download?path=${encodeURIComponent(entry.path)}`}
                            className="text-zinc-400 hover:text-zinc-200"
                            title="Download"
                          >
                            <Download className="h-3.5 w-3.5" />
                          </a>
                        ) : null}
                        <button
                          type="button"
                          aria-label={`Delete ${entry.filename}`}
                          onClick={() => deleteMutation.mutate(entry.path)}
                          className="text-zinc-500 hover:text-rose-400"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="flex-row items-center justify-between space-y-0">
              <CardTitle className="font-mono text-xs truncate">
                {editingPath ?? "Select a text file to preview & edit"}
              </CardTitle>
              {editingPath ? (
                <Button
                  size="sm"
                  onClick={() => saveFileMutation.mutate()}
                  disabled={saveFileMutation.isPending}
                >
                  <Save className="h-3.5 w-3.5" />
                  Save (with .bak)
                </Button>
              ) : null}
            </CardHeader>
            <CardContent>
              {editingPath ? (
                <textarea
                  rows={18}
                  value={editorContent}
                  onChange={(e) => setEditorContent(e.target.value)}
                  className="w-full rounded border border-zinc-800 bg-zinc-950 p-3 font-mono text-xs text-zinc-100 focus:border-emerald-500 focus:outline-none"
                />
              ) : (
                <div className="py-16 text-center text-xs text-zinc-500">
                  Click any file on the left to inspect or edit safely.
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
