# Reproducible Browser E2E Verification (`tests/e2e/`)

`auth_workspaces_e2e.mjs` runs headless Chromium/Edge end-to-end checks against live FastAPI (`:8000`) and Next.js (`:3000`) servers covering:

- Public routes (`/`, `/about`, `/privacy`, `/terms`, `/help`, `/forgot-password`, `/reset-password`) & custom `404`
- Unauthenticated protected route redirects
- `/register`, duplicate email rejection, invalid `/login` rejection, valid login & `HttpOnly` cookie session (zero tokens in `localStorage`)
- Multi-workspace creation (`personal`, `minor`, `parent`, `business`), reload persistence, UI + cross-user `403` isolation, role-aware sidebar & HTTP `200` checks across every workspace sub-route
- Parent–Minor link invitation & acceptance (`approval_threshold_minor = 300000` paise / `₹3,000`), simulated account creation, `Cmd+K` search, Notification Center `Sheet`
- `/settings` profile & password update persistence, Light/Dark theme persistence, `375x812` mobile layout & drawer, logout JTI token revocation, and post-logout route blocking

## Running Locally (Zero Extra Project Dependencies)

Start both local servers:
```powershell
# Terminal 1 (Backend)
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# Terminal 2 (Frontend)
cd frontend
npm run dev -- -p 3000
```

Run the E2E suite pointing `E2E_PW_CORE` (or `NODE_PATH`) to an external directory with `playwright-core`:
```powershell
$env:E2E_PW_CORE = "C:\path\to\node_modules\playwright-core\index.js"
node .\tests\e2e\auth_workspaces_e2e.mjs
```

Optional environment overrides:
- `E2E_BASE_URL` (default `http://127.0.0.1:3000`)
- `E2E_API_URL` (default `http://127.0.0.1:8000`)
- `E2E_CHROME_PATH` (auto-detects Chrome/Edge on Windows/macOS/Linux)
- `E2E_HEADLESS` (`false` to inspect live browser window)
