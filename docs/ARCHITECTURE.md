# Architecture (Actual Baseline + Target Modular Monolith)

## 1. Current Repository Layout (Verified 2026-12-04)

```text
Fintech-2.0/
├── AGENTS.md                         # Agent behavioral & engineering rules
├── README.md                         # Project overview & verified local setup guide
├── docker-compose.yml                # Postgres 16, Redis 7, backend, frontend (celery_worker isolated via profile)
├── .env.example                      # Reference environment variables
├── samples/                          # Synthetic CSV bank statements (hdfc, icici, sbi)
├── docs/                             # Audit status, backlog, specs, decisions, changelog
├── backend/
│   ├── Dockerfile
│   ├── pytest.ini
│   ├── requirements.txt
│   ├── .venv/                        # Local Python 3.13.7 venv (gitignored)
│   ├── .env                          # Local SQLite + JWT env (gitignored)
│   ├── app/
│   │   ├── main.py                   # FastAPI app, CORS, lifespan init_db + seed_default_data, 13 v1 routers
│   │   ├── core/
│   │   │   ├── config.py             # Pydantic BaseSettings (SQLite fallback, JWT/Redis settings)
│   │   │   └── security.py           # Argon2 password hashing, JWT access/refresh helpers
│   │   ├── db/
│   │   │   ├── session.py            # Async SQLAlchemy engine & AsyncSessionLocal
│   │   │   └── init_db.py            # Base.metadata.create_all + 15 default categories + demo@upismart.in
│   │   ├── models/
│   │   │   └── entities.py           # 15 ORM models (User, Account, Category, RawIngest, Transaction, MerchantRule,
│   │   │                             # Budget, Goal, RecurringItem, Family, FamilyMember, ApprovalRequest,
│   │   │                             # BusinessParty, BusinessInvoice, AuditLog)
│   │   ├── api/
│   │   │   ├── deps.py               # OAuth2PasswordBearer + get_current_user
│   │   │   └── v1/                   # auth, ingest, transactions, dashboard, categories, budgets,
│   │   │                             # insights, family, business, security, notifications, settings, demo
│   │   └── services/
│   │       ├── parsers/              # base.py (UPI RRN/VPA, dedupe hash) + bank_parsers.py (SBI/HDFC/ICICI/Axis/IB/Generic)
│   │       ├── categorization/       # classifier.py (Layer 1 Rules -> Layer 2 Keywords -> Layer 3 TF-IDF+LR)
│   │       ├── anomaly/              # detector.py (IQR/Z-score outliers, odd-hour, fuzzy duplicates - currently unwired)
│   │       ├── forecasting/          # engine.py (30-day cash-flow CI bands + What-If)
│   │       ├── recurring/            # detector.py (monthly/quarterly/annual periodicity clustering)
│   │       └── integrations/         # account_aggregator.py (sandbox mock) + webhooks.py (Razorpay payload parser)
│   └── tests/                        # 6 pytest files (23 unit tests)
└── frontend/
    ├── Dockerfile                    # Standalone Next.js runner
    ├── next.config.mjs               # reactStrictMode: true, output: "standalone"
    ├── package.json / package-lock.json
    ├── tsconfig.json                 # strict: true, @/* -> ./src/*
    ├── .eslintrc.json                # next/core-web-vitals
    ├── .env.local                    # NEXT_PUBLIC_API_URL (gitignored)
    └── src/
        ├── lib/utils.ts              # cn, formatINR (en-IN), formatDate
        ├── components/
        │   ├── layout/               # sidebar.tsx, topbar.tsx
        │   └── ui/                   # badge, budget-bar, button, card, empty-state, input, kpi-card, theme-toggle
        └── app/
            ├── page.tsx              # Public landing page (/)
            ├── design-system/        # Token & component showcase (/design-system)
            ├── (onboarding)/onboarding/ # 3-step onboarding wizard (/onboarding)
            └── (dashboard)/          # layout.tsx + dashboard, transactions, import, categories, budgets,
                                      # insights, family, business, security, settings
```

## 2. Current vs. Target Architecture Gaps

- **Current State:** Modular FastAPI monolith with SQLite/Postgres persistence for personal core tables (`User`, `Account`, `Category`, `RawIngest`, `Transaction`, `MerchantRule`, `Budget`, `Goal`, `AuditLog`). However, `family.py` and `business.py` return hardcoded mocks instead of querying their ORM models, `frontend` pages use static local state without an authenticated API client, and `categorizer`/`anomaly_detector` are not yet wired into `ingest.py`.
- **Target State (Proposed for Next Phase, Pending Approval):**
  `UI (Next.js) -> Authenticated API Client -> FastAPI Routers -> Server-Side Workspace & Role Guards -> Domain Services (Ledger, Budgets/Goals, Family Approvals, Business Records, Deterministic Intelligence, Reconciliation) -> PostgreSQL/SQLite (Alembic-managed, integer minor units)`.
  - Enforce workspace isolation (`workspace_id` + membership checks) on all domain queries.
  - Use database transactions for atomic ledger postings, reversals, and approval settlements; use an outbox/async worker only when needed.
  - Keep AI optional and isolated; deterministic categorization, anomaly math, and forecasts must operate with no external API key.
