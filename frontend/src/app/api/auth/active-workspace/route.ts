import { NextRequest, NextResponse } from "next/server";
import {
  ACCESS_COOKIE,
  CSRF_COOKIE,
  getBackendApiBase,
  setSessionCookies,
  verifyCsrf,
  verifySameOrigin,
} from "@/lib/server-auth";

export async function POST(request: NextRequest) {
  if (!verifySameOrigin(request) || !verifyCsrf(request)) {
    return NextResponse.json({ detail: "Invalid CSRF token or origin" }, { status: 403 });
  }

  const accessToken = request.cookies.get(ACCESS_COOKIE)?.value;
  if (!accessToken) {
    return NextResponse.json({ detail: "Authentication required" }, { status: 401 });
  }

  let body: { workspace_id?: string };
  try {
    body = await request.json();
  } catch {
    return NextResponse.json({ detail: "Invalid JSON body" }, { status: 400 });
  }

  const workspaceId = (body.workspace_id || "").trim();
  if (!workspaceId) {
    return NextResponse.json({ detail: "workspace_id is required" }, { status: 422 });
  }

  try {
    const wsRes = await fetch(`${getBackendApiBase()}/workspaces/${encodeURIComponent(workspaceId)}`, {
      headers: { Authorization: `Bearer ${accessToken}` },
      cache: "no-store",
    });

    const data = await wsRes.json().catch(() => ({}));
    if (!wsRes.ok) {
      return NextResponse.json(
        { detail: data.detail || "Access denied to requested workspace" },
        { status: wsRes.status }
      );
    }

    const response = NextResponse.json({ workspace: data, activeWorkspaceId: data.id });
    setSessionCookies(response, {
      accessToken,
      workspaceId: data.id,
      csrfToken: request.cookies.get(CSRF_COOKIE)?.value,
    });
    return response;
  } catch {
    return NextResponse.json({ detail: "Backend service unavailable" }, { status: 503 });
  }
}
