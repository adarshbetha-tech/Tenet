export type WorkspaceType = "personal" | "minor" | "parent" | "business";

export type AccountOwnershipType = "personal" | "family" | "joint";
export type BankAccountType =
  | "savings"
  | "current"
  | "salary"
  | "joint"
  | "fixed_deposit"
  | "recurring_deposit"
  | "credit_card"
  | "wallet"
  | "cash";
export type DataScopeFilter = "all" | "real" | "demo";

export interface AuthUser {
  id: string;
  email: string;
  full_name: string;
  role: string;
  phone_number?: string | null;
  is_totp_enabled?: boolean;
  onboarding_completed_at?: string | null;
  onboarding_status?: "in_progress" | "completed" | string;
  onboarding_step?: number;
  onboarding_metadata?: Record<string, unknown>;
}

export interface WorkspaceSummary {
  id: string;
  name: string;
  workspace_type: WorkspaceType;
  role: string;
  currency: string;
  owner_user_id?: string;
  onboarding_completed?: boolean;
  profile_metadata?: Record<string, unknown>;
}

export interface WorkspaceAccount {
  id: string;
  workspace_id: string;
  account_name: string;
  bank_name: string;
  account_number_mask: string;
  account_type: BankAccountType | string;
  ownership_type?: AccountOwnershipType;
  available_balance_minor: number;
  posted_balance_minor: number;
  balance: number;
  available_balance?: number;
  currency: string;
  is_simulated?: boolean;
  is_demo?: boolean;
  integration_provider?: string | null;
  external_account_ref?: string | null;
  is_active?: boolean;
  nickname?: string | null;
  account_holder_name?: string | null;
  ifsc_code?: string | null;
  connection_source?: string;
  connection_status?: string;
  provider_account_ref?: string | null;
  last_synced_at?: string | null;
}

export interface SessionPayload {
  authenticated: boolean;
  user: AuthUser;
  workspaces: WorkspaceSummary[];
  accounts: WorkspaceAccount[];
  needsOnboarding?: boolean;
  hasDemoAccounts?: boolean;
  hasRealAccounts?: boolean;
  activeWorkspaceId: string | null;
}

import { CSRF_COOKIE } from "@/lib/cookie-names";

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

function readCsrfCookie(): string | null {
  if (typeof document === "undefined") return null;
  const prefix = `${CSRF_COOKIE}=`;
  const parts = document.cookie.split(";");
  for (const part of parts) {
    const trimmed = part.trim();
    if (trimmed.startsWith(prefix)) {
      return decodeURIComponent(trimmed.slice(prefix.length));
    }
  }
  return null;
}

async function ensureCsrfToken(): Promise<string | null> {
  const existing = readCsrfCookie();
  if (existing) return existing;
  await fetch("/api/auth/csrf", { method: "GET", credentials: "same-origin" });
  return readCsrfCookie();
}

export async function apiRequest<T>(
  url: string,
  options: RequestInit & { workspaceId?: string | null } = {}
): Promise<T> {
  const method = (options.method || "GET").toUpperCase();
  const headers = new Headers(options.headers || {});

  if (options.workspaceId) {
    headers.set("X-Workspace-Id", options.workspaceId);
  }

  if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  if (method !== "GET" && method !== "HEAD") {
    const csrf = await ensureCsrfToken();
    if (csrf) {
      headers.set("X-CSRF-Token", csrf);
    }
  }

  const res = await fetch(url, {
    ...options,
    method,
    headers,
    credentials: "same-origin",
    cache: "no-store",
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const payload = await res.json();
      if (typeof payload?.detail === "string") {
        detail = payload.detail;
      } else if (payload?.detail && typeof payload.detail === "object") {
        detail = String(payload.detail.message || payload.detail.code || detail);
      } else if (typeof payload?.message === "string") {
        detail = payload.message;
      }
    } catch {
      // Ignore non-JSON error body
    }
    throw new ApiError(res.status, detail);
  }

  if (res.status === 204) {
    return undefined as T;
  }

  return (await res.json()) as T;
}

