import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Play, ShieldAlert, X } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { StatePanel } from "@/components/ui/state-panel";
import { apiFetch } from "@/lib/api";
import { useAuthStore } from "@/stores/authStore";

interface ApprovalDto {
  id: string;
  task_id: string | null;
  server_id: string;
  tool_name: string;
  canonical_args_json: string;
  action_hash: string;
  risk_level: number;
  reason: string;
  expected_impact: string;
  status: string;
  expires_at: string;
  created_at: string;
}

export function ApprovalQueuePage() {
  const queryClient = useQueryClient();
  const accessToken = useAuthStore((s) => s.accessToken);

  const approvalsQuery = useQuery({
    queryKey: ["approvals"],
    queryFn: () => apiFetch<ApprovalDto[]>("/agent/approvals", {}, accessToken),
    enabled: Boolean(accessToken),
  });

  const decideMutation = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: "approved" | "rejected" }) =>
      apiFetch<ApprovalDto>(
        `/agent/approvals/${id}/decide`,
        { method: "POST", body: JSON.stringify({ decision }) },
        accessToken,
      ),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["approvals"] });
    },
  });

  const resumeMutation = useMutation({
    mutationFn: ({ taskId, approvalId }: { taskId: string; approvalId: string }) =>
      apiFetch(
        `/agent/tasks/${taskId}/resume`,
        { method: "POST", body: JSON.stringify({ approval_id: approvalId }) },
        accessToken,
      ),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["approvals"] });
      void queryClient.invalidateQueries({ queryKey: ["agent-tasks"] });
    },
  });

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-lg font-semibold tracking-tight text-zinc-100">Approval Queue</h2>
        <p className="text-xs text-zinc-400">
          Approvals are cryptographically bound to the exact server, tool, and arguments.
        </p>
      </div>

      {approvalsQuery.isLoading ? (
        <StatePanel mode="loading" title="Loading approvals" description="Fetching pending policy gates." />
      ) : !approvalsQuery.data?.length ? (
        <StatePanel
          mode="empty"
          title="No pending approvals"
          description="When an agent plan proposes a Level 3/4 operation, its exact command, arguments, impact, and expiration appear here."
        />
      ) : (
        <div className="space-y-3">
          {approvalsQuery.data.map((item) => (
            <Card key={item.id}>
              <CardHeader className="flex-row items-start justify-between space-y-0">
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <ShieldAlert className="h-4 w-4 text-amber-400" />
                    <CardTitle className="font-mono">{item.tool_name}</CardTitle>
                    <Badge variant={item.risk_level >= 4 ? "danger" : "warning"}>
                      Level {item.risk_level}
                    </Badge>
                  </div>
                  <CardDescription>{item.reason}</CardDescription>
                </div>
                <Badge
                  variant={
                    item.status === "approved" || item.status === "consumed"
                      ? "success"
                      : item.status === "rejected" || item.status === "expired"
                        ? "danger"
                        : "warning"
                  }
                >
                  {item.status}
                </Badge>
              </CardHeader>
              <CardContent className="space-y-3 text-xs">
                <div className="rounded border border-zinc-800 bg-zinc-950 p-2.5 font-mono text-[11px] text-zinc-300 break-all">
                  {item.canonical_args_json}
                </div>
                <div className="flex flex-wrap items-center justify-between gap-2 text-zinc-400">
                  <span>Impact: {item.expected_impact}</span>
                  <span className="font-mono text-[11px]">
                    Hash: {item.action_hash.slice(0, 16)}...
                  </span>
                </div>
                <div className="flex items-center justify-end gap-2">
                  {item.status === "pending" ? (
                    <>
                      <Button
                        size="sm"
                        variant="destructive"
                        onClick={() => decideMutation.mutate({ id: item.id, decision: "rejected" })}
                      >
                        <X className="h-3.5 w-3.5" />
                        Reject
                      </Button>
                      <Button
                        size="sm"
                        onClick={() => decideMutation.mutate({ id: item.id, decision: "approved" })}
                      >
                        <Check className="h-3.5 w-3.5" />
                        Approve Action
                      </Button>
                    </>
                  ) : null}
                  {item.status === "approved" && item.task_id ? (
                    <Button
                      size="sm"
                      onClick={() =>
                        resumeMutation.mutate({ taskId: item.task_id!, approvalId: item.id })
                      }
                    >
                      <Play className="h-3.5 w-3.5" />
                      Execute &amp; Resume Task
                    </Button>
                  ) : null}
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
