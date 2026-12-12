# AI SSH AGENT — Implementation Backlog

## Phase 1: Project Foundation
- [x] Inspect workspace and establish PRAR & project docs (`GEMINI.md`, `LEARNINGS.gemini.md`, `README.md`, `docs/*`)
- [x] Initialize backend (`pyproject.toml`, config, AES-256-GCM cipher, DB/Redis setup, all 16 SQLAlchemy models, Alembic initial migration, FastAPI app, ARQ worker)
- [x] Initialize frontend (Vite + React + TS + Tailwind + shadcn/ui dark DevOps shell + 15 routes)
- [x] Configure Docker Compose (`compose.yaml`, Dockerfiles, Nginx reverse proxy, `.env.example`)
- [x] Verify Phase 1 tests, lint, typecheck, and frontend build

## Phase 2: Authentication & Sessions
- [x] User registration, login, JWT access + DB refresh sessions, logout, `/me`, rate-limit & cookie security
- [x] Frontend login/register views, auth context, protected route guards
- [x] Auth & cross-user isolation tests

## Phase 3: SSH Core & Server Registry
- [x] Server CRUD, credential envelope encryption, strict host-key verification, AsyncSSH connection pool & discovery
- [x] Server management, Add/Edit server, Server details pages
- [x] AsyncSSH real-server test suite + host-key mismatch tests

## Phase 4: Interactive Terminal
- [x] SSH PTY manager + authenticated WebSocket bridge + audit events
- [x] `xterm.js` multi-tab terminal with resize, copy/paste, reconnect
- [x] Terminal WebSocket & ownership tests

## Phase 5: AI Providers
- [x] Provider interface + OpenAI, Anthropic, DeepSeek, Gemini, OpenAI-compatible, Local LLM adapters
- [x] Capability detection, retry/backoff, fallback, token tracking, health checks
- [x] AI Provider settings UI + provider adapter test suite

## Phase 6: Autonomous AI Agent & Tool Registry
- [x] Typed tool registry (Server, SSH, Files, Docker, System, Network)
- [x] Bounded agent orchestrator state machine + WebSocket progress streaming
- [x] AI Agent workspace UI

## Phase 7: Security Policy, Approvals & Audit Logs
- [x] 5-level policy engine, bound approval cryptographic hashing, emergency cancellation
- [x] Append-only audit log service + Approval Queue & Activity Logs pages
- [x] Security & approval replay/tamper tests

## Phase 8: SFTP File Manager
- [ ] Path-validated SFTP operations, config backup, size limits
- [ ] Remote File Manager UI (tree, preview, editor, chmod, upload/download)
- [ ] Path traversal & SFTP tests

## Phase 9: Server Monitoring
- [ ] Agentless collector, `server_snapshots`, ARQ polling, WebSocket updates
- [ ] Monitoring page & Right Context Panel live metrics
- [ ] Monitoring integration tests

## Phase 10: Docker Management
- [ ] Containers, logs, images, volumes, networks, Compose project lifecycle
- [ ] Docker Manager UI & safeguards tests

## Phase 11: Linux System Manager
- [ ] Ubuntu LTS detection, APT, systemd, processes, UFW, logs, cron, users
- [ ] System Manager UI & system tests

## Phase 12: Persistent Server Memory
- [ ] Discovery snapshots, verified memory extraction, staleness tracking, retrieval
- [ ] Agent Memory UI & memory tests

## Phase 13: Hardening & Security Audit
- [ ] Multi-user isolation audit, prompt-injection tests, failure recovery, performance tuning

## Phase 14: Final Release
- [ ] Full end-to-end verification, complete operational guides, Final Implementation & Testing Report
