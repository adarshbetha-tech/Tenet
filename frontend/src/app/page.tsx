"use client";

import * as React from "react";
import Link from "next/link";
import {
  ArrowRight,
  Bot,
  Building2,
  Coins,
  Menu,
  ShieldCheck,
  Sparkles,
  Users,
  Wallet,
  X,
} from "lucide-react";
import { ThemeToggle } from "@/components/ui/theme-toggle";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { TextHoverEffect } from "@/components/ui/text-hover-effect";
import { SafeCubesBackground } from "@/components/ui/safe-cubes-bg";
import { useAuth } from "@/components/providers/auth-provider";

const WORKSPACE_OVERVIEW = [
  {
    title: "Personal Finance",
    icon: Wallet,
    accent: "bg-indigo-500/10 text-indigo-500",
    description:
      "Multi-account ledger tracking, UPI statement ingestion, expense analytics, monthly budgets, savings goals & health scoring.",
    tags: ["Accounts & Ledger", "Budgets & Goals", "Health Score"],
  },
  {
    title: "Minor Finance",
    icon: Coins,
    accent: "bg-emerald-500/10 text-emerald-500",
    description:
      "Linked digital allowances, spending limits, savings goals, transaction approval requests & age-appropriate financial education.",
    tags: ["Allowance Caps", "Savings Goals", "Financial Learning"],
  },
  {
    title: "Parent Finance",
    icon: Users,
    accent: "bg-sky-500/10 text-sky-500",
    description:
      "Manage multiple linked minors, configure allowances & blocklists, monitor authorized spend & approve requests above ₹3,000.",
    tags: ["Multi-Minor Oversight", "₹3,000 Threshold", "Live Alerts"],
  },
  {
    title: "Business Finance",
    icon: Building2,
    accent: "bg-amber-500/10 text-amber-500",
    description:
      "Small-business accounts, sales & inventory management, GST invoicing, Profit & Loss analysis & 30/60/90-day cash-flow forecasts.",
    tags: ["Sales & Inventory", "Invoices & P&L", "Cash Flow"],
  },
];

