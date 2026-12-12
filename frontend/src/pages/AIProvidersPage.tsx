import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Cpu, Loader2, Plus, Trash2, Zap } from "lucide-react";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { StatePanel } from "@/components/ui/state-panel";
import { ApiError, apiFetch } from "@/lib/api";
import { useAuthStore } from "@/stores/authStore";
import { useWorkspaceStore } from "@/stores/workspaceStore";

export interface AIModelDto {
  id: string;
  provider_id: string;
  model_id: string;
  display_name: string;
  context_window: number;
  supports_tools: boolean;
  supports_streaming: boolean;
  is_default: boolean;
  is_enabled: boolean;
}

export interface AIProviderDto {
  id: string;
  name: string;
  provider_type: "openai" | "anthropic" | "deepseek" | "gemini" | "openai_compatible" | "local";
  base_url: string | null;
  has_api_key: boolean;
  is_default: boolean;
  is_enabled: boolean;
  timeout_seconds: number;
  max_retries: number;
  health_status: string;
  models: AIModelDto[];
}

interface TestResult {
  healthy: boolean;
  health_status: string;
  message: string;
  capabilities: Record<string, boolean>;
}

export function AIProvidersPage() {
  const queryClient = useQueryClient();
  const accessToken = useAuthStore((s) => s.accessToken);
  const { selectedProviderId, selectedModelId, setSelectedModel } = useWorkspaceStore();

  const [name, setName] = useState("");
  const [providerType, setProviderType] = useState<AIProviderDto["provider_type"]>("openai");
  const [baseUrl, setBaseUrl] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [isDefault, setIsDefault] = useState(true);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const providersQuery = useQuery({
    queryKey: ["providers"],
    queryFn: () => apiFetch<AIProviderDto[]>("/providers", {}, accessToken),
    enabled: Boolean(accessToken),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      apiFetch<AIProviderDto>(
        "/providers",
        {
          method: "POST",
          body: JSON.stringify({
            name,
            provider_type: providerType,
            base_url: baseUrl || null,
            api_key: apiKey || null,
            is_default: isDefault,
          }),
        },
        accessToken,
      ),
    onSuccess: (created) => {
      setName("");
      setBaseUrl("");
      setApiKey("");
      setErrorMessage(null);
      setStatusMessage(`Provider "${created.name}" saved with encrypted credentials.`);
      const defaultModel = created.models.find((m) => m.is_default) ?? created.models[0];
      if (defaultModel) {
        setSelectedModel(created.id, defaultModel.model_id);
      }
      void queryClient.invalidateQueries({ queryKey: ["providers"] });
    },
    onError: (err) => {
      setErrorMessage(err instanceof ApiError ? err.message : "Failed to save provider.");
    },
  });

  const testMutation = useMutation({
    mutationFn: (providerId: string) =>
      apiFetch<TestResult>(`/providers/${providerId}/test`, { method: "POST" }, accessToken),
    onSuccess: (res) => {
      setErrorMessage(res.healthy ? null : res.message);
      setStatusMessage(res.healthy ? res.message : null);
      void queryClient.invalidateQueries({ queryKey: ["providers"] });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (providerId: string) =>
      apiFetch<void>(`/providers/${providerId}`, { method: "DELETE" }, accessToken),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["providers"] });
    },
  });

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-lg font-semibold tracking-tight text-zinc-100">AI Provider Settings</h2>
        <p className="text-xs text-zinc-400">
          Configure OpenAI, Anthropic, DeepSeek, Gemini, OpenAI-compatible, or local LLM endpoints.
        </p>
      </div>

      {statusMessage ? (
        <div className="flex items-center gap-2 rounded-md border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-300">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          <span>{statusMessage}</span>
        </div>
      ) : null}

      {errorMessage ? (
        <div className="rounded-md border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
          {errorMessage}
        </div>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>Register AI Provider</CardTitle>
          <CardDescription>
            API keys are encrypted with AES-256-GCM on the backend and never exposed after saving.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              createMutation.mutate();
            }}
            className="grid gap-3 sm:grid-cols-2"
          >
            <div className="space-y-1">
              <label className="text-xs font-medium text-zinc-300">Profile Name</label>
              <input
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Production OpenAI"
                className="w-full rounded-md border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 focus:border-emerald-500 focus:outline-none"
              />
            </div>

            <div className="space-y-1">
              <label className="text-xs font-medium text-zinc-300">Provider Type</label>
              <select
                value={providerType}
                onChange={(e) => setProviderType(e.target.value as AIProviderDto["provider_type"])}
                className="w-full rounded-md border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 focus:border-emerald-500 focus:outline-none"
              >
                <option value="openai">OpenAI</option>
                <option value="anthropic">Anthropic</option>
                <option value="deepseek">DeepSeek</option>
                <option value="gemini">Google Gemini</option>
                <option value="openai_compatible">OpenAI-Compatible</option>
                <option value="local">Local LLM (Ollama / vLLM)</option>
              </select>
            </div>

            <div className="space-y-1">
              <label className="text-xs font-medium text-zinc-300">Base URL (optional)</label>
              <input
                value={baseUrl}
                onChange={(e) => setBaseUrl(e.target.value)}
                placeholder="Leave blank for official endpoint"
                className="w-full rounded-md border border-zinc-800 bg-zinc-950 px-3 py-2 font-mono text-xs text-zinc-100 focus:border-emerald-500 focus:outline-none"
              />
            </div>

            <div className="space-y-1">
              <label className="text-xs font-medium text-zinc-300">API Key</label>
              <input
                type="password"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                placeholder={providerType === "local" ? "Optional for local LLM" : "sk-..."}
                className="w-full rounded-md border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 focus:border-emerald-500 focus:outline-none"
              />
            </div>

            <div className="flex items-center justify-between sm:col-span-2 pt-1">
              <label className="flex items-center gap-2 text-xs text-zinc-300">
                <input
                  type="checkbox"
                  checked={isDefault}
                  onChange={(e) => setIsDefault(e.target.checked)}
                />
                Set as default provider
              </label>

              <Button type="submit" size="sm" disabled={createMutation.isPending}>
                {createMutation.isPending ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Plus className="h-3.5 w-3.5" />
                )}
                Add Provider
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {providersQuery.isLoading ? (
        <StatePanel mode="loading" title="Loading providers" description="Fetching configured AI providers." />
      ) : !providersQuery.data?.length ? (
        <StatePanel
          mode="empty"
          title="No AI providers configured"
          description="Add a provider above to power autonomous planning and tool execution."
        />
      ) : (
        <div className="grid gap-3 md:grid-cols-2">
          {providersQuery.data.map((prov) => (
            <Card key={prov.id}>
              <CardHeader className="flex-row items-start justify-between space-y-0">
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <Cpu className="h-4 w-4 text-zinc-400" />
                    <CardTitle>{prov.name}</CardTitle>
                    {prov.is_default ? <Badge variant="success">Default</Badge> : null}
                  </div>
                  <CardDescription className="font-mono">
                    {prov.provider_type} · {prov.base_url}
                  </CardDescription>
                </div>
                <Badge
                  variant={
                    prov.health_status === "healthy"
                      ? "success"
                      : prov.health_status === "unhealthy"
                        ? "danger"
                        : "neutral"
                  }
                >
                  {prov.health_status}
                </Badge>
              </CardHeader>
              <CardContent className="space-y-3">
                <div className="flex flex-wrap gap-1.5">
                  {prov.models.map((m) => {
                    const active = selectedProviderId === prov.id && selectedModelId === m.model_id;
                    return (
                      <button
                        key={m.id}
                        type="button"
                        onClick={() => setSelectedModel(prov.id, m.model_id)}
                        className={`rounded border px-2 py-1 font-mono text-[11px] transition-colors ${
                          active
                            ? "border-emerald-500/60 bg-emerald-500/10 text-emerald-300"
                            : "border-zinc-800 bg-zinc-950 text-zinc-400 hover:text-zinc-200"
                        }`}
                      >
                        {m.model_id}
                      </button>
                    );
                  })}
                </div>

                <div className="flex items-center justify-between pt-1">
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={testMutation.isPending}
                    onClick={() => testMutation.mutate(prov.id)}
                  >
                    <Zap className="h-3.5 w-3.5 text-emerald-400" />
                    Test Connection
                  </Button>

                  <Button
                    size="sm"
                    variant="ghost"
                    aria-label={`Delete ${prov.name}`}
                    onClick={() => deleteMutation.mutate(prov.id)}
                  >
                    <Trash2 className="h-3.5 w-3.5 text-rose-400" />
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
