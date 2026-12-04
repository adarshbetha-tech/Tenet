import { NextRequest, NextResponse } from "next/server";
import { CSRF_COOKIE, setCsrfCookie } from "@/lib/server-auth";

export async function GET(request: NextRequest) {
  const existing = request.cookies.get(CSRF_COOKIE)?.value;
  const res = NextResponse.json({ ok: true });
  setCsrfCookie(res, existing);
  return res;
}
