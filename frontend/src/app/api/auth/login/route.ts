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
    return NextResponse.json({ detail: "Cross-origin login forbidden" }, { status: 403 });
  }
  if (request.cookies.get(CSRF_COOKIE)?.value && !verifyCsrf(request)) {
    return NextResponse.json({ detail: "Invalid CSRF token" }, { status: 403 });
  }

  let body: { email?: string; password?: string };
  try {
    body = await request.json();
  } catch {
    return NextResponse.json({ detail: "Invalid request payload" }, { status: 400 });
  }

  const email = (body.email || "").trim();
  const password = body.password || "";
  if (!email || !password) {
    return NextResponse.json({ detail: "Email and password are required" }, { status: 422 });
  }

  const form = new URLSearchParams();
  form.set("username", email);
  form.set("password", password);

  try {
    const backendRes = await fetch(`${getBackendApiBase()}/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: form.toString(),
      cache: "no-store",
    });

    const data = await backendRes.json().catch(() => ({}));
    if (!backendRes.ok) {
      return NextResponse.json(
        { detail: data.detail || "Incorrect email or password" },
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
