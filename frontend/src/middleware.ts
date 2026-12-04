import { NextRequest, NextResponse } from "next/server";
import { ACCESS_COOKIE, REFRESH_COOKIE } from "@/lib/cookie-names";

const PROTECTED_PREFIXES = [
  "/dashboard",
  "/select-workspace",
  "/onboarding",
  "/accounts",
  "/transactions",
  "/import",
  "/categories",
  "/expense-analysis",
  "/budgets",
  "/goals",
  "/insights",
  "/recommendations",
  "/unusual-spending",
  "/subscriptions",
  "/forecasts",
  "/assistant",
  "/minor",
  "/parent",
  "/business",
  "/family",
  "/security",
  "/settings",
];

export function middleware(request: NextRequest) {
  const { pathname, search } = request.nextUrl;

  const isProtected = PROTECTED_PREFIXES.some(
    (prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`)
  );
  if (!isProtected) {
    return NextResponse.next();
  }

  const hasAccess = Boolean(request.cookies.get(ACCESS_COOKIE)?.value);
  const hasRefresh = Boolean(request.cookies.get(REFRESH_COOKIE)?.value);

  if (!hasAccess && !hasRefresh) {
    const loginUrl = new URL("/login", request.url);
    loginUrl.searchParams.set("next", `${pathname}${search}`);
    loginUrl.searchParams.set("reason", "auth_required");
    return NextResponse.redirect(loginUrl);
  }

  return NextResponse.next();
}

export const config = {
  matcher: [
    "/dashboard/:path*",
    "/select-workspace/:path*",
    "/onboarding/:path*",
    "/accounts/:path*",
    "/transactions/:path*",
    "/import/:path*",
    "/categories/:path*",
    "/expense-analysis/:path*",
    "/budgets/:path*",
    "/goals/:path*",
    "/insights/:path*",
    "/recommendations/:path*",
    "/unusual-spending/:path*",
    "/subscriptions/:path*",
    "/forecasts/:path*",
    "/assistant/:path*",
    "/minor/:path*",
    "/parent/:path*",
    "/business/:path*",
    "/family/:path*",
    "/security/:path*",
    "/settings/:path*",
  ],
};
