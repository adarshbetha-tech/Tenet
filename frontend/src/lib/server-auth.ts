import crypto from "node:crypto";
import { NextRequest, NextResponse } from "next/server";

export const ACCESS_COOKIE = "upismart_access";
export const REFRESH_COOKIE = "upismart_refresh";
export const WORKSPACE_COOKIE = "upismart_ws";
export const CSRF_COOKIE = "upismart_csrf";

export function getBackendApiBase(): string {
  const configured =
    process.env.BACKEND_INTERNAL_URL ||
    process.env.NEXT_PUBLIC_API_URL ||
    "http://127.0.0.1:8000/api/v1";
  return configured.replace(/\/+$/, "");
}

function isSecureCookie(): boolean {
  return process.env.NODE_ENV === "production" && process.env.ALLOW_INSECURE_COOKIES !== "true";
}

export function generateCsrfToken(): string {
  return crypto.randomBytes(24).toString("hex");
}

export function verifyCsrf(request: NextRequest): boolean {
  const cookieToken = request.cookies.get(CSRF_COOKIE)?.value;
  const headerToken = request.headers.get("x-csrf-token");
  if (!cookieToken || !headerToken) return false;

  const a = Buffer.from(cookieToken);
  const b = Buffer.from(headerToken);
  if (a.length !== b.length) return false;
  return crypto.timingSafeEqual(a, b);
}

export function verifySameOrigin(request: NextRequest): boolean {
  const origin = request.headers.get("origin");
  if (!origin) return true;
  const host = request.headers.get("host");
  if (!host) return false;
  try {
    const parsedOrigin = new URL(origin);
    return parsedOrigin.host === host;
  } catch {
    return false;
  }
}

export function setSessionCookies(
  response: NextResponse,
  params: {
    accessToken: string;
    refreshToken?: string;
    workspaceId?: string | null;
    csrfToken?: string;
  }
): void {
  const secure = isSecureCookie();

  response.cookies.set(ACCESS_COOKIE, params.accessToken, {
    httpOnly: true,
    sameSite: "lax",
    secure,
    path: "/",
    maxAge: 60 * 60, // 60 minutes
  });

  if (params.refreshToken) {
    response.cookies.set(REFRESH_COOKIE, params.refreshToken, {
      httpOnly: true,
      sameSite: "lax",
      secure,
      path: "/",
      maxAge: 60 * 60 * 24 * 7, // 7 days
    });
  }

  if (params.workspaceId) {
    response.cookies.set(WORKSPACE_COOKIE, params.workspaceId, {
      httpOnly: true,
      sameSite: "lax",
      secure,
      path: "/",
      maxAge: 60 * 60 * 24 * 7,
    });
  }

  const csrf = params.csrfToken || generateCsrfToken();
  response.cookies.set(CSRF_COOKIE, csrf, {
    httpOnly: false, // Read by client JS to echo in X-CSRF-Token header
    sameSite: "lax",
    secure,
    path: "/",
    maxAge: 60 * 60 * 24 * 7,
  });
}

export function setCsrfCookie(response: NextResponse, token?: string): string {
  const csrf = token || generateCsrfToken();
  response.cookies.set(CSRF_COOKIE, csrf, {
    httpOnly: false,
    sameSite: "lax",
    secure: isSecureCookie(),
    path: "/",
    maxAge: 60 * 60 * 24 * 7,
  });
  return csrf;
}

export function clearSessionCookies(response: NextResponse): void {
  for (const name of [ACCESS_COOKIE, REFRESH_COOKIE, WORKSPACE_COOKIE, CSRF_COOKIE]) {
    response.cookies.set(name, "", {
      httpOnly: name !== CSRF_COOKIE,
      sameSite: "lax",
      secure: isSecureCookie(),
      path: "/",
      maxAge: 0,
    });
  }
}
