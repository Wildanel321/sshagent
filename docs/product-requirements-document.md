# Product Requirements Document (PRD) — AI SSH AGENT

## 1. Vision
**"Manage Your Servers. Just Tell AI What to Do."**
AI SSH AGENT bridges traditional DevOps control planes and autonomous AI engineering. Operators get a fast, dark-first desktop-grade workspace where an AI agent plans, explains risks, requests explicit bound approval for impactful actions, executes via typed tools, verifies outcomes directly on the server, and remembers verified system state.

## 2. Target Users
- DevOps Engineers & SREs managing fleets of Ubuntu LTS servers.
- Full-stack developers running production Docker/Compose workloads on VPS hosts.
- Linux System Administrators requiring auditable, policy-governed automation.

## 3. Workspace & UX Architecture
- **Left Sidebar:** Logo, Dashboard, Servers, AI Agent, Terminal, File Manager, Docker, Monitoring, System Manager, AI Providers, Activity Logs, Settings (plus quick access to Agent Memory & Approval Queue).
- **Topbar:** Active workspace title, selected server switcher, live connection indicator, AI provider & model selector, notification/approval bell, user menu.
- **Main Content:** Context-specific workspace across all 15 functional pages with explicit loading, empty, error, offline, and success states.
- **Right Context Panel:** Live summary for the selected server — connection status, CPU/RAM/Disk/Network gauges, running services, active AI task, and execution state.

## 4. Non-Goals
- No simulated terminals, fake metrics, or mock dashboards in production.
- No unrestricted autonomous root shell execution.
- No mandatory permanent monitoring agents installed on managed Ubuntu hosts.
