import { NextRequest, NextResponse } from "next/server";
import {
  ACCESS_COOKIE,
  clearSessionCookies,
  CSRF_COOKIE,
  getBackendApiBase,
  REFRESH_COOKIE,
  setSessionCookies,
  verifyCsrf,
  verifySameOrigin,
  WORKSPACE_COOKIE,
} from "@/lib/server-auth";

async function handleProxy(request: NextRequest, params: { path: string[] }) {
  const method = request.method.toUpperCase();
  const isSafeMethod = method === "GET" || method === "HEAD";

  if (!verifySameOrigin(request)) {
    return NextResponse.json({ detail: "Cross-origin request rejected" }, { status: 403 });
  }
  if (!isSafeMethod && !verifyCsrf(request)) {
    return NextResponse.json({ detail: "Invalid CSRF token" }, { status: 403 });
  }

  let accessToken = request.cookies.get(ACCESS_COOKIE)?.value;
  const refreshToken = request.cookies.get(REFRESH_COOKIE)?.value;
  const workspaceId =
    request.headers.get("x-workspace-id") || request.cookies.get(WORKSPACE_COOKIE)?.value;

  if (!accessToken && !refreshToken) {
    return NextResponse.json({ detail: "Authentication required" }, { status: 401 });
  }

  const targetPath = params.path.map(encodeURIComponent).join("/");
  const trailingSlash = request.nextUrl.pathname.endsWith("/") ? "/" : "";
  const search = request.nextUrl.search;
  const targetUrl = `${getBackendApiBase()}/${targetPath}${trailingSlash}${search}`;

  const rawBody = !isSafeMethod ? await request.arrayBuffer() : undefined;
  const contentType = request.headers.get("content-type");

  const forwardCall = async (token: string) => {
    const headers = new Headers();
    headers.set("Authorization", `Bearer ${token}`);
    if (workspaceId) {
      headers.set("X-Workspace-Id", workspaceId);
    }
    if (contentType) {
      headers.set("Content-Type", contentType);
    }
    const idempotencyKey = request.headers.get("idempotency-key");
    if (idempotencyKey) {
      headers.set("Idempotency-Key", idempotencyKey);
    }
    return fetch(targetUrl, {
      method,
      headers,
      body: rawBody && rawBody.byteLength > 0 ? rawBody : undefined,
      cache: "no-store",
    });
  };

  try {
    let backendRes = accessToken ? await forwardCall(accessToken) : null;
    let refreshedAccessToken: string | undefined;

    if ((!backendRes || backendRes.status === 401) && refreshToken) {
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
          backendRes = await forwardCall(accessToken);
        }
      }
    }

    if (!backendRes) {
      const res = NextResponse.json({ detail: "Session invalid" }, { status: 401 });
      clearSessionCookies(res);
      return res;
    }

    const resContentType = backendRes.headers.get("content-type") || "application/json";
    const textBody = await backendRes.text();
    const response = new NextResponse(textBody, {
      status: backendRes.status,
      headers: { "Content-Type": resContentType },
    });

    if (backendRes.status === 401) {
      clearSessionCookies(response);
    } else if (refreshedAccessToken) {
      setSessionCookies(response, {
        accessToken: refreshedAccessToken,
        csrfToken: request.cookies.get(CSRF_COOKIE)?.value,
      });
    }

    return response;
  } catch {
    return NextResponse.json({ detail: "Unable to reach backend API" }, { status: 503 });
  }
}

export async function GET(request: NextRequest, context: { params: { path: string[] } }) {
  return handleProxy(request, context.params);
}
export async function POST(request: NextRequest, context: { params: { path: string[] } }) {
  return handleProxy(request, context.params);
}
export async function PUT(request: NextRequest, context: { params: { path: string[] } }) {
  return handleProxy(request, context.params);
}
export async function PATCH(request: NextRequest, context: { params: { path: string[] } }) {
  return handleProxy(request, context.params);
}
export async function DELETE(request: NextRequest, context: { params: { path: string[] } }) {
  return handleProxy(request, context.params);
}
