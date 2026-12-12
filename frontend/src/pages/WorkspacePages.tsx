import { useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { StatePanel } from "@/components/ui/state-panel";

function ModulePage({
  title,
  subtitle,
  emptyTitle,
  emptyDescription,
  actionLabel,
  actionPath,
}: {
  title: string;
  subtitle: string;
  emptyTitle: string;
  emptyDescription: string;
  actionLabel?: string;
  actionPath?: string;
}) {
  const navigate = useNavigate();
  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-lg font-semibold tracking-tight text-zinc-100">{title}</h2>
        <p className="text-xs text-zinc-400">{subtitle}</p>
      </div>
      <StatePanel
        mode="empty"
        title={emptyTitle}
        description={emptyDescription}
        action={
          actionLabel && actionPath ? (
            <Button size="sm" onClick={() => navigate(actionPath)}>
              {actionLabel}
            </Button>
          ) : undefined
        }
      />
    </div>
  );
}

export function FileManagerPage() {
  return (
    <ModulePage
      title="Remote File Manager"
      subtitle="SFTP browser with path-traversal protection, transfer limits, and automatic config backups."
      emptyTitle="No SFTP connection active"
      emptyDescription="Choose an Ubuntu server to inspect directories, upload/download files, or edit configurations safely."
      actionLabel="Select Server"
      actionPath="/servers"
    />
  );
}

export function DockerManagerPage() {
  return (
    <ModulePage
      title="Docker Manager"
      subtitle="Manage containers, logs, images, volumes, networks, and Docker Compose projects."
      emptyTitle="No Docker host selected"
      emptyDescription="Connect to a server with Docker Engine installed to inspect and control workloads."
      actionLabel="Select Server"
      actionPath="/servers"
    />
  );
}

export function MonitoringPage() {
  return (
    <ModulePage
      title="Server Monitoring"
      subtitle="Agentless real-time CPU, RAM, swap, disk, network, load, and process telemetry."
      emptyTitle="No monitoring snapshots collected"
      emptyDescription="Telemetry begins streaming via WebSocket once a server is connected."
      actionLabel="Select Server"
      actionPath="/servers"
    />
  );
}

export function SystemManagerPage() {
  return (
    <ModulePage
      title="Linux System Manager"
      subtitle="Ubuntu LTS detection, APT packages, systemd services, UFW firewall, users, cron, and logs."
      emptyTitle="No Ubuntu host selected"
      emptyDescription="Select a server to inspect system services, packages, network interfaces, and journal logs."
      actionLabel="Select Server"
      actionPath="/servers"
    />
  );
}

export function AgentMemoryPage() {
  return (
    <ModulePage
      title="Persistent Server Memory"
      subtitle="Verified OS facts, installed packages, ports, Docker resources, and known fixes."
      emptyTitle="No verified memory entries yet"
      emptyDescription="Facts are recorded automatically only after tool execution and verification succeed."
    />
  );
}

export function SettingsPage() {
  return (
    <ModulePage
      title="Application Settings"
      subtitle="Security policy defaults, monitoring intervals, bounded execution limits, and account preferences."
      emptyTitle="Default security policy active"
      emptyDescription="Level 1-2 automatic, Level 3 configurable, Level 4 mandatory approval, Level 5 blocked."
    />
  );
}
