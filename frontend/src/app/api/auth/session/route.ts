import { NextRequest, NextResponse } from "next/server";
import {
  ACCESS_COOKIE,
  clearSessionCookies,
  CSRF_COOKIE,
  getBackendApiBase,
  REFRESH_COOKIE,
  setCsrfCookie,
  setSessionCookies,
  WORKSPACE_COOKIE,
} from "@/lib/server-auth";

async function fetchMe(accessToken: string) {
  return fetch(`${getBackendApiBase()}/auth/me`, {
    headers: { Authorization: `Bearer ${accessToken}` },
    cache: "no-store",
  });
}

export async function GET(request: NextRequest) {
  let accessToken = request.cookies.get(ACCESS_COOKIE)?.value;
  const refreshToken = request.cookies.get(REFRESH_COOKIE)?.value;
  const cookieWsId = request.cookies.get(WORKSPACE_COOKIE)?.value;
  const existingCsrf = request.cookies.get(CSRF_COOKIE)?.value;

  if (!accessToken && !refreshToken) {
    const res = NextResponse.json({ authenticated: false }, { status: 401 });
    setCsrfCookie(res, existingCsrf);
    return res;
  }

  try {
    let meRes = accessToken ? await fetchMe(accessToken) : null;
    let refreshedAccessToken: string | undefined;

    if ((!meRes || meRes.status === 401) && refreshToken) {
      const refRes = await fetch(`${getBackendApiBase()}/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: refreshToken }),
        cache: "no-store",
      });
      if (refRes.ok) {
        const refData = await refRes.json();
        refreshedAccessToken = refData.access_token;
        accessToken = refreshedAccessToken;
        if (accessToken) {
          meRes = await fetchMe(accessToken);
        }
      }
    }

    if (!meRes || !meRes.ok || !accessToken) {
      const res = NextResponse.json(
        { authenticated: false, detail: "Session invalid or expired" },
        { status: 401 }
      );
      clearSessionCookies(res);
      return res;
    }

    const meData = await meRes.json();
    const workspaces = Array.isArray(meData.workspaces) ? meData.workspaces : [];
    const matchedWs = workspaces.find((w: { id: string }) => w.id === cookieWsId);
    const activeWs =
      matchedWs ||
      workspaces.find((w: { workspace_type?: string }) => w.workspace_type === "personal") ||
      workspaces[0] ||
      null;

    const response = NextResponse.json({
      authenticated: true,
      user: {
        id: meData.id,
        email: meData.email,
        full_name: meData.full_name,
        role: meData.role,
        phone_number: meData.phone_number,
        is_totp_enabled: meData.is_totp_enabled,
        onboarding_completed_at: meData.onboarding_completed_at ?? null,
        onboarding_status: meData.onboarding_status || "completed",
        onboarding_step: meData.onboarding_step ?? 7,
        onboarding_metadata: meData.onboarding_metadata || {},
      },
      workspaces,
      accounts: meData.accounts || [],
      needsOnboarding: Boolean(meData.needs_onboarding),
      hasDemoAccounts: Boolean(meData.has_demo_accounts),
      hasRealAccounts: Boolean(meData.has_real_accounts),
      activeWorkspaceId: activeWs?.id ?? null,
    });

    if (refreshedAccessToken || (activeWs && activeWs.id !== cookieWsId) || !existingCsrf) {
      setSessionCookies(response, {
        accessToken,
        workspaceId: activeWs?.id ?? null,
        csrfToken: existingCsrf,
      });
    }

    return response;
  } catch {
    return NextResponse.json(
      { authenticated: false, detail: "Backend authentication service unavailable" },
      { status: 503 }
    );
  }
}
