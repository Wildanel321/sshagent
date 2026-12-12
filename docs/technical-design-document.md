# Technical Design Document (TDD) — AI SSH AGENT

## 1. Database Schema (16 Core Entities)
1. `users`: id (UUID), email (unique), full_name, password_hash, role, is_active, preferences (JSONB), created_at, updated_at.
2. `sessions`: id, user_id (FK), refresh_token_hash, user_agent, ip_address, expires_at, revoked_at, created_at.
3. `servers`: id, user_id (FK), name, hostname, port, username, auth_type (`key`|`password`), host_key_fingerprint, host_key_policy (`strict`|`tofu`), os_name, os_version, is_supported_os, status, last_seen_at, metadata (JSONB), created_at, updated_at.
4. `server_credentials`: id, server_id (FK unique), encrypted_secret (BYTEA/Text), nonce, key_version, passphrase_encrypted, created_at, updated_at.
5. `ai_providers`: id, user_id (FK), name, provider_type, base_url, api_key_encrypted, nonce, is_default, is_enabled, timeout_seconds, max_retries, health_status, last_checked_at, created_at, updated_at.
6. `ai_models`: id, provider_id (FK), model_id, display_name, context_window, supports_tools, supports_streaming, is_default, is_enabled.
7. `conversations`: id, user_id (FK), server_id (FK nullable), provider_id (FK nullable), model_id (nullable), title, created_at, updated_at.
8. `messages`: id, conversation_id (FK), role (`user`|`assistant`|`system`|`tool`), content, tool_calls (JSONB), token_usage (JSONB), created_at.
9. `agent_tasks`: id, user_id (FK), server_id (FK), conversation_id (FK nullable), goal, state, plan (JSONB), summary, error_message, tool_calls_count, max_tool_calls, started_at, completed_at, cancelled_at, created_at.
10. `agent_steps`: id, task_id (FK), step_index, title, tool_name, sanitized_args (JSONB), risk_level, status, output_summary, error_message, duration_ms, created_at, completed_at.
11. `approvals`: id, task_id (FK nullable), step_id (FK nullable), user_id (FK), server_id (FK), tool_name, canonical_args_json, action_hash, risk_level, reason, expected_impact, status (`pending`|`approved`|`rejected`|`expired`|`consumed`), expires_at, decided_by (FK nullable), decided_at, created_at.
12. `server_memory`: id, user_id (FK), server_id (FK), category, memory_key, value (JSONB), source, verified_at, is_stale, created_at, updated_at.
13. `server_snapshots`: id, server_id (FK), cpu_percent, ram_used_mb, ram_total_mb, swap_used_mb, swap_total_mb, disk_used_gb, disk_total_gb, net_rx_bytes, net_tx_bytes, load_1m, load_5m, load_15m, uptime_seconds, status, raw_summary (JSONB), collected_at.
14. `terminal_sessions`: id, user_id (FK), server_id (FK), cols, rows, status (`active`|`closed`|`error`), started_at, closed_at.
15. `file_operations`: id, user_id (FK), server_id (FK), operation, remote_path, target_path, bytes_transferred, backup_path, status, error_message, created_at.
16. `audit_logs`: id, user_id (FK nullable), server_id (FK nullable), operation, tool_name, sanitized_args (JSONB), risk_level, approval_id (FK nullable), status, duration_ms, error_details, ip_address, created_at.

## 2. API Surface (`/api/v1`)
- `/api/v1/health`
- `/api/v1/auth` (register, login, refresh, logout, me)
- `/api/v1/servers` (CRUD, connect, disconnect, test, host-key verify, discovery)
- `/api/v1/servers/{id}/metrics` (current, history, poll)
- `/api/v1/servers/{id}/system` (os, packages, install, services, processes, logs, network, ufw, cron, users)
- `/api/v1/servers/{id}/docker` (containers, start/stop/restart, logs, images, volumes, networks, compose)
- `/api/v1/servers/{id}/files` (list, stat, read, write, upload, download, mkdir, rename, move, copy, delete, chmod)
- `/api/v1/terminal` (sessions, close, WS `/api/v1/terminal/ws/{session_id}`)
- `/api/v1/agent/tasks`, `/api/v1/agent/conversations`, `/api/v1/agent/approvals`, WS `/api/v1/agent/ws/{task_id}`
- `/api/v1/providers` (CRUD, test, models, health)
- `/api/v1/memory` (CRUD, refresh, staleness)
- `/api/v1/audit` (query, export)

## 3. Verification Strategy (TDD)
Every phase begins with unit/integration tests covering happy paths, error paths, and security invariants (ownership, traversal, command injection, prompt injection, host-key pinning, bound approval integrity).
