export type WorkspaceType = "personal" | "minor" | "parent" | "business";

export interface AuthUser {
  id: string;
  email: string;
  full_name: string;
  role: string;
  phone_number?: string | null;
  is_totp_enabled?: boolean;
}

export interface WorkspaceSummary {
  id: string;
  name: string;
  workspace_type: WorkspaceType;
  role: string;
  currency: string;
  owner_user_id?: string;
}

export interface WorkspaceAccount {
  id: string;
  workspace_id: string;
  account_name: string;
  bank_name: string;
  account_number_mask: string;
  account_type: string;
  available_balance_minor: number;
  posted_balance_minor: number;
  balance: number;
  currency: string;
  is_simulated?: boolean;
}

export interface SessionPayload {
  authenticated: boolean;
  user: AuthUser;
  workspaces: WorkspaceSummary[];
  accounts: WorkspaceAccount[];
  activeWorkspaceId: string | null;
}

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
  const prefix = "upismart_csrf=";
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
      detail = payload.detail || payload.message || detail;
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
    apiRequest<{ user: AuthUser; workspaces: WorkspaceSummary[]; activeWorkspaceId: string | null }>(
      "/api/auth/login",
      { method: "POST", body: JSON.stringify(payload) }
    ),
  register: (payload: { full_name: string; email: string; password: string; phone_number?: string }) =>
    apiRequest<{ user: AuthUser; workspaces: WorkspaceSummary[]; activeWorkspaceId: string | null }>(
      "/api/auth/register",
      { method: "POST", body: JSON.stringify(payload) }
    ),
  requestOtp: (payload: { phone_number: string; purpose: "login" | "register" }) =>
    apiRequest<{
      challenge_token: string;
      masked_phone: string;
      expires_in: number;
      purpose: "login" | "register";
      demo_otp?: string | null;
    }>("/api/auth/otp/request", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  verifyOtpLogin: (payload: { phone_number: string; challenge_token: string; otp_code: string }) =>
    apiRequest<{ user: AuthUser; workspaces: WorkspaceSummary[]; activeWorkspaceId: string | null }>(
      "/api/auth/otp/verify-login",
      { method: "POST", body: JSON.stringify(payload) }
    ),
  verifyOtpRegister: (payload: {
    full_name: string;
    phone_number: string;
    challenge_token: string;
    otp_code: string;
  }) =>
    apiRequest<{ user: AuthUser; workspaces: WorkspaceSummary[]; activeWorkspaceId: string | null }>(
      "/api/auth/otp/verify-register",
      { method: "POST", body: JSON.stringify(payload) }
    ),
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
  create: (payload: { name: string; workspace_type: WorkspaceType; currency?: string }) =>
    apiRequest<WorkspaceSummary>("/api/proxy/workspaces", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getAccounts: (wsId: string) =>
    apiRequest<WorkspaceAccount[]>(`/api/proxy/workspaces/${encodeURIComponent(wsId)}/accounts`, {
      workspaceId: wsId,
    }),
  createAccount: (
    wsId: string,
    payload: {
      account_name: string;
      bank_name: string;
      account_number_mask: string;
      account_type?: string;
      initial_balance_minor?: number;
    }
  ) =>
    apiRequest(`/api/proxy/workspaces/${encodeURIComponent(wsId)}/accounts`, {
      method: "POST",
      workspaceId: wsId,
      body: JSON.stringify(payload),
    }),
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
  type: string;
  title: string;
  message: string;
  severity: string;
  action_url?: string | null;
  is_read: boolean;
  created_at: string;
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
  listNotifications: (wsId?: string | null) =>
    apiRequest<NotificationRecord[]>("/api/proxy/notifications/", { workspaceId: wsId }),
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
    apiRequest<{ items: Array<Record<string, unknown>>; total: number }>(
      "/api/proxy/transactions/?limit=25",
      { workspaceId: wsId }
    ),
};
