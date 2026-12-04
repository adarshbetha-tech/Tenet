# Product requirements
## P0: demonstrable MVP
- Authentication and workspace switching with server-side access control.
- Personal: transaction CRUD/import, categories, monthly budgets, savings goals and dashboard.
- Family: parent/teen roles, allowance allocation, spending limits, approval/rejection with history; teens cannot bypass limits or approve their own requests.
- Business: sales, expenses, inventory expense records, receivables/payables and cash-flow projection.
- Intelligence: explainable categorization, duplicate candidates, unusual spending alerts and shortage forecast.
- Reliability: idempotent writes, atomic ledger updates, pending/failed/reversed states, retry/reconciliation and audit history.
## P1
Recurring transactions, notifications, CSV exports, richer inventory tracking, accessibility polish.
## Out of scope until approved
Live bank connections, real money transfers, investment advice, production regulatory compliance claims.
## Acceptance
Each P0 feature persists data, enforces workspace permissions, handles errors and has a reproducible demo/test. All forecasts show assumptions and uncertainty.
