import Link from "next/link";
import {
  ArrowRight,
  ShieldCheck,
  Zap,
  Layers,
  BarChart3,
  Users,
  Building2,
  Lock,
  Sparkles,
  TrendingUp,
  Receipt,
  CheckCircle2,
} from "lucide-react";
import { ThemeToggle } from "@/components/ui/theme-toggle";

export default function Home() {
  return (
    <div className="min-h-screen bg-background text-foreground flex flex-col justify-between selection:bg-primary/20">
      {/* Header */}
      <header className="border-b border-border/80 px-8 py-5 flex items-center justify-between backdrop-blur-md sticky top-0 z-50 bg-background/90">
        <div className="flex items-center space-x-3">
          <div className="h-9 w-9 rounded-xl bg-primary flex items-center justify-center text-primary-foreground font-black text-lg shadow-fintech-glow">
            ₹
          </div>
          <div>
            <span className="font-bold text-xl tracking-tight text-foreground">UPI-Smart</span>
            <span className="ml-2 text-xs uppercase font-mono px-2 py-0.5 rounded-full bg-primary/10 text-primary font-semibold">
              India 2.0
            </span>
          </div>
        </div>

        <div className="flex items-center space-x-4">
          <Link
            href="/design-system"
            className="text-sm font-medium text-muted-foreground hover:text-foreground transition-colors hidden sm:inline"
          >
            Design Tokens
          </Link>
          <ThemeToggle />
          <Link
            href="/dashboard"
            className="text-sm font-semibold bg-primary text-primary-foreground px-4 py-2 rounded-lg hover:bg-primary-hover shadow-sm transition-all flex items-center"
          >
            Open Cockpit <ArrowRight className="inline ml-1.5 w-4 h-4" />
          </Link>
        </div>
      </header>

      {/* Hero Section */}
      <main className="max-w-6xl mx-auto px-6 py-16 sm:py-24 text-center space-y-8">
        <div className="inline-flex items-center space-x-2 px-3.5 py-1.5 rounded-full border border-primary/20 bg-primary/5 text-primary text-xs font-semibold">
          <Sparkles className="w-3.5 h-3.5" />
          <span>Unified Financial Intelligence for Personal, Family & Kirana Business</span>
        </div>

        <h1 className="text-4xl sm:text-6xl lg:text-7xl font-extrabold tracking-tight text-foreground max-w-4xl mx-auto leading-tight">
          Where am I spending the{" "}
          <span className="text-transparent bg-clip-text bg-gradient-to-r from-indigo-500 via-emerald-400 to-indigo-400">
            most money?
          </span>
        </h1>

        <p className="text-lg text-muted-foreground max-w-2xl mx-auto leading-relaxed">
          The intelligent financial cockpit unifying personal, family, and small-business accounts in India. Tailored for ₹ Lakhs & Crores, UPI VPA classification, statement reconciliations, and DPDP compliance.
        </p>

        {/* CTA Group */}
        <div className="flex flex-wrap items-center justify-center gap-4 pt-4">
          <Link
            href="/dashboard"
            className="h-11 px-6 rounded-lg bg-primary text-primary-foreground font-semibold text-sm flex items-center shadow-lg shadow-primary/20 hover:bg-primary-hover transition-all"
          >
            Launch Live Dashboard <ArrowRight className="ml-2 w-4 h-4" />
          </Link>
          <Link
            href="/onboarding"
            className="h-11 px-6 rounded-lg border border-border bg-card text-foreground font-semibold text-sm flex items-center hover:bg-secondary/70 transition-all"
          >
            3-Step Onboarding Wizard
          </Link>
          <Link
            href="/design-system"
            className="h-11 px-5 rounded-lg border border-border bg-secondary/50 text-muted-foreground hover:text-foreground font-medium text-xs flex items-center transition-all"
          >
            View /design-system
          </Link>
        </div>

        {/* 3 Core Modules Showcase */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6 pt-16 text-left">
          {/* Personal */}
          <div className="p-6 rounded-2xl border border-border bg-card/60 backdrop-blur-sm shadow-sm space-y-3 hover:border-primary/50 transition-all">
            <div className="p-2.5 rounded-xl bg-indigo-500/10 text-indigo-500 w-fit">
              <BarChart3 className="w-5 h-5" />
            </div>
            <h3 className="font-bold text-foreground text-base">Personal Ingest & Intelligence</h3>
            <p className="text-xs text-muted-foreground leading-relaxed">
              Native parsers for SBI, HDFC, ICICI, Axis & Indian Bank. 4-layer ML categorization with deterministic deduplication and explainable anomaly detection.
            </p>
            <div className="pt-2 flex flex-wrap gap-1.5 text-[11px] font-mono text-muted-foreground">
              <span className="bg-secondary px-2 py-0.5 rounded">Swiggy VPA</span>
              <span className="bg-secondary px-2 py-0.5 rounded">Z-Score Outliers</span>
              <span className="bg-secondary px-2 py-0.5 rounded">What-If Sliders</span>
            </div>
          </div>

          {/* Family */}
          <div className="p-6 rounded-2xl border border-border bg-card/60 backdrop-blur-sm shadow-sm space-y-3 hover:border-primary/50 transition-all">
            <div className="p-2.5 rounded-xl bg-emerald-500/10 text-emerald-500 w-fit">
              <Users className="w-5 h-5" />
            </div>
            <h3 className="font-bold text-foreground text-base">Family Care & Teen Finance</h3>
            <p className="text-xs text-muted-foreground leading-relaxed">
              Parent-controlled digital pocket money. Allowance tracking, merchant blocklists (Dream11, PUBG, Betting), and one-click micro-purchase approval inbox.
            </p>
            <div className="pt-2 flex flex-wrap gap-1.5 text-[11px] font-mono text-muted-foreground">
              <span className="bg-secondary px-2 py-0.5 rounded">Parent RBAC</span>
              <span className="bg-secondary px-2 py-0.5 rounded">Approval Inbox</span>
              <span className="bg-secondary px-2 py-0.5 rounded">Pocket Money</span>
            </div>
          </div>

          {/* Kirana Business */}
          <div className="p-6 rounded-2xl border border-border bg-card/60 backdrop-blur-sm shadow-sm space-y-3 hover:border-primary/50 transition-all">
            <div className="p-2.5 rounded-xl bg-amber-500/10 text-amber-500 w-fit">
              <Building2 className="w-5 h-5" />
            </div>
            <h3 className="font-bold text-foreground text-base">Kirana & MSME Shop Tools</h3>
            <p className="text-xs text-muted-foreground leading-relaxed">
              Sales entries, customer Udhar ledgers, supplier payables, overdue aging brackets (0–30, 31–60, 60+ days), and instant GST-ready CSV export.
            </p>
            <div className="pt-2 flex flex-wrap gap-1.5 text-[11px] font-mono text-muted-foreground">
              <span className="bg-secondary px-2 py-0.5 rounded">Udhar Ledger</span>
              <span className="bg-secondary px-2 py-0.5 rounded">30/60/90d Cashflow</span>
              <span className="bg-secondary px-2 py-0.5 rounded">GSTR-1 CSV</span>
            </div>
          </div>
        </div>

        {/* Security & DPDP Compliance Ribbon */}
        <div className="p-6 rounded-2xl bg-secondary/30 border border-border flex flex-col sm:flex-row items-center justify-between gap-4 text-xs">
          <div className="flex items-center space-x-3 text-left">
            <div className="p-2 rounded-lg bg-emerald-500/10 text-emerald-500">
              <ShieldCheck className="w-5 h-5" />
            </div>
            <div>
              <p className="font-bold text-foreground">Digital Personal Data Protection Act (DPDP Act 2023) Aligned</p>
              <p className="text-muted-foreground">
                We never store UPI PINs, passwords, or card CVVs. Full Right to Portability (JSON/CSV) and Right to Erasure supported.
              </p>
            </div>
          </div>
          <Link
            href="/security"
            className="text-primary hover:underline font-semibold whitespace-nowrap"
          >
            Review Security Center &rarr;
          </Link>
        </div>
      </main>

      {/* Footer */}
      <footer className="border-t border-border/80 px-8 py-6 text-center text-xs text-muted-foreground flex flex-col sm:flex-row items-center justify-between gap-2 max-w-6xl w-full mx-auto">
        <span>UPI-Smart &bull; Precision Indian Financial Cockpit &bull; Lakhs & Crores (en-IN)</span>
        <div className="flex items-center space-x-4">
          <Link href="/security" className="hover:text-foreground">Security</Link>
          <Link href="/onboarding" className="hover:text-foreground">Onboarding</Link>
          <Link href="/design-system" className="hover:text-foreground">Design Tokens</Link>
        </div>
      </footer>
    </div>
  );
}
