# Centralized AI Intelligence Engine (`docs/AI_ENGINE.md`)

**Last Updated:** 2026-12-04 (Finalized AI Architecture & Technology Selection)

---

## 1. Design Principles & Strict Safety Guardrails

1. **Deterministic Math vs. Generative AI Separation (Mandatory):**
   - Every monetary calculation (balances, budget utilization %, category sums, P&L profit, COGS, Financial Health Score, cash runway, Z-score/IQR thresholds, minor spending limit checks) MUST execute deterministically in Python/SQL using exact minor units (`BigInteger` paise) or `Decimal`.
   - **Never** allow Gemini or any LLM to compute, modify, or invent account balances, transaction amounts, or statistics.
2. **Explainable AI First:** Every classification, anomaly alert, recommendation, and forecast includes structured metadata (`source`, `confidence`, `reason`, `baseline_metrics`, `assumptions`).
3. **Uncertainty & Manual Corrections (Item-Ambiguity Rule):**
   - Banking/UPI merchant strings (e.g., `"AMAZON PAY"`, `"RELIANCE SMART"`, `"DMART"`) identify the **merchant**, NOT individual purchased items.
   - Predictions with `confidence < 0.70` or broad multi-category merchants are flagged `needs_review = true`. Users can override categories or split a single receipt across multiple categories; user corrections create persistent `MerchantRule` entries / labeled examples for subsequent categorization.
4. **PII Redaction & Offline Resilience:** All deterministic ML/rule pipelines run locally with **zero external API dependency** (`GEMINI_API_KEY` empty). Optional Gemini API calls receive anonymized/aggregated facts only—never raw bank account numbers, phone numbers, or passwords.

---

## 2. Technology Evaluation & Implementation Justification

| Capability | Selected Technique / Stack | Current Baseline Status | Implementation Justification & Target Behavior |
|---|---|---|---|
| **ML Framework** | **Scikit-learn** (`>=1.5.2`, installed) | Installed & active in `classifier.py` | Lightweight, CPU-fast, deterministic, offline-capable inside FastAPI without GPU or heavy serving containers; works seamlessly on SQLite/Postgres prototypes. |
| **Transaction Categorization** | **4-Tier Pipeline:** (1) User `MerchantRule` -> (2) `BUILTIN_INDIAN_RULES` keywords -> (3) **TF-IDF + Logistic Regression** (`TfidfVectorizer(ngram_range=(1,2))` + `LogisticRegression`) -> (4) Optional Gemini fallback | Tiers 1–3 exist in `classifier.py` (passes `test_categorization.py`), **unwired from `ingest.py`** | Sub-millisecond explainable classification tuned for Indian UPI VPAs (`@icici`, `@okhdfcbank`), Indian brands (`Swiggy`, `Zepto`, `BESCOM`), and user corrections. Retrains incrementally on user-corrected workspace rows when sample count suffices. Flags `confidence < 0.70` as `needs_review`. |
| **Statistical Anomaly Detection** | **Per-Category IQR (`1.5x`) + Z-Score (`> 2.0`)** + **Odd-Hour Check (1–5 AM)** + **Duplicate Time-Window Matcher (24h)** | Exists in `anomaly/detector.py` (passes `test_anomaly.py`), **unwired from `ingest.py`** | Transparent, mathematically verifiable thresholds (`"Flagged: 3.4x median ₹450 spend in Food & Dining"`); enforces minimum sample size (`>= 4` historical txns) to curb sparse-history noise. |
| **Multi-Feature Anomaly Detection** | **Scikit-learn `IsolationForest`** | Planned (`T6.x`) alongside statistical checks | Complements univariate Z-score/IQR by scoring joint feature vectors (`amount_minor`, `hour_of_day`, `day_of_week`, `days_since_last_merchant_txn`, `category_frequency`) once a workspace has `>= 25` transactions, surfacing multi-dimensional unusual business/minor spend with feature contribution explanations. |
| **Hybrid Recommendation Engine** | **Deterministic Rule Engine + Dynamic Threshold Triggers** (Workspace-aware) | Mock static arrays in `dashboard.py` & `insights.py` | Evaluates workspace-specific rules (e.g., Personal: savings rate `< 20%`, subscription creep; Minor: approaching weekly/monthly limit, goal milestone tip; Parent: minor repeated high-value requests near ₹3,000; Business: low stock + high overdue receivables). Produces reproducible action cards without hallucination. |
| **Time-Series Forecasting** | **Deterministic Rolling Discretionary Burn + Scheduled Recurring / Invoice Cashflows + 90% CI Spread** | Exists in `forecasting/engine.py` (passes `test_forecast.py`), **hardcoded `2080.0` burn in `insights.py`** | Superior to black-box deep learning or ARIMA on short 30–180 day hackathon histories: explicitly models known future rent/EMIs/allowances/invoices, computes empirical mean/std burn from persisted non-deleted transactions, shows `1.645 * std * sqrt(d)` uncertainty bands, What-If sliders, and surfaces low-data warnings (`< 14` active days). |
| **Conversational Assistant & Narrative Explainability** | **Gemini API + Pydantic Structured Output Validation** (`ENABLE_LLM_CATEGORIZATION`, `GEMINI_API_KEY` already in `.env.example`) | Planned (`T6.x` / `P1`; SDK not yet in `requirements.txt`) | Generates clear human-readable explanations, age-appropriate Minor financial education tips, and answers natural-language questions grounded exclusively in a server-assembled context payload. Output parsed into strict Pydantic models (`AssistantResponse(answer, cited_metrics, disclaimers, suggested_actions)`). Falls back to deterministic template responses if `GEMINI_API_KEY` is missing or invalid. |
| **Real-Time Notifications** | **FastAPI WebSockets (`/ws/notifications`) + Persistent `notifications` Table** | Mock REST stub in `notifications.py` | Delivers instant Parent approval alerts, anomaly warnings, and budget triggers directly inside the app with zero email/SMS infrastructure dependencies. |

---

## 3. Centralized Engine Workspace Specialization

All 4 workspaces invoke the **same centralized AI services** parametrized by `workspace_type`:
- **Personal:** Category analysis, Financial Health Score (`0–100` from savings rate + budget adherence + emergency runway + EMI ratio), recurring bills, shortage alerts.
- **Minor:** Allowance pacing ("At current ₹180/day spend, allowance finishes 5 days early"), savings goal encouragement, gentle age-appropriate education nudges (zero harsh jargon).
- **Parent:** Cross-minor anomaly summaries, rule/threshold breach alerts (e.g., requests exceeding configurable **₹3,000** cap), allowance adjustment recommendations across linked minors.
- **Business:** Unusual vendor expenditure spikes, P&L margin trends, overdue Udhar risk highlights, low-inventory restock recommendations, 30/60/90-day cash crunch warnings.

---

## 4. Verification & Edge-Case Policy
- Test empty workspaces (`0` transactions), sparse histories (`< 4` category rows, `< 14` days history), low-confidence categorization (`needs_review=True`), merchant-ambiguity multi-category splits, duplicate false positives, and offline/failed Gemini API fallbacks.
