"use client";

import * as React from "react";
import { BarChart3, Calendar, RefreshCw, TrendingDown, TrendingUp } from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { toast } from "sonner";
import { useAuth } from "@/components/providers/auth-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { WorkspaceRestrictedCard } from "@/components/workspace/workspace-guard";
import { analyticsApi, ApiError, type AnalyticsPeriod, type AnalyticsResponse } from "@/lib/api";
import {
  RECHARTS_AXIS_STROKE,
  RECHARTS_GRID_STROKE,
  RECHARTS_TICK_STYLE,
  RECHARTS_TOOLTIP_STYLE,
} from "@/lib/chart-theme";
import { formatINR } from "@/lib/utils";

const PERIODS: Array<{ value: AnalyticsPeriod; label: string }> = [
  { value: "daily", label: "Daily" },
  { value: "weekly", label: "Weekly" },
  { value: "monthly", label: "Monthly" },
  { value: "yearly", label: "Yearly" },
];

export default function ExpenseAnalysisPage() {
  const { activeWorkspace } = useAuth();
  const [period, setPeriod] = React.useState<AnalyticsPeriod>("monthly");
  const [startDate, setStartDate] = React.useState("");
  const [endDate, setEndDate] = React.useState("");
  const [data, setData] = React.useState<AnalyticsResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  const loadAnalytics = React.useCallback(async () => {
    if (!activeWorkspace || activeWorkspace.workspace_type !== "personal") {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const res = await analyticsApi.getAnalytics(
        activeWorkspace.id,
        period,
        startDate || undefined,
        endDate || undefined
      );
      setData(res);
    } catch (err) {
      const msg = err instanceof ApiError ? err.detail : "Failed to load expense analytics.";
      setError(msg);
      toast.error(msg);
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace, period, startDate, endDate]);

  React.useEffect(() => {
    void loadAnalytics();
  }, [loadAnalytics]);

  if (activeWorkspace && activeWorkspace.workspace_type !== "personal") {
    return (
      <WorkspaceRestrictedCard
        title="Expense Analysis"
        allowedWorkspaces={["personal"]}
        activeWorkspace={activeWorkspace}
      />
    );
  }

  const lineData = (data?.line_series || []).map((pt) => ({
    label: pt.label,
    income: Number((pt.income_minor / 100).toFixed(2)),
    expense: Number((pt.expense_minor / 100).toFixed(2)),
    net: Number((pt.net_minor / 100).toFixed(2)),
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <BarChart3 className="h-6 w-6 text-primary" />
            Expense Analysis
          </h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Deterministic integer-paise cash flow, category breakdown, merchant concentration & MoM deltas.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-xl border border-border bg-card p-1">
            {PERIODS.map((p) => (
              <button
                key={p.value}
                type="button"
                onClick={() => setPeriod(p.value)}
                className={`px-3 py-1 rounded-lg text-xs font-medium transition-colors ${
                  period === p.value
                    ? "bg-primary text-primary-foreground"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                {p.label}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-1.5">
            <Calendar className="h-3.5 w-3.5 text-muted-foreground" />
            <Input
              type="date"
              aria-label="Start date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              className="h-8 w-36 text-xs"
            />
            <span className="text-xs text-muted-foreground">to</span>
            <Input
              type="date"
              aria-label="End date"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
              className="h-8 w-36 text-xs"
            />
          </div>

          <Button variant="outline" size="sm" onClick={() => void loadAnalytics()} disabled={loading}>
            <RefreshCw className={`h-3.5 w-3.5 mr-1.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </Button>
        </div>
      </div>

      {error && (
        <div role="alert" className="rounded-xl border border-destructive/40 bg-destructive/10 px-4 py-3 text-xs text-destructive">
          {error}
        </div>
      )}

      {loading ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <Skeleton className="h-28 rounded-xl" />
          <Skeleton className="h-28 rounded-xl" />
          <Skeleton className="h-28 rounded-xl" />
          <Skeleton className="h-28 rounded-xl" />
          <Skeleton className="h-72 rounded-xl sm:col-span-2 lg:col-span-4" />
        </div>
      ) : !data || data.transaction_count === 0 ? (
        <EmptyState
          icon={BarChart3}
          title="No settled transactions in selected range"
          description="Add manual transactions or import a CSV/Excel bank statement in Personal Finance to view category, merchant, and cash-flow trends."
        />
      ) : (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <Card className="p-4 space-y-1">
              <p className="text-[11px] font-mono uppercase text-muted-foreground">Total Expenses</p>
              <p className="text-2xl font-bold font-mono tabular-nums text-rose-500">
                {formatINR(data.total_expenses_minor / 100)}
              </p>
              <p className="text-[11px] text-muted-foreground">
                Avg daily: {formatINR(data.average_daily_expenditure_minor / 100)}
              </p>
            </Card>

            <Card className="p-4 space-y-1">
              <p className="text-[11px] font-mono uppercase text-muted-foreground">Total Income</p>
              <p className="text-2xl font-bold font-mono tabular-nums text-emerald-500">
                {formatINR(data.total_income_minor / 100)}
              </p>
              <p className="text-[11px] text-muted-foreground">
                {data.transaction_count} transactions ({data.period_days}d)
              </p>
            </Card>

            <Card className="p-4 space-y-1">
              <p className="text-[11px] font-mono uppercase text-muted-foreground">Net Savings Rate</p>
              <p className="text-2xl font-bold font-mono tabular-nums">
                {data.savings_rate_pct.toFixed(1)}%
              </p>
              <p className="text-[11px] text-muted-foreground">
                Net flow: {formatINR(data.net_cash_flow_minor / 100, { showSign: true })}
              </p>
            </Card>

            <Card className="p-4 space-y-1">
              <p className="text-[11px] font-mono uppercase text-muted-foreground">Month-over-Month</p>
              <div className="flex items-center gap-1.5">
                {data.month_over_month.expense_change_minor > 0 ? (
                  <TrendingUp className="h-4 w-4 text-rose-500" />
                ) : (
                  <TrendingDown className="h-4 w-4 text-emerald-500" />
                )}
                <p className="text-xl font-bold font-mono tabular-nums">
                  {data.month_over_month.expense_change_pct !== null
                    ? `${data.month_over_month.expense_change_pct > 0 ? "+" : ""}${data.month_over_month.expense_change_pct}%`
                    : "N/A"}
                </p>
              </div>
              <p className="text-[11px] text-muted-foreground">
                This month: {formatINR(data.month_over_month.current_month_expense_minor / 100)}
              </p>
            </Card>
          </div>

          <Card className="p-5 space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-semibold">Income vs. Expenditure Trend</h2>
                <p className="text-xs text-muted-foreground">
                  Excludes reversed entries & internal transfers; historical imports preserved accurately.
                </p>
              </div>
              <div className="flex items-center gap-2 text-xs">
                <Badge variant="outline">
                  Recurring {data.recurring_vs_discretionary.recurring_pct}% (
                  {formatINR(data.recurring_vs_discretionary.recurring_expense_minor / 100)})
                </Badge>
                <Badge variant="outline">
                  Discretionary {data.recurring_vs_discretionary.discretionary_pct}% (
                  {formatINR(data.recurring_vs_discretionary.discretionary_expense_minor / 100)})
                </Badge>
              </div>
            </div>

            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={lineData}>
                  <CartesianGrid strokeDasharray="3 3" stroke={RECHARTS_GRID_STROKE} opacity={0.55} />
                  <XAxis
                    dataKey="label"
                    stroke={RECHARTS_AXIS_STROKE}
                    tick={RECHARTS_TICK_STYLE}
                    tickLine={{ stroke: RECHARTS_GRID_STROKE }}
                  />
                  <YAxis
                    stroke={RECHARTS_AXIS_STROKE}
                    tick={RECHARTS_TICK_STYLE}
                    tickLine={{ stroke: RECHARTS_GRID_STROKE }}
                    tickFormatter={(v) => `₹${Math.round(Number(v)).toLocaleString("en-IN")}`}
                  />
                  <Tooltip
                    formatter={(val: unknown) => formatINR(Number(val || 0))}
                    contentStyle={RECHARTS_TOOLTIP_STYLE}
                  />
                  <Line type="monotone" dataKey="income" name="Income" stroke="#10b981" strokeWidth={2.5} dot={{ r: 3 }} />
                  <Line type="monotone" dataKey="expense" name="Expenses" stroke="#f43f5e" strokeWidth={2.5} dot={{ r: 3 }} />
                  <Line type="monotone" dataKey="net" name="Net Cash Flow" stroke="#38bdf8" strokeWidth={2} strokeDasharray="4 4" dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </Card>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <Card className="p-5 space-y-4">
              <h2 className="text-sm font-semibold">Category Distribution</h2>
              {data.category_breakdown.length === 0 ? (
                <p className="text-xs text-muted-foreground">No expense categories recorded for this period.</p>
              ) : (
                <div className="space-y-3">
                  {data.category_breakdown.map((cat, idx) => (
                    <div key={`${cat.category_id || cat.category_name}-${idx}`} className="space-y-1">
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-medium flex items-center gap-2">
                          <span
                            className="h-2.5 w-2.5 rounded-full inline-block"
                            style={{ backgroundColor: cat.color || "#6366F1" }}
                          />
                          {cat.category_name}
                          <span className="text-muted-foreground">({cat.transaction_count})</span>
                        </span>
                        <span className="font-mono font-semibold tabular-nums">
                          {formatINR(cat.amount_minor / 100)} ({cat.percentage.toFixed(1)}%)
                        </span>
                      </div>
                      <div className="h-2 w-full rounded-full bg-secondary overflow-hidden">
                        <div
                          className="h-full rounded-full transition-all"
                          style={{
                            width: `${Math.min(100, cat.percentage)}%`,
                            backgroundColor: cat.color || "#6366F1",
                          }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </Card>

            <Card className="p-5 space-y-4">
              <h2 className="text-sm font-semibold">Top Merchants Concentration</h2>
              {data.top_merchants.length === 0 ? (
                <p className="text-xs text-muted-foreground">No merchant outflows recorded for this period.</p>
              ) : (
                <div className="divide-y divide-border">
                  {data.top_merchants.map((m, idx) => (
                    <div key={`${m.payee_merchant}-${idx}`} className="py-2.5 flex items-center justify-between text-xs">
                      <div>
                        <p className="font-medium">{m.payee_merchant}</p>
                        <p className="text-[11px] text-muted-foreground">{m.transaction_count} transaction(s)</p>
                      </div>
                      <p className="font-mono font-semibold tabular-nums">{formatINR(m.amount_minor / 100)}</p>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
