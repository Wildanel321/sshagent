import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useAuthStore } from "@/stores/authStore";
import { AppRoutes } from "./App";

describe("AI SSH AGENT Shell, Auth & Routing", () => {
  beforeEach(() => {
    useAuthStore.setState({
      accessToken: "test-access-token",
      user: {
        id: "user-1",
        email: "ops@example.com",
        full_name: "Ops Lead",
        role: "admin",
        is_active: true,
        preferences: {},
      },
      initialized: true,
    });
  });

  it("renders login screen when unauthenticated", () => {
    useAuthStore.setState({
      accessToken: null,
      user: null,
      initialized: true,
    });

    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/"]}>
          <AppRoutes />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(screen.getByText("Operator Sign In")).toBeInTheDocument();
  });

  it("renders sidebar navigation and dashboard when authenticated", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({
          status: "ok",
          service: "ai-ssh-agent",
          database: "ok",
          redis: "ok",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );

    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/"]}>
          <AppRoutes />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(screen.getByText("AI SSH AGENT")).toBeInTheDocument();
    expect(screen.getByText("Ops Lead")).toBeInTheDocument();
    expect(screen.getByText("Control Plane Overview")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Terminal" })).toBeInTheDocument();
  });

  it("renders all primary workspace routes cleanly", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify([]), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );

    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/approvals"]}>
          <AppRoutes />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(screen.getByRole("heading", { name: "Approval Queue", level: 1 })).toBeInTheDocument();
    expect(await screen.findByText("No pending approvals")).toBeInTheDocument();
  });
});
