import { NextRequest, NextResponse } from "next/server";
import {
  CSRF_COOKIE,
  getBackendApiBase,
  setSessionCookies,
  verifyCsrf,
  verifySameOrigin,
} from "@/lib/server-auth";

export async function POST(request: NextRequest) {
  if (!verifySameOrigin(request)) {
    return NextResponse.json({ detail: "Cross-origin request forbidden" }, { status: 403 });
  }
  if (request.cookies.get(CSRF_COOKIE)?.value && !verifyCsrf(request)) {
    return NextResponse.json({ detail: "Invalid CSRF token" }, { status: 403 });
  }

  let body: {
    phone_number?: string;
    challenge_id?: string;
    challenge_token?: string;
    otp_code?: string;
    totp_code?: string;
  };
  try {
    body = await request.json();
  } catch {
    return NextResponse.json({ detail: "Invalid request payload" }, { status: 400 });
  }

  const headers: Record<string, string> = { "Content-Type": "application/json" };
  const forwardedFor = request.headers.get("x-forwarded-for");
  if (forwardedFor) {
    headers["X-Forwarded-For"] = forwardedFor;
  }

  try {
    const backendRes = await fetch(`${getBackendApiBase()}/auth/otp/verify-login`, {
      method: "POST",
      headers,
      body: JSON.stringify({
        phone_number: body.phone_number || "",
        challenge_id: body.challenge_id || body.challenge_token || "",
        challenge_token: body.challenge_token || body.challenge_id || "",
        otp_code: body.otp_code || "",
        ...(body.totp_code ? { totp_code: body.totp_code } : {}),
      }),
      cache: "no-store",
    });

    const data = await backendRes.json().catch(() => ({}));
    if (!backendRes.ok) {
      return NextResponse.json(
        { detail: data.detail || "OTP verification failed" },
        { status: backendRes.status }
      );
    }

    const workspaces = Array.isArray(data.workspaces) ? data.workspaces : [];
    const defaultWs =
      workspaces.find((w: { workspace_type?: string }) => w.workspace_type === "personal") ||
      workspaces[0] ||
      null;

    const response = NextResponse.json({
      user: data.user,
      workspaces,
      accounts: data.accounts || [],
      needsOnboarding: Boolean(data.needs_onboarding),
      isNewUser: Boolean(data.is_new_user),
      hasDemoAccounts: Boolean(data.has_demo_accounts),
      hasRealAccounts: Boolean(data.has_real_accounts),
      activeWorkspaceId: defaultWs?.id ?? null,
      is_new_user: Boolean(data.is_new_user),
      onboarding: data.onboarding ?? null,
    });

    setSessionCookies(response, {
      accessToken: data.access_token,
      refreshToken: data.refresh_token,
      workspaceId: defaultWs?.id ?? null,
      csrfToken: request.cookies.get(CSRF_COOKIE)?.value,
    });
    return response;
  } catch {
    return NextResponse.json(
      { detail: "Unable to connect to authentication server" },
      { status: 503 }
    );
  }
}
