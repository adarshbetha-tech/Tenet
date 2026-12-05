"use client";

import * as React from "react";
import Link from "next/link";
import { Plus, RefreshCw, ShieldAlert } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/components/providers/auth-provider";
import { apiRequest, commonApi, workspaceApi, type WorkspaceAccount } from "@/lib/api";
import {
  BalanceHeroWidget,
  type MonthlyCashflowPoint,
} from "@/components/dashboard/balance-hero-widget";
import { BankCardsGrid } from "@/components/dashboard/bank-cards-grid";
import {
  RecentTransactionsWidget,
  type DashboardTransactionItem,
  type TransactionCategoryItem,
} from "@/components/dashboard/recent-transactions-widget";
import {
  RecurringPaymentsWidget,
  type RecurringItem,
} from "@/components/dashboard/recurring-payments-widget";

function getTimeGreeting(): string {
  const hr = new Date().getHours();
  if (hr < 12) return "GOOD MORNING";
  if (hr < 17) return "GOOD AFTERNOON";
  return "GOOD EVENING";
}

function getOrdinalDateHeading(): string {
  const now = new Date();
  const day = now.getDate();
  const suffix =
    day % 10 === 1 && day !== 11
      ? "ST"
      : day % 10 === 2 && day !== 12
      ? "ND"
      : day % 10 === 3 && day !== 13
      ? "RD"
      : "TH";
  const month = now.toLocaleString("en-US", { month: "long" }).toUpperCase();
  const weekday = now.toLocaleString("en-US", { weekday: "long" }).toUpperCase();
  return `IT'S ${day}${suffix} OF ${month}, A ${weekday}`;
}

