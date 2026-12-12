# AI SSH AGENT — Engineering Learning Log

This is an immutable, timestamped log of PRAR (Perceive, Reason, Act, Refine) cycles across all implementation phases.

---

## 2026-12-12 — Phase 1: Project Foundation (Initialization)
- **Perceive:** Inspected empty workspace `i:\sshagent`. Verified host tools: Git, Python 3.14.3, `uv` 0.11.19, Node v24.16.0, npm 11.13.0. Docker Desktop, `psql`, and `redis-cli` are not natively installed on Windows; WSL2 `Ubuntu 26.04 LTS` has PostgreSQL 18 running and reachable on `127.0.0.1:5432`.
- **Reason:** Selected modular monolith layout (`backend/`, `frontend/`, `infra/`, `docs/`), SQLAlchemy 2.0 async + Alembic for PostgreSQL, ARQ for Redis async workers, AES-256-GCM envelope encryption for credential storage, and Vite + React + TypeScript + Tailwind + xterm.js for the DevOps UI.
- **Act:** Proceeding to initialize documentation (`README.md`, `docs/`), backend skeleton, frontend skeleton, and Docker Compose deployment configuration.
- **Refine:** Pending Phase 1 build, lint, typecheck, and test verification.

## 2026-12-12 — Phases 1–3 Completed & Verified
- **Findings:** `asyncssh.connect(..., known_hosts=None)` disables `SSHClient.validate_host_public_key` silently; fixed by passing `asyncssh.import_known_hosts("")` so TOFU and strict SHA-256 host-key verification always execute. Also ordered pytest fixtures so the AsyncSSH test server tears down after client connections close.
- **Verification:** Backend `pytest` (`12 passed`), `ruff check` (0 issues), `mypy` (`no issues found in 35 source files`), Frontend `tsc -b && vite build` and `vitest` (`3 passed`).

## 2026-12-12 — Phase 4 Completed & Verified
- **Findings:** AsyncSSH PTY `process.stdin` raises `TerminalSizeChanged` on window-resize frames and `terminal_websocket` must race the PTY stdout pump against the WebSocket receiver so remote shell exit closes the socket immediately. Testing ASGI WebSockets via an in-process `asyncio.Queue` harness avoids `TestClient` BlockingPortal teardown deadlocks with `pytest-asyncio`.
- **Verification:** `13 passed` in pytest (including full PTY echo, resize, and cross-user WS rejection), Ruff clean, Mypy `39 source files` clean, Frontend build + `3 passed` Vitest.

## 2026-12-12 — Phase 5 Completed & Verified
- **Implementation:** Built unified provider adapter interface with OpenAI, Anthropic, Gemini, DeepSeek, OpenAI-compatible, and local LLM support, exponential-backoff retries on 429/5xx, context window trimming, non-native tool JSON envelope fallback, encrypted API key storage, and multi-provider fallback routing.
- **Verification:** `16 passed` in pytest (including `respx` HTTP contract tests), Ruff clean, Mypy `45 source files` clean, Frontend build + `3 passed` Vitest.

## 2026-12-12 — Phases 6–7 Completed & Verified
- **Implementation:** Implemented append-only `AuditService` with deep secret redaction, 5-level `SecurityPolicyEngine`, cryptographically bound single-use `ApprovalService`, 34 typed tools in `ToolRegistry` with `shlex.quote` injection protection, bounded `AgentOrchestrator` with loop detection and WebSocket streaming, plus Agent, Approval Queue, and Activity Logs pages.
- **Verification:** `20 passed` in pytest (including bound-approval tamper/replay/expiry security tests and full agent approval->resume->verify->audit integration test), Ruff clean, Mypy `61 source files` clean, Frontend build + `3 passed` Vitest.
