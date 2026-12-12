import type { ReactNode } from "react";
import { AlertCircle, Inbox, Loader2, WifiOff } from "lucide-react";
import { Card, CardContent } from "@/components/ui/card";

export function StatePanel({
  mode,
  title,
  description,
  action,
}: {
  mode: "loading" | "empty" | "error" | "offline";
  title: string;
  description: string;
  action?: ReactNode;
}) {
  const icon = {
    loading: <Loader2 className="h-5 w-5 animate-spin text-emerald-400" />,
    empty: <Inbox className="h-5 w-5 text-zinc-400" />,
    error: <AlertCircle className="h-5 w-5 text-rose-400" />,
    offline: <WifiOff className="h-5 w-5 text-amber-400" />,
  }[mode];

  return (
    <Card className="border-dashed">
      <CardContent className="flex flex-col items-center justify-center py-10 text-center gap-2">
        <div className="rounded-md border border-zinc-800 bg-zinc-950 p-2.5">{icon}</div>
        <h4 className="text-sm font-medium text-zinc-200">{title}</h4>
        <p className="max-w-md text-xs text-zinc-400">{description}</p>
        {action ? <div className="mt-2">{action}</div> : null}
      </CardContent>
    </Card>
  );
}
