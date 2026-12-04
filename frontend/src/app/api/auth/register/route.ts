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
    return NextResponse.json({ detail: "Cross-origin registration forbidden" }, { status: 403 });
  }
  if (request.cookies.get(CSRF_COOKIE)?.value && !verifyCsrf(request)) {
    return NextResponse.json({ detail: "Invalid CSRF token" }, { status: 403 });
  }

  let body: { full_name?: string; email?: string; password?: string; phone_number?: string };
  try {
    body = await request.json();
  } catch {
    return NextResponse.json({ detail: "Invalid request payload" }, { status: 400 });
  }

  const fullName = (body.full_name || "").trim();
  const email = (body.email || "").trim();
  const password = body.password || "";

  if (fullName.length < 2 || !email || password.length < 8) {
    return NextResponse.json(
      { detail: "Valid full name, email, and 8+ character password are required" },
      { status: 422 }
    );
  }

  try {
    const backendRes = await fetch(`${getBackendApiBase()}/auth/register`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        full_name: fullName,
        email,
        password,
        phone_number: body.phone_number || "+91-9876543210",
      }),
      cache: "no-store",
    });

    const data = await backendRes.json().catch(() => ({}));
    if (!backendRes.ok) {
      return NextResponse.json(
        { detail: data.detail || "Registration failed" },
        { status: backendRes.status }
      );
    }

    const workspaces = Array.isArray(data.workspaces) ? data.workspaces : [];
    const defaultWs = workspaces[0] ?? null;

    const response = NextResponse.json(
      {
        user: data.user,
        workspaces,
        activeWorkspaceId: defaultWs?.id ?? null,
      },
      { status: 201 }
    );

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
