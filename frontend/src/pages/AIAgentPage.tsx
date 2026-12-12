import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bot, CheckCircle2, Loader2, Play, Send, ShieldAlert, Square } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { StatePanel } from "@/components/ui/state-panel";
import { ApiError, apiFetch } from "@/lib/api";
import type { AIProviderDto } from "@/pages/AIProvidersPage";
import type { ServerDto } from "@/pages/ServersPages";
import { useAuthStore } from "@/stores/authStore";
import { useWorkspaceStore } from "@/stores/workspaceStore";

export interface AgentStepDto {
  id: string;
  step_index: number;
  title: string;
  tool_name: string;
  sanitized_args: Record<string, unknown>;
  risk_level: number;
  status: string;
  output_summary: string | null;
  error_message: string | null;
  duration_ms: number | null;
}

export interface AgentTaskDto {
  id: string;
  server_id: string;
  goal: string;
  state: string;
  summary: string | null;
  error_message: string | null;
  tool_calls_count: number;
  max_tool_calls: number;
  created_at: string;
  steps: AgentStepDto[];
}

export function AIAgentPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const accessToken = useAuthStore((s) => s.accessToken);
  const { selectedServerId, selectedProviderId, selectedModelId } = useWorkspaceStore();

  const [goal, setGoal] = useState("");
  const [targetServerId, setTargetServerId] = useState(selectedServerId ?? "");
  const [activeTaskId, setActiveTaskId] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const serversQuery = useQuery({
    queryKey: ["servers"],
    queryFn: () => apiFetch<ServerDto[]>("/servers", {}, accessToken),
    enabled: Boolean(accessToken),
  });

  const providersQuery = useQuery({
    queryKey: ["providers"],
    queryFn: () => apiFetch<AIProviderDto[]>("/providers", {}, accessToken),
    enabled: Boolean(accessToken),
  });

  const tasksQuery = useQuery({
    queryKey: ["agent-tasks"],
    queryFn: () => apiFetch<AgentTaskDto[]>("/agent/tasks", {}, accessToken),
    enabled: Boolean(accessToken),
  });

  const effectiveServerId = targetServerId || selectedServerId || serversQuery.data?.[0]?.id || "";

  const runMutation = useMutation({
    mutationFn: () =>
      apiFetch<AgentTaskDto>(
        "/agent/tasks",
        {
          method: "POST",
          body: JSON.stringify({
            server_id: effectiveServerId,
            goal,
            provider_id: selectedProviderId,
            model_id: selectedModelId,
          }),
        },
        accessToken,
      ),
    onSuccess: (task) => {
      setGoal("");
      setErrorMsg(null);
      setActiveTaskId(task.id);
      void queryClient.invalidateQueries({ queryKey: ["agent-tasks"] });
      void queryClient.invalidateQueries({ queryKey: ["approvals"] });
    },
    onError: (err) => {
      setErrorMsg(err instanceof ApiError ? err.message : "Failed to run agent task.");
    },
  });

  const cancelMutation = useMutation({
    mutationFn: (taskId: string) =>
      apiFetch<AgentTaskDto>(`/agent/tasks/${taskId}/cancel`, { method: "POST" }, accessToken),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["agent-tasks"] });
    },
  });

  const activeTask =
    tasksQuery.data?.find((t) => t.id === activeTaskId) ?? tasksQuery.data?.[0] ?? null;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold tracking-tight text-zinc-100">
            AI Agent Workspace
          </h2>
          <p className="text-xs text-zinc-400">
            Bounded tool-calling execution with 5-level policy gating and mandatory verification.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <select
            aria-label="Agent target server"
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
        </div>
      </div>

      {!providersQuery.data?.length ? (
        <StatePanel
          mode="empty"
          title="No AI provider configured"
          description="Register an OpenAI, Anthropic, DeepSeek, Gemini, or local LLM provider first."
          action={
            <Button size="sm" onClick={() => navigate("/providers")}>
              Configure AI Provider
            </Button>
          }
        />
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>Instruction</CardTitle>
          <CardDescription>
            Describe an operational task. Read-only checks run automatically; risky changes require bound approval.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (!effectiveServerId || !goal.trim()) return;
              runMutation.mutate();
            }}
            className="space-y-3"
          >
            <textarea
              rows={3}
              required
              value={goal}
              onChange={(e) => setGoal(e.target.value)}
              placeholder="e.g., Inspect disk usage, check nginx service health, and summarize any warnings in recent logs."
              className="w-full rounded-md border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 placeholder:text-zinc-600 focus:border-emerald-500 focus:outline-none"
            />
            {errorMsg ? (
              <div className="rounded border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
                {errorMsg}
              </div>
            ) : null}
            <div className="flex justify-end">
              <Button
                type="submit"
                size="sm"
                disabled={!effectiveServerId || runMutation.isPending}
              >
                {runMutation.isPending ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Send className="h-3.5 w-3.5" />
                )}
                Execute Task
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {activeTask ? (
        <Card>
          <CardHeader className="flex-row items-start justify-between space-y-0">
            <div className="space-y-1">
              <div className="flex items-center gap-2">
                <Bot className="h-4 w-4 text-emerald-400" />
                <CardTitle>{activeTask.goal}</CardTitle>
              </div>
              <CardDescription className="font-mono">
                Tool calls: {activeTask.tool_calls_count}/{activeTask.max_tool_calls}
              </CardDescription>
            </div>
            <div className="flex items-center gap-2">
              <Badge
                variant={
                  activeTask.state === "COMPLETED"
                    ? "success"
                    : activeTask.state === "WAITING_APPROVAL"
                      ? "warning"
                      : activeTask.state === "FAILED"
                        ? "danger"
                        : "neutral"
                }
              >
                {activeTask.state}
              </Badge>
              {activeTask.state === "WAITING_APPROVAL" ? (
                <Button size="sm" variant="outline" onClick={() => navigate("/approvals")}>
                  <ShieldAlert className="h-3.5 w-3.5 text-amber-400" />
                  Review Approval
                </Button>
              ) : null}
              {!["COMPLETED", "FAILED", "CANCELLED"].includes(activeTask.state) ? (
                <Button
                  size="sm"
                  variant="destructive"
                  onClick={() => cancelMutation.mutate(activeTask.id)}
                >
                  <Square className="h-3 w-3" />
                  Cancel
                </Button>
              ) : null}
            </div>
          </CardHeader>
          <CardContent className="space-y-3">
            {activeTask.steps.map((step) => (
              <div
                key={step.id}
                className="rounded-md border border-zinc-800 bg-zinc-950 p-3 space-y-1.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs text-zinc-500">#{step.step_index}</span>
                    <span className="font-mono text-xs font-semibold text-zinc-200">
                      {step.tool_name}
                    </span>
                    <Badge variant={step.risk_level >= 4 ? "danger" : step.risk_level === 3 ? "warning" : "neutral"}>
                      L{step.risk_level}
                    </Badge>
                  </div>
                  <Badge variant={step.status === "COMPLETED" ? "success" : "neutral"}>
                    {step.status}
                  </Badge>
                </div>
                {step.output_summary ? (
                  <pre className="max-h-40 overflow-auto rounded bg-zinc-900/70 p-2 font-mono text-[11px] text-zinc-300">
                    {step.output_summary}
                  </pre>
                ) : null}
                {step.error_message ? (
                  <div className="text-xs text-rose-400">{step.error_message}</div>
                ) : null}
              </div>
            ))}

            {activeTask.summary ? (
              <div className="rounded-md border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs text-emerald-100 space-y-1">
                <div className="flex items-center gap-1.5 font-semibold text-emerald-300">
                  <CheckCircle2 className="h-4 w-4" />
                  Verified Final Report
                </div>
                <div className="whitespace-pre-wrap">{activeTask.summary}</div>
              </div>
            ) : null}

            {activeTask.error_message ? (
              <div className="rounded-md border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-300">
                {activeTask.error_message}
              </div>
            ) : null}
          </CardContent>
        </Card>
      ) : (
        <StatePanel
          mode="empty"
          title="No agent tasks executed yet"
          description="Submit an instruction above to inspect or operate a connected Ubuntu server."
        />
      )}

      {tasksQuery.data && tasksQuery.data.length > 1 ? (
        <Card>
          <CardHeader>
            <CardTitle>Recent Tasks</CardTitle>
          </CardHeader>
          <CardContent className="space-y-1.5">
            {tasksQuery.data.map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setActiveTaskId(t.id)}
                className="flex w-full items-center justify-between rounded border border-zinc-800/80 bg-zinc-950 px-3 py-2 text-left text-xs hover:border-zinc-700"
              >
                <span className="flex items-center gap-2 truncate">
                  <Play className="h-3 w-3 text-zinc-500 shrink-0" />
                  <span className="truncate text-zinc-200">{t.goal}</span>
                </span>
                <Badge variant={t.state === "COMPLETED" ? "success" : "neutral"}>{t.state}</Badge>
              </button>
            ))}
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
