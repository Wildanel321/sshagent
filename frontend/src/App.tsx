import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useEffect } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "@/components/layout/AppShell";
import { AuthPage } from "@/pages/AuthPage";
import { DashboardPage } from "@/pages/DashboardPage";
import { ActivityLogsPage } from "@/pages/ActivityLogsPage";
import { AIAgentPage } from "@/pages/AIAgentPage";
import { AIProvidersPage } from "@/pages/AIProvidersPage";
import { ApprovalQueuePage } from "@/pages/ApprovalQueuePage";
import { FileManagerPage } from "@/pages/FileManagerPage";
import { MonitoringPage } from "@/pages/MonitoringPage";
import {
  AddEditServerPage,
  ServerDetailsPage,
  ServersPage,
} from "@/pages/ServersPages";
import { TerminalPage } from "@/pages/TerminalPage";
import {
  AgentMemoryPage,
  DockerManagerPage,
  SettingsPage,
  SystemManagerPage,
} from "@/pages/WorkspacePages";
import { useAuthStore } from "@/stores/authStore";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 10_000,
      refetchOnWindowFocus: false,
    },
  },
});

export function AppRoutes() {
  const { accessToken, initialized, initializeSession } = useAuthStore();

  useEffect(() => {
    void initializeSession();
  }, [initializeSession]);

  if (!initialized) {
    return (
      <div className="flex h-screen items-center justify-center bg-zinc-950 text-xs text-zinc-400">
        Verifying session...
      </div>
    );
  }

  if (!accessToken) {
    return <AuthPage />;
  }

  return (
    <AppShell>
      <Routes>
        <Route path="/" element={<DashboardPage />} />
        <Route path="/servers" element={<ServersPage />} />
        <Route path="/servers/new" element={<AddEditServerPage mode="add" />} />
        <Route path="/servers/:serverId" element={<ServerDetailsPage />} />
        <Route path="/servers/:serverId/edit" element={<AddEditServerPage mode="edit" />} />
        <Route path="/agent" element={<AIAgentPage />} />
        <Route path="/terminal" element={<TerminalPage />} />
        <Route path="/files" element={<FileManagerPage />} />
        <Route path="/docker" element={<DockerManagerPage />} />
        <Route path="/monitoring" element={<MonitoringPage />} />
        <Route path="/system" element={<SystemManagerPage />} />
        <Route path="/providers" element={<AIProvidersPage />} />
        <Route path="/memory" element={<AgentMemoryPage />} />
        <Route path="/approvals" element={<ApprovalQueuePage />} />
        <Route path="/audit" element={<ActivityLogsPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </AppShell>
  );
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AppRoutes />
      </BrowserRouter>
    </QueryClientProvider>
  );
}
