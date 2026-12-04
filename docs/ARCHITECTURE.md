# System Architecture (`docs/ARCHITECTURE.md`)

**Last Updated:** 2026-12-04 (Finalized 4-Workspace & Centralized AI Architecture)

---

## 1. Existing Repository Baseline (Verified 2026-12-04)

```text
Fintech-2.0/
├── AGENTS.md / PROMPTS.md / README.md
├── docker-compose.yml                # Postgres 16, Redis 7, backend, frontend (celery_worker under profile)
├── .env.example                      # Reference config (SQLite/Postgres, JWT, optional GEMINI_API_KEY)
├── samples/                          # Synthetic CSV statements (hdfc, icici, sbi)
├── docs/                             # Complete planning, security, AI, DB & task docs
├── backend/
│   ├── requirements.txt              # FastAPI, SQLAlchemy 2 Async, Alembic, Scikit-learn, Pandas, PyOTP, Pytest
│   ├── .venv/                        # Local Python 3.13.7 virtualenv
│   └── app/
│       ├── main.py                   # FastAPI lifespan (init_db + seed_default_data) + 13 v1 routers
│       ├── core/{config,security}.py # Settings, Argon2 hashing, JWT tokens
│       ├── db/{session,init_db}.py   # AsyncSessionLocal + table bootstrap
│       ├── models/entities.py        # 15 Round 0 ORM models (Float money; no Workspace/Minor/Sales/Notif tables yet)
│       ├── api/deps.py               # OAuth2PasswordBearer + get_current_user (no workspace RBAC yet)
│       ├── api/v1/*.py               # auth, ingest, transactions, dashboard, categories, budgets, insights,
│       │                             # family (mock), business (mock), security (partial mock), notifications (mock),
│       │                             # settings, demo
│       └── services/                 # parsers/, categorization/, anomaly/ (unwired), forecasting/, recurring/, integrations/
└── frontend/
    ├── package.json                  # Next.js 14.2.35, React 18.3.1, Tailwind 3.4.14, geist, @base-ui/react, cmdk, sonner
    └── src/
        ├── lib/utils.ts              # cn, formatINR, formatDate
        ├── components/layout/        # sidebar.tsx, topbar.tsx (local 4-mode switcher: Personal/Parent/Teen/Business)
        ├── components/ui/            # 14 shadcn Nova primitives + custom KpiCard, BudgetBar, EmptyState, BrandLogo, SafeCubesBackground
        └── app/                      # /, /design-system, /onboarding, and 10 (dashboard)/* mock-driven pages
```

---

## 2. Target 4-Workspace Modular Monolith Architecture

```mermaid
flowchart LR
  UI["Next.js 14 App Router\n(4 Workspace Views + Nova UI)"] -->|"JWT + Workspace ID + WS"| API["FastAPI v1 + WebSocket Gateway"]
  API --> AuthZ["Server-Side RBAC &\nParent-Minor Link Guard"]
  AuthZ --> Ledger["Ledger & Idempotency Engine\n(Minor Units + Atomic Commits)"]
  AuthZ --> Domain["Domain Modules\nPersonal | Minor | Parent | Business"]
  Domain --> Ledger
  Domain --> AI["Centralized AI Engine\nRules + ML + Anomaly + Forecast + Gemini"]
  Domain --> Notif["Notification & Outbox Service\nDB Persist + WS Room Push"]
  Ledger --> DB[("SQLite (Dev) / PostgreSQL (Prod)\nAlembic-Managed")]
  AI --> DB
  Notif --> DB
  Notif -->|"Real-time Push"| UI
```

### Key Architectural Boundaries
1. **Four Isolated Workspaces (`personal`, `minor`, `parent`, `business`):**
   - Every financial entity carries `workspace_id`. Users switch active workspace in `TopBar`, backed by `/api/v1/workspaces` membership records.
   - Workspace-specific dashboards & permissions prevent Business metrics from leaking into Personal analytics or Minor limits from being modified by Minor users.
2. **Shared Parent–Minor Relationship Layer (`parent_minor_links`):**
   - A `Parent` workspace does **not** merge into a `Minor` workspace; instead, explicit active records in `parent_minor_links` grant a Parent user scoped authority to:
     - Read linked Minor balances, transactions, goals, and anomaly flags.
     - Configure `allowance_amount_minor`, `spending_limit_minor`, `approval_threshold_minor` (default `300000` paise = **₹3,000**), and `merchant_blocklist`.
     - Approve or reject Minor `approval_requests`.
   - Unlinked Parents or sibling Minors receive HTTP `403`/`404`.
