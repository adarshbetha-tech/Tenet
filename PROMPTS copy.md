# Antigravity prompts
## 1. Read-only audit
Inspect the entire existing repository, including manifests, routes, schema, migrations, UI, API, auth, tests and git status. Do not edit application code or install dependencies. Run safe existing checks where available. Compare against docs/REQUIREMENTS.md. Classify each feature as missing, UI-only, partial, implemented-unverified, verified or blocked. Cite file paths and test evidence; distinguish mocks from persistence. Report broken flows, security risks, technical debt and exact blockers. Update PROJECT_STATUS.md and propose prioritized TASKS.md; ask before modifying app code.
## 2. Plan
Read AGENTS.md and audit. Reconcile proposed architecture with actual stack. Produce dependency-ordered P0 tasks with acceptance tests, file impact, risks and estimated effort. Preserve existing functionality. Wait for approval before destructive changes.
## 3. Implement
Select the highest-priority approved unblocked task. Implement one vertical slice across UI, API and database as needed. Use existing conventions. Run targeted tests and build; report evidence and failures. Update status, tasks and changelog. Stop before starting unrelated work.
## 4. UI upgrade
Audit current screens. Establish reusable tokens, navigation and accessible components. Preserve existing routes and functionality. Use shadcn/Tailwind where compatible, Recharts for real computed data, subtle motion. Implement responsive layouts and loading/empty/error states. Verify each affected flow.
## 5. Intelligence and reliability
Implement deterministic categorization, duplicate flags, explainable anomalies and cash forecast using persisted data. Test low-data and AI failure cases. Implement atomic idempotent financial writes and simulate failure/retry/concurrent approvals. No real payments or automatic deletion.
## 6. Final verification
Run all available checks and P0 end-to-end journeys. Verify cross-workspace authorization, money arithmetic, duplicate retries and demo deployment. Report exact commands, pass/fail counts and remaining gaps. Update docs; do not claim untested features work.
## 7. Resume session
Read AGENTS.md, PROJECT_STATUS.md, TASKS.md, CHANGELOG.md and git diff. Summarize current state, blockers and next approved task. Continue only that task and update documentation after verification.