export default function HomePage() {
  const { status } = useAuth();
  const [mobileMenuOpen, setMobileMenuOpen] = React.useState(false);

  const isAuthenticated = status === "authenticated";

  return (
    <div className="min-h-screen bg-background text-foreground flex flex-col justify-between selection:bg-primary/20">
      {/* Header */}
      <header className="border-b border-border/80 px-4 sm:px-8 py-4 backdrop-blur-md sticky top-0 z-50 bg-background/90">
        <div className="max-w-7xl mx-auto flex items-center justify-between gap-4">
          <Link href="/" className="flex items-center space-x-3">
            <div className="h-9 w-9 rounded-xl bg-primary flex items-center justify-center text-primary-foreground font-black text-lg shadow-fintech-glow">
              ₹
            </div>
            <div>
              <span className="font-bold text-lg sm:text-xl tracking-tight text-foreground">
                UPI-Smart
              </span>
              <span className="ml-2 text-[10px] uppercase font-mono px-2 py-0.5 rounded-full bg-primary/10 text-primary font-semibold">
                Ecosystem 2.0
              </span>
            </div>
          </Link>

          {/* Desktop Navigation */}
          <nav className="hidden md:flex items-center space-x-6 text-sm font-medium text-muted-foreground">
            <Link href="/about" className="hover:text-foreground transition-colors">
              About
            </Link>
            <Link href="/help" className="hover:text-foreground transition-colors">
              Help
            </Link>
            <Link href="/privacy" className="hover:text-foreground transition-colors">
              Privacy
            </Link>
            <Link href="/design-system" className="hover:text-foreground transition-colors">
              Design System
            </Link>
          </nav>

          {/* Right Auth & Theme Actions */}
          <div className="hidden md:flex items-center space-x-2.5">
            <ThemeToggle showLabel />
            {isAuthenticated ? (
              <Link href="/select-workspace">
                <Button size="sm" className="gap-1.5 font-semibold">
                  Open Workspaces
                  <ArrowRight className="w-4 h-4" />
                </Button>
              </Link>
            ) : (
              <>
                <Link href="/login">
                  <Button variant="outline" size="sm">
                    Login
                  </Button>
                </Link>
                <Link href="/register">
                  <Button variant="secondary" size="sm">
                    Sign Up
                  </Button>
                </Link>
                <Link href="/register">
                  <Button size="sm" className="gap-1.5 font-semibold">
                    Get Started
                    <ArrowRight className="w-4 h-4" />
                  </Button>
                </Link>
              </>
            )}
          </div>

          {/* Mobile Menu Toggle */}
          <div className="flex md:hidden items-center gap-2">
            <ThemeToggle />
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
            <div className="flex flex-col space-y-2 text-sm">
              <Link href="/about" className="px-2 py-1.5 rounded hover:bg-muted">
                About Platform
              </Link>
              <Link href="/help" className="px-2 py-1.5 rounded hover:bg-muted">
                Help & Support
              </Link>
              <Link href="/privacy" className="px-2 py-1.5 rounded hover:bg-muted">
                Privacy Policy
              </Link>
              <Link href="/terms" className="px-2 py-1.5 rounded hover:bg-muted">
                Terms of Use
              </Link>
            </div>
            <div className="flex flex-wrap gap-2 pt-2">
              {isAuthenticated ? (
                <Link href="/select-workspace" className="w-full">
                  <Button className="w-full gap-1.5">
                    Open Workspaces <ArrowRight className="w-4 h-4" />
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
                    <Button className="w-full">Sign Up</Button>
                  </Link>
                </>
              )}
            </div>
          </div>
        )}
      </header>

      {/* Hero Section */}
      <section className="relative overflow-hidden border-b border-border/60">
        <SafeCubesBackground />
        <div className="relative z-10 max-w-6xl mx-auto px-6 py-14 sm:py-20 text-center space-y-7">
          <div className="inline-flex items-center space-x-2 px-3.5 py-1.5 rounded-full border border-primary/25 bg-card/80 backdrop-blur text-primary text-xs font-semibold">
            <Sparkles className="w-3.5 h-3.5" />
            <span>Four Workspaces • Deterministic INR Ledger • Explainable AI</span>
          </div>

          <h1 className="text-4xl sm:text-5xl lg:text-6xl font-extrabold tracking-tight text-foreground max-w-4xl mx-auto leading-tight">
            Unified Financial Intelligence for{" "}
            <span className="text-transparent bg-clip-text bg-gradient-to-r from-indigo-500 via-emerald-400 to-sky-400">
              Personal, Family & Business
            </span>
          </h1>

          <p className="text-base sm:text-lg text-muted-foreground max-w-2xl mx-auto leading-relaxed">
            Built for Indian INR finances (₹ Lakhs & Crores) with four server-isolated workspaces, parent–minor guardrails, integer minor-unit precision, and explainable ML insights using synthetic demo data.
          </p>

          <div className="flex flex-wrap items-center justify-center gap-3 pt-2">
            <Link href={isAuthenticated ? "/select-workspace" : "/register"}>
              <Button size="lg" className="gap-2 font-semibold shadow-lg shadow-primary/20">
                {isAuthenticated ? "Go to Workspace Selector" : "Get Started"}
                <ArrowRight className="w-4 h-4" />
              </Button>
            </Link>
            {!isAuthenticated && (
              <Link href="/login">
                <Button variant="outline" size="lg">
                  Sign In to Account
                </Button>
              </Link>
            )}
            <Link href="/about">
              <Button variant="ghost" size="lg">
                Explore Platform Architecture
              </Button>
            </Link>
          </div>

          {/* Subtle Brand Hover Accent */}
          <div className="h-24 sm:h-28 max-w-2xl mx-auto pt-4 opacity-80">
            <TextHoverEffect text="UPI-SMART" />
          </div>
        </div>
      </section>

      {/* Main Content */}
      <main className="max-w-6xl mx-auto px-6 py-16 space-y-16 w-full">
        {/* Four Financial Workspaces */}
        <section className="space-y-6">
          <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-2">
            <div>
              <Badge variant="outline" className="mb-2 font-mono text-[10px] uppercase">
                Four Isolated Workspaces
              </Badge>
              <h2 className="text-2xl sm:text-3xl font-bold tracking-tight">
                Dedicated Experiences, Strictly Authorized
              </h2>
            </div>
            <p className="text-xs text-muted-foreground max-w-md">
              Server-side RBAC keeps Personal, Minor, Parent, and Business data strictly compartmentalized via workspace memberships and linked consent.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-5">
            {WORKSPACE_OVERVIEW.map((ws) => {
              const Icon = ws.icon;
              return (
                <Card
                  key={ws.title}
                  className="p-5 space-y-3 bg-card/70 hover:border-primary/40 transition-colors flex flex-col justify-between"
                >
                  <div className="space-y-3">
                    <div className={`p-2.5 rounded-xl w-fit ${ws.accent}`}>
                      <Icon className="w-5 h-5" />
                    </div>
                    <h3 className="font-bold text-base text-foreground">{ws.title}</h3>
                    <p className="text-xs text-muted-foreground leading-relaxed">
                      {ws.description}
                    </p>
                  </div>
                  <div className="pt-2 flex flex-wrap gap-1.5 text-[11px] font-mono text-muted-foreground">
                    {ws.tags.map((tag) => (
                      <span key={tag} className="bg-secondary px-2 py-0.5 rounded">
                        {tag}
                      </span>
                    ))}
                  </div>
                </Card>
              );
            })}
          </div>
        </section>

        {/* AI Intelligence & Security Overview */}
        <section className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <Card className="p-6 space-y-3">
            <div className="flex items-center gap-2.5">
              <div className="p-2 rounded-lg bg-indigo-500/10 text-indigo-500">
                <Bot className="w-5 h-5" />
              </div>
              <h3 className="font-bold text-base">Centralized Explainable AI Engine</h3>
            </div>
            <p className="text-xs text-muted-foreground leading-relaxed">
              Combines Scikit-learn TF-IDF + Logistic Regression categorization, Z-score/IQR outlier & duplicate detection, empirical cash-flow forecasting with confidence intervals, and grounded assistant narratives. Financial sums remain 100% deterministic in Python/SQL minor units.
            </p>
            <div className="flex flex-wrap gap-2 text-[11px] font-mono text-muted-foreground pt-1">
              <span className="bg-secondary px-2 py-0.5 rounded">Deterministic Minor Units</span>
              <span className="bg-secondary px-2 py-0.5 rounded">Confidence Review Flags</span>
            </div>
          </Card>

          <Card className="p-6 space-y-3">
            <div className="flex items-center gap-2.5">
              <div className="p-2 rounded-lg bg-emerald-500/10 text-emerald-500">
                <ShieldCheck className="w-5 h-5" />
              </div>
              <h3 className="font-bold text-base">Security, Privacy & Prototype Transparency</h3>
            </div>
            <p className="text-xs text-muted-foreground leading-relaxed">
              Argon2 password hashing, HttpOnly cookie sessions backed by FastAPI JWT revocation, CSRF protection, immutable audit logging, and parent-minor invite consent. Hackathon prototype operates on synthetic INR data only—no live bank credentials stored.
            </p>
            <div className="flex items-center gap-4 pt-1 text-xs">
              <Link href="/privacy" className="text-primary hover:underline font-medium">
                Privacy Policy &rarr;
              </Link>
              <Link href="/terms" className="text-primary hover:underline font-medium">
                Terms of Use &rarr;
              </Link>
            </div>
          </Card>
        </section>
      </main>

      {/* Footer */}
      <footer className="border-t border-border/80 px-6 py-6 text-xs text-muted-foreground">
        <div className="max-w-6xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-3">
          <span>
            UPI-Smart &bull; Intelligent Financial Management Ecosystem (Synthetic Demo Prototype)
          </span>
          <div className="flex flex-wrap items-center gap-4">
            <Link href="/about" className="hover:text-foreground">
              About
            </Link>
            <Link href="/privacy" className="hover:text-foreground">
              Privacy
            </Link>
            <Link href="/terms" className="hover:text-foreground">
              Terms
            </Link>
            <Link href="/help" className="hover:text-foreground">
              Help
            </Link>
            <Link href="/login" className="hover:text-foreground">
              Login
            </Link>
            <Link href="/register" className="hover:text-foreground">
              Sign Up
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
