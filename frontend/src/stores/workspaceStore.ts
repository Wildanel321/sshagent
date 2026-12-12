import { create } from "zustand";

export interface SelectedServerSummary {
  id: string;
  name: string;
  hostname: string;
  status: "online" | "offline" | "connecting" | "unknown";
  osLabel?: string;
}

interface WorkspaceState {
  selectedServerId: string | null;
  selectedServer: SelectedServerSummary | null;
  selectedProviderId: string | null;
  selectedModelId: string | null;
  rightPanelOpen: boolean;
  setSelectedServer: (server: SelectedServerSummary | null) => void;
  setSelectedModel: (providerId: string | null, modelId: string | null) => void;
  toggleRightPanel: () => void;
}

export const useWorkspaceStore = create<WorkspaceState>((set) => ({
  selectedServerId: null,
  selectedServer: null,
  selectedProviderId: null,
  selectedModelId: null,
  rightPanelOpen: true,
  setSelectedServer: (server) =>
    set({
      selectedServer: server,
      selectedServerId: server?.id ?? null,
    }),
  setSelectedModel: (providerId, modelId) =>
    set({
      selectedProviderId: providerId,
      selectedModelId: modelId,
    }),
  toggleRightPanel: () => set((state) => ({ rightPanelOpen: !state.rightPanelOpen })),
}));
