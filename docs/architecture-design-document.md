# Architecture Design Document (ADD) — AI SSH AGENT

## 1. Architectural Style
AI SSH AGENT is built as a **Modular Monolith** with strict module boundaries, dependency injection, and typed interfaces, paired with **Redis** and an **ARQ background worker** for asynchronous monitoring, long-running tasks, and horizontal scaling readiness.

## 2. Backend Module Topology (`backend/app/modules/`)
1. `auth` — User registration/login, bcrypt/argon2 password hashing, JWT + persistent DB sessions, ownership guards.
2. `servers` — Server profiles, encrypted credentials (`server_credentials`), known-host fingerprint verification, connection tests.
3. `ssh` — `AsyncSSH` connection pool, per-server semaphores, bounded command runner, OS detection, keepalive & reconnection.
4. `terminal` — Persistent SSH PTY lifecycle manager + WebSocket bridge with ownership & audit hooks.
5. `sftp` — Path-validated SFTP operations, size limits, automatic config backups, transfer tracking.
6. `ai_providers` — Provider adapter protocol, OpenAI/Anthropic/DeepSeek/Gemini/OpenAI-compatible/local adapters, capability detection, retries & fallback.
7. `tools` — Typed tool registry (Server, SSH, Files, Docker, System, Network) with strict Pydantic input/output schemas and command policy validators.
8. `policy` — 5-level risk classifier, argument validator, command policy engine, prompt-injection isolation markers.
9. `approvals` — Cryptographically bound approval records (SHA-256 canonical payload hash, TTL expiration, single-use consumption).
10. `agent` — Autonomous execution state machine (`PENDING` -> `ANALYZING` -> `PLANNING` -> `WAITING_APPROVAL` -> `EXECUTING` -> `VERIFYING` -> `RECOVERING` -> `COMPLETED`/`FAILED`/`CANCELLED`), loop detection, WebSocket event streaming.
11. `monitoring` — Agentless metric collector, historical `server_snapshots`, periodic ARQ/scheduler polling, WebSocket live updates.
12. `docker` — Docker CLI/engine operations over SSH + Compose project management with destructive-action safeguards.
13. `system` — Ubuntu LTS version check, APT, systemd, processes, disks, interfaces, UFW, users/groups, journalctl, cron.
14. `memory` — Structured `server_memory` facts with source/verification timestamps, staleness detection, and prompt-context retrieval.
15. `audit` — Append-only `audit_logs` writer with automatic secret redaction.

## 3. Why These Technical Choices
- **FastAPI + AsyncSSH + asyncpg:** Single async event loop handles concurrent SSH connections, PTY WebSockets, and streaming AI responses efficiently without thread exhaustion.
- **AES-256-GCM Envelope Encryption:** Each credential uses a unique random nonce and authenticated encryption with a server-side master key, abstracted behind a `CredentialCipher` interface so KMS/Vault backends can drop in cleanly.
- **ARQ over Celery:** Lightweight native `asyncio` worker sharing the exact Pydantic/SQLAlchemy/AsyncSSH stack as FastAPI.
- **React + Vite + Tailwind + xterm.js:** Fast, deterministic TypeScript SPA with native WebSocket terminal rendering and strict component modularity.
