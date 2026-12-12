# AI SSH AGENT

**"Manage Your Servers. Just Tell AI What to Do."**

AI SSH AGENT is an autonomous AI-powered Ubuntu Linux server management platform. It combines real SSH/SFTP connectivity, an interactive `xterm.js` PTY terminal, real-time monitoring, Docker & Compose orchestration, Linux system management, multi-provider AI integration, a bounded tool-calling agent, a 5-level security policy & bound-approval engine, persistent server memory, and append-only audit logging.

---

## Core Capabilities

- **Real SSH & SFTP Engine (`asyncssh`):** Multi-server profiles, key/password auth, strict host-key verification, pooling, per-server concurrency limits, and AES-256-GCM encrypted credential storage.
- **Interactive PTY Terminal (`xterm.js` + WebSockets):** Real multi-tab interactive shells with resize, scrollback, reconnection, session ownership checks, and audit logging.
- **Multi-Provider AI Abstraction:** OpenAI, Anthropic, DeepSeek, Google Gemini, generic OpenAI-compatible endpoints, and local LLM endpoints with capability detection, token tracking, retries, and fallback.
- **Autonomous Tool-Calling Agent:** Structured lifecycle (`PENDING` -> `ANALYZING` -> `PLANNING` -> `WAITING_APPROVAL` -> `EXECUTING` -> `VERIFYING` -> `COMPLETED`) with bounded execution, loop detection, and mandatory verification before reporting success.
- **5-Level Security Policy & Bound Approvals:** Level 1 (Read-Only) through Level 5 (Critical, blocked by default). High-risk actions require explicit approval cryptographically bound to the exact server, tool, and arguments.
- **Server Management Suite:** SFTP file manager (with config backups & traversal protection), real-time telemetry (CPU, RAM, disk, network, processes, services), Docker/Compose management, Ubuntu APT/systemd/UFW management, persistent verified server memory, and append-only audit logs.

## Architecture

- **Frontend:** React + TypeScript + Vite + Tailwind CSS + shadcn/ui + `@xterm/xterm`
- **Backend:** Python + FastAPI + AsyncSSH + SQLAlchemy 2.0 (async) + Alembic
- **Data & Workers:** PostgreSQL + Redis + ARQ background worker
- **Deployment:** Docker Compose (`frontend`, `backend`, `worker`, `postgres`, `redis`, `reverse-proxy`)

## Quick Start (Docker Compose)

1. Copy environment template and generate strong secrets:
   ```bash
   cp .env.example .env
   ```
2. Update `JWT_SECRET_KEY`, `CREDENTIAL_MASTER_KEY`, and `POSTGRES_PASSWORD` in `.env`.
3. Launch the platform:
   ```bash
   docker compose up -d --build
   ```
4. Access the web interface at `http://localhost:8080`.

## Local Development

### Backend
```bash
cd backend
uv sync --dev
uv run uvicorn app.main:app --reload --port 8000
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

### Tests
```bash
# Backend tests
cd backend && uv run pytest

# Frontend tests
cd frontend && npm test
```

## Documentation
- [Software Requirements Specification](docs/software-requirements-specification.md)
- [Product Requirements Document](docs/product-requirements-document.md)
- [Architecture Design Document](docs/architecture-design-document.md)
- [Technical Design Document](docs/technical-design-document.md)
- [Project Backlog](docs/backlog.md)
- [Configuration Guide](docs/configuration-guide.md)
- [Deployment Guide](docs/deployment-guide.md)
- [Security Guide](docs/security-guide.md)
- [Testing Guide](docs/testing-guide.md)
- [User Guide](docs/user-guide.md)
