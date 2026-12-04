"use client";

import * as React from "react";
import Link from "next/link";
import {
  ArrowDown,
  ArrowRight,
  Building2,
  CalendarClock,
  Coins,
  Info,
  Layers,
  Menu,
  ShieldCheck,
  Smartphone,
  Sparkles,
  Target,
  TrendingUp,
  Users,
  Wallet,
  X,
} from "lucide-react";
import { BrandLogo } from "@/components/ui/brand-logo";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { SafeCubesBackground } from "@/components/ui/safe-cubes-bg";
import { useAuth } from "@/components/providers/auth-provider";

const SOLVED_PROBLEMS = [
  {
    icon: Wallet,
    title: "Scattered Accounts & UPI Noise",
    description:
      "Unifies multiple bank balances and high-frequency UPI spends into a single live ledger with automatic categorization.",
  },
  {
    icon: CalendarClock,
    title: "Missed Bills & Surprise Renewals",
    description:
      "Maps rent, EMIs, and recurring subscriptions onto a monthly calendar so upcoming obligations are always visible.",
  },
  {
    icon: ShieldCheck,
    title: "Unchecked Teen & Family Spend",
    description:
      "Gives parents configurable allowances, merchant controls, and ₹3,000+ approval workflows while helping minors build savings habits.",
  },
  {
    icon: TrendingUp,
    title: "MSME Cash-Flow Blind Spots",
    description:
      "Separates business revenue, GST invoicing, inventory movements, and 30/60/90-day cash-flow projections from personal money.",
  },
];

const WORKSPACES = [
  {
    icon: Wallet,
    name: "Personal",
    accent: "bg-teal-500/15 text-teal-400",
    summary: "Bank balance aggregation, recurring bill calendar, budgets, and savings goals.",
  },
  {
    icon: Coins,
    name: "Minor",
    accent: "bg-emerald-500/15 text-emerald-400",
    summary: "Guided digital allowance, spending caps, savings targets, and approval requests.",
  },
  {
    icon: Users,
    name: "Parent",
    accent: "bg-cyan-500/15 text-cyan-400",
    summary: "Multi-minor oversight, real-time spend alerts, and instant approval decisions.",
  },
  {
    icon: Building2,
    name: "Business",
    accent: "bg-amber-500/15 text-amber-400",
    summary: "Business accounts, sales, inventory, GST invoices, P&L, and cash-flow planning.",
  },
];

