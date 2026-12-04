import { NextRequest, NextResponse } from "next/server";
import {
  ACCESS_COOKIE,
  clearSessionCookies,
  getBackendApiBase,
  verifyCsrf,
  verifySameOrigin,
} from "@/lib/server-auth";

export async function POST(request: NextRequest) {
  if (!verifySameOrigin(request) || !verifyCsrf(request)) {
    return NextResponse.json({ detail: "Invalid CSRF token or origin" }, { status: 403 });
  }

  const accessToken = request.cookies.get(ACCESS_COOKIE)?.value;
  if (accessToken) {
    try {
      await fetch(`${getBackendApiBase()}/auth/logout`, {
        method: "POST",
        headers: { Authorization: `Bearer ${accessToken}` },
        cache: "no-store",
      });
    } catch {
      // Clear local session cookies even if backend is temporarily unreachable
    }
  }

  const response = NextResponse.json({ success: true });
  clearSessionCookies(response);
  return response;
}
