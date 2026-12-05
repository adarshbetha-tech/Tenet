"use client";

import * as React from "react";
import Link from "next/link";
import { toast } from "sonner";
import {
  AlertTriangle,
  ArrowDownRight,
  ArrowRight,
  ArrowUpRight,
  HeartPulse,
  Landmark,
  Lightbulb,
  PieChart,
  Plus,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { BudgetBar } from "@/components/ui/budget-bar";
import { KpiCard } from "@/components/ui/kpi-card";
import { useAuth } from "@/components/providers/auth-provider";
import {
  analyticsApi,
  apiRequest,
  budgetsApi,
  commonApi,
  workspaceApi,
  type AccountOwnershipType,
  type AnomalyItem,
  type BudgetsListResponse,
  type ForecastResponse,
  type HealthScoreResponse,
  type RecommendationItem,
  type WorkspaceAccount,
} from "@/lib/api";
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
import { formatINR } from "@/lib/utils";

interface DashboardSummaryResponse {
  kpis: {
    total_income_minor: number;
    total_expense_minor: number;
    net_savings_minor: number;
    current_liquid_balance_minor: number;
    month_end_forecast_minor: number;
    daily_burn_rate_minor: number;
    monthly_expenditure_minor: number;
    total_income: number;
    total_expense: number;
    net_savings: number;
    savings_rate_pct: number;
    current_liquid_balance: number;
    month_end_forecast: number;
    daily_burn_rate: number;
    monthly_expenditure: number;
  };
  month_over_month: {
    current_month: string;
    previous_month: string;
    current_month_expense_minor: number;
    previous_month_expense_minor: number;
    expense_change_minor: number;
    expense_change_pct: number | null;
    current_month_income_minor: number;
    previous_month_income_minor: number;
    income_change_minor: number;
    income_change_pct: number | null;
  };
  highest_spending_categories: Array<{
    category_id: string | null;
    name: string;
    color: string;
    amount_minor: number;
    amount: number;
    percentage: number;
    transaction_count: number;
  }>;
  trends?: {
    income_sparkline?: number[];
    expense_sparkline?: number[];
    savings_sparkline?: number[];
  };
}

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
  const [ownershipFilter, setOwnershipFilter] = React.useState<AccountOwnershipType | "all">("all");

  const [accounts, setAccounts] = React.useState<WorkspaceAccount[]>([]);
  const [selectedAccountIds, setSelectedAccountIds] = React.useState<string[]>([]);
  const [summaryData, setSummaryData] = React.useState<DashboardSummaryResponse | null>(null);
  const [cashflowPoints, setCashflowPoints] = React.useState<MonthlyCashflowPoint[]>([]);
  const [recurringItems, setRecurringItems] = React.useState<RecurringItem[]>([]);
  const [transactions, setTransactions] = React.useState<DashboardTransactionItem[]>([]);
  const [categories, setCategories] = React.useState<TransactionCategoryItem[]>([]);
  const [budgets, setBudgets] = React.useState<BudgetsListResponse | null>(null);
  const [anomalies, setAnomalies] = React.useState<AnomalyItem[]>([]);
  const [forecast, setForecast] = React.useState<ForecastResponse | null>(null);
  const [recommendations, setRecommendations] = React.useState<RecommendationItem[]>([]);
  const [healthScore, setHealthScore] = React.useState<HealthScoreResponse | null>(null);
  const [loading, setLoading] = React.useState(true);

  const loadData = React.useCallback(async () => {
    if (!activeWorkspace || activeWorkspace.workspace_type !== "personal") {
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const scopeQs = new URLSearchParams();
      if (ownershipFilter !== "all") scopeQs.set("ownership_type", ownershipFilter);
      const qsSuffix = scopeQs.toString() ? `?${scopeQs.toString()}` : "";
      const cfQs = new URLSearchParams({ months: "6" });
      if (ownershipFilter !== "all") cfQs.set("ownership_type", ownershipFilter);

      const scopeOpts = { ownershipType: ownershipFilter };

      const [
        accs,
        dash,
        cashflow,
        recurring,
        txs,
        cats,
        budgetRes,
        anomRes,
        forecastRes,
        recRes,
        healthRes,
      ] = await Promise.all([
        workspaceApi.getAccounts(activeWorkspace.id, scopeOpts),
        apiRequest<DashboardSummaryResponse>(`/api/proxy/dashboard/summary${qsSuffix}`, {
          workspaceId: activeWorkspace.id,
        }).catch(() => null),
        apiRequest<MonthlyCashflowPoint[]>(`/api/proxy/dashboard/income-vs-expense?${cfQs.toString()}`, {
          workspaceId: activeWorkspace.id,
        }).catch(() => []),
        analyticsApi.getRecurring(activeWorkspace.id, scopeOpts).catch(() => []),
        commonApi.listTransactions(activeWorkspace.id).catch(() => ({ items: [], total: 0 })),
        apiRequest<TransactionCategoryItem[]>("/api/proxy/transactions/categories", {
          workspaceId: activeWorkspace.id,
        }).catch(() => []),
        budgetsApi.list(activeWorkspace.id).catch(() => null),
        analyticsApi.getAnomalies(activeWorkspace.id, 30, scopeOpts).catch(() => ({ items: [] })),
        analyticsApi.getForecast(activeWorkspace.id).catch(() => null),
        analyticsApi.getRecommendations(activeWorkspace.id, scopeOpts).catch(() => ({ recommendations: [] })),
        analyticsApi.getHealthScore(activeWorkspace.id, scopeOpts).catch(() => null),
      ]);

      setAccounts(accs);
      setSelectedAccountIds((prev) => {
        const validIds = accs.map((a) => a.id);
        const kept = prev.filter((id) => validIds.includes(id));
        return kept.length > 0 ? kept : validIds;
      });

      setSummaryData(dash);
      setCashflowPoints(Array.isArray(cashflow) ? cashflow : []);
      setRecurringItems(Array.isArray(recurring) ? (recurring as unknown as RecurringItem[]) : []);
      setTransactions((txs.items || []) as unknown as DashboardTransactionItem[]);
      setCategories(Array.isArray(cats) ? cats : []);
      setBudgets(budgetRes);
      setAnomalies(anomRes?.items || []);
      setForecast(forecastRes);
      setRecommendations(recRes?.recommendations || []);
      setHealthScore(healthRes);
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace, ownershipFilter]);

  React.useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleToggleAccount = React.useCallback((id: string) => {
    setSelectedAccountIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  }, []);

  const firstName = React.useMemo(
    () => (user?.full_name || "USER").trim().split(/\s+/)[0].toUpperCase(),
    [user?.full_name]
  );
  const kpis = summaryData?.kpis;
  const mom = summaryData?.month_over_month;
  const topCategories = React.useMemo(
    () => summaryData?.highest_spending_categories || [],
    [summaryData?.highest_spending_categories]
  );
  const needsReviewCount = React.useMemo(
    () => transactions.filter((t) => Boolean(t.needs_review)).length,
    [transactions]
  );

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

  return (
    <div className="space-y-6">
      {/* Top Ownership Scope Bar */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 rounded-2xl border border-border/80 bg-card/70 px-4 py-3">
        <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Account ownership scope">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground mr-1">
            Ownership Scope:
          </span>
          {(["all", "personal", "family", "joint"] as const).map((item) => (
            <Button
              key={item}
              aria-pressed={ownershipFilter === item}
              size="xs"
              variant={ownershipFilter === item ? "default" : "outline"}
              onClick={() => setOwnershipFilter(item)}
              className="capitalize"
            >
              {item === "all" ? "All Accounts" : item}
            </Button>
          ))}
        </div>

        <Button
          size="xs"
          variant="ghost"
          onClick={() => void loadData()}
          className="gap-1.5 text-muted-foreground"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh
        </Button>
      </div>

      {/* First-Time Empty Account Onboarding Prompt */}
      {!loading && accounts.length === 0 && (
        <Card className="p-6 border-border bg-card flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="space-y-1">
            <div className="flex items-center gap-2">
              <Landmark className="h-4 w-4 text-primary" />
              <h2 className="text-sm font-semibold">No bank accounts matched this view</h2>
            </div>
            <p className="text-xs text-muted-foreground">
              Connect a Savings, Current, Salary, Joint, FD, or RD account to start tracking balances and cash flow.
            </p>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <Link href="/onboarding">
              <Button size="sm" className="gap-1.5">
                <Plus className="h-3.5 w-3.5" /> Connect Bank Account
              </Button>
            </Link>
          </div>
        </Card>
      )}

      {/* Primary 3-Column Bento Overview */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
        {/* Left Column: Recurring Payments Calendar + Paid/Upcoming */}
        <div className="xl:col-span-3">
          <RecurringPaymentsWidget items={recurringItems} loading={loading} />
        </div>

        {/* Center Column: Greeting + Balance Hero + Linked Bank Cards */}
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
              <Button
                variant="outline"
                size="sm"
                onClick={() => void loadData()}
                disabled={loading}
                className="gap-1.5 rounded-xl h-8 text-xs"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
              </Button>
              <Link href="/import">
                <Button variant="outline" size="sm" className="gap-1.5 rounded-xl h-8 text-xs">
                  Import Statement
                </Button>
              </Link>
              <Link href="/accounts">
                <Button size="sm" className="gap-1.5 rounded-xl h-8 text-xs font-semibold">
                  <Plus className="h-3.5 w-3.5" /> Add Bank
                </Button>
              </Link>
            </div>
          </div>

          {/* MoM + Health KPIs */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <KpiCard
              title="Period Income"
              amount={kpis?.total_income ?? 0}
              change={mom?.income_change_pct ?? undefined}
              changePeriod="vs last month"
              type="income"
              sparklineData={
                summaryData?.trends?.income_sparkline && summaryData.trends.income_sparkline.length >= 2
                  ? summaryData.trends.income_sparkline
                  : undefined
              }
            />
            <KpiCard
              title="Period Spend"
              amount={kpis?.total_expense ?? 0}
              change={mom?.expense_change_pct ?? undefined}
              changePeriod="vs last month"
              type="expense"
              sparklineData={
                summaryData?.trends?.expense_sparkline && summaryData.trends.expense_sparkline.length >= 2
                  ? summaryData.trends.expense_sparkline
                  : undefined
              }
            />
            <KpiCard
              title="Predicted 30d Balance"
              amount={
                forecast?.status === "ok"
                  ? forecast.month_end_balance
                  : kpis?.month_end_forecast ?? kpis?.current_liquid_balance ?? 0
              }
              subtitle={
                forecast?.status === "ok"
                  ? `Daily burn ${formatINR(forecast.daily_burn_rate)}`
                  : "Forecast builds over 7+ active days"
              }
              type="forecast"
            />
            <KpiCard
              title="Net Savings"
              amount={kpis?.net_savings ?? 0}
              subtitle={
                healthScore?.status === "ok" && healthScore.score !== null
                  ? `Health ${healthScore.score}/100${needsReviewCount > 0 ? ` · ${needsReviewCount} to review` : ""}`
                  : needsReviewCount > 0
                  ? `${needsReviewCount} categories to review`
                  : "Deterministic ledger math"
              }
              type="neutral"
              sparklineData={
                summaryData?.trends?.savings_sparkline && summaryData.trends.savings_sparkline.length >= 2
                  ? summaryData.trends.savings_sparkline
                  : undefined
              }
            />
          </div>

          <BalanceHeroWidget
            accounts={accounts}
            selectedAccountIds={selectedAccountIds}
            onToggleAccount={handleToggleAccount}
            savingsRatePct={kpis?.savings_rate_pct ?? 0}
            totalIncome={kpis?.total_income ?? 0}
            totalExpense={kpis?.total_expense ?? 0}
            cashflowPoints={cashflowPoints}
          />

          <BankCardsGrid
            accounts={accounts}
            holderName={user?.full_name || "Account Holder"}
            workspaceId={activeWorkspace?.id}
          />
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

      {/* Financial Intelligence & Context-Aware Insights Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        {/* 1. Expense Categorization & MoM Breakdown */}
        <Card className="p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold flex items-center gap-2">
              <PieChart className="h-4 w-4 text-primary" /> Expense Categorization
            </h2>
            <Link href="/expense-analysis" className="text-xs text-primary hover:underline flex items-center gap-1">
              Details <ArrowRight className="h-3 w-3" />
            </Link>
          </div>

          {mom && (
            <div className="rounded-xl border border-border/80 bg-secondary/25 p-3 flex items-center justify-between text-xs">
              <div>
                <p className="text-[11px] text-muted-foreground">Month-over-Month Spend</p>
                <p className="font-mono font-semibold">
                  {formatINR((mom.current_month_expense_minor || 0) / 100)} vs{" "}
                  {formatINR((mom.previous_month_expense_minor || 0) / 100)}
                </p>
              </div>
              {mom.expense_change_pct !== null && (
                <Badge
                  variant={mom.expense_change_pct > 0 ? "destructive" : "secondary"}
                  className="font-mono gap-0.5"
                >
                  {mom.expense_change_pct > 0 ? (
                    <ArrowUpRight className="h-3 w-3" />
                  ) : (
                    <ArrowDownRight className="h-3 w-3" />
                  )}
                  {Math.abs(mom.expense_change_pct)}%
                </Badge>
              )}
            </div>
          )}

          {topCategories.length === 0 ? (
            <p className="text-xs text-muted-foreground">
              Import or record transactions to see category distribution.
            </p>
          ) : (
            <div className="space-y-2.5">
              {topCategories.slice(0, 5).map((cat) => (
                <div key={cat.name} className="space-y-1">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-medium truncate">{cat.name}</span>
                    <span className="font-mono text-[11px] text-muted-foreground">
                      {formatINR(cat.amount)} ({cat.percentage}%)
                    </span>
                  </div>
                  <div className="h-1.5 rounded-full bg-secondary overflow-hidden">
                    <div
                      className="h-full rounded-full"
                      style={{
                        width: `${Math.min(100, Math.max(4, cat.percentage))}%`,
                        backgroundColor: cat.color || "var(--primary)",
                      }}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>

        {/* 2. Budget Tracking & Predictive Expenditure */}
        <Card className="p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold flex items-center gap-2">
              <TrendingUp className="h-4 w-4 text-primary" /> Budgets &amp; Predictive Spend
            </h2>
            <Link href="/budgets" className="text-xs text-primary hover:underline flex items-center gap-1">
              Manage <ArrowRight className="h-3 w-3" />
            </Link>
          </div>

          {forecast?.status === "ok" && forecast.horizons?.["30"] ? (
            <div className="rounded-xl border border-border/80 bg-secondary/25 p-3 space-y-1 text-xs">
              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">30-Day Predicted Expenditure</span>
                <span className="font-mono font-bold">
                  {formatINR(forecast.horizons["30"].total_projected_expense)}
                </span>
              </div>
              <p className="text-[11px] text-muted-foreground">
                Discretionary: {formatINR(forecast.horizons["30"].expected_discretionary_expense)} &bull; Recurring:{" "}
                {formatINR(forecast.horizons["30"].expected_recurring_expense)}
              </p>
            </div>
          ) : (
            <div className="rounded-xl border border-dashed border-border p-3 text-[11px] text-muted-foreground">
              {forecast?.reason || "Record transactions across at least 7 days to unlock EWMA expenditure forecasting."}
            </div>
          )}

          {budgets && budgets.items.length > 0 ? (
            <div className="space-y-3">
              {budgets.items.slice(0, 3).map((b) => (
                <BudgetBar
                  key={b.id || b.name}
                  category={b.category_name}
                  spent={b.current_spent}
                  allocated={b.monthly_limit}
                />
              ))}
            </div>
          ) : (
            <p className="text-xs text-muted-foreground">
              No monthly category budgets set yet. Configure targets on the Budgets page for 80%/100% overrun alerts.
            </p>
          )}

          {anomalies.length > 0 && (
            <div className="pt-2 border-t border-border space-y-1.5">
              <div className="flex items-center justify-between text-xs font-semibold text-amber-500">
                <span className="flex items-center gap-1">
                  <AlertTriangle className="h-3.5 w-3.5" /> Unusual Transactions ({anomalies.length})
                </span>
                <Link href="/unusual-spending" className="underline text-[11px]">
                  Inspect
                </Link>
              </div>
              <p className="text-[11px] text-muted-foreground truncate">
                {anomalies[0].payee_merchant} ({formatINR(anomalies[0].amount)}): {anomalies[0].reason}
              </p>
            </div>
          )}
        </Card>

        {/* 3. Context-Aware Insights & Recommendations with Numerical Evidence */}
        <Card className="p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold flex items-center gap-2">
              <Lightbulb className="h-4 w-4 text-primary" /> Context-Aware Insights
            </h2>
            <Link href="/insights" className="text-xs text-primary hover:underline flex items-center gap-1">
              All Insights <ArrowRight className="h-3 w-3" />
            </Link>
          </div>

          {recommendations.length === 0 ? (
            <div className="rounded-xl border border-dashed border-border p-4 text-xs text-muted-foreground space-y-2">
              <p className="flex items-center gap-1.5 font-medium text-foreground">
                <Sparkles className="h-3.5 w-3.5 text-primary" /> Waiting for activity
              </p>
              <p>
                Insights on spending increases, unusual activity, budget overruns, recurring bills, and savings opportunities appear automatically once transactions are present.
              </p>
            </div>
          ) : (
            <div className="space-y-2.5 max-h-80 overflow-y-auto pr-1">
              {recommendations.slice(0, 4).map((rec) => (
                <div
                  key={rec.id}
                  className="rounded-xl border border-border bg-secondary/20 p-3 space-y-1.5 text-xs"
                >
                  <div className="flex items-start justify-between gap-2">
                    <span className="font-semibold leading-snug">{rec.title}</span>
                    <Badge
                      variant={rec.severity === "high" ? "destructive" : "outline"}
                      className="text-[10px] shrink-0 uppercase"
                    >
                      {rec.severity}
                    </Badge>
                  </div>
                  <p className="text-muted-foreground leading-relaxed">{rec.description}</p>
                  <p className="text-[10px] font-mono text-muted-foreground/90 border-t border-border/60 pt-1">
                    Evidence: {rec.rationale}
                  </p>
                </div>
              ))}
            </div>
          )}

          {healthScore?.status === "ok" && (
            <div className="pt-2 border-t border-border flex items-center justify-between text-xs">
              <span className="flex items-center gap-1.5 text-muted-foreground">
                <HeartPulse className="h-3.5 w-3.5 text-primary" /> Financial Health
              </span>
              <span className="font-mono font-bold text-primary">{healthScore.score} / 100</span>
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