export default function HomePage() {
  const { status } = useAuth();
  const [mobileMenuOpen, setMobileMenuOpen] = React.useState(false);

  const isAuthenticated = status === "authenticated";

  const scrollToSection = (id: string) => {
    setMobileMenuOpen(false);
    if (typeof document !== "undefined") {
      document.getElementById(id)?.scrollIntoView({ behavior: "smooth" });
    }
  };

  return (
    <div className="min-h-screen bg-background text-foreground flex flex-col justify-between selection:bg-primary/25">
      {/* Header: Brand + Section Anchors + Auth Actions */}
      <header className="border-b border-border/80 px-4 sm:px-8 py-3.5 backdrop-blur-xl sticky top-0 z-50 bg-background/85">
        <div className="max-w-6xl mx-auto flex items-center justify-between gap-4">
          <Link href="/" className="flex items-center space-x-2.5 shrink-0">
            <BrandLogo size="lg" />
            <span className="font-brand font-bold text-xl sm:text-2xl tracking-tight text-foreground">
              FinSight
            </span>
          </Link>

          {/* Same-page smooth navigation */}
          <nav
            aria-label="Landing Sections"
            className="hidden md:flex items-center gap-1 rounded-xl border border-border/80 bg-card/70 p-1"
          >
            <a
              href="#what-we-solve"
              onClick={(e) => {
                e.preventDefault();
                scrollToSection("what-we-solve");
              }}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium text-muted-foreground hover:text-foreground hover:bg-secondary/70 transition-colors"
            >
              <Target className="h-3.5 w-3.5 text-primary" />
              <span>What We Solve</span>
            </a>
            <a
              href="#workspaces"
              onClick={(e) => {
                e.preventDefault();
                scrollToSection("workspaces");
              }}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium text-muted-foreground hover:text-foreground hover:bg-secondary/70 transition-colors"
            >
              <Layers className="h-3.5 w-3.5 text-primary" />
              <span>Workspaces</span>
            </a>
            <a
              href="#about-us"
              onClick={(e) => {
                e.preventDefault();
                scrollToSection("about-us");
              }}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium text-muted-foreground hover:text-foreground hover:bg-secondary/70 transition-colors"
            >
              <Info className="h-3.5 w-3.5 text-primary" />
              <span>About Us</span>
            </a>
          </nav>

          {/* Right Auth Actions */}
          <div className="hidden md:flex items-center space-x-2.5 shrink-0">
            {isAuthenticated ? (
              <Link href="/dashboard">
                <Button size="sm" className="gap-1.5 font-semibold rounded-xl">
                  Open Dashboard
                  <ArrowRight className="w-4 h-4" />
                </Button>
              </Link>
            ) : (
              <>
                <Link href="/login">
                  <Button variant="outline" size="sm" className="rounded-xl">
                    Login
                  </Button>
                </Link>
                <Link href="/register">
                  <Button size="sm" className="gap-1.5 font-semibold rounded-xl">
                    Get Started
                    <ArrowRight className="w-4 h-4" />
                  </Button>
                </Link>
              </>
            )}
          </div>

          {/* Mobile Menu Toggle */}
          <div className="flex md:hidden items-center">
            <Button
              type="button"
              variant="outline"
              size="icon"
              aria-label="Toggle navigation menu"
              onClick={() => setMobileMenuOpen((prev) => !prev)}
            >
              {mobileMenuOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
            </Button>
          </div>
        </div>

        {/* Mobile Drawer */}
        {mobileMenuOpen && (
          <div className="md:hidden pt-4 pb-2 border-t border-border mt-3 space-y-3">
            <div className="flex flex-col space-y-1.5 text-xs font-medium">
              <button
                type="button"
                onClick={() => scrollToSection("what-we-solve")}
                className="flex items-center gap-2 px-3 py-2 rounded-lg hover:bg-secondary text-left"
              >
                <Target className="h-3.5 w-3.5 text-primary" />
                What We Solve
              </button>
              <button
                type="button"
                onClick={() => scrollToSection("workspaces")}
                className="flex items-center gap-2 px-3 py-2 rounded-lg hover:bg-secondary text-left"
              >
                <Layers className="h-3.5 w-3.5 text-primary" />
                Workspaces
              </button>
              <button
                type="button"
                onClick={() => scrollToSection("about-us")}
                className="flex items-center gap-2 px-3 py-2 rounded-lg hover:bg-secondary text-left"
              >
                <Info className="h-3.5 w-3.5 text-primary" />
                About Us
              </button>
            </div>
            <div className="flex flex-wrap gap-2 pt-2 border-t border-border/70">
              {isAuthenticated ? (
                <Link href="/dashboard" className="w-full">
                  <Button className="w-full gap-1.5">
                    Open Dashboard <ArrowRight className="w-4 h-4" />
                  </Button>
                </Link>
              ) : (
                <>
                  <Link href="/login" className="flex-1">
                    <Button variant="outline" className="w-full">
                      Login
                    </Button>
                  </Link>
                  <Link href="/register" className="flex-1">
                    <Button className="w-full">Get Started</Button>
                  </Link>
                </>
              )}
            </div>
          </div>
        )}
      </header>

      {/* Hero Entryway — fills viewport on initial load */}
      <section className="relative min-h-[calc(100vh-4.25rem)] flex flex-col items-center justify-center overflow-hidden border-b border-border/70 px-6 py-16">
        <SafeCubesBackground />
        <div className="relative z-10 max-w-3xl mx-auto text-center space-y-7 my-auto">
          <h1 className="text-4xl sm:text-6xl font-extrabold tracking-tight text-foreground leading-tight">
            Clear Control Over{" "}
            <span className="text-transparent bg-clip-text bg-gradient-to-r from-teal-400 via-emerald-300 to-cyan-400">
              Every Rupee
            </span>
          </h1>

          <p className="text-sm sm:text-base text-muted-foreground max-w-xl mx-auto leading-relaxed">
            Manage personal bank accounts, recurring bills, family allowances, and business cash flow in one calm workspace.
          </p>

          <div className="flex flex-col sm:flex-row items-center justify-center gap-3 pt-2">
            {isAuthenticated ? (
              <Link href="/dashboard" className="w-full sm:w-auto">
                <Button size="lg" className="w-full sm:w-auto gap-2 font-semibold rounded-xl shadow-lg shadow-primary/20">
                  Go to Dashboard
                  <ArrowRight className="w-4 h-4" />
                </Button>
              </Link>
            ) : (
              <>
                <Link href="/login" className="w-full sm:w-auto">
                  <Button size="lg" className="w-full sm:w-auto gap-2 font-semibold rounded-xl shadow-lg shadow-primary/20">
                    <Smartphone className="w-4 h-4" />
                    Login with Mobile OTP
                  </Button>
                </Link>
                <Link href="/register" className="w-full sm:w-auto">
                  <Button variant="outline" size="lg" className="w-full sm:w-auto rounded-xl gap-1.5">
                    Create Account
                    <ArrowRight className="w-4 h-4" />
                  </Button>
                </Link>
              </>
            )}
          </div>
        </div>

        <button
          type="button"
          onClick={() => scrollToSection("what-we-solve")}
          className="relative z-10 mt-10 inline-flex items-center gap-1.5 text-xs font-medium text-muted-foreground hover:text-primary transition-colors"
        >
          <span>Explore what we solve</span>
          <ArrowDown className="h-3.5 w-3.5 animate-bounce" />
        </button>
      </section>

      {/* Main Same-Page Sections */}
      <main className="max-w-6xl mx-auto px-6 py-16 space-y-20 w-full">
        {/* Section 1: What We Solve */}
        <section id="what-we-solve" className="scroll-mt-24 space-y-8">
          <div className="max-w-2xl space-y-2">
            <div className="flex items-center gap-2.5">
              <span className="h-8 w-8 rounded-lg bg-secondary border border-border flex items-center justify-center text-primary shrink-0">
                <Target className="h-4 w-4" />
              </span>
              <h2 className="text-2xl sm:text-3xl font-bold tracking-tight">
                What We Solve
              </h2>
            </div>
            <p className="text-sm text-muted-foreground">
              From high-frequency UPI payments to family guardrails and small-business liquidity, FinSight brings structure without complexity.
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-5">
            {SOLVED_PROBLEMS.map((item) => {
              const Icon = item.icon;
              return (
                <Card
                  key={item.title}
                  className="p-6 rounded-2xl border-border/80 bg-card/80 hover:border-primary/40 transition-colors space-y-3"
                >
                  <div className="h-10 w-10 rounded-xl bg-primary/15 text-primary flex items-center justify-center">
                    <Icon className="h-5 w-5" />
                  </div>
                  <h3 className="text-base font-bold text-foreground">{item.title}</h3>
                  <p className="text-xs sm:text-sm text-muted-foreground leading-relaxed">
                    {item.description}
                  </p>
                </Card>
              );
            })}
          </div>
        </section>

        {/* Section 2: Workspaces */}
        <section id="workspaces" className="scroll-mt-24 space-y-8">
          <div className="max-w-2xl space-y-2">
            <div className="flex items-center gap-2.5">
              <span className="h-8 w-8 rounded-lg bg-secondary border border-border flex items-center justify-center text-primary shrink-0">
                <Layers className="h-4 w-4" />
              </span>
              <h2 className="text-2xl sm:text-3xl font-bold tracking-tight">
                Four Workspaces
              </h2>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
            {WORKSPACES.map((ws) => {
              const Icon = ws.icon;
              return (
                <Card
                  key={ws.name}
                  className="p-5 rounded-2xl border-border/80 bg-card/80 hover:border-primary/40 transition-colors space-y-3"
                >
                  <div className={`h-9 w-9 rounded-xl flex items-center justify-center ${ws.accent}`}>
                    <Icon className="h-4 w-4" />
                  </div>
                  <h3 className="text-base font-bold">{ws.name}</h3>
                  <p className="text-xs text-muted-foreground leading-relaxed">{ws.summary}</p>
                </Card>
              );
            })}
          </div>
        </section>

        {/* Section 3: About Us */}
        <section id="about-us" className="scroll-mt-24">
          <Card className="p-6 sm:p-10 rounded-3xl border-border/80 bg-card/90 grid grid-cols-1 md:grid-cols-12 gap-8 items-center">
            <div className="md:col-span-8 space-y-3">
              <div className="flex items-center gap-2.5">
                <span className="h-8 w-8 rounded-lg bg-secondary border border-border flex items-center justify-center text-primary shrink-0">
                  <Sparkles className="h-4 w-4" />
                </span>
                <h2 className="text-2xl sm:text-3xl font-bold tracking-tight">
                  About <span className="font-brand">FinSight</span>
                </h2>
              </div>
              <p className="text-xs sm:text-sm text-muted-foreground leading-relaxed">
                FinSight is built around a simple belief: managing money across yourself, your family, and your business shouldn&apos;t require juggling five disconnected spreadsheets or apps. We combine instant mobile OTP access, clear INR ledgers, recurring payment visibility, and role-safe workspaces into one calm financial home.
              </p>
            </div>
            <div className="md:col-span-4 flex flex-col sm:flex-row md:flex-col gap-3">
              <Link href={isAuthenticated ? "/dashboard" : "/register"} className="w-full">
                <Button className="w-full h-11 rounded-xl font-semibold gap-2">
                  {isAuthenticated ? "Open Your Dashboard" : "Get Started Free"}
                  <ArrowRight className="h-4 w-4" />
                </Button>
              </Link>
              {!isAuthenticated && (
                <Link href="/login" className="w-full">
                  <Button variant="outline" className="w-full h-11 rounded-xl">
                    Sign In with OTP
                  </Button>
                </Link>
              )}
            </div>
          </Card>
        </section>
      </main>

      {/* Footer */}
      <footer className="border-t border-border/80 px-6 py-6 text-xs text-muted-foreground">
        <div className="max-w-6xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-3">
          <span className="font-brand font-semibold text-foreground">FinSight</span>
          <div className="flex flex-wrap items-center gap-5">
            <a
              href="#what-we-solve"
              onClick={(e) => {
                e.preventDefault();
                scrollToSection("what-we-solve");
              }}
              className="hover:text-foreground"
            >
              What We Solve
            </a>
            <a
              href="#about-us"
              onClick={(e) => {
                e.preventDefault();
                scrollToSection("about-us");
              }}
              className="hover:text-foreground"
            >
              About Us
            </a>
            <Link href="/privacy" className="hover:text-foreground">
              Privacy
            </Link>
            <Link href="/terms" className="hover:text-foreground">
              Terms
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
