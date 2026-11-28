import Link from "next/link";
import { ArrowRight, ShieldCheck, Zap, Layers, BarChart3, Users, Building2 } from "lucide-react";
import { ThemeToggle } from "@/components/ui/theme-toggle";

export default function Home() {
  return (
    <div className="min-h-screen bg-background text-foreground flex flex-col justify-between">
      {/* Header */}
      <header className="border-b border-border/80 px-8 py-5 flex items-center justify-between backdrop-blur-md sticky top-0 z-50 bg-background/90">
        <div className="flex items-center space-x-3">
          <div className="h-9 w-9 rounded-xl bg-primary flex items-center justify-center text-primary-foreground font-black text-lg shadow-fintech-glow">
            ₹
          </div>
          <div>
            <span className="font-bold text-xl tracking-tight text-foreground">UPI-Smart</span>
            <span className="ml-2 text-xs uppercase font-mono px-2 py-0.5 rounded-full bg-primary/10 text-primary font-semibold">
              Preview
            </span>
          </div>
        </div>

        <div className="flex items-center space-x-4">
          <Link
            href="/design-system"
            className="text-sm font-medium text-muted-foreground hover:text-foreground transition-colors"
          >
            Design System
          </Link>
          <ThemeToggle />
          <Link
            href="/design-system"
            className="text-sm font-medium bg-primary text-primary-foreground px-4 py-2 rounded-lg hover:bg-primary-hover shadow-sm transition-all"
          >
            Explore System <ArrowRight className="inline ml-1 w-4 h-4" />
          </Link>
        </div>
      </header>

      {/* Hero Section */}
      <main className="max-w-5xl mx-auto px-6 py-20 text-center space-y-8">
        <div className="inline-flex items-center space-x-2 px-3 py-1 rounded-full border border-primary/20 bg-primary/5 text-primary text-xs font-semibold">
          <Zap className="w-3.5 h-3.5" />
          <span>Phase 0: Architecture & Design System Ready</span>
        </div>

        <h1 className="text-4xl sm:text-6xl font-extrabold tracking-tight text-foreground max-w-4xl mx-auto leading-tight">
          Where am I spending the <span className="text-transparent bg-clip-text bg-gradient-to-r from-indigo-500 via-emerald-400 to-indigo-400">most money?</span>
        </h1>

        <p className="text-lg text-muted-foreground max-w-2xl mx-auto leading-relaxed">
          The intelligent financial cockpit unifying personal, family, and small-business accounts in India. Tailored for ₹ Lakhs/Crores, UPI VPA classification, and bank statement intelligence.
        </p>

        <div className="flex flex-wrap items-center justify-center gap-4 pt-4">
          <Link
            href="/design-system"
            className="h-11 px-6 rounded-lg bg-primary text-primary-foreground font-medium text-sm flex items-center shadow-lg shadow-primary/20 hover:bg-primary-hover transition-all"
          >
            View /design-system Showcase <ArrowRight className="ml-2 w-4 h-4" />
          </Link>
        </div>

        {/* Feature Highlights Grid */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6 pt-16 text-left">
          <div className="p-6 rounded-xl border border-border bg-card shadow-sm space-y-2">
            <div className="p-2.5 rounded-lg bg-emerald-500/10 text-emerald-500 w-fit">
              <BarChart3 className="w-5 h-5" />
            </div>
            <h3 className="font-semibold text-foreground">Indian Banking Ingest</h3>
            <p className="text-xs text-muted-foreground leading-relaxed">
              Native parsers for SBI, HDFC, ICICI, Axis & Indian Bank with deterministic dedupe hashes.
            </p>
          </div>

          <div className="p-6 rounded-xl border border-border bg-card shadow-sm space-y-2">
            <div className="p-2.5 rounded-lg bg-indigo-500/10 text-indigo-500 w-fit">
              <Users className="w-5 h-5" />
            </div>
            <h3 className="font-semibold text-foreground">Family & Teen Controls</h3>
            <p className="text-xs text-muted-foreground leading-relaxed">
              Allowance management, category spend caps, and parent-approved micro-purchases.
            </p>
          </div>

          <div className="p-6 rounded-xl border border-border bg-card shadow-sm space-y-2">
            <div className="p-2.5 rounded-lg bg-amber-500/10 text-amber-500 w-fit">
              <Building2 className="w-5 h-5" />
            </div>
            <h3 className="font-semibold text-foreground">Kirana & MSME Tools</h3>
            <p className="text-xs text-muted-foreground leading-relaxed">
              Pending payables/receivables, supplier tracking, and 30/60/90-day cash projections.
            </p>
          </div>
        </div>
      </main>

      {/* Footer */}
      <footer className="border-t border-border/80 px-8 py-6 text-center text-xs text-muted-foreground">
        UPI-Smart &bull; Designed with high-density Stripe/Mercury principles &bull; DPDP Act Aligned
      </footer>
    </div>
  );
}