3. **Centralized AI Engine (`backend/app/services/ai/`):**
   - Shared across all 4 workspaces with workspace-type-specific prompt templates, rules, and baselines:
     - **Deterministic tier (always available offline):** Merchant Rules -> Indian Keywords -> TF-IDF + Logistic Regression (`classifier.py`), Z-score/IQR + Isolation Forest (`detector.py`), Recurring Periodicity (`recurring/detector.py`), Cash-Flow Forecasting (`forecasting/engine.py`), Financial Health Scoring & Hybrid Rule Recommendations.
     - **Optional LLM tier (Gemini API + Pydantic):** Receives **only** sanitized, pre-computed summaries/aggregates for authorized data to generate grounded explanations and conversational assistant responses—never raw secrets, full bank numbers, or authoritative balance math.
4. **Real-Time In-App Notification Architecture:**
   - **No email/SMS dependency required.** Every high-signal event (Minor approval request, Parent approval/rejection decision, unusual spend alert, budget 80%/100% breach, invoice overdue, projected cash shortage) writes a persistent row to `notifications` inside the DB transaction and publishes via FastAPI WebSocket `ConnectionManager` (`/api/v1/ws/notifications`) keyed by `(user_id, workspace_id)`.

---

## 3. Parent–Minor Transaction Approval Workflow (Simulated Payment)

```mermaid
sequenceDiagram
  autonumber
  participant M as Minor Workspace UI
  participant API as FastAPI Approval & Ledger Service
  participant DB as SQLite / Postgres
  participant WS as Notification Service + WebSocket
  participant P as Parent Workspace UI

  M->>API: POST /workspaces/{minor_ws}/simulated-payments (Idempotency-Key)
  API->>DB: Verify Minor membership & fetch active ParentMinorLink
  alt Merchant on blocklist OR amount_minor > approval_threshold_minor (default ₹3,000)
    API->>DB: Create Transaction (status='pending_approval') + ApprovalRequest (status='pending') + AuditLog
    API->>DB: Insert persistent Notification for Parent user
    API->>WS: Push real-time approval_request event to Parent room
    WS-->>P: Instant in-app alert + Toast + Approval Inbox update
    API-->>M: HTTP 202 Accepted (pending parent approval)
  else Within limits & non-blocked
    API->>DB: Atomic Ledger debit (available & posted minor units) + status='succeeded'
    API-->>M: HTTP 201 Created
  end

  P->>API: POST /workspaces/{parent_ws}/approvals/{req_id}/decision (approve | reject, Idempotency-Key)
  API->>DB: Verify Parent links to Minor + Lock pending ApprovalRequest (row lock / atomic update)
  alt Approved & sufficient balance/limit
    API->>DB: Mark request 'approved', post LedgerEntry, set Transaction='succeeded', insert Notification for Minor + AuditLog
    API->>WS: Push approval_decision ('approved') to Minor room
    WS-->>M: Live notification + updated balance/status
  else Rejected
    API->>DB: Mark request 'rejected', transition Transaction -> 'failed'/'cancelled', release hold, notify Minor
    API->>WS: Push approval_decision ('rejected') to Minor room
  end
```

---

## 4. Target Backend Services Layout (Planned Additions)

| Planned Component | Purpose | Target Phase |
|---|---|---|
| `backend/alembic/` | Schema migration history & reproducible upgrades/downgrades | `P0-1` (`T1.1`) |
| `app/api/deps.py` workspace guards | `require_workspace_member`, `require_workspace_role`, `require_linked_parent` | `P0-1` (`T1.2`) |
| `app/services/ledger/` | Minor-unit postings, double-entry/balance updates, reversals, idempotency | `P0-2` (`T2.1`) |
| `app/services/notifications/` | DB persistence + FastAPI WebSocket `ConnectionManager` | `P0-4` (`T4.1`) |
| `app/services/ai/` | Health score, Isolation Forest outlier check, hybrid recommendations, Gemini Pydantic adapter | `P0-6` / `P1` |
