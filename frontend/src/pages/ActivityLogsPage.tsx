import { useQuery } from "@tanstack/react-query";
import { ScrollText } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { StatePanel } from "@/components/ui/state-panel";
import { apiFetch } from "@/lib/api";
import { useAuthStore } from "@/stores/authStore";

interface AuditLogDto {
  id: string;
  server_id: string | null;
  operation: string;
  tool_name: string | null;
  sanitized_args: Record<string, unknown>;
  risk_level: number;
  status: string;
  duration_ms: number | null;
  error_details: string | null;
  created_at: string;
}

export function ActivityLogsPage() {
  const accessToken = useAuthStore((s) => s.accessToken);
  const logsQuery = useQuery({
    queryKey: ["audit-logs"],
    queryFn: () => apiFetch<AuditLogDto[]>("/audit?limit=100", {}, accessToken),
    enabled: Boolean(accessToken),
  });

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-lg font-semibold tracking-tight text-zinc-100">
          Activity &amp; Audit Logs
        </h2>
        <p className="text-xs text-zinc-400">
          Append-only operational ledger with automatic credential redaction.
        </p>
      </div>

      {logsQuery.isLoading ? (
        <StatePanel mode="loading" title="Loading audit logs" description="Reading append-only ledger." />
      ) : !logsQuery.data?.length ? (
        <StatePanel
          mode="empty"
          title="No audit events recorded"
          description="Every authentication, SSH command, SFTP transfer, and agent action is logged here."
        />
      ) : (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <ScrollText className="h-4 w-4 text-zinc-400" />
              Recent Events ({logsQuery.data.length})
            </CardTitle>
          </CardHeader>
          <CardContent className="p-0">
            <div className="divide-y divide-zinc-800/80">
              {logsQuery.data.map((row) => (
                <div key={row.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 text-xs">
                  <div className="space-y-0.5 min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="font-mono font-medium text-zinc-200">{row.operation}</span>
                      <Badge variant={row.risk_level >= 4 ? "danger" : row.risk_level === 3 ? "warning" : "neutral"}>
                        L{row.risk_level}
                      </Badge>
                      <Badge variant={row.status === "success" ? "success" : row.status === "failed" || row.status === "blocked" ? "danger" : "neutral"}>
                        {row.status}
                      </Badge>
                    </div>
                    <div className="font-mono text-[11px] text-zinc-500 truncate max-w-2xl">
                      {JSON.stringify(row.sanitized_args)}
                    </div>
                    {row.error_details ? (
                      <div className="text-[11px] text-rose-400">{row.error_details}</div>
                    ) : null}
                  </div>
                  <div className="font-mono text-[11px] text-zinc-500">
                    {new Date(row.created_at).toLocaleString()}
                  </div>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
