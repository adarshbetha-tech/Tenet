import { NextRequest, NextResponse } from "next/server";
import {
  CSRF_COOKIE,
  getBackendApiBase,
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
    challenge_id?: string;
    challenge_token?: string;
    phone_number?: string;
    purpose?: string;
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
    const backendRes = await fetch(`${getBackendApiBase()}/auth/otp/resend`, {
      method: "POST",
      headers,
      body: JSON.stringify({
        challenge_id: body.challenge_id || body.challenge_token || "",
        challenge_token: body.challenge_token || body.challenge_id || "",
        phone_number: body.phone_number || "",
        purpose: body.purpose || "login",
      }),
      cache: "no-store",
    });

    const data = await backendRes.json().catch(() => ({}));
    if (!backendRes.ok) {
      const resHeaders = new Headers();
      const retryAfter = backendRes.headers.get("retry-after");
      if (retryAfter) {
        resHeaders.set("Retry-After", retryAfter);
      }
      return NextResponse.json(
        { detail: data.detail || "Could not resend OTP" },
        { status: backendRes.status, headers: resHeaders }
      );
    }

    return NextResponse.json(data, { status: 200 });
  } catch {
    return NextResponse.json(
      { detail: "Unable to connect to authentication server" },
      { status: 503 }
    );
  }
}
