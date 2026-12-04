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

  let body: { phone_number?: string; purpose?: string };
  try {
    body = await request.json();
  } catch {
    return NextResponse.json({ detail: "Invalid request payload" }, { status: 400 });
  }

  try {
    const backendRes = await fetch(`${getBackendApiBase()}/auth/otp/request`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        phone_number: body.phone_number || "",
        purpose: body.purpose || "login",
      }),
      cache: "no-store",
    });

    const data = await backendRes.json().catch(() => ({}));
    if (!backendRes.ok) {
      return NextResponse.json(
        { detail: data.detail || "Could not send OTP" },
        { status: backendRes.status }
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