export const authApi = {
  getSession: () => apiRequest<SessionPayload>("/api/auth/session"),
  login: (payload: { email: string; password: string }) =>
    apiRequest<{
      user: AuthUser;
      workspaces: WorkspaceSummary[];
      accounts?: WorkspaceAccount[];
      needsOnboarding?: boolean;
      hasDemoAccounts?: boolean;
      hasRealAccounts?: boolean;
      activeWorkspaceId: string | null;
    }>("/api/auth/login", { method: "POST", body: JSON.stringify(payload) }),
  register: (payload: { full_name: string; email: string; password: string; phone_number?: string }) =>
    apiRequest<{
      user: AuthUser;
      workspaces: WorkspaceSummary[];
      accounts?: WorkspaceAccount[];
      needsOnboarding?: boolean;
      isNewUser?: boolean;
      activeWorkspaceId: string | null;
    }>("/api/auth/register", { method: "POST", body: JSON.stringify(payload) }),
  requestOtp: (payload: { phone_number: string; purpose: "login" | "register"; email?: string }) =>
    apiRequest<{
      challenge_id: string;
      challenge_token: string;
      masked_phone: string;
      expires_in: number;
      expires_in_seconds: number;
      resend_available_in_seconds: number;
      purpose: "login" | "register";
      message?: string;
    }>("/api/auth/otp/request", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  resendOtp: (payload: {
    challenge_id: string;
    challenge_token?: string;
    phone_number: string;
    purpose: "login" | "register" | "unified";
  }) =>
    apiRequest<{
      challenge_id: string;
      challenge_token: string;
      masked_phone: string;
      expires_in: number;
      expires_in_seconds: number;
      resend_available_in_seconds: number;
      purpose: "login" | "register" | "unified";
      message?: string;
    }>("/api/auth/otp/resend", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  requestUnifiedOtp: (payload: { phone_number: string; full_name?: string }) =>
    apiRequest<{
      challenge_id: string;
      challenge_token: string;
      masked_phone: string;
      expires_in: number;
      expires_in_seconds: number;
      resend_available_in_seconds: number;
      purpose: "unified";
      message?: string;
    }>("/api/auth/otp/unified/request", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  verifyUnifiedOtp: (payload: {
    phone_number: string;
    challenge_id?: string;
    challenge_token: string;
    otp_code: string;
    full_name?: string;
    totp_code?: string;
  }) =>
    apiRequest<{
      user: AuthUser;
      workspaces: WorkspaceSummary[];
      activeWorkspaceId: string | null;
      is_new_user: boolean;
      onboarding?: { status: string; step: number; metadata?: Record<string, unknown> } | null;
    }>("/api/auth/otp/unified/verify", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getOnboarding: () =>
    apiRequest<{
      onboarding_status: string;
      onboarding_step: number;
      onboarding_metadata: Record<string, unknown>;
      user: AuthUser;
      workspaces: WorkspaceSummary[];
    }>("/api/proxy/auth/onboarding"),
  updateOnboarding: (payload: {
    onboarding_status?: "in_progress" | "completed";
    onboarding_step?: number;
    onboarding_metadata?: Record<string, unknown>;
    full_name?: string;
    email?: string;
  }) =>
    apiRequest<{
      onboarding_status: string;
      onboarding_step: number;
      onboarding_metadata: Record<string, unknown>;
      user: AuthUser;
      workspaces: WorkspaceSummary[];
    }>("/api/proxy/auth/onboarding", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  verifyOtpLogin: (payload: {
    phone_number: string;
    challenge_id?: string;
    challenge_token: string;
    otp_code: string;
    totp_code?: string;
  }) =>
    apiRequest<{
      user: AuthUser;
      workspaces: WorkspaceSummary[];
      accounts?: WorkspaceAccount[];
      needsOnboarding?: boolean;
      hasDemoAccounts?: boolean;
      hasRealAccounts?: boolean;
      activeWorkspaceId: string | null;
      is_new_user?: boolean;
      onboarding?: { status: string; step: number; metadata?: Record<string, unknown> } | null;
    }>("/api/auth/otp/verify-login", { method: "POST", body: JSON.stringify(payload) }),
  verifyOtpRegister: (payload: {
    full_name: string;
    phone_number: string;
    challenge_id?: string;
    challenge_token: string;
    otp_code: string;
    email?: string;
  }) =>
    apiRequest<{
      user: AuthUser;
      workspaces: WorkspaceSummary[];
      accounts?: WorkspaceAccount[];
      needsOnboarding?: boolean;
      isNewUser?: boolean;
      activeWorkspaceId: string | null;
    }>("/api/auth/otp/verify-register", { method: "POST", body: JSON.stringify(payload) }),
  completeOnboarding: () =>
    apiRequest<{ success: boolean; onboarding_completed_at: string }>("/api/proxy/auth/complete-onboarding", {
      method: "POST",
    }),
  logout: () => apiRequest<{ success: boolean }>("/api/auth/logout", { method: "POST" }),
  setActiveWorkspace: (workspace_id: string) =>
    apiRequest<{ workspace: WorkspaceSummary; activeWorkspaceId: string }>(
      "/api/auth/active-workspace",
      { method: "POST", body: JSON.stringify({ workspace_id }) }
    ),
  changePassword: (payload: { current_password: string; new_password: string }) =>
    apiRequest<{ success: boolean; message: string }>("/api/proxy/auth/change-password", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};

export const workspaceApi = {
  list: () => apiRequest<WorkspaceSummary[]>("/api/proxy/workspaces"),
  create: (payload: {
    name: string;
    workspace_type: WorkspaceType;
    currency?: string;
    profile_metadata?: Record<string, unknown>;
    onboarding_completed?: boolean;
    skip_default_account?: boolean;
  }) =>
    apiRequest<WorkspaceSummary>("/api/proxy/workspaces", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getBanksCatalog: () =>
    apiRequest<{
      banks: Array<{ id: string; name: string; short_name: string; ifsc_prefix: string; aa_fip_id: string }>;
      account_types_by_workspace: Record<
        string,
        Array<{ value: string; label: string; backend_enum: string }>
      >;
    }>("/api/proxy/workspaces/banks/catalog"),
  onboardProfile: (payload: {
    workspace_type: WorkspaceType;
    name: string;
    full_name?: string;
    email?: string;
    business_category?: string;
    gstin?: string;
    guardian_or_minor_note?: string;
    workspace_id?: string;
    skip_default_account?: boolean;
  }) =>
    apiRequest<{ workspace: WorkspaceSummary; onboarding_status: string; onboarding_step: number }>(
      "/api/proxy/workspaces/onboard-profile",
      { method: "POST", body: JSON.stringify(payload) }
    ),
  getAccounts: (
    wsId: string,
    opts?: { ownershipType?: AccountOwnershipType | "all"; dataScope?: DataScopeFilter }
  ) => {
    const qs = new URLSearchParams();
    if (opts?.ownershipType && opts.ownershipType !== "all") qs.set("ownership_type", opts.ownershipType);
    if (opts?.dataScope && opts.dataScope !== "all") qs.set("data_scope", opts.dataScope);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiRequest<WorkspaceAccount[]>(`/api/proxy/workspaces/${encodeURIComponent(wsId)}/accounts${suffix}`, {
      workspaceId: wsId,
    });
  },
  createAccount: (
    wsId: string,
    payload: {
      account_name: string;
      bank_name: string;
      account_number_mask: string;
      account_type?: string;
      ownership_type?: AccountOwnershipType;
      initial_balance_minor?: number;
      is_demo?: boolean;
      integration_provider?: string;
      external_account_ref?: string;
      nickname?: string;
      account_holder_name?: string;
      ifsc_code?: string;
      connection_source?: string;
      provider_account_ref?: string;
    }
  ) =>
    apiRequest<WorkspaceAccount>(`/api/proxy/workspaces/${encodeURIComponent(wsId)}/accounts`, {
      method: "POST",
      workspaceId: wsId,
      headers: { "Idempotency-Key": makeIdempotencyKey("acc-create") },
      body: JSON.stringify(payload),
    }),
  updateAccount: (
    wsId: string,
    accountId: string,
    payload: {
      account_name?: string;
      bank_name?: string;
      account_number_mask?: string;
      account_type?: string;
      ownership_type?: AccountOwnershipType;
      is_active?: boolean;
    }
  ) =>
    apiRequest<WorkspaceAccount>(
      `/api/proxy/workspaces/${encodeURIComponent(wsId)}/accounts/${encodeURIComponent(accountId)}`,
      {
        method: "PATCH",
        workspaceId: wsId,
        body: JSON.stringify(payload),
      }
    ),
  disconnectAccount: (wsId: string, accountId: string) =>
    apiRequest<{ success: boolean; account: WorkspaceAccount; revoked_consents: number }>(
      `/api/proxy/workspaces/${encodeURIComponent(wsId)}/accounts/${encodeURIComponent(accountId)}/disconnect`,
      { method: "POST", workspaceId: wsId }
    ),
  listLinkedMinors: (parentWsId: string) =>
    apiRequest<Array<Record<string, unknown>>>(
      `/api/proxy/workspaces/${encodeURIComponent(parentWsId)}/parent/minors`,
      { workspaceId: parentWsId }
    ),
  createParentMinorLink: (
    parentWsId: string,
    payload: {
      minor_workspace_id: string;
      allowance_amount_minor?: number;
      monthly_limit_minor?: number;
      approval_threshold_minor?: number;
      merchant_blocklist?: string[];
    }
  ) =>
    apiRequest<Record<string, unknown>>(
      `/api/proxy/workspaces/${encodeURIComponent(parentWsId)}/parent/links`,
      { method: "POST", workspaceId: parentWsId, body: JSON.stringify(payload) }
    ),
  acceptParentLink: (minorWsId: string, linkId: string) =>
    apiRequest<{ id: string; link_status: string }>(
      `/api/proxy/workspaces/${encodeURIComponent(minorWsId)}/minor/links/${encodeURIComponent(linkId)}/accept`,
      { method: "POST", workspaceId: minorWsId }
    ),
  getMinorPermissions: (minorWsId: string) =>
    apiRequest<Array<Record<string, unknown>>>(
      `/api/proxy/workspaces/${encodeURIComponent(minorWsId)}/minor/permissions`,
      { workspaceId: minorWsId }
    ),
  getLinkedMinorOverview: (parentWsId: string, minorWsId: string) =>
    apiRequest<{
      link_id: string;
      minor_workspace_id: string;
      minor_workspace_name: string;
      approval_threshold_minor: number;
      monthly_limit_minor: number;
      allowance_amount_minor: number;
      accounts: Array<{
        id: string;
        account_name: string;
        available_balance_minor: number;
        posted_balance_minor: number;
      }>;
      recent_transactions: Array<{
        id: string;
        payee_merchant: string;
        amount_minor: number;
        direction: string;
        status: string;
        date: string;
      }>;
    }>(
      `/api/proxy/workspaces/${encodeURIComponent(parentWsId)}/parent/minors/${encodeURIComponent(minorWsId)}/overview`,
      { workspaceId: parentWsId }
    ),
  updateParentMinorLink: (parentWsId: string, linkId: string, payload: Record<string, unknown>) =>
    apiRequest<Record<string, unknown>>(
      `/api/proxy/workspaces/${encodeURIComponent(parentWsId)}/parent/links/${encodeURIComponent(linkId)}`,
      { method: "PATCH", workspaceId: parentWsId, body: JSON.stringify(payload) }
    ),
};

export interface NotificationRecord {
  id: string;
  workspace_id: string;
  recipient_user_id?: string;
  type: string;
  dedupe_key?: string | null;
  title: string;
  message: string;
  severity: string;
  action_url?: string | null;
  related_entity_type?: string | null;
  related_entity_id?: string | null;
  is_read: boolean;
  read_at?: string | null;
  created_at: string;
}

export interface WsTicketResponse {
  ticket: string;
  expires_in_seconds: number;
  workspace_id: string;
  ws_path: string;
}

export type AnalyticsPeriod = "daily" | "weekly" | "monthly" | "yearly";

export interface AnalyticsLinePoint {
  bucket: string;
  label: string;
  income_minor: number;
  expense_minor: number;
  net_minor: number;
  income: number;
  expense: number;
  net: number;
  savings: number;
}

export interface CategoryBreakdownItem {
  category_id: string | null;
  category_name: string;
  color: string;
  amount_minor: number;
  amount: number;
  percentage: number;
  transaction_count: number;
}

export interface MerchantBreakdownItem {
  payee_merchant: string;
  amount_minor: number;
  amount: number;
  transaction_count: number;
}

export interface AnomalyItem {
  transaction_id: string;
  payee_merchant: string;
  category_name: string;
  amount_minor: number;
  amount: number;
  date: string;
  anomaly_type: string;
  severity: string;
  z_score?: number;
  ratio_to_median?: number;
  reason: string;
}

export interface RecurringPatternItem {
  payee_merchant: string;
  cadence: string;
  recurring_type: string;
  average_amount: number;
  occurrence_count: number;
  last_date: string;
  next_expected_date: string;
}

export interface AnalyticsResponse {
  workspace_id: string;
  period: AnalyticsPeriod;
  start_date: string;
  end_date: string;
  period_days: number;
  transaction_count: number;
  historical_import_transactions: number;
  total_income_minor: number;
  total_expenses_minor: number;
  net_cash_flow_minor: number;
  savings_amount_minor: number;
  savings_rate_pct: number;
  average_daily_expenditure_minor: number;
  monthly_expenditure_minor: number;
  current_liquid_balance_minor: number;
  total_income: number;
  total_expenses: number;
  net_cash_flow: number;
  savings_amount: number;
  average_daily_expenditure: number;
  monthly_expenditure: number;
  current_liquid_balance: number;
  month_over_month: {
    current_month: string;
    previous_month: string;
    current_month_expense_minor: number;
    previous_month_expense_minor: number;
    expense_change_minor: number;
    expense_change_pct: number | null;
    current_month_income_minor: number;
    previous_month_income_minor: number;
    income_change_minor: number;
    income_change_pct: number | null;
  };
  recurring_vs_discretionary: {
    recurring_expense_minor: number;
    discretionary_expense_minor: number;
    recurring_expense: number;
    discretionary_expense: number;
    recurring_pct: number;
    discretionary_pct: number;
    recurring_patterns: RecurringPatternItem[];
  };
  category_breakdown: CategoryBreakdownItem[];
  highest_spending_categories: CategoryBreakdownItem[];
  top_merchants: MerchantBreakdownItem[];
  line_series: AnalyticsLinePoint[];
  anomalies: AnomalyItem[];
}

export interface HealthScoreResponse {
  workspace_id: string;
  status: "ok" | "insufficient_data";
  score: number | null;
  factors: Array<{ name: string; score: number; max_score: number; value?: string }>;
  message?: string;
}

export interface ForecastHorizonItem {
  horizon_days: number;
  expected_discretionary_expense_minor: number;
  expected_recurring_expense_minor: number;
  total_projected_expense_minor: number;
  expected_income_minor: number;
  projected_savings_minor: number;
  projected_cash_flow_minor: number;
  projected_ending_balance_minor: number;
  expected_discretionary_expense: number;
  expected_recurring_expense: number;
  total_projected_expense: number;
  expected_income: number;
  projected_savings: number;
  projected_cash_flow: number;
  projected_ending_balance: number;
  confidence_range_minor: { low: number; median: number; high: number };
  low_balance_warning: {
    has_shortage: boolean;
    shortage_date: string | null;
    days_to_shortage: number | null;
    shortfall_amount_minor: number;
    threshold_minor: number;
  };
}

export interface ForecastTimelinePoint {
  day: number;
  date: string;
  low_balance: number;
  median_balance: number;
  high_balance: number;
  daily_spend?: number;
}

export interface ForecastResponse {
  status: "ok" | "insufficient_data";
  insufficient_data: boolean;
  workspace_id: string;
  methodology?: string;
  reason?: string;
  transactions_observed: number;
  distinct_days_observed: number;
  current_balance_minor: number;
  current_balance: number;
  month_end_balance: number;
  month_end_balance_minor?: number;
  horizon_days: number;
  daily_burn_rate: number;
  daily_burn_rate_minor?: number;
  what_if_factor: number;
  horizons: Record<string, ForecastHorizonItem>;
  recurring_commitments: RecurringPatternItem[];
  shortage_warning: {
    has_shortage: boolean;
    shortage_date: string | null;
    days_to_shortage: number | null;
    shortfall_amount: number;
    shortfall_amount_minor?: number;
    threshold: number;
    advice: string;
  };
  timeline: ForecastTimelinePoint[];
}

export interface RecommendationItem {
  id: string;
  type: string;
  severity: "high" | "warning" | "info" | "success" | string;
  category_id?: string | null;
  category_name?: string;
  goal_id?: string;
  transaction_id?: string;
  title: string;
  description: string;
  amount_minor?: number;
  recommended_budget_minor?: number;
  additional_monthly_minor?: number;
  shortfall_amount_minor?: number;
  evidence?: Record<string, unknown>;
  suggested_goal?: {
    name: string;
    target_amount_minor: number;
    target_date: string;
    priority: "high" | "medium" | "low";
    recommended_monthly_minor: number;
  };
  rationale: string;
  action_label: string;
}

export interface BudgetItemRecord {
  id: string | null;
  scope: "monthly" | "category";
  is_explicit_budget: boolean;
  is_active: boolean;
  category_id: string | null;
  category_name: string;
  name: string;
  slug?: string;
  icon?: string;
  color?: string;
  monthly_limit_minor: number;
  monthly_limit: number;
  current_spent_minor: number;
  current_spent: number;
  remaining_minor: number;
  remaining: number;
  utilization_pct: number;
  projected_month_end_minor: number;
  projected_month_end: number;
  overspending_risk: string;
  suggested_daily_limit_minor: number;
  suggested_daily_limit: number;
  warning_threshold_pct: number;
  critical_threshold_pct: number;
  status: "normal" | "warning" | "over_budget";
}

export interface BudgetsListResponse {
  workspace_id: string;
  month: string;
  days_in_month: number;
  elapsed_days: number;
  remaining_days: number;
  monthly_budget: BudgetItemRecord | null;
  items: BudgetItemRecord[];
  archived_items: Array<Record<string, unknown>>;
  alerts_triggered: Array<Record<string, unknown>>;
  summary: {
    total_budgeted_minor: number;
    total_spent_minor: number;
    total_remaining_minor: number;
    overall_percentage: number;
    suggested_daily_limit_minor: number;
  };
}

export interface BudgetSuggestionItem {
  category_id: string;
  category_name: string;
  current_budget_minor: number;
  suggested_budget_minor: number;
  suggested_budget: number;
  months_observed: number;
  rationale: string;
}

export interface GoalRecord {
  id: string;
  workspace_id: string;
  name: string;
  priority: "high" | "medium" | "low";
  is_active: boolean;
  target_amount_minor: number;
  current_amount_minor: number;
  remaining_target_minor: number;
  required_monthly_contribution_minor: number;
  projected_monthly_savings_minor: number;
  target_amount: number;
  current_amount: number;
  remaining_amount: number;
  required_monthly_contribution: number;
  monthly_needed: number;
  projected_monthly_savings: number;
  progress_percentage: number;
  target_date: string;
  days_remaining: number;
  estimated_completion_date: string | null;
  status: "on_track" | "delayed" | "achieved";
  is_on_track: boolean;
  is_achieved: boolean;
  contribution_count: number;
  ledger_contributions_minor: number;
  color: string;
  icon: string;
  created_at?: string | null;
}

export interface CategoryRecord {
  id: string;
  name: string;
  slug: string;
  color: string;
  icon: string;
  is_income: boolean;
  monthly_budget_minor: number;
  monthly_budget: number;
}

export interface TransactionAccountSummary {
  id: string;
  account_name: string;
  bank_name: string;
  account_number_mask: string;
  account_type: string;
  ownership_type: string;
}

export interface TransactionRecord {
  id: string;
  workspace_id: string;
  account_id: string;
  account?: TransactionAccountSummary | null;
  date: string;
  amount_minor: number;
  signed_amount_minor?: number;
  balance_after_minor?: number | null;
  amount: number;
  direction: string;
  txn_type: string;
  currency: string;
  payee_merchant: string;
  upi_ref?: string | null;
  vpa?: string | null;
  description?: string | null;
  source?: string;
  confidence?: number;
  needs_review?: boolean;
  category_review_status?: string;
  suggested_category_id?: string | null;
  suggested_category?: { id: string; name: string; color: string; icon: string } | null;
  category_alternatives?: Array<Record<string, unknown>> | null;
  explanation_text?: string | null;
  anomaly_score?: number | null;
  anomaly_severity?: string | null;
  anomaly_explanation?: string | null;
  anomaly_evidence?: Record<string, unknown> | null;
  anomaly_detected_at?: string | null;
  anomaly_review_status?: string | null;
  is_historical_import?: boolean;
  status: string;
  is_flagged?: boolean;
  flag_type?: string | null;
  flag_reason?: string | null;
  notes?: string | null;
  category?: { id: string; name: string; color: string; icon: string } | null;
}

export interface ApprovalRequestRecord {
  id: string;
  link_id?: string | null;
  parent_workspace_id: string;
  minor_workspace_id: string;
  requested_by_user_id: string;
  account_id?: string | null;
  category_id?: string | null;
  transaction_id?: string | null;
  payee_merchant: string;
  vpa?: string | null;
  amount_minor: number;
  amount_inr: number;
  threshold_snapshot_minor: number;
  category_name: string;
  trigger_reason: string;
  purpose_note: string;
  status: "pending" | "approved" | "rejected" | "expired" | "cancelled";
  expires_at?: string | null;
  is_expired?: boolean;
  decided_by_user_id?: string | null;
  parent_note?: string | null;
  decided_at?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface AllowanceAllocationRecord {
  id: string;
  link_id: string;
  parent_workspace_id: string;
  minor_workspace_id: string;
  parent_account_id?: string | null;
  minor_account_id?: string | null;
  amount_minor: number;
  amount_inr: number;
  frequency: string;
  allocation_type: string;
  period_key?: string | null;
  notes?: string | null;
  created_at?: string | null;
}

export interface ParentDashboardResponse {
  parent_workspace_id: string;
  summary: {
    linked_minors_count: number;
    total_minor_available_minor: number;
    total_minor_posted_minor: number;
    total_minor_held_minor: number;
    pending_approvals_count: number;
    anomaly_alerts_count: number;
  };
  linked_minors: Array<{
    link_id: string;
    link_status: string;
    minor_workspace_id: string;
    minor_workspace_name: string;
    accounts: Array<{
      id: string;
      account_name: string;
      available_balance_minor: number;
      posted_balance_minor: number;
    }>;
    balances: {
      available_balance_minor: number;
      posted_balance_minor: number;
      held_balance_minor: number;
    };
    policies: {
      approval_threshold_minor: number;
      daily_limit_minor: number | null;
      weekly_limit_minor: number | null;
      monthly_limit_minor: number;
      per_tx_limit_minor: number | null;
      merchant_blocklist: string[];
      restricted_categories: string[];
      approval_expiry_hours: number;
    };
    spending_summary: {
      daily_spent_minor: number;
      weekly_spent_minor: number;
      monthly_spent_minor: number;
      remaining_allowance_minor: number;
    };
    allowance: {
      allowance_amount_minor: number;
      allowance_frequency: string;
      next_allowance_due_at: string | null;
      last_allowance_paid_at: string | null;
    };
  }>;
  pending_approvals: ApprovalRequestRecord[];
  recent_approvals: ApprovalRequestRecord[];
  recent_minor_transactions: TransactionRecord[];
  anomaly_alerts: TransactionRecord[];
  allowance_history: AllowanceAllocationRecord[];
  category_breakdown: Array<{ category_name: string; total_minor: number; total_inr: number }>;
}

export interface MinorDashboardResponse {
  workspace_id: string;
  workspace_name: string;
  balances: {
    available_balance_minor: number;
    available_balance_inr: number;
    posted_balance_minor: number;
    posted_balance_inr: number;
    held_balance_minor: number;
    held_balance_inr: number;
  };
  accounts: WorkspaceAccount[];
  spending_controls: {
    is_paused: boolean;
    active_links_count: number;
    approval_threshold_minor: number;
    daily_limit_minor: number | null;
    daily_spent_minor: number;
    daily_remaining_minor: number | null;
    weekly_limit_minor: number | null;
    weekly_spent_minor: number;
    weekly_remaining_minor: number | null;
    monthly_limit_minor: number | null;
    monthly_spent_minor: number;
    monthly_remaining_minor: number | null;
    per_tx_limit_minor: number | null;
    restricted_categories: string[];
    merchant_blocklist: string[];
  };
  allowance: {
    configured_allowance_minor: number;
    frequency: string;
    next_allowance_due_at: string | null;
    last_allowance_paid_at: string | null;
    received_in_period_minor: number;
    remaining_in_period_minor: number;
    recent_allocations: AllowanceAllocationRecord[];
  };
  pending_approvals: ApprovalRequestRecord[];
  recent_approval_history: ApprovalRequestRecord[];
  recent_transactions: TransactionRecord[];
  category_breakdown: Array<{ category_name: string; total_minor: number; total_inr: number }>;
  goals: Array<{
    id: string;
    name: string;
    target_amount_minor: number;
    current_amount_minor: number;
    is_achieved: boolean;
  }>;
  literacy_guidance: Array<{ type: string; title: string; message: string }>;
}

function makeIdempotencyKey(prefix: string): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return `${prefix}-${crypto.randomUUID()}`;
  }
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

export const commonApi = {
  getSettings: (wsId?: string | null) =>
    apiRequest<{
      profile: Record<string, unknown>;
      notifications: Record<string, boolean>;
      appearance: Record<string, string>;
      data_sources: Array<{ provider: string; status: string; type: string }>;
    }>("/api/proxy/settings/", { workspaceId: wsId }),
  updateProfile: (payload: { full_name?: string; phone_number?: string }, wsId?: string | null) =>
    apiRequest<{ success: boolean; message: string }>("/api/proxy/settings/profile", {
      method: "PATCH",
      workspaceId: wsId,
      body: JSON.stringify(payload),
    }),
  updateNotifications: (payload: Record<string, boolean>, wsId?: string | null) =>
    apiRequest<{ success: boolean; message: string }>("/api/proxy/settings/notifications", {
      method: "PATCH",
      workspaceId: wsId,
      body: JSON.stringify(payload),
    }),
  listNotifications: (wsId?: string | null, unreadOnly = false) =>
    apiRequest<NotificationRecord[]>(
      `/api/proxy/notifications/${unreadOnly ? "?unread_only=true" : ""}`,
      { workspaceId: wsId }
    ),
  getUnreadNotificationCount: (wsId?: string | null) =>
    apiRequest<{ workspace_id: string; unread_count: number }>(
      "/api/proxy/notifications/unread-count",
      { workspaceId: wsId }
    ),
  issueWsTicket: (wsId?: string | null) =>
    apiRequest<WsTicketResponse>("/api/proxy/notifications/ws-ticket", {
      method: "POST",
      workspaceId: wsId,
    }),
  markNotificationRead: (id: string, wsId?: string | null) =>
    apiRequest<{ success: boolean }>(`/api/proxy/notifications/${encodeURIComponent(id)}/read`, {
      method: "POST",
      workspaceId: wsId,
    }),
  markAllNotificationsRead: (wsId?: string | null) =>
    apiRequest<{ success: boolean }>("/api/proxy/notifications/read-all", {
      method: "POST",
      workspaceId: wsId,
    }),
  listAuditLogs: (wsId?: string | null) =>
    apiRequest<Array<Record<string, unknown>>>("/api/proxy/security/audit-logs", {
      workspaceId: wsId,
    }),
  listTransactions: (wsId?: string | null) =>
    apiRequest<{ items: TransactionRecord[]; total: number }>(
      "/api/proxy/transactions/?limit=25",
      { workspaceId: wsId }
    ),
};

export const analyticsApi = {
  getAnalytics: (
    wsId: string,
    period: AnalyticsPeriod = "monthly",
    startDate?: string,
    endDate?: string,
    opts?: { ownershipType?: AccountOwnershipType | "all"; dataScope?: DataScopeFilter }
  ) => {
    const qs = new URLSearchParams({ period });
    if (startDate) qs.set("start_date", startDate);
    if (endDate) qs.set("end_date", endDate);
    if (opts?.ownershipType && opts.ownershipType !== "all") qs.set("ownership_type", opts.ownershipType);
    if (opts?.dataScope && opts.dataScope !== "all") qs.set("data_scope", opts.dataScope);
    return apiRequest<AnalyticsResponse>(`/api/proxy/dashboard/analytics?${qs.toString()}`, {
      workspaceId: wsId,
    });
  },
  getRecurring: (
    wsId: string,
    opts?: { ownershipType?: AccountOwnershipType | "all"; dataScope?: DataScopeFilter }
  ) => {
    const qs = new URLSearchParams();
    if (opts?.ownershipType && opts.ownershipType !== "all") qs.set("ownership_type", opts.ownershipType);
    if (opts?.dataScope && opts.dataScope !== "all") qs.set("data_scope", opts.dataScope);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiRequest<RecurringPatternItem[]>(`/api/proxy/insights/recurring${suffix}`, { workspaceId: wsId });
  },
  getAnomalies: (
    wsId: string,
    lookbackDays = 30,
    opts?: { ownershipType?: AccountOwnershipType | "all"; dataScope?: DataScopeFilter }
  ) => {
    const qs = new URLSearchParams({ lookback_days: String(lookbackDays) });
    if (opts?.ownershipType && opts.ownershipType !== "all") qs.set("ownership_type", opts.ownershipType);
    if (opts?.dataScope && opts.dataScope !== "all") qs.set("data_scope", opts.dataScope);
    return apiRequest<{ workspace_id: string; lookback_days: number; total: number; items: AnomalyItem[] }>(
      `/api/proxy/insights/anomalies?${qs.toString()}`,
      { workspaceId: wsId }
    );
  },
  getRecommendations: (
    wsId: string,
    opts?: { ownershipType?: AccountOwnershipType | "all"; dataScope?: DataScopeFilter }
  ) => {
    const qs = new URLSearchParams();
    if (opts?.ownershipType && opts.ownershipType !== "all") qs.set("ownership_type", opts.ownershipType);
    if (opts?.dataScope && opts.dataScope !== "all") qs.set("data_scope", opts.dataScope);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiRequest<{ workspace_id: string; status: string; total: number; recommendations: RecommendationItem[] }>(
      `/api/proxy/insights/recommendations${suffix}`,
      { workspaceId: wsId }
    );
  },
  getForecast: (wsId: string, whatIfSpendReductionPct = 0, shortageThresholdMinor = 1_000_000) => {
    const qs = new URLSearchParams({
      what_if_spend_reduction_pct: String(whatIfSpendReductionPct),
      shortage_threshold_minor: String(shortageThresholdMinor),
    });
    return apiRequest<ForecastResponse>(`/api/proxy/insights/forecast?${qs.toString()}`, {
      workspaceId: wsId,
    });
  },
  getHealthScore: (
    wsId: string,
    opts?: { ownershipType?: AccountOwnershipType | "all"; dataScope?: DataScopeFilter }
  ) => {
    const qs = new URLSearchParams();
    if (opts?.ownershipType && opts.ownershipType !== "all") qs.set("ownership_type", opts.ownershipType);
    if (opts?.dataScope && opts.dataScope !== "all") qs.set("data_scope", opts.dataScope);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiRequest<HealthScoreResponse>(`/api/proxy/insights/health-score${suffix}`, { workspaceId: wsId });
  },
};

export const budgetsApi = {
  list: (wsId: string, includeArchived = false) =>
    apiRequest<BudgetsListResponse>(
      `/api/proxy/budgets/?include_archived=${includeArchived ? "true" : "false"}`,
      { workspaceId: wsId }
    ),
  createOrUpdate: (
    wsId: string,
    payload: {
      category_id?: string | null;
      name?: string | null;
      monthly_limit_minor: number;
      warning_threshold_pct?: number;
      critical_threshold_pct?: number;
      alert_threshold_80?: boolean;
      alert_threshold_100?: boolean;
    }
  ) =>
    apiRequest<{ success: boolean; budget_id: string }>("/api/proxy/budgets/", {
      method: "POST",
      workspaceId: wsId,
      body: JSON.stringify(payload),
    }),
  update: (
    wsId: string,
    budgetId: string,
    payload: {
      monthly_limit_minor?: number;
      warning_threshold_pct?: number;
      critical_threshold_pct?: number;
      name?: string;
    }
  ) =>
    apiRequest<{ success: boolean }>(`/api/proxy/budgets/${encodeURIComponent(budgetId)}`, {
      method: "PATCH",
      workspaceId: wsId,
      body: JSON.stringify(payload),
    }),
  archive: (wsId: string, budgetId: string) =>
    apiRequest<{ success: boolean }>(
      `/api/proxy/budgets/${encodeURIComponent(budgetId)}/archive`,
      { method: "POST", workspaceId: wsId }
    ),
  evaluateAlerts: (wsId: string) =>
    apiRequest<{ alerts_triggered: Array<Record<string, unknown>>; triggered_count: number }>(
      "/api/proxy/budgets/evaluate-alerts",
      { method: "POST", workspaceId: wsId }
    ),
  suggestions: (wsId: string) =>
    apiRequest<{ workspace_id: string; suggestions: BudgetSuggestionItem[] }>(
      "/api/proxy/budgets/suggestions",
      { workspaceId: wsId }
    ),
};

export const goalsApi = {
  list: (wsId: string, includeArchived = false) =>
    apiRequest<GoalRecord[]>(
      `/api/proxy/budgets/goals?include_archived=${includeArchived ? "true" : "false"}`,
      { workspaceId: wsId }
    ),
  create: (
    wsId: string,
    payload: {
      name: string;
      target_amount_minor: number;
      current_amount_minor?: number;
      target_date: string;
      priority: "high" | "medium" | "low";
    }
  ) =>
    apiRequest<GoalRecord>("/api/proxy/budgets/goals", {
      method: "POST",
      workspaceId: wsId,
      body: JSON.stringify(payload),
    }),
  update: (
    wsId: string,
    goalId: string,
    payload: {
      name?: string;
      target_amount_minor?: number;
      target_date?: string;
      priority?: "high" | "medium" | "low";
    }
  ) =>
    apiRequest<{ success: boolean }>(`/api/proxy/budgets/goals/${encodeURIComponent(goalId)}`, {
      method: "PATCH",
      workspaceId: wsId,
      body: JSON.stringify(payload),
    }),
  archive: (wsId: string, goalId: string) =>
    apiRequest<{ success: boolean }>(
      `/api/proxy/budgets/goals/${encodeURIComponent(goalId)}/archive`,
      { method: "POST", workspaceId: wsId }
    ),
  contribute: (
    wsId: string,
    goalId: string,
    payload: { account_id?: string; amount_minor: number; notes?: string }
  ) =>
    apiRequest<{
      success: boolean;
      goal_id: string;
      new_balance_minor: number;
      is_achieved: boolean;
    }>(`/api/proxy/budgets/goals/${encodeURIComponent(goalId)}/contribute`, {
      method: "POST",
      workspaceId: wsId,
      headers: { "Idempotency-Key": makeIdempotencyKey("goal-contrib") },
      body: JSON.stringify(payload),
    }),
};

export interface TransactionFilterParams {
  search?: string;
  account_id?: string;
  ownership_type?: string;
  account_type?: string;
  txn_type?: string;
  category_id?: string;
  needs_review?: boolean;
  is_flagged?: boolean;
  anomaly_only?: boolean;
  status?: string;
  start_date?: string;
  end_date?: string;
  min_amount?: number;
  max_amount?: number;
  sort_by?: "date_desc" | "date_asc" | "amount_desc" | "amount_asc";
  limit?: number;
  page?: number;
}

export function buildTransactionFilterQuery(
  params: TransactionFilterParams = {},
  options: { includePagination?: boolean } = {}
): string {
  const qs = new URLSearchParams();
  if (params.search) qs.set("search", params.search);
  if (params.account_id) qs.set("account_id", params.account_id);
  if (params.ownership_type && params.ownership_type !== "all") {
    qs.set("ownership_type", params.ownership_type);
  }
  if (params.account_type && params.account_type !== "all") {
    qs.set("account_type", params.account_type);
  }
  if (params.txn_type) qs.set("txn_type", params.txn_type);
  if (params.category_id) qs.set("category_id", params.category_id);
  if (params.needs_review !== undefined) qs.set("needs_review", String(params.needs_review));
  if (params.is_flagged !== undefined) qs.set("is_flagged", String(params.is_flagged));
  if (params.anomaly_only !== undefined) qs.set("anomaly_only", String(params.anomaly_only));
  if (params.status) qs.set("status", params.status);
  if (params.start_date) qs.set("start_date", params.start_date);
  if (params.end_date) qs.set("end_date", params.end_date);
  if (params.min_amount !== undefined) qs.set("min_amount", String(params.min_amount));
  if (params.max_amount !== undefined) qs.set("max_amount", String(params.max_amount));
  if (params.sort_by) qs.set("sort_by", params.sort_by);
  if (options.includePagination !== false) {
    qs.set("limit", String(params.limit ?? 50));
    qs.set("page", String(params.page ?? 1));
  }
  return qs.toString();
}

export const transactionsApi = {
  list: (wsId: string, params: TransactionFilterParams = {}) => {
    const query = buildTransactionFilterQuery(params, { includePagination: true });
    return apiRequest<{
      items: TransactionRecord[];
      total: number;
      page: number;
      limit: number;
      pages?: number;
      summary?: {
        total_debit_minor: number;
        total_credit_minor: number;
        net_minor: number;
      };
    }>(`/api/proxy/transactions/?${query}`, { workspaceId: wsId });
  },
  getCategories: (wsId: string) =>
    apiRequest<CategoryRecord[]>("/api/proxy/transactions/categories", { workspaceId: wsId }),
  patchTransaction: (
    wsId: string,
    txId: string,
    payload: { category_id?: string; notes?: string; remember_rule?: boolean; resolve_review?: boolean }
  ) =>
    apiRequest<Record<string, unknown>>(`/api/proxy/transactions/${encodeURIComponent(txId)}`, {
      method: "PATCH",
      workspaceId: wsId,
      body: JSON.stringify(payload),
    }),
  reviewCategory: (
    wsId: string,
    txId: string,
    payload: {
      action: "accept_suggestion" | "correct" | "mark_uncategorized";
      category_id?: string;
      remember_rule?: boolean;
      notes?: string;
    }
  ) =>
    apiRequest<Record<string, unknown>>(
      `/api/proxy/transactions/${encodeURIComponent(txId)}/review-category`,
      { method: "POST", workspaceId: wsId, body: JSON.stringify(payload) }
    ),
  reviewAnomaly: (
    wsId: string,
    txId: string,
    payload: {
      decision: "confirmed_expected" | "acknowledged_unusual" | "escalated";
      notes?: string;
    }
  ) =>
    apiRequest<{ success: boolean; transaction: TransactionRecord }>(
      `/api/proxy/transactions/${encodeURIComponent(txId)}/review-anomaly`,
      { method: "POST", workspaceId: wsId, body: JSON.stringify(payload) }
    ),
};

export const parentMinorApi = {
  getParentDashboard: (wsId: string, minorWsId?: string) => {
    const qs = minorWsId ? `?minor_workspace_id=${encodeURIComponent(minorWsId)}` : "";
    return apiRequest<ParentDashboardResponse>(
      `/api/proxy/workspaces/${encodeURIComponent(wsId)}/parent/dashboard${qs}`,
      { workspaceId: wsId }
    );
  },
  listParentApprovals: (wsId: string, status?: string, minorWsId?: string) => {
    const qs = new URLSearchParams();
    if (status) qs.set("status", status);
    if (minorWsId) qs.set("minor_workspace_id", minorWsId);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiRequest<ApprovalRequestRecord[]>(
      `/api/proxy/workspaces/${encodeURIComponent(wsId)}/parent/approvals${suffix}`,
      { workspaceId: wsId }
    );
  },
  decideApproval: (
    wsId: string,
    requestId: string,
    payload: { decision: "approved" | "rejected"; parent_note?: string }
  ) =>
    apiRequest<{ success: boolean; decision: string; approval_request: ApprovalRequestRecord }>(
      `/api/proxy/workspaces/${encodeURIComponent(wsId)}/parent/approvals/${encodeURIComponent(
        requestId
      )}/decision`,
      {
        method: "POST",
        workspaceId: wsId,
        headers: { "Idempotency-Key": makeIdempotencyKey("approval-decide") },
        body: JSON.stringify(payload),
      }
    ),
  processExpiry: (wsId: string) =>
    apiRequest<{ expired_count: number; expired_ids: string[] }>(
      `/api/proxy/workspaces/${encodeURIComponent(wsId)}/parent/approvals/process-expiry`,
      { method: "POST", workspaceId: wsId }
    ),
  allocateAllowance: (
    wsId: string,
    minorWsId: string,
    payload: {
      parent_account_id: string;
      minor_account_id?: string;
      amount_minor?: number;
      allocation_type?: "manual" | "recurring";
      notes?: string;
    }
  ) =>
    apiRequest<{ success: boolean; allocation: AllowanceAllocationRecord }>(
      `/api/proxy/workspaces/${encodeURIComponent(wsId)}/parent/minors/${encodeURIComponent(
        minorWsId
      )}/allowance`,
      {
        method: "POST",
        workspaceId: wsId,
        headers: { "Idempotency-Key": makeIdempotencyKey("allowance") },
        body: JSON.stringify(payload),
      }
    ),
  processDueAllowances: (wsId: string, parentAccountId: string) =>
    apiRequest<{ processed_count: number; results: Array<Record<string, unknown>> }>(
      `/api/proxy/workspaces/${encodeURIComponent(wsId)}/parent/allowances/process-due`,
      {
        method: "POST",
        workspaceId: wsId,
        body: JSON.stringify({ parent_account_id: parentAccountId }),
      }
    ),
  listMinorAllowances: (wsId: string, minorWsId: string) =>
    apiRequest<{
      configured_allowance_minor: number;
      allowance_frequency: string;
      next_allowance_due_at: string | null;
      last_allowance_paid_at: string | null;
      received_in_period_minor: number;
      remaining_allowance_minor: number;
      allocations: AllowanceAllocationRecord[];
    }>(
      `/api/proxy/workspaces/${encodeURIComponent(wsId)}/parent/minors/${encodeURIComponent(
        minorWsId
      )}/allowances`,
      { workspaceId: wsId }
    ),
  revokeParentLink: (wsId: string, linkId: string) =>
    apiRequest<{ id: string; link_status: string }>(
      `/api/proxy/workspaces/${encodeURIComponent(wsId)}/parent/links/${encodeURIComponent(
        linkId
      )}/revoke`,
      { method: "POST", workspaceId: wsId }
    ),
  getMinorDashboard: (wsId: string) =>
    apiRequest<MinorDashboardResponse>(
      `/api/proxy/workspaces/${encodeURIComponent(wsId)}/minor/dashboard`,
      { workspaceId: wsId }
    ),
  listMinorLinks: (wsId: string) =>
    apiRequest<Array<Record<string, unknown>>>(
      `/api/proxy/workspaces/${encodeURIComponent(wsId)}/minor/links`,
      { workspaceId: wsId }
    ),
  revokeMinorLink: (wsId: string, linkId: string) =>
    apiRequest<{ id: string; link_status: string }>(
      `/api/proxy/workspaces/${encodeURIComponent(wsId)}/minor/links/${encodeURIComponent(
        linkId
      )}/revoke`,
      { method: "POST", workspaceId: wsId }
    ),
  submitMinorPayment: (
    wsId: string,
    payload: {
      account_id: string;
      amount_minor: number;
      payee_merchant: string;
      category_id?: string;
      vpa?: string;
      purpose_note?: string;
    }
  ) =>
    apiRequest<{
      status: "succeeded" | "pending_approval";
      requires_approval: boolean;
      transaction: TransactionRecord;
      approval_request: ApprovalRequestRecord | null;
    }>(`/api/proxy/workspaces/${encodeURIComponent(wsId)}/minor/payments`, {
      method: "POST",
      workspaceId: wsId,
      headers: { "Idempotency-Key": makeIdempotencyKey("minor-pay") },
      body: JSON.stringify(payload),
    }),
  listMinorPayments: (wsId: string, status?: string) => {
    const qs = status ? `?status=${encodeURIComponent(status)}` : "";
    return apiRequest<Array<TransactionRecord & { approval_request: ApprovalRequestRecord | null }>>(
      `/api/proxy/workspaces/${encodeURIComponent(wsId)}/minor/payments${qs}`,
      { workspaceId: wsId }
    );
  },
  cancelMinorPayment: (wsId: string, paymentId: string) =>
    apiRequest<{ success: boolean; status: string }>(
      `/api/proxy/workspaces/${encodeURIComponent(wsId)}/minor/payments/${encodeURIComponent(
        paymentId
      )}/cancel`,
      {
        method: "POST",
        workspaceId: wsId,
        headers: { "Idempotency-Key": makeIdempotencyKey("minor-cancel") },
      }
    ),
};

// ==============================================================================
// T5: SMALL BUSINESS ERP & INTELLIGENCE API
// ==============================================================================

export interface InventoryItemRecord {
  id: string;
  workspace_id: string;
  sku: string;
  name: string;
  description?: string | null;
  unit: string;
  unit_cost_minor: number;
  unit_cost: number;
  selling_price_minor: number;
  selling_price: number;
  gst_rate_bps: number;
  gst_rate_pct: number;
  quantity_on_hand: number;
  reorder_level: number;
  stock_status: "healthy" | "low_stock" | "out_of_stock";
  cost_valuation_minor: number;
  cost_valuation: number;
  retail_valuation_minor: number;
  retail_valuation: number;
  is_active: boolean;
  created_at?: string | null;
}

export interface InventoryMovementRecord {
  id: string;
  item_id: string;
  item_name?: string | null;
  sku?: string | null;
  movement_type: string;
  quantity_delta: number;
  unit_cost_minor: number;
  reference_type: string;
  notes?: string | null;
  created_at?: string | null;
}

export interface BusinessPartyRecord {
  id: string;
  workspace_id: string;
  name: string;
  party_type: "customer" | "supplier";
  phone?: string | null;
  email?: string | null;
  gstin?: string | null;
  address?: string | null;
  net_balance_minor: number;
  net_balance: number;
  receivable_minor: number;
  payable_minor: number;
  is_active: boolean;
  archived_at?: string | null;
  created_at?: string | null;
}

export interface BusinessSaleRecord {
  id: string;
  sale_number?: string | null;
  party_id?: string | null;
  party_name?: string | null;
  account_id?: string | null;
  invoice_id?: string | null;
  gross_amount_minor: number;
  discount_amount_minor: number;
  taxable_amount_minor: number;
  tax_amount_minor: number;
  net_amount_minor: number;
  paid_amount_minor: number;
  balance_due_minor: number;
  cogs_minor: number;
  gross_profit_minor: number;
  payment_mode: string;
  payment_status: "paid" | "partial" | "unpaid" | "reversed";
  status: "completed" | "reversed";
  notes?: string | null;
  sold_at?: string | null;
  items: Array<{
    id: string;
    inventory_item_id?: string | null;
    item_name: string;
    sku?: string | null;
    quantity: number;
    unit_price_minor: number;
    discount_minor: number;
    tax_minor: number;
    line_total_minor: number;
  }>;
}

export interface BusinessInvoiceRecord {
  id: string;
  party_id: string;
  party_name?: string | null;
  party_type?: string | null;
  party_gstin?: string | null;
  party_address?: string | null;
  invoice_number: string;
  invoice_type: "receivable" | "payable";
  supply_type: "intra_state" | "inter_state";
  subtotal_minor: number;
  discount_amount_minor: number;
  taxable_value_minor: number;
  gst_rate_bps: number;
  gst_rate_pct: number;
  tax_amount_minor: number;
  cgst_minor: number;
  sgst_minor: number;
  igst_minor: number;
  total_amount_minor: number;
  paid_amount_minor: number;
  balance_due_minor: number;
  sale_id?: string | null;
  due_date?: string | null;
  issued_at?: string | null;
  status: string;
  stored_status: string;
  is_overdue: boolean;
  days_overdue: number;
  notes?: string | null;
  created_at?: string | null;
  items: Array<{
    id: string;
    inventory_item_id?: string | null;
    description: string;
    quantity: number;
    unit_price_minor: number;
    discount_minor: number;
    gst_rate_bps: number;
    tax_amount_minor: number;
    line_total_minor: number;
  }>;
  payments: Array<{
    id: string;
    account_id?: string | null;
    amount_minor: number;
    payment_mode: string;
    reference?: string | null;
    notes?: string | null;
    paid_at?: string | null;
  }>;
}

export interface BusinessPnlResponse {
  basis_mode: "accrual" | "cash";
  period_days: number;
  selected: {
    net_revenue_minor: number;
    cogs_minor: number;
    gross_profit_minor: number;
    gross_margin_pct: number;
    operating_expenses_minor: number;
    net_profit_minor: number;
    net_margin_pct: number;
  };
  accrual: {
    gross_revenue_minor: number;
    discounts_minor: number;
    reversals_minor: number;
    net_revenue_minor: number;
    cogs_minor: number;
    gross_profit_minor: number;
    gross_margin_pct: number;
    operating_expenses_minor: number;
    net_profit_minor: number;
    net_margin_pct: number;
  };
  cash: {
    net_revenue_minor: number;
    cogs_minor: number;
    gross_profit_minor: number;
    gross_margin_pct: number;
    operating_expenses_minor: number;
    net_profit_minor: number;
    net_margin_pct: number;
  };
  tax_summary: {
    output_gst_minor: number;
    input_gst_minor: number;
    net_gst_liability_minor: number;
  };
  comparison: {
    previous_net_revenue_minor: number;
    previous_net_profit_minor: number;
    revenue_change_minor: number;
    revenue_change_pct: number;
    net_profit_change_minor: number;
    margin_delta_pct_pts: number;
  };
  expense_breakdown: Array<{ category: string; amount_minor: number; amount: number; share_pct: number }>;
  line_series: Array<{
    date: string;
    revenue: number;
    cash_revenue: number;
    cogs: number;
    expenses: number;
    net_profit: number;
  }>;
}

export interface BusinessCashFlowResponse {
  period_days: number;
  opening_cash_minor: number;
  inflows_minor: number;
  outflows_minor: number;
  net_cash_flow_minor: number;
  closing_cash_minor: number;
  pending_receivables_minor: number;
  overdue_receivables_minor: number;
  pending_payables_minor: number;
  overdue_payables_minor: number;
  working_capital_net_minor: number;
  expected_cash_positions: {
    "30d_minor": number;
    "60d_minor": number;
    "90d_minor": number;
  };
  reserve_threshold_minor: number;
  low_cash_warning: boolean;
  shortage_warning?: string | null;
  statistical_forecast: ForecastResponse;
  line_series: Array<{
    date: string;
    inflows: number;
    outflows: number;
    net_flow: number;
    running_cash: number;
  }>;
}

export interface BusinessIntelligenceResponse {
  fast_selling_skus: Array<{
    inventory_item_id?: string | null;
    item_name: string;
    sku?: string | null;
    units_sold: number;
    revenue_minor: number;
    gross_profit_minor: number;
  }>;
  low_performing_skus: Array<{
    inventory_item_id: string;
    sku: string;
    item_name: string;
    quantity_on_hand: number;
    units_sold_30d: number;
    tied_capital_minor: number;
  }>;
  stock_replenishment: Array<{
    inventory_item_id: string;
    sku: string;
    name: string;
    stock_status: string;
    quantity_on_hand: number;
    reorder_level: number;
    suggested_reorder_qty: number;
    estimated_restock_cost_minor: number;
  }>;
  unusual_business_expenses: Array<{
    transaction_id: string;
    payee_merchant: string;
    amount_minor: number;
    severity: string;
    reason: string;
    date?: string | null;
  }>;
  margin_health: {
    gross_margin_pct: number;
    net_margin_pct: number;
    margin_delta_pct_pts: number;
    opex_to_revenue_pct: number;
  };
  cash_health: {
    low_cash_warning: boolean;
    overdue_receivables_minor: number;
    overdue_payables_minor: number;
  };
  recommendations: Array<{
    code: string;
    severity: string;
    title: string;
    description: string;
    action_route: string;
  }>;
}

export interface BusinessDashboardResponse {
  workspace_id: string;
  business_name: string;
  kpis: {
    cash_balance_minor: number;
    monthly_sales_minor: number;
    monthly_expenses_minor: number;
    cogs_minor: number;
    gross_profit_minor: number;
    net_profit_minor: number;
    pending_receivables_minor: number;
    pending_payables_minor: number;
    overdue_receivables_minor: number;
    inventory_valuation_minor: number;
    low_stock_count: number;
    out_of_stock_count: number;
  };
  tax_summary: {
    output_gst_minor: number;
    input_gst_minor: number;
    net_gst_liability_minor: number;
  };
  pnl_trend: Array<{ date: string; revenue: number; expenses: number; net_profit: number; cogs: number }>;
  cash_flow_trend: Array<{ date: string; inflows: number; outflows: number; running_cash: number }>;
  inventory_summary: {
    total_skus: number;
    total_units: number;
    cost_valuation_minor: number;
    retail_valuation_minor: number;
    potential_margin_minor: number;
    low_stock_count: number;
    out_of_stock_count: number;
  };
  intelligence: BusinessIntelligenceResponse;
  recent_sales: Array<{
    id: string;
    sale_number?: string | null;
    party_name?: string | null;
    net_amount_minor: number;
    payment_status: string;
    status: string;
    sold_at?: string | null;
  }>;
  recent_invoices: Array<{
    id: string;
    invoice_number: string;
    invoice_type: string;
    party_name?: string | null;
    total_amount_minor: number;
    balance_due_minor: number;
    status: string;
    due_date?: string | null;
  }>;
}

export const businessApi = {
  getOverview: (wsId: string) =>
    apiRequest<BusinessDashboardResponse>("/api/proxy/business/overview", { workspaceId: wsId }),

  getInventory: (wsId: string, params: { search?: string; stock_filter?: string; include_inactive?: boolean } = {}) => {
    const qs = new URLSearchParams();
    if (params.search) qs.set("search", params.search);
    if (params.stock_filter) qs.set("stock_filter", params.stock_filter);
    if (params.include_inactive) qs.set("include_inactive", "true");
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiRequest<{
      items: InventoryItemRecord[];
      summary: BusinessDashboardResponse["inventory_summary"];
    }>(`/api/proxy/business/inventory${suffix}`, { workspaceId: wsId });
  },
  createInventoryItem: (
    wsId: string,
    payload: {
      sku: string;
      name: string;
      description?: string;
      unit?: string;
      unit_cost_minor: number;
      selling_price_minor: number;
      gst_rate_bps?: number;
      quantity_on_hand: number;
      reorder_level: number;
    }
  ) =>
    apiRequest<{ item: InventoryItemRecord }>("/api/proxy/business/inventory", {
      method: "POST",
      workspaceId: wsId,
      body: JSON.stringify(payload),
    }),
  adjustStock: (
    wsId: string,
    itemId: string,
    payload: { quantity_delta: number; movement_type?: string; unit_cost_minor?: number; notes?: string }
  ) =>
    apiRequest<{ item: InventoryItemRecord; movement: InventoryMovementRecord }>(
      `/api/proxy/business/inventory/${encodeURIComponent(itemId)}/adjust`,
      { method: "POST", workspaceId: wsId, body: JSON.stringify(payload) }
    ),
  listInventoryMovements: (wsId: string, itemId?: string) => {
    const qs = itemId ? `?item_id=${encodeURIComponent(itemId)}` : "";
    return apiRequest<{ movements: InventoryMovementRecord[] }>(
      `/api/proxy/business/inventory/movements${qs}`,
      { workspaceId: wsId }
    );
  },

  listSales: (
    wsId: string,
    params: { payment_status?: string; status?: string; search?: string } = {}
  ) => {
    const qs = new URLSearchParams();
    if (params.payment_status) qs.set("payment_status", params.payment_status);
    if (params.status) qs.set("status", params.status);
    if (params.search) qs.set("search", params.search);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiRequest<{ sales: BusinessSaleRecord[] }>(`/api/proxy/business/sales${suffix}`, {
      workspaceId: wsId,
    });
  },
  getSalesReport: (wsId: string, granularity: "daily" | "weekly" | "monthly" = "daily", days = 30) =>
    apiRequest<{
      granularity: string;
      summary: {
        completed_orders: number;
        reversed_orders: number;
        taxable_revenue_minor: number;
        tax_collected_minor: number;
        net_sales_minor: number;
        collected_minor: number;
        receivable_minor: number;
        cogs_minor: number;
        gross_profit_minor: number;
      };
      line_series: Array<{
        period: string;
        taxable_revenue: number;
        net_sales: number;
        cogs: number;
        gross_profit: number;
        orders: number;
      }>;
    }>(`/api/proxy/business/sales/report?granularity=${granularity}&days=${days}`, {
      workspaceId: wsId,
    }),
  createSale: (
    wsId: string,
    payload: {
      party_id?: string;
      account_id?: string;
      payment_mode: string;
      payment_status: "paid" | "partial" | "unpaid";
      paid_amount_minor?: number;
      discount_amount_minor?: number;
      create_invoice?: boolean;
      supply_type?: "intra_state" | "inter_state";
      notes?: string;
      items: Array<{
        inventory_item_id?: string;
        item_name?: string;
        quantity: number;
        unit_price_minor?: number;
        discount_minor?: number;
        gst_rate_bps?: number;
      }>;
    }
  ) =>
    apiRequest<{ sale: BusinessSaleRecord }>("/api/proxy/business/sales", {
      method: "POST",
      workspaceId: wsId,
      headers: { "Idempotency-Key": makeIdempotencyKey("biz-sale") },
      body: JSON.stringify(payload),
    }),
  reverseSale: (wsId: string, saleId: string, reason?: string) =>
    apiRequest<{ sale: BusinessSaleRecord }>(
      `/api/proxy/business/sales/${encodeURIComponent(saleId)}/reverse`,
      { method: "POST", workspaceId: wsId, body: JSON.stringify({ reason }) }
    ),

  listParties: (wsId: string, params: { party_type?: string; search?: string; include_archived?: boolean } = {}) => {
    const qs = new URLSearchParams();
    if (params.party_type) qs.set("party_type", params.party_type);
    if (params.search) qs.set("search", params.search);
    if (params.include_archived) qs.set("include_archived", "true");
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiRequest<{ parties: BusinessPartyRecord[] }>(`/api/proxy/business/parties${suffix}`, {
      workspaceId: wsId,
    });
  },
  createParty: (
    wsId: string,
    payload: {
      name: string;
      party_type: "customer" | "supplier";
      phone?: string;
      email?: string;
      gstin?: string;
      address?: string;
    }
  ) =>
    apiRequest<{ party: BusinessPartyRecord }>("/api/proxy/business/parties", {
      method: "POST",
      workspaceId: wsId,
      body: JSON.stringify(payload),
    }),
  archiveParty: (wsId: string, partyId: string) =>
    apiRequest<{ party: BusinessPartyRecord }>(
      `/api/proxy/business/parties/${encodeURIComponent(partyId)}/archive`,
      { method: "POST", workspaceId: wsId }
    ),
  getPartyLedger: (wsId: string, partyId: string) =>
    apiRequest<{
      party: BusinessPartyRecord;
      invoices: BusinessInvoiceRecord[];
      sales: BusinessSaleRecord[];
      payments: Array<{
        id: string;
        invoice_id: string;
        amount_minor: number;
        payment_mode: string;
        reference?: string | null;
        paid_at?: string | null;
      }>;
    }>(`/api/proxy/business/parties/${encodeURIComponent(partyId)}/ledger`, {
      workspaceId: wsId,
    }),

  listInvoices: (wsId: string, params: { invoice_type?: string; status?: string; search?: string } = {}) => {
    const qs = new URLSearchParams();
    if (params.invoice_type) qs.set("invoice_type", params.invoice_type);
    if (params.status) qs.set("status", params.status);
    if (params.search) qs.set("search", params.search);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiRequest<BusinessInvoiceRecord[]>(`/api/proxy/business/invoices${suffix}`, {
      workspaceId: wsId,
    });
  },
  createInvoice: (
    wsId: string,
    payload: {
      party_id: string;
      invoice_number: string;
      invoice_type: "receivable" | "payable";
      supply_type: "intra_state" | "inter_state";
      gst_rate_bps: number;
      due_date: string;
      discount_amount_minor?: number;
      status?: "draft" | "issued";
      notes?: string;
      items: Array<{
        inventory_item_id?: string;
        description: string;
        quantity: number;
        unit_price_minor: number;
      }>;
    }
  ) =>
    apiRequest<{ invoice: BusinessInvoiceRecord }>("/api/proxy/business/invoices", {
      method: "POST",
      workspaceId: wsId,
      headers: { "Idempotency-Key": makeIdempotencyKey("biz-inv") },
      body: JSON.stringify(payload),
    }),
  recordInvoicePayment: (
    wsId: string,
    invoiceId: string,
    payload: {
      amount_minor: number;
      account_id?: string;
      payment_mode: string;
      reference?: string;
      notes?: string;
    }
  ) =>
    apiRequest<{ invoice: BusinessInvoiceRecord }>(
      `/api/proxy/business/invoices/${encodeURIComponent(invoiceId)}/payments`,
      {
        method: "POST",
        workspaceId: wsId,
        headers: { "Idempotency-Key": makeIdempotencyKey("biz-inv-pay") },
        body: JSON.stringify(payload),
      }
    ),
  updateInvoiceStatus: (wsId: string, invoiceId: string, status: "issued" | "cancelled" | "overdue") =>
    apiRequest<{ invoice: BusinessInvoiceRecord }>(
      `/api/proxy/business/invoices/${encodeURIComponent(invoiceId)}/status`,
      { method: "PATCH", workspaceId: wsId, body: JSON.stringify({ status }) }
    ),
  getAgingReport: (wsId: string) =>
    apiRequest<{
      receivables_buckets_minor: Record<string, number>;
      payables_buckets_minor: Record<string, number>;
      receivables_aging: Array<Record<string, unknown>>;
      payables_aging: Array<Record<string, unknown>>;
    }>("/api/proxy/business/aging-report", { workspaceId: wsId }),

  getProfitLoss: (wsId: string, periodDays = 30, basis: "accrual" | "cash" = "accrual") =>
    apiRequest<BusinessPnlResponse>(
      `/api/proxy/business/profit-loss?period_days=${periodDays}&basis=${basis}`,
      { workspaceId: wsId }
    ),
  getCashFlowProjection: (wsId: string, periodDays = 30, reserveThresholdMinor = 2_500_000) =>
    apiRequest<BusinessCashFlowResponse>(
      `/api/proxy/business/cashflow-projection?period_days=${periodDays}&reserve_threshold_minor=${reserveThresholdMinor}`,
      { workspaceId: wsId }
    ),
  getIntelligence: (wsId: string) =>
    apiRequest<BusinessIntelligenceResponse>("/api/proxy/business/intelligence", { workspaceId: wsId }),
};

// ==============================================================================
// T6: MULTI-AGENT AI ASSISTANT, MINOR LEARNING & BANK STATEMENT IMPORT
// ==============================================================================

export interface AssistantEvidenceItem {
  label: string;
  value: string;
  source_tool: string;
  agent_name: string;
  note?: string | null;
}

export interface AssistantRecommendationItem {
  title: string;
  description: string;
  severity: "high" | "medium" | "low" | "info";
  action_route?: string | null;
  estimated_impact?: string | null;
}

export interface AssistantChartData {
  title: string;
  chart_type: "line";
  x_key: string;
  series: Array<{ key: string; label: string }>;
  points: Array<Record<string, unknown>>;
}

export interface AssistantChatResponse {
  conversation_id: string;
  message_id: string;
  answer: string;
  agents_used: string[];
  evidence: AssistantEvidenceItem[];
  recommendations: AssistantRecommendationItem[];
  suggested_actions: Array<{ label: string; route: string }>;
  chart_data?: AssistantChartData | null;
  warnings: string[];
  data_as_of: string;
  ai_provider_mode: "gemini" | "deterministic_fallback";
  model_used?: string | null;
  status: "success" | "insufficient_data" | "gemini_unavailable" | "blocked";
}

export interface AssistantConversationSummary {
  id: string;
  workspace_id: string;
  title: string;
  is_archived: boolean;
  created_at: string;
  updated_at: string;
  message_count: number;
}

export interface AssistantStatusResponse {
  configured: boolean;
  available: boolean;
  provider: string;
  model?: string | null;
  read_only: boolean;
  supported_workspaces: string[];
  agents_count: number;
  tools_count: number;
  message: string;
}

export const assistantApi = {
  getStatus: (wsId: string) =>
    apiRequest<AssistantStatusResponse>("/api/proxy/assistant/status", { workspaceId: wsId }),
  getSuggestions: (wsId: string) =>
    apiRequest<{
      workspace_id: string;
      workspace_type: WorkspaceType;
      greeting: string;
      suggestions: string[];
    }>("/api/proxy/assistant/suggestions", { workspaceId: wsId }),
  listConversations: (wsId: string, includeArchived = false) =>
    apiRequest<{ conversations: AssistantConversationSummary[] }>(
      `/api/proxy/assistant/conversations?include_archived=${includeArchived ? "true" : "false"}`,
      { workspaceId: wsId }
    ),
  createConversation: (wsId: string, title?: string) =>
    apiRequest<{ conversation: AssistantConversationSummary }>("/api/proxy/assistant/conversations", {
      method: "POST",
      workspaceId: wsId,
      body: JSON.stringify({ title }),
    }),
  getConversationDetail: (wsId: string, conversationId: string) =>
    apiRequest<{
      conversation: AssistantConversationSummary;
      messages: Array<{
        id: string;
        role: "user" | "assistant" | "system";
        content: string;
        structured_response?: AssistantChatResponse | null;
        created_at: string;
      }>;
    }>(`/api/proxy/assistant/conversations/${encodeURIComponent(conversationId)}`, {
      workspaceId: wsId,
    }),
  archiveConversation: (wsId: string, conversationId: string) =>
    apiRequest<{ conversation: AssistantConversationSummary }>(
      `/api/proxy/assistant/conversations/${encodeURIComponent(conversationId)}/archive`,
      { method: "POST", workspaceId: wsId }
    ),
  deleteConversation: (wsId: string, conversationId: string) =>
    apiRequest<{ success: boolean }>(
      `/api/proxy/assistant/conversations/${encodeURIComponent(conversationId)}`,
      { method: "DELETE", workspaceId: wsId }
    ),
  chat: (
    wsId: string,
    payload: { message: string; conversation_id?: string | null; allow_external_ai?: boolean }
  ) =>
    apiRequest<AssistantChatResponse>("/api/proxy/assistant/chat", {
      method: "POST",
      workspaceId: wsId,
      body: JSON.stringify(payload),
    }),
};

export interface LearningModuleRecord {
  slug: string;
  order: number;
  title: string;
  summary: string;
  reading_minutes: number;
  lesson_points: string[];
  key_takeaway: string;
  quiz: Array<{ id: string; question: string; options: string[] }>;
  progress: {
    completed: boolean;
    score_pct: number;
    attempts: number;
    completed_at?: string | null;
  };
}

export interface LearningModulesResponse {
  workspace_id: string;
  summary: {
    total_modules: number;
    completed_modules: number;
    completion_pct: number;
    average_score_pct: number;
    next_recommended_slug?: string | null;
  };
  achievements: Array<{ id: string; title: string; description: string; unlocked: boolean }>;
  modules: LearningModuleRecord[];
  glossary: Array<{ term: string; definition: string }>;
}

export interface QuizSubmitResponse {
  module_slug: string;
  module_title: string;
  score_pct: number;
  correct_answers: number;
  total_questions: number;
  passed: boolean;
  question_results: Array<{
    question_id: string;
    selected_index: number;
    correct_index: number;
    is_correct: boolean;
    explanation: string;
  }>;
  summary: LearningModulesResponse["summary"];
  achievements: LearningModulesResponse["achievements"];
}

export const learningApi = {
  getModules: (wsId: string) =>
    apiRequest<LearningModulesResponse>("/api/proxy/learning/modules", { workspaceId: wsId }),
  submitQuiz: (wsId: string, moduleSlug: string, answers: number[]) =>
    apiRequest<QuizSubmitResponse>(
      `/api/proxy/learning/modules/${encodeURIComponent(moduleSlug)}/quiz`,
      { method: "POST", workspaceId: wsId, body: JSON.stringify({ answers }) }
    ),
};

export interface ImportPreviewRow {
  row_index: number;
  date: string;
  payee_merchant: string;
  amount_minor: number;
  direction: "debit" | "credit";
  upi_ref?: string | null;
  vpa?: string | null;
  duplicate_status: "new" | "exact_duplicate" | "ambiguous_duplicate";
  duplicate_reason?: string | null;
  suggested_category?: string | null;
  confidence?: number;
  needs_category_review?: boolean;
  explanation?: string | null;
}

export interface ImportPreviewResponse {
  ingest_id: string;
  status: string;
  file_name: string;
  detected_bank: string;
  statement_period?: { start_date: string; end_date: string } | null;
  account_id: string;
  account_posted_balance_minor: number;
  recommended_apply_to_balance: boolean;
  total_rows: number;
  new_rows_count: number;
  exact_duplicate_count: number;
  ambiguous_duplicate_count: number;
  rows: ImportPreviewRow[];
}

export interface ImportHistoryItem {
  id: string;
  ingest_id?: string;
  account_id?: string | null;
  file_name: string;
  file_type: string;
  bank_detected: string;
  apply_to_balance: boolean;
  total_rows: number;
  row_count: number;
  duplicate_count: number;
  ambiguous_count: number;
  status: string;
  confirmed_at?: string | null;
  reversed_at?: string | null;
  created_at: string;
}

export const importApi = {
  uploadPreview: (wsId: string, file: File, accountId?: string, bankOverride?: string) => {
    const fd = new FormData();
    fd.append("file", file);
    if (accountId) fd.append("account_id", accountId);
    if (bankOverride) fd.append("bank_override", bankOverride);
    fd.append("dry_run", "true");
    return apiRequest<ImportPreviewResponse>("/api/proxy/ingest/upload", {
      method: "POST",
      workspaceId: wsId,
      body: fd,
    });
  },
  confirmBatch: (
    wsId: string,
    ingestId: string,
    payload: {
      apply_to_balance: boolean;
      skip_exact_duplicates: boolean;
      ambiguous_decisions?: Record<string, "include" | "skip">;
    }
  ) =>
    apiRequest<Record<string, unknown>>(
      `/api/proxy/ingest/${encodeURIComponent(ingestId)}/confirm`,
      {
        method: "POST",
        workspaceId: wsId,
        headers: { "Idempotency-Key": makeIdempotencyKey("ingest-confirm") },
        body: JSON.stringify(payload),
      }
    ),
  getHistory: (wsId: string) =>
    apiRequest<{ items?: ImportHistoryItem[] } | ImportHistoryItem[]>("/api/proxy/ingest/history", {
      workspaceId: wsId,
    }),
  reverseBatch: (wsId: string, ingestId: string, reason = "Reversed from Import Center") =>
    apiRequest<Record<string, unknown>>(
      `/api/proxy/ingest/${encodeURIComponent(ingestId)}/reverse`,
      {
        method: "POST",
        workspaceId: wsId,
        headers: { "Idempotency-Key": makeIdempotencyKey("ingest-rev") },
        body: JSON.stringify({ reason }),
      }
    ),
};

export interface BankingInstitution {
  code: string;
  name: string;
  ifsc_prefix: string;
  supports_account_discovery: boolean;
  supports_statement_import: boolean;
  supported_account_types: string[];
  integration_mode: string;
}

export interface BankingDiscoveredAccount {
  institution_code: string;
  bank_name: string;
  account_name: string;
  account_number_mask: string;
  suggested_account_type: string;
  supports_auto_classification: boolean;
  available_balance_minor: number;
  posted_balance_minor: number;
  currency: string;
  integration_provider: string;
  external_account_ref: string;
  retrieved_at: string;
}

export const bankingApi = {
  getInstitutions: () =>
    apiRequest<{
      supported_account_types: string[];
      supported_ownership_types: AccountOwnershipType[];
      institutions: BankingInstitution[];
    }>("/api/proxy/banking/institutions"),
  discover: (payload: {
    institution_code: string;
    account_number_hint: string;
    account_type?: string;
    opening_balance_minor?: number;
  }) =>
    apiRequest<{
      requires_explicit_ownership_classification: boolean;
      accounts: BankingDiscoveredAccount[];
    }>("/api/proxy/banking/discover", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  connectAccounts: (
    wsId: string,
    payload: {
      accounts: Array<{
        account_name: string;
        bank_name: string;
        account_number_mask: string;
        account_type: string;
        ownership_type: AccountOwnershipType;
        initial_balance_minor: number;
        integration_provider?: string;
        external_account_ref?: string;
      }>;
      mark_onboarding_complete?: boolean;
    }
  ) =>
    apiRequest<{
      connected_count: number;
      onboarding_completed: boolean;
      accounts: WorkspaceAccount[];
    }>(`/api/proxy/banking/workspaces/${encodeURIComponent(wsId)}/connect`, {
      method: "POST",
      workspaceId: wsId,
      headers: { "Idempotency-Key": makeIdempotencyKey("bank-connect") },
      body: JSON.stringify(payload),
    }),
};

export const demoApi = {
  seed: (wsId: string) =>
    apiRequest<{ success: boolean; workspace_id: string; account_id?: string; is_demo: boolean; message: string }>(
      "/api/proxy/demo/seed",
      { method: "POST", workspaceId: wsId }
    ),
  clear: (wsId: string) =>
    apiRequest<{ success: boolean; removed_accounts: number; removed_transactions: number }>(
      "/api/proxy/demo/clear",
      { method: "DELETE", workspaceId: wsId }
    ),
};

export interface FamilyContributionRecord {
  id: string;
  shared_expense_id?: string | null;
  member_user_id?: string | null;
  member_name: string;
  member_role: string;
  target_share_minor: number;
  target_share: number;
  contributed_minor: number;
  contributed: number;
  remaining_minor: number;
  status: "pending" | "partial" | "settled" | string;
  contributed_at?: string | null;
  notes?: string | null;
}

export interface FamilySharedExpenseRecord {
  id: string;
  title: string;
  category_name: string;
  account_id?: string | null;
  paid_by_name: string;
  total_amount_minor: number;
  total_amount: number;
  contributed_minor: number;
  contributed: number;
  remaining_minor: number;
  split_mode: string;
  status: "active" | "settled" | string;
  expense_date: string;
  notes?: string | null;
  contributions: FamilyContributionRecord[];
}

export interface FamilyOverviewResponse {
  workspace_id: string;
  workspace_name: string;
  shared_accounts: WorkspaceAccount[];
  family_balance_minor: number;
  family_balance: number;
  members: Array<{ user_id: string; name: string; email: string; role: string; source: string }>;
  linked_minors_count: number;
  member_contributions_summary: Array<{
    member_name: string;
    member_role: string;
    total_share_minor: number;
    total_contributed_minor: number;
    pending_minor: number;
    contributions_count: number;
    total_share: number;
    total_contributed: number;
    pending: number;
  }>;
  shared_expenses: FamilySharedExpenseRecord[];
  standalone_contributions: Array<{
    id: string;
    member_name: string;
    member_role: string;
    target_share_minor: number;
    contributed_minor: number;
    status: string;
    notes?: string | null;
    created_at: string;
  }>;
  summary: {
    total_shared_expenses_minor: number;
    total_shared_expenses: number;
    total_contributed_minor: number;
    total_contributed: number;
    total_pending_minor: number;
    total_pending: number;
    shared_accounts_count: number;
    members_tracked: number;
  };
}

export const familyApi = {
  getOverview: (wsId: string) =>
    apiRequest<FamilyOverviewResponse>("/api/proxy/family/overview", { workspaceId: wsId }),
  addMember: (
    wsId: string,
    payload: { full_name: string; role?: string; monthly_contribution_target_minor?: number }
  ) =>
    apiRequest<Record<string, unknown>>("/api/proxy/family/members", {
      method: "POST",
      workspaceId: wsId,
      body: JSON.stringify(payload),
    }),
  createSharedExpense: (
    wsId: string,
    payload: {
      title: string;
      category_name?: string;
      total_amount_minor: number;
      account_id?: string | null;
      paid_by_name?: string;
      split_mode?: "equal" | "custom" | "percentage";
      notes?: string;
      shares: Array<{
        member_name: string;
        member_role?: string;
        target_share_minor?: number;
        already_contributed_minor?: number;
      }>;
    }
  ) =>
    apiRequest<Record<string, unknown>>("/api/proxy/family/shared-expenses", {
      method: "POST",
      workspaceId: wsId,
      body: JSON.stringify(payload),
    }),
  recordContribution: (wsId: string, contributionId: string, amountMinor: number, notes?: string) =>
    apiRequest<Record<string, unknown>>(
      `/api/proxy/family/contributions/${encodeURIComponent(contributionId)}/record`,
      {
        method: "POST",
        workspaceId: wsId,
        body: JSON.stringify({ amount_minor: amountMinor, notes }),
      }
    ),
};

export interface DiscoveredBankAccount {
  account_ref: string;
  bank_name: string;
  account_type: string;
  masked_number: string;
  ifsc_code: string;
  fip_id: string;
  is_simulated: boolean;
  provider_label: string;
}

export interface BankConsentRecord {
  id: string;
  workspace_id: string;
  account_id?: string | null;
  provider_name: string;
  is_simulated: boolean;
  bank_name: string;
  account_type: string;
  account_holder_name?: string | null;
  ifsc_code?: string | null;
  nickname?: string | null;
  consent_handle: string;
  redirect_url?: string | null;
  discovered_accounts: DiscoveredBankAccount[];
  selected_account_ref?: string | null;
  selected_account_mask?: string | null;
  status: "pending" | "approved" | "rejected" | "expired" | "revoked" | "failed";
  error_reason?: string | null;
  last_synced_at?: string | null;
  expires_at: string;
  created_at: string;
}

export const aaApi = {
  discover: (wsId: string, payload: { bank_name: string; account_type: string }) =>
    apiRequest<{
      provider_name: string;
      is_simulated: boolean;
      notice: string;
      accounts: DiscoveredBankAccount[];
    }>("/api/proxy/ingest/account-aggregator/discover", {
      method: "POST",
      workspaceId: wsId,
      body: JSON.stringify(payload),
    }),
  listConsents: (wsId: string) =>
    apiRequest<BankConsentRecord[]>("/api/proxy/ingest/account-aggregator/consents", {
      workspaceId: wsId,
    }),
  initiateConsent: (
    wsId: string,
    payload: {
      bank_name: string;
      account_type: string;
      selected_account_ref?: string;
      selected_account_mask?: string;
      account_holder_name?: string;
      ifsc_code?: string;
      nickname?: string;
      account_id?: string;
      phone_number?: string;
    }
  ) =>
    apiRequest<BankConsentRecord>("/api/proxy/ingest/account-aggregator/consent", {
      method: "POST",
      workspaceId: wsId,
      body: JSON.stringify(payload),
    }),
  decideConsent: (
    wsId: string,
    consentId: string,
    payload: {
      decision: "approved" | "rejected" | "expired" | "failed";
      selected_account_ref?: string;
      selected_account_mask?: string;
      reason?: string;
    }
  ) =>
    apiRequest<BankConsentRecord>(
      `/api/proxy/ingest/account-aggregator/consent/${encodeURIComponent(consentId)}/decision`,
      {
        method: "POST",
        workspaceId: wsId,
        body: JSON.stringify(payload),
      }
    ),
  syncConsent: (wsId: string, consentId: string) =>
    apiRequest<{
      success: boolean;
      provider: string;
      is_simulated: boolean;
      ingest_id: string;
      inserted_count: number;
      duplicate_count: number;
      needs_review_count: number;
      account: WorkspaceAccount;
      consent: BankConsentRecord;
      message: string;
    }>(`/api/proxy/ingest/account-aggregator/consent/${encodeURIComponent(consentId)}/sync`, {
      method: "POST",
      workspaceId: wsId,
    }),
  revokeConsent: (wsId: string, consentId: string) =>
    apiRequest<BankConsentRecord>(
      `/api/proxy/ingest/account-aggregator/consent/${encodeURIComponent(consentId)}/revoke`,
      {
        method: "POST",
        workspaceId: wsId,
      }
    ),
};


// =====================================================================
// FinSight v2.0 Intelligence APIs (Digital Twin, Proactive, Receipts, Health, Parental Risk)
// =====================================================================

export interface SimulationPreviewPayload {
  scenario_type: string;
  horizon_days: 7 | 30 | 90 | 180 | 365;
  title?: string;
  amount_rupees?: number;
  monthly_delta_rupees?: number;
  pct_change?: number;
  delay_days?: number;
}

export interface SimulationPreviewResult {
  workspace_id: string;
  workspace_type: string;
  title: string;
  scenario_type: string;
  horizon_days: number;
  read_only_guaranteed: boolean;
  baseline_projection: {
    starting_balance_minor: number;
    starting_balance: number;
    ending_balance_minor: number;
    ending_balance: number;
    runway_days: number;
  };
  alternative_projection: {
    ending_balance_minor: number;
    ending_balance: number;
    runway_days: number;
  };
  financial_impact: {
    delta_end_balance_minor: number;
    delta_end_balance: number;
    runway_days_baseline: number;
    runway_days_scenario: number;
  };
  timeline: Array<{
    day: number;
    date: string;
    baseline_balance: number;
    scenario_balance: number;
  }>;
  risk_factors: Array<{ code: string; severity: string; message: string }>;
  suggested_alternatives: string[];
  data_sufficiency: { status: string; distinct_days: number; tx_count: number; reason: string };
}

export const simulationApi = {
  getTemplates: (wsId: string) =>
    apiRequest<{
      workspace_id: string;
      workspace_type: string;
      templates: Array<{
        id: string;
        title: string;
        scenario_type: string;
        description: string;
        default_params: Record<string, unknown>;
      }>;
    }>("/api/proxy/simulation/templates", { workspaceId: wsId }),
  preview: (wsId: string, payload: SimulationPreviewPayload) =>
    apiRequest<SimulationPreviewResult>("/api/proxy/simulation/preview", {
      method: "POST",
      workspaceId: wsId,
      body: JSON.stringify(payload),
    }),
  compare: (wsId: string, horizon_days: 7 | 30 | 90 | 180 | 365, scenarios: SimulationPreviewPayload[]) =>
    apiRequest<{ workspace_id: string; horizon_days: number; scenarios: SimulationPreviewResult[] }>(
      "/api/proxy/simulation/compare",
      {
        method: "POST",
        workspaceId: wsId,
        body: JSON.stringify({ horizon_days, scenarios }),
      }
    ),
  save: (wsId: string, title: string, scenario: SimulationPreviewPayload) =>
    apiRequest<{ id: string; title: string }>("/api/proxy/simulation/scenarios", {
      method: "POST",
      workspaceId: wsId,
      body: JSON.stringify({ title, scenario }),
    }),
  listSaved: (wsId: string) =>
    apiRequest<{ workspace_id: string; scenarios: Array<Record<string, unknown>> }>(
      "/api/proxy/simulation/scenarios",
      { workspaceId: wsId }
    ),
};

export interface ProactiveInsightRecord {
  id: string;
  workspace_id: string;
  insight_type: string;
  priority: "low" | "medium" | "high" | "critical";
  title: string;
  summary: string;
  why_it_matters: string;
  recommended_action: string;
  confidence: number;
  status: string;
  created_at?: string | null;
}

export const proactiveApi = {
  getInsights: (wsId: string, refresh = true) =>
    apiRequest<{ workspace_id: string; total: number; insights: ProactiveInsightRecord[] }>(
      `/api/proxy/proactive/insights?refresh=${refresh ? "true" : "false"}`,
      { workspaceId: wsId }
    ),
  dismiss: (wsId: string, insightId: string) =>
    apiRequest<ProactiveInsightRecord>(
      `/api/proxy/proactive/insights/${encodeURIComponent(insightId)}/dismiss`,
      { method: "POST", workspaceId: wsId }
    ),
  resolve: (wsId: string, insightId: string) =>
    apiRequest<ProactiveInsightRecord>(
      `/api/proxy/proactive/insights/${encodeURIComponent(insightId)}/resolve`,
      { method: "POST", workspaceId: wsId }
    ),
};

export interface ReceiptRecord {
  id: string;
  workspace_id: string;
  transaction_id?: string | null;
  file_name: string;
  mime_type: string;
  merchant_name?: string | null;
  total_minor: number;
  total: number;
  extraction_provider?: string | null;
  extraction_confidence?: number | null;
  status: string;
  items: Array<{
    id: string;
    item_name: string;
    quantity: number;
    total_minor: number;
    total: number;
    suggested_category_id?: string | null;
    confirmed_category_id?: string | null;
    needs_review: boolean;
  }>;
}

export const receiptsApi = {
  list: (wsId: string) =>
    apiRequest<{ workspace_id: string; receipts: ReceiptRecord[] }>("/api/proxy/receipts", {
      workspaceId: wsId,
    }),
  upload: async (wsId: string, file: File, aiConsent: boolean, rawTextHint?: string) => {
    const form = new FormData();
    form.append("file", file);
    form.append("ai_consent_granted", aiConsent ? "true" : "false");
    if (rawTextHint) form.append("raw_text_hint", rawTextHint);
    const resp = await fetch("/api/proxy/receipts/upload", {
      method: "POST",
      headers: { "X-Workspace-ID": wsId },
      body: form,
    });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({ detail: "Receipt upload failed" }));
      throw new ApiError(resp.status, err.detail || "Receipt upload failed");
    }
    return (await resp.json()) as ReceiptRecord;
  },
  matchCandidates: (wsId: string, receiptId: string) =>
    apiRequest<{
      receipt_id: string;
      candidates: Array<{
        transaction_id: string;
        payee_merchant: string;
        amount_minor: number;
        amount: number;
        date: string;
        match_score: number;
        reasons: string[];
      }>;
    }>(`/api/proxy/receipts/${encodeURIComponent(receiptId)}/match-candidates`, { workspaceId: wsId }),
  confirm: (
    wsId: string,
    receiptId: string,
    payload: {
      transaction_id?: string;
      item_categories?: Record<string, string>;
      allocations?: Array<{ category_id: string; amount_minor: number; note?: string }>;
    }
  ) =>
    apiRequest<ReceiptRecord>(`/api/proxy/receipts/${encodeURIComponent(receiptId)}/confirm`, {
      method: "POST",
      workspaceId: wsId,
      body: JSON.stringify(payload),
    }),
  remove: (wsId: string, receiptId: string) =>
    apiRequest<{ deleted: boolean }>(`/api/proxy/receipts/${encodeURIComponent(receiptId)}`, {
      method: "DELETE",
      workspaceId: wsId,
    }),
};

export const parentRiskApi = {
  assessMinorRisk: (wsId: string, minorWsId: string, amountMinor: number, payeeMerchant: string) =>
    apiRequest<{
      risk_score: number;
      risk_level: string;
      classification: string;
      triggered_rules: string[];
      explanation: string;
      recommended_action: string;
    }>(
      `/api/proxy/workspaces/${encodeURIComponent(wsId)}/parent/minors/${encodeURIComponent(
        minorWsId
      )}/risk-assessment?amount_minor=${amountMinor}&payee_merchant=${encodeURIComponent(payeeMerchant)}`,
      { workspaceId: wsId }
    ),
};
