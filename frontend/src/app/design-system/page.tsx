"use client";

import * as React from "react";
import {
  Wallet,
  ArrowUpRight,
  ArrowDownRight,
  TrendingUp,
  Receipt,
  AlertTriangle,
  CheckCircle2,
  Filter,
  Download,
  Search,
  MoreVertical,
  SlidersHorizontal,
  Layers,
  Sparkles,
  CreditCard,
  Building,
  Users,
  ShieldCheck,
  Tag,
  ArrowRight,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { KpiCard } from "@/components/ui/kpi-card";
import { BudgetBar } from "@/components/ui/budget-bar";
import { EmptyState } from "@/components/ui/empty-state";
import { ThemeToggle } from "@/components/ui/theme-toggle";
import { formatINR, formatDate } from "@/lib/utils";

// Sample mock data for Design System Showcase
const sampleTransactions = [
  {
    id: "tx_upi_89230491",
    date: "2026-11-28",
    merchant: "Swiggy UPI",
    vpa: "swiggy@icici",
    category: "Food & Dining",
    amount: -489.0,
    type: "expense",
    status: "verified",
    confidence: "98% (Rule)",
  },
  {
    id: "tx_upi_89230492",
    date: "2026-11-27",
    merchant: "HDFC Salary Credit",
    vpa: "techcorp@hdfcbank",
    category: "Salary & Income",
    amount: 145000.0,
    type: "income",
    status: "verified",
    confidence: "100% (Rule)",
  },
  {
    id: "tx_upi_89230493",
    date: "2026-11-26",
    merchant: "Amazon India",
    vpa: "amazonpay@apl",
    category: "Shopping",
    amount: -3499.0,
    type: "expense",
    status: "flagged",
    confidence: "74% (ML)",
  },
  {
    id: "tx_upi_89230494",
    date: "2026-11-25",
    merchant: "Urban Company",
    vpa: "urbancompany@okhdfcbank",
    category: "Home & Utilities",
    amount: -1250.0,
    type: "expense",
    status: "verified",
    confidence: "92% (ML)",
  },
];

export default function DesignSystemPage() {
  const [activeTab, setActiveTab] = React.useState<"tokens" | "components" | "tables" | "charts">("tokens");
  const [selectedCategory, setSelectedCategory] = React.useState<string>("All");

  return (
    <div className="min-h-screen bg-background text-foreground transition-colors duration-200">
      {/* Top Header */}
      <header className="sticky top-0 z-50 border-b border-border bg-background/80 backdrop-blur-md px-6 py-4 flex items-center justify-between">
        <div className="flex items-center space-x-3">
          <div className="h-8 w-8 rounded-lg bg-primary flex items-center justify-center text-primary-foreground font-bold shadow-fintech-glow">
            ₹
          </div>
          <div>
            <h1 className="text-lg font-bold tracking-tight text-foreground flex items-center gap-2">
              UPI-Smart <span className="text-xs px-2 py-0.5 rounded-full bg-primary/10 text-primary font-mono font-medium">Design System</span>
            </h1>
            <p className="text-xs text-muted-foreground">Precision fintech tokens, components, and Indian formatting</p>
          </div>
        </div>

        <div className="flex items-center space-x-3">
          <div className="hidden sm:flex border border-border rounded-lg p-0.5 bg-muted/40 text-xs font-medium">
            <button
              onClick={() => setActiveTab("tokens")}
              className={`px-3 py-1.5 rounded-md transition-all ${
                activeTab === "tokens" ? "bg-background shadow-sm text-foreground" : "text-muted-foreground hover:text-foreground"
              }`}
            >
              Tokens & Colors
            </button>
            <button
              onClick={() => setActiveTab("components")}
              className={`px-3 py-1.5 rounded-md transition-all ${
                activeTab === "components" ? "bg-background shadow-sm text-foreground" : "text-muted-foreground hover:text-foreground"
              }`}
            >
              KPI & Controls
            </button>
            <button
              onClick={() => setActiveTab("tables")}
              className={`px-3 py-1.5 rounded-md transition-all ${
                activeTab === "tables" ? "bg-background shadow-sm text-foreground" : "text-muted-foreground hover:text-foreground"
              }`}
            >
              Data Tables
            </button>
          </div>
          <ThemeToggle />
          <a
            href="/"
            className="text-xs px-3 py-1.5 rounded-md border border-border bg-secondary hover:bg-secondary/80 font-medium inline-flex items-center"
          >
            Dashboard Preview <ArrowRight className="ml-1 w-3.5 h-3.5" />
          </a>
        </div>
      </header>

      {/* Main Container */}
      <main className="max-w-7xl mx-auto px-6 py-8 space-y-12">
        {/* Intro Banner */}
        <section className="p-6 rounded-2xl bg-gradient-to-r from-slate-900 via-indigo-950 to-slate-900 text-white border border-slate-800 shadow-fintech-card">
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
            <div className="space-y-1">
              <span className="text-xs font-mono tracking-wider uppercase text-indigo-400 font-semibold">
                FINTECH DESIGN SPECIFICATION
              </span>
              <h2 className="text-2xl font-bold tracking-tight">Stripe & Mercury Inspired Interface</h2>
              <p className="text-slate-300 text-sm max-w-2xl">
                Engineered for Indian digit grouping (₹ Lakhs & Crores), high-density data tables, accessible contrast ratios, and dark/light modes.
              </p>
            </div>
            <div className="flex items-center space-x-2">
              <Badge variant="income">WCAG AA Compliant</Badge>
              <Badge variant="upi">Inter + Tabular Nums</Badge>
              <Badge variant="neutral">4px Grid</Badge>
            </div>
          </div>
        </section>

        {/* SECTION 1: Design Tokens & Palette */}
        {(activeTab === "tokens" || activeTab === "components") && (
          <section className="space-y-6">
            <div className="flex items-center justify-between border-b pb-3">
              <div>
                <h3 className="text-lg font-semibold text-foreground">Color Palette & Semantic Tokens</h3>
                <p className="text-xs text-muted-foreground">Deep ink neutrals, confident indigo, emerald income, and coral expense</p>
              </div>
            </div>

            <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-6 gap-4">
              <div className="p-4 rounded-xl border bg-card space-y-2">
                <div className="h-12 w-full rounded-lg bg-primary shadow-inner" />
                <div className="text-xs">
                  <p className="font-semibold text-foreground">Primary Accent</p>
                  <p className="font-mono text-muted-foreground">Indigo (#6366F1)</p>
                </div>
              </div>

              <div className="p-4 rounded-xl border bg-card space-y-2">
                <div className="h-12 w-full rounded-lg bg-emerald-500 shadow-inner" />
                <div className="text-xs">
                  <p className="font-semibold text-foreground">Income Green</p>
                  <p className="font-mono text-muted-foreground">Emerald (#10B981)</p>
                </div>
              </div>

              <div className="p-4 rounded-xl border bg-card space-y-2">
                <div className="h-12 w-full rounded-lg bg-rose-500 shadow-inner" />
                <div className="text-xs">
                  <p className="font-semibold text-foreground">Expense Coral</p>
                  <p className="font-mono text-muted-foreground">Rose (#F43F5E)</p>
                </div>
              </div>

              <div className="p-4 rounded-xl border bg-card space-y-2">
                <div className="h-12 w-full rounded-lg bg-amber-500 shadow-inner" />
                <div className="text-xs">
                  <p className="font-semibold text-foreground">Warning Amber</p>
                  <p className="font-mono text-muted-foreground">Amber (#F59E0B)</p>
                </div>
              </div>

              <div className="p-4 rounded-xl border bg-card space-y-2">
                <div className="h-12 w-full rounded-lg bg-slate-900 border border-slate-700 shadow-inner" />
                <div className="text-xs">
                  <p className="font-semibold text-foreground">Deep Navy Neutral</p>
                  <p className="font-mono text-muted-foreground">Navy (#0F172A)</p>
                </div>
              </div>

              <div className="p-4 rounded-xl border bg-card space-y-2">
                <div className="h-12 w-full rounded-lg bg-secondary shadow-inner" />
                <div className="text-xs">
                  <p className="font-semibold text-foreground">Muted Surface</p>
                  <p className="font-mono text-muted-foreground">Muted / Border</p>
                </div>
              </div>
            </div>

            {/* Typography & Number Formatting */}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-6 pt-2">
              <Card className="p-5 space-y-3">
                <span className="text-xs font-mono uppercase text-muted-foreground font-semibold">Indian Digit Grouping (en-IN)</span>
                <div className="space-y-1">
                  <div className="text-3xl font-bold tabular-nums text-foreground">{formatINR(125000)}</div>
                  <p className="text-xs text-muted-foreground">Standard Lakh grouping: ₹1,25,000.00</p>
                </div>
                <div className="space-y-1 pt-2 border-t">
                  <div className="text-xl font-semibold tabular-nums text-emerald-600 dark:text-emerald-400">
                    {formatINR(4500000, { compact: true })}
                  </div>
                  <p className="text-xs text-muted-foreground">Compact Crore formatting: ₹45.00 L</p>
                </div>
              </Card>

              <Card className="p-5 space-y-3">
                <span className="text-xs font-mono uppercase text-muted-foreground font-semibold">Identifier Monospace</span>
                <div className="space-y-2">
                  <div className="font-mono text-xs bg-muted p-2 rounded border border-border">
                    UPI-REF: 432190881290
                  </div>
                  <div className="font-mono text-xs bg-muted p-2 rounded border border-border">
                    HASH: 5e884898da28047151d0
                  </div>
                </div>
                <p className="text-xs text-muted-foreground">JetBrains Mono for deterministic audit and transaction hashes</p>
              </Card>

              <Card className="p-5 space-y-3">
                <span className="text-xs font-mono uppercase text-muted-foreground font-semibold">Financial Badges</span>
                <div className="flex flex-wrap gap-2 pt-1">
                  <Badge variant="income">+ ₹45,000</Badge>
                  <Badge variant="expense">- ₹3,499</Badge>
                  <Badge variant="warning">80% Budget</Badge>
                  <Badge variant="upi">UPI P2P</Badge>
                  <Badge variant="destructive">Duplicate</Badge>
                  <Badge variant="secondary">Sandbox</Badge>
                </div>
                <p className="text-xs text-muted-foreground">Subtle tint backgrounds with WCAG-AA compliant text</p>
              </Card>
            </div>
          </section>
        )}

        {/* SECTION 2: KPI Cards with Sparklines */}
        {(activeTab === "tokens" || activeTab === "components") && (
          <section className="space-y-6">
            <div className="flex items-center justify-between border-b pb-3">
              <div>
                <h3 className="text-lg font-semibold text-foreground">KPI Cards & Live Sparklines</h3>
                <p className="text-xs text-muted-foreground">Summary cards configured for Indian currency with trend vectors</p>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              <KpiCard
                title="Total Income"
                amount={185000}
                change={8.5}
                changePeriod="vs last month"
                type="income"
                icon={<ArrowUpRight className="h-4 w-4 text-emerald-500" />}
                sparklineData={[120, 140, 135, 160, 175, 185]}
              />

              <KpiCard
                title="Total Expenses"
                amount={62450}
                change={-3.2}
                changePeriod="vs last month"
                type="expense"
                icon={<ArrowDownRight className="h-4 w-4 text-rose-500" />}
                sparklineData={[75, 80, 72, 68, 65, 62]}
              />

              <KpiCard
                title="Net Savings"
                amount={122550}
                change={14.8}
                changePeriod="vs last month"
                type="neutral"
                icon={<Wallet className="h-4 w-4 text-indigo-500" />}
                sparklineData={[90, 100, 105, 110, 115, 122]}
                subtitle="66.2% savings rate"
              />

              <KpiCard
                title="Month-End Forecast"
                amount={108200}
                change={-1.5}
                changePeriod="expected balance"
                type="forecast"
                icon={<TrendingUp className="h-4 w-4 text-indigo-500" />}
                sparklineData={[140, 135, 130, 125, 118, 108]}
                subtitle="Safe cushion: ₹45,000"
              />
            </div>
          </section>
        )}

        {/* SECTION 3: Budget Bars with Warning Thresholds */}
        {(activeTab === "tokens" || activeTab === "components") && (
          <section className="space-y-6">
            <div className="flex items-center justify-between border-b pb-3">
              <div>
                <h3 className="text-lg font-semibold text-foreground">Adaptive Budget Progress</h3>
                <p className="text-xs text-muted-foreground">Interactive status indicators with 80% warning and 100% breach notifications</p>
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
              <Card className="p-5 space-y-4">
                <span className="text-xs font-semibold uppercase text-emerald-600 dark:text-emerald-400">Normal Spend (&lt;80%)</span>
                <BudgetBar category="Groceries & Essentials" spent={8450} allocated={15000} />
              </Card>

              <Card className="p-5 space-y-4">
                <span className="text-xs font-semibold uppercase text-amber-600 dark:text-amber-400">Warning State (&gt;=80%)</span>
                <BudgetBar category="Food & Dining (Swiggy/Zomato)" spent={12800} allocated={15000} />
              </Card>

              <Card className="p-5 space-y-4">
                <span className="text-xs font-semibold uppercase text-rose-600 dark:text-rose-400">Over-Budget State (&gt;=100%)</span>
                <BudgetBar category="Entertainment & Shopping" spent={13200} allocated={10000} />
              </Card>
            </div>
          </section>
        )}

        {/* SECTION 4: Interactive Data Table & Filter Controls */}
        {(activeTab === "tokens" || activeTab === "tables") && (
          <section className="space-y-6">
            <div className="flex items-center justify-between border-b pb-3">
              <div>
                <h3 className="text-lg font-semibold text-foreground">Data Table (Transactions & Ingest)</h3>
                <p className="text-xs text-muted-foreground">Sortable, sticky headers, inline category editing, and anomaly flags</p>
              </div>
              <div className="flex items-center space-x-2">
                <Button variant="outline" size="sm">
                  <Filter className="w-3.5 h-3.5 mr-1.5" /> Filter
                </Button>
                <Button variant="outline" size="sm">
                  <Download className="w-3.5 h-3.5 mr-1.5" /> Export CSV
                </Button>
              </div>
            </div>

            <Card className="overflow-hidden border shadow-sm">
              <div className="p-4 border-b flex flex-wrap items-center justify-between gap-3 bg-card/60">
                <div className="relative w-72">
                  <Search className="absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
                  <Input placeholder="Search merchant, VPA, ref..." className="pl-9 text-xs" />
                </div>
                <div className="flex items-center space-x-2">
                  <span className="text-xs text-muted-foreground">Showing 4 of 4 mock transactions</span>
                </div>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm border-collapse">
                  <thead>
                    <tr className="border-b bg-muted/30 text-xs font-medium text-muted-foreground uppercase tracking-wider">
                      <th className="py-3 px-4">Date</th>
                      <th className="py-3 px-4">Merchant / Payee</th>
                      <th className="py-3 px-4">Category & Source</th>
                      <th className="py-3 px-4">Status</th>
                      <th className="py-3 px-4 text-right">Amount (₹)</th>
                      <th className="py-3 px-4 text-center">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {sampleTransactions.map((tx) => (
                      <tr key={tx.id} className="hover:bg-muted/40 transition-colors">
                        <td className="py-3 px-4 text-xs font-medium text-muted-foreground whitespace-nowrap">
                          {formatDate(tx.date)}
                        </td>
                        <td className="py-3 px-4">
                          <div className="font-semibold text-foreground text-sm">{tx.merchant}</div>
                          <div className="font-mono text-xs text-muted-foreground">{tx.vpa}</div>
                        </td>
                        <td className="py-3 px-4">
                          <div className="inline-flex items-center space-x-1.5">
                            <span className="font-medium text-xs text-foreground bg-secondary px-2 py-0.5 rounded">
                              {tx.category}
                            </span>
                          </div>
                          <div className="text-[10px] text-muted-foreground mt-0.5 font-mono">
                            {tx.confidence}
                          </div>
                        </td>
                        <td className="py-3 px-4">
                          {tx.status === "verified" ? (
                            <Badge variant="income" className="text-[10px] px-1.5 py-0">
                              <CheckCircle2 className="w-3 h-3 mr-1" /> Verified
                            </Badge>
                          ) : (
                            <Badge variant="warning" className="text-[10px] px-1.5 py-0">
                              <AlertTriangle className="w-3 h-3 mr-1" /> Check ML
                            </Badge>
                          )}
                        </td>
                        <td className="py-3 px-4 text-right font-semibold tabular-nums text-sm">
                          <span className={tx.amount > 0 ? "text-emerald-600 dark:text-emerald-400" : "text-foreground"}>
                            {formatINR(tx.amount, { showSign: true })}
                          </span>
                        </td>
                        <td className="py-3 px-4 text-center">
                          <Button variant="ghost" size="icon" className="h-7 w-7 text-muted-foreground hover:text-foreground">
                            <MoreVertical className="h-4 w-4" />
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          </section>
        )}

        {/* SECTION 5: Empty States & Error Placeholders */}
        {(activeTab === "tokens" || activeTab === "components") && (
          <section className="space-y-6">
            <div className="flex items-center justify-between border-b pb-3">
              <div>
                <h3 className="text-lg font-semibold text-foreground">Empty States & Microcopy</h3>
                <p className="text-xs text-muted-foreground">Standardized zero-data states with contextual guidance and actions</p>
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              <EmptyState
                icon={Receipt}
                title="No transactions uploaded yet"
                description="Upload an SBI, HDFC, ICICI, Axis or Indian Bank statement, or connect via Account Aggregator Sandbox."
                actionLabel="Import Bank Statement"
                onAction={() => alert("Trigger import drawer")}
              />

              <EmptyState
                icon={Sparkles}
                title="All anomalies resolved"
                description="Your transaction records are clean and verified against bank statement reconciliations. No duplicates found."
                actionLabel="Run Manual Check"
                onAction={() => alert("Running duplicate & anomaly detection")}
              />
            </div>
          </section>
        )}
      </main>
    </div>
  );
}
