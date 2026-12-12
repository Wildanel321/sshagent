# Software Requirements Specification (SRS) — AI SSH AGENT

## 1. Purpose & Scope
AI SSH AGENT is a web-based autonomous Ubuntu Linux server administration platform enabling users to inspect, manage, troubleshoot, and operate multiple remote Ubuntu LTS servers over SSH/SFTP via natural language and interactive DevOps tooling.

## 2. Functional Requirements
- **FR-01 Authentication & Isolation:** Email/password registration and login, JWT access + refresh sessions, per-user strict resource isolation across servers, credentials, conversations, tasks, files, and audit logs.
- **FR-02 Server & Credential Management:** CRUD for Ubuntu server profiles, strict SSH host-key verification (TOFU/known-hosts fingerprint pinning), AES-256-GCM encrypted private key/password storage, connection testing, OS detection.
- **FR-03 Interactive PTY Terminal:** Persistent WebSocket-backed SSH PTY sessions via `xterm.js`, multi-tab support, resize, kill, ownership enforcement, and audit logging.
- **FR-04 SFTP File Manager:** Directory browsing, metadata inspection, upload/download with size limits, preview/edit with automatic `.bak` backups on config edits, rename, move, copy, delete (blocking recursive root/bulk deletion), chmod, path-traversal prevention.
- **FR-05 Server Monitoring:** Agentless periodic SSH metric collection (CPU, RAM, swap, disk, network, load, uptime, processes, services, Docker status) stored as snapshots and streamed via WebSocket.
- **FR-06 Docker & Compose Management:** Container lifecycle, logs, inspection, images, volumes, networks, Compose project listing/editing/up/down/restart with security gating.
- **FR-07 Linux System Management:** Ubuntu LTS detection, APT package list/install/update, systemd services, process table, disk/interfaces/UFW inspection, users/groups, journalctl logs, cron inspection.
- **FR-08 Multi-Provider AI System:** Unified adapter interface for OpenAI, Anthropic, DeepSeek, Google Gemini, generic OpenAI-compatible, and local LLM endpoints with capability detection, health tests, retries, token tracking, and fallback.
- **FR-09 Autonomous AI Agent & Tool Registry:** Typed tool registry (Server, SSH, Files, Docker, System, Network), bounded execution (max tool calls, max duration, max retries, max output, loop detection), structured plan -> policy check -> approval -> execute -> verify -> report -> memory update.
- **FR-10 Security Policy & Bound Approvals:** 5-tier risk classification (Level 1–5). Level 4 requires explicit user approval bound to server, tool, and exact argument hash with expiration; Level 5 is blocked by default.
- **FR-11 Persistent Server Memory:** Structured per-server verified facts (OS, packages, Docker, services, ports, fixes) separated from user preferences, tracking verification timestamps and staleness.
- **FR-12 Append-Only Audit Logs:** Immutable recording of user, server, operation, tool, sanitized args, risk level, approval ID, outcome, duration, and errors.

## 3. Non-Functional Requirements
- **Security:** Zero credential exposure to browser or logs; prompt-injection defense treating all remote output as untrusted data; host-key mismatch rejection; CSRF/CORS/cookie hardening; non-root containers.
- **Reliability:** Bounded timeouts, async non-blocking I/O (`FastAPI` + `AsyncSSH` + `asyncpg` + `redis.asyncio`), clean cancellation, graceful degradation on unsupported OS versions or unreachable servers.
- **Performance:** Connection pooling with per-server concurrency caps; WebSocket streaming for terminal, monitoring, and agent events.
