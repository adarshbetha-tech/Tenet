# FinSight v2.0 AI & Deterministic Financial Intelligence

FinSight strictly separates **deterministic financial math** (computed in Python/SQL using exact integer paise `amount_minor`) from **LLM-assisted orchestration and natural-language explanation** (Gemini API).

## 1. Financial Digital Twin (`/api/v1/simulation/*`)
- **Read-Only Sandbox Guarantee:** `preview`, `compare`, and `scenarios` never mutate `accounts.available_balance_minor`, `accounts.posted_balance_minor`, or `ledger_entries`.
- **Engines (`app/services/simulation/`):**
  - `projection_engine.py`: Deterministic daily baseline projection using EWMA burn, empirical daily credits, recurring commitments, and business AR/AP. Reports `insufficient_data` when `< 3` transactions across `< 3` distinct days exist.
  - `risk_analysis.py`: Evaluates projected negative balance, low reserve buffer (`< ₹5,000`), active budget breaches via `evaluate_workspace_budgets`, goal impacts, and parental policy impacts.
  - `scenario_engine.py`: Supports Personal, Minor, Parent, and Business scenarios (`one_time_purchase`, `monthly_savings_delta`, `income_change_pct`, `rent_change`, `cancel_subscription`, `medical_emergency`, `delay_purchase`, `minor_spend_now`, `minor_goal_reachability`, `allowance_runway`, `parent_allowance_change`, `family_budget_impact`, `minor_pattern_repeat`, `business_revenue_change`, `supplier_cost_increase`, `delayed_customer_payment`, `hire_employee`, `inventory_purchase`) with seeded Monte Carlo uncertainty bands.

## 2. Explainable Parental Intervention (`app/services/parent_minor_policy.py`)
- **Hard Rules First:** Configured `approval_threshold_minor` (default `₹3,000` / `300000` paise), daily/weekly/monthly limits, blocklists, and restricted categories always take precedence (`₹3,000` allowed, `₹3,001` held for approval).
- **Explainable Risk Signals (`assess_minor_spending_risk`):** Combines hard policy outcomes with `NEW_MERCHANT`, `REPEATED_MERCHANT_24H`, `HIGH_VELOCITY_24H`, `ODD_HOUR_ACTIVITY`, and `UNCERTAIN_MERCHANT_CLASSIFICATION` (`confidence < 0.70`), exposed via `GET /api/v1/workspaces/{ws_id}/parent/minors/{minor_ws_id}/risk-assessment` and embedded in approval notifications.

## 3. Receipt Intelligence & Split Expenses (`/api/v1/receipts/*`)
- **Validation (`validator.py`):** Magic-byte + MIME verification for JPEG, PNG, WebP, and PDF (up to 8 MB, Pillow decompression-bomb guard, `pdfplumber` <= 10 pages).
- **Extraction (`extractor.py`):** Uses Gemini multimodal when `ai_consent_granted=true` with untrusted-input prompt-injection isolation, and deterministic `pdfplumber`/regex fallback otherwise.
- **Zero Double-Counting Splits:** `TransactionCategoryAllocation` splits are respected by `compute_workspace_analytics` (`analytics_service.py`) and `evaluate_workspace_budgets` (`budget_service.py`) so category totals always equal `transaction.amount_minor`.

## 4. Explainable Financial Health Score (`/api/v1/insights/health-score`)
- **Workspace-Specific Models (`health_score_service.py`):**
  - **Personal & Parent:** 7-factor weighted model (savings rate, emergency runway, budget adherence, spending volatility, recurring burden, goal momentum, anomaly hygiene) with missing-data weight normalization and `data_coverage_pct`.
  - **Minor:** Savings habit, responsible spending discipline, goal progress, wallet runway.
  - **Business:** Operating cash margin, business cash runway, cash vs accrual (AR/AP) balance, bookkeeping hygiene.
- **Snapshots:** Persisted to `financial_health_snapshots` and queryable via `/api/v1/insights/health-score/history`.

## 5. Proactive Financial AI & Persistent Scheduler (`/api/v1/proactive/*`)
- **Deduplicated Insights (`insight_engine.py`):** Generates period-scoped `ProactiveInsight` records with `dismiss` and `resolve` lifecycle and `NotificationPreference` controls.
- **Lightweight Persistent Scheduler (`scheduler.py`):** Single-instance lock (`BackgroundJobState.locked_until`), `max_retries=3`, and execution timing without requiring Redis/Celery.

## 6. Authorized AI Tool Registry (`app/services/ai/tool_registry.py`)
- **51 Read-Only Tools across 10 Specialized Agents:** Every tool executes through `execute_authorized_tool` with strict workspace-type RBAC enforcement.