export default function PersonalDashboardPage() {
  const { user, activeWorkspace } = useAuth();
  const [accounts, setAccounts] = React.useState<WorkspaceAccount[]>([]);
  const [selectedAccountIds, setSelectedAccountIds] = React.useState<string[]>([]);
  const [rangeDays, setRangeDays] = React.useState<7 | 30 | 90 | 365>(30);
  const [summary, setSummary] = React.useState<{
    total_income: number;
    total_expense: number;
    net_savings: number;
    savings_rate_pct: number;
  } | null>(null);
  const [cashflowPoints, setCashflowPoints] = React.useState<MonthlyCashflowPoint[]>([]);
  const [recurringItems, setRecurringItems] = React.useState<RecurringItem[]>([]);
  const [transactions, setTransactions] = React.useState<DashboardTransactionItem[]>([]);
  const [categories, setCategories] = React.useState<TransactionCategoryItem[]>([]);
  const [loading, setLoading] = React.useState(true);

  const loadData = React.useCallback(async () => {
    if (!activeWorkspace || activeWorkspace.workspace_type !== "personal") {
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const [accs, dash, cashflow, recurring, txs, cats] = await Promise.all([
        workspaceApi.getAccounts(activeWorkspace.id),
        apiRequest<{
          kpis: {
            total_income: number;
            total_expense: number;
            net_savings: number;
            savings_rate_pct: number;
          };
        }>(`/api/proxy/dashboard/summary?days=${rangeDays}`, { workspaceId: activeWorkspace.id }).catch(() => null),
        apiRequest<MonthlyCashflowPoint[]>("/api/proxy/dashboard/income-vs-expense?months=6", {
          workspaceId: activeWorkspace.id,
        }).catch(() => []),
        apiRequest<RecurringItem[]>("/api/proxy/insights/recurring", {
          workspaceId: activeWorkspace.id,
        }).catch(() => []),
        commonApi.listTransactions(activeWorkspace.id).catch(() => ({ items: [], total: 0 })),
        apiRequest<TransactionCategoryItem[]>("/api/proxy/transactions/categories", {
          workspaceId: activeWorkspace.id,
        }).catch(() => []),
      ]);

      setAccounts(accs);
      setSelectedAccountIds((prev) => {
        const validIds = accs.map((a) => a.id);
        const kept = prev.filter((id) => validIds.includes(id));
        return kept.length > 0 ? kept : validIds;
      });

      setSummary(
        dash?.kpis ?? {
          total_income: 0,
          total_expense: 0,
          net_savings: 0,
          savings_rate_pct: 0,
        }
      );
      setCashflowPoints(Array.isArray(cashflow) ? cashflow : []);
      setRecurringItems(Array.isArray(recurring) ? recurring : []);
      setTransactions((txs.items || []) as unknown as DashboardTransactionItem[]);
      setCategories(Array.isArray(cats) ? cats : []);
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace, rangeDays]);

  React.useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleToggleAccount = (id: string) => {
    setSelectedAccountIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  if (activeWorkspace && activeWorkspace.workspace_type !== "personal") {
    return (
      <Card className="p-8 max-w-xl mx-auto text-center space-y-3 border-destructive/40">
        <ShieldAlert className="h-8 w-8 text-destructive mx-auto" />
        <Badge variant="destructive">403 — Personal Workspace View</Badge>
        <h1 className="text-lg font-bold">
          This dashboard belongs to Personal Finance, while {activeWorkspace.name} is{" "}
          {activeWorkspace.workspace_type}
        </h1>
        <p className="text-xs text-muted-foreground">
          Switch back to your Personal Finance workspace or open your active workspace&apos;s home dashboard.
        </p>
        <div className="flex justify-center gap-2 pt-2">
          <Link href="/select-workspace">
            <Button size="sm">Switch Workspace</Button>
          </Link>
        </div>
      </Card>
    );
  }

  const firstName = (user?.full_name || "USER").trim().split(/\s+/)[0].toUpperCase();

  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
      {/* Left Column: Recurring Payments Calendar + Paid/Upcoming */}
      <div className="xl:col-span-3">
        <RecurringPaymentsWidget items={recurringItems} loading={loading} />
      </div>

      {/* Center Column: Greeting + Banks & Balance Hero + Bank Detail Cards */}
      <div className="xl:col-span-6 space-y-5">
        <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3 px-1">
          <div className="space-y-1">
            <p className="text-[11px] font-semibold tracking-[0.14em] uppercase text-muted-foreground">
              {getTimeGreeting()}, {firstName}
            </p>
            <h1 className="text-lg sm:text-xl font-bold tracking-wide uppercase text-foreground">
              {getOrdinalDateHeading()}
            </h1>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex rounded-xl border border-border bg-secondary/40 p-0.5 text-[11px]" role="group" aria-label="Date range filter">
              {([
                [7, "7D"],
                [30, "30D"],
                [90, "90D"],
                [365, "1Y"],
              ] as const).map(([days, label]) => (
                <button
                  key={days}
                  type="button"
                  onClick={() => setRangeDays(days)}
                  className={`px-2.5 py-1 rounded-lg font-medium transition-colors ${
                    rangeDays === days ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
            <Button
              variant="outline"
              size="sm"
              onClick={() => void loadData()}
              disabled={loading}
              className="gap-1.5 rounded-xl h-8 text-xs"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
            </Button>
            <Link href="/accounts">
              <Button size="sm" className="gap-1.5 rounded-xl h-8 text-xs font-semibold">
                <Plus className="h-3.5 w-3.5" /> Add Bank
              </Button>
            </Link>
          </div>
        </div>

        <BalanceHeroWidget
          accounts={accounts}
          selectedAccountIds={selectedAccountIds}
          onToggleAccount={handleToggleAccount}
          savingsRatePct={summary?.savings_rate_pct ?? 0}
          totalIncome={summary?.total_income ?? 0}
          totalExpense={summary?.total_expense ?? 0}
          cashflowPoints={cashflowPoints}
        />

        <BankCardsGrid
          accounts={accounts}
          holderName={user?.full_name || "Account Holder"}
          workspaceId={activeWorkspace?.id}
        />

        <Card className="p-4 flex flex-wrap items-center justify-between gap-2 text-xs">
          <span className="font-semibold text-muted-foreground">Personal Intelligence Modules:</span>
          <div className="flex flex-wrap gap-1.5">
            <Link href="/expense-analysis"><Button size="xs" variant="outline">Categories</Button></Link>
            <Link href="/budgets"><Button size="xs" variant="outline">Budgets</Button></Link>
            <Link href="/goals"><Button size="xs" variant="outline">Goals</Button></Link>
            <Link href="/unusual-spending"><Button size="xs" variant="outline">Unusual Spend</Button></Link>
            <Link href="/forecasts"><Button size="xs" variant="outline">Forecasts</Button></Link>
            <Link href="/recommendations"><Button size="xs" variant="outline">AI Recommendations</Button></Link>
          </div>
        </Card>
      </div>

      {/* Right Column: Recent Transactions Feed */}
      <div className="xl:col-span-3">
        <RecentTransactionsWidget
          transactions={transactions}
          categories={categories}
          workspaceId={activeWorkspace?.id}
          loading={loading}
          onReload={loadData}
        />
      </div>
    </div>
  );
}
