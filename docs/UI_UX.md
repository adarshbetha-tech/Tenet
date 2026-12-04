# UI / UX Architecture & Design System (`docs/UI_UX.md`)

**Last Updated:** 2026-12-04 (Stabilized Nova Design System + 4-Workspace UX)

---

## 1. Stabilized Design System Foundation (`frontend/`)

- **Core Stack:** Next.js `14.2.35` (App Router), React `18.3.1`, TypeScript (`strict: true`), Tailwind CSS `3.4.14`, `geist` (`GeistSans` / `GeistMono`), Recharts, Lucide Icons, Motion (`14.14.0`).
- **Theme & Tokens (`globals.css`, `tailwind.config.ts`):**
  - **Nova OKLCH Palette** bridged for Tailwind v3 opacity modifiers (`color-mix(in oklch, var(...) calc(<alpha-value> * 100%), transparent)`), supporting Light & Dark modes via `ThemeToggle`.
  - **Semantic Fintech Palette:** Emerald `#059669` (`income`), Rose (`expense`), Slate (`#0F172A` / `#F8FAFC`), Indigo/Amber (`warning` / `upi`), strictly tabular monospace (`tabular-nums`) for INR figures via `formatINR` (`en-IN` Lakhs/Crores grouping) & `formatDate`.
- **Installed UI Primitives (`frontend/src/components/ui/`, Verified on `/design-system`):**
  - **All 14 shadcn Nova primitives installed:** `card`, `badge`, `table`, `dialog`, `alert-dialog`, `sonner`, `select`, `tabs`, `sheet`, `progress`, `command`, `skeleton`, `calendar`, `tooltip` (plus supporting `button`, `input`, `textarea`, `input-group`).
  - **Fintech domain components:** `KpiCard`, `BudgetBar`, `EmptyState`, `Sidebar`, `TopBar`.
  - **Aceternity UI extras (`unintegrated` selectively available for landing/hero flair):** `FloatingDock`, `FloatingDockDemo`, `TextHoverEffect`, `BackgroundCubesGrid` — use selectively on `/` or marketing panels without cluttering dense financial tables.

---

## 2. Four-Workspace Navigation & UX Architecture

`TopBar` (`frontend/src/components/layout/topbar.tsx`) currently exposes a local mock switcher (`Personal`, `Parent`, `Teen`, `Business`). In **`P0-1` (`T1.3`)**, this becomes a **server-backed Workspace Switcher** bound to `/api/v1/workspaces` (displaying `Personal Finance`, `Minor Finance`, `Parent Finance`, `Business Finance`), updating navigation items dynamically by workspace type while keeping persistent access to **Notification Bell Drawer (`Sheet`)**, **Global Command Palette (`Command` / `Cmd+K`)**, and **AI Financial Assistant Drawer (`Sheet`)**.

### Public, Error & Common Application Routes
- **Public & Entry:** `/`, `/login`, `/register`, `/forgot-password`, `/reset-password`, `/onboarding`, `/select-workspace`, `/about`, `/privacy`, `/terms`, `/help`, plus custom `not-found.tsx` (404) and `error.tsx`.
- **TopBar & Profile Controls:** Global search (`Cmd+K`), Notification bell drawer (`Sheet`) with unread count badge, Appearance (`Light`, `Dark`, `System`) & currency/language preferences, Workspace Switcher (`/select-workspace` + dropdown), and Profile dropdown (Profile management, Change Password, Security, Privacy, Help & Support, Logout).

### Dedicated Workspace Navigation Trees (Role-Aware)
1. **Personal Finance (`personal`):**
   `Dashboard` · `Accounts` · `Transactions` · `Expense Analysis` · `Budgets` · `Financial Goals` · `AI Insights` · `Recommendations` · `Unusual Spending` · `Subscriptions` · `Forecasts` · `AI Assistant`
2. **Minor Finance (`minor`):**
   `Dashboard` · `My Account` · `My Allowance` · `Transactions` · `Spending Limits` · `Savings Goals` · `Approval Requests` · `AI Insights` · `Recommendations` · `Financial Learning` · `Linked Parent` · `AI Assistant`
   *(Parent configuration/approval controls are hidden and blocked server-side.)*
3. **Parent Finance (`parent`):**
   `Dashboard` · `Accounts` · `Linked Minors` · `Manage Allowances` · `Minor Transactions` · `Spending Controls` · `Unusual Spending` · `Pending Approvals` · `Spending Analytics` · `Financial Goals` · `AI Insights` · `Recommendations` · `AI Assistant`
4. **Business Finance (`business`):**
   `Dashboard` · `Business Accounts` · `Transactions` · `Sales` · `Inventory` · `Invoices` · `Customers` · `Profit and Loss` · `Cash Flow` · `Business Goals` · `Unusual Expenses` · `AI Insights` · `Recommendations` · `AI Assistant`

### Primary Workspace Flow Modules (Existing Routes Evolving with Backend Integration)
1. **Personal Finance (`/dashboard`, `/transactions`, `/import`, `/categories`, `/budgets`, `/insights`):**
   - Net worth & multi-account summary, **Financial Health Score card (0–100)** with clickable explanation popover, category budgets (`BudgetBar` / `Progress`), savings goals, recurring subscriptions, and Recharts cash-flow forecast with confidence band + What-If slider.
   - Transactions ledger supports inline category review badge (**Needs Review** when confidence `< 0.70`), manual category correction, split transaction `Dialog`, anomaly reason `Tooltip`, and duplicate alerts.
2. **Minor Finance (`/minor`, evolving from `/family` teen view):**
   - Current digital allowance `Progress`, daily/monthly remaining spend limits, savings goals, **Simulated Spend & Approval Request** `Dialog` (shows live warning when `amount > ₹3,000` or merchant restricted), live request status timeline, and **Financial Education / Tips cards** (age-appropriate, non-intimidating). Parent-admin limit controls are completely absent/hidden (and server-blocked).
3. **Parent Finance (`/parent`, evolving from `/family` parent view):**
   - Linked Minors switcher (`Select` / `Tabs` supporting multiple minors cleanly), allowance & **₹3,000 configurable threshold** `Dialog`/`Sheet`, merchant blocklist tags, **Real-Time Approval Inbox** triggered via WebSocket + `sonner` toast notifications, `AlertDialog` / atomic Approve & Reject buttons with optional parent note, and linked-minor unusual spending feed.
4. **Business Finance (`/business`):**
   - Business KPIs (Revenue, COGS, Expenses, **Net Profit & Loss summary**, Low Stock count, Receivables/Payables), tabbed modules (`Tabs`): **Overview & P&L**, **Sales**, **Inventory (`Table` + stock adjustments)**, **Invoices & Udhar** (working "Create Invoice" `Dialog` + atomic "Mark Paid"), **Revenue/Profit Goals**, and **30/60/90-day Cash-Flow Forecast**.

---

## 3. UI Quality, States & Accessibility Checklist
- **States on every data view:** Loading (`Skeleton` matching card/table geometry), Empty (`EmptyState` with CTA), Error banner with retry action, Offline/WebSocket reconnecting badge, Pending/Failed transaction status badges with Retry (`AlertDialog` confirmation).
- **Accessibility & Data Integrity:** Keyboard navigation (`Cmd+K`, focus rings, `aria-label` on icon buttons, accessible chart summaries), high contrast in light & dark themes, **no decorative charts with fabricated values** once wired, and explicit `"Synthetic Demo Mode"` banner on seeded/demo workspaces.
