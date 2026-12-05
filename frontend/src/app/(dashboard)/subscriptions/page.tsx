"use client";

import * as React from "react";
import { RefreshCw, Repeat } from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useAuth } from "@/components/providers/auth-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";
import { WorkspaceRestrictedCard } from "@/components/workspace/workspace-guard";
import {
  analyticsApi,
  ApiError,
  type AnalyticsResponse,
  type RecurringPatternItem,
} from "@/lib/api";
import {
  RECHARTS_AXIS_STROKE,
  RECHARTS_GRID_STROKE,
  RECHARTS_TICK_STYLE,
  RECHARTS_TOOLTIP_STYLE,
} from "@/lib/chart-theme";
import { formatDate, formatINR } from "@/lib/utils";

export default function SubscriptionsPage() {
  const { activeWorkspace } = useAuth();
  const [patterns, setPatterns] = React.useState<RecurringPatternItem[]>([]);
  const [analytics, setAnalytics] = React.useState<AnalyticsResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  const load = React.useCallback(async () => {
    if (!activeWorkspace || activeWorkspace.workspace_type !== "personal") {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const [rec, an] = await Promise.all([
        analyticsApi.getRecurring(activeWorkspace.id),
        analyticsApi.getAnalytics(activeWorkspace.id, "monthly"),
      ]);
      setPatterns(rec || []);
      setAnalytics(an);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load recurring subscriptions.");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace]);

  React.useEffect(() => {
    void load();
  }, [load]);

  if (activeWorkspace && activeWorkspace.workspace_type !== "personal") {
    return (
      <WorkspaceRestrictedCard
        title="Subscriptions & Recurring Payments"
        allowedWorkspaces={["personal"]}
        activeWorkspace={activeWorkspace}
      />
    );
  }

  const lineData = (analytics?.line_series || []).map((pt) => ({
    label: pt.label,
    expense: Number((pt.expense_minor / 100).toFixed(2)),
    income: Number((pt.income_minor / 100).toFixed(2)),
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <Repeat className="h-6 w-6 text-primary" />
            Subscriptions & Recurring Payments
          </h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Automatic periodicity detection across settled bills, OTT subscriptions, EMIs, and salary inflows.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={() => void load()} disabled={loading}>
          <RefreshCw className={`h-3.5 w-3.5 mr-1.5 ${loading ? "animate-spin" : ""}`} /> Refresh
        </Button>
      </div>

      {error && (
        <div role="alert" className="rounded-xl border border-destructive/40 bg-destructive/10 px-4 py-3 text-xs text-destructive">
          {error}
        </div>
      )}

      {analytics && (
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <Card className="p-4 space-y-1">
            <p className="text-[11px] font-mono uppercase text-muted-foreground">Detected Patterns</p>
            <p className="text-2xl font-bold font-mono">{patterns.length}</p>
            <p className="text-[11px] text-muted-foreground">Observed recurring streams</p>
          </Card>
          <Card className="p-4 space-y-1">
            <p className="text-[11px] font-mono uppercase text-muted-foreground">Recurring Spend (30d)</p>
            <p className="text-2xl font-bold font-mono tabular-nums">
              {formatINR(analytics.recurring_vs_discretionary.recurring_expense_minor / 100)}
            </p>
            <p className="text-[11px] text-muted-foreground">
              {analytics.recurring_vs_discretionary.recurring_pct}% of monthly expenses
            </p>
          </Card>
          <Card className="p-4 space-y-1">
            <p className="text-[11px] font-mono uppercase text-muted-foreground">Discretionary Spend (30d)</p>
            <p className="text-2xl font-bold font-mono tabular-nums">
              {formatINR(analytics.recurring_vs_discretionary.discretionary_expense_minor / 100)}
            </p>
            <p className="text-[11px] text-muted-foreground">
              {analytics.recurring_vs_discretionary.discretionary_pct}% of monthly expenses
            </p>
          </Card>
        </div>
      )}

      {lineData.length > 0 && (
        <Card className="p-5 space-y-3">
          <h2 className="text-sm font-semibold">Monthly Spend & Inflow Timeline</h2>
          <div className="h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={lineData}>
                <CartesianGrid strokeDasharray="3 3" stroke={RECHARTS_GRID_STROKE} opacity={0.55} />
                <XAxis
                  dataKey="label"
                  stroke={RECHARTS_AXIS_STROKE}
                  tick={RECHARTS_TICK_STYLE}
                />
                <YAxis
                  stroke={RECHARTS_AXIS_STROKE}
                  tick={RECHARTS_TICK_STYLE}
                />
                <Tooltip
                  formatter={(v: unknown) => formatINR(Number(v || 0))}
                  contentStyle={RECHARTS_TOOLTIP_STYLE}
                />
                <Line type="monotone" dataKey="expense" name="Expenses" stroke="#f43f5e" strokeWidth={2} />
                <Line type="monotone" dataKey="income" name="Income" stroke="#10b981" strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>
      )}

      {loading ? (
        <Skeleton className="h-44 rounded-xl" />
      ) : patterns.length === 0 ? (
        <EmptyState
          icon={Repeat}
          title="No recurring payments detected yet"
          description="Recurring bills, EMIs, and subscriptions appear automatically once 2+ matching periodic transactions exist."
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="divide-y divide-border">
            {patterns.map((p, idx) => (
              <div key={`${p.payee_merchant}-${idx}`} className="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs">
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-sm">{p.payee_merchant}</span>
                    <Badge variant="outline" className="text-[10px] uppercase">{p.cadence}</Badge>
                    <Badge variant={p.recurring_type === "salary" ? "income" : "secondary"} className="text-[10px]">
                      {p.recurring_type}
                    </Badge>
                  </div>
                  <p className="text-muted-foreground">
                    {p.occurrence_count} occurrence(s) · Last: {formatDate(p.last_date)} · Next expected:{" "}
                    <strong>{formatDate(p.next_expected_date)}</strong>
                  </p>
                </div>
                <p className="font-mono font-bold text-sm tabular-nums">
                  {formatINR(Math.abs(p.average_amount))}
                </p>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}
