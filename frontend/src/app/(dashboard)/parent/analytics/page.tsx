"use client";

import * as React from "react";
import { BarChart3, RefreshCw } from "lucide-react";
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
  ApiError,
  parentMinorApi,
  type ParentDashboardResponse,
} from "@/lib/api";
import {
  RECHARTS_AXIS_STROKE,
  RECHARTS_GRID_STROKE,
  RECHARTS_TICK_STYLE,
  RECHARTS_TOOLTIP_STYLE,
} from "@/lib/chart-theme";
import { formatINR } from "@/lib/utils";

export default function ParentAnalyticsPage() {
  const { activeWorkspace } = useAuth();
  const [selectedMinorId, setSelectedMinorId] = React.useState<string>("");
  const [dash, setDash] = React.useState<ParentDashboardResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  const load = React.useCallback(async () => {
    if (!activeWorkspace || activeWorkspace.workspace_type !== "parent") {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const res = await parentMinorApi.getParentDashboard(
        activeWorkspace.id,
        selectedMinorId || undefined
      );
      setDash(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load minor spending analytics.");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace, selectedMinorId]);

  React.useEffect(() => {
    void load();
  }, [load]);

  // Group recent minor transactions into chronological daily spend line series
  const dailyTrend = React.useMemo(() => {
    const map = new Map<string, number>();
    for (const tx of dash?.recent_minor_transactions || []) {
      if (tx.direction !== "debit" || tx.status === "reversed" || tx.status === "rejected" || tx.status === "cancelled") {
        continue;
      }
      const day = String(tx.date).slice(0, 10);
      map.set(day, (map.get(day) || 0) + (tx.amount_minor || 0));
    }
    return Array.from(map.entries())
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([date, minor]) => ({ date, spend: Number((minor / 100).toFixed(2)) }));
  }, [dash]);

  if (activeWorkspace && activeWorkspace.workspace_type !== "parent") {
    return (
      <WorkspaceRestrictedCard
        title="Minor Spending Analytics"
        allowedWorkspaces={["parent"]}
        activeWorkspace={activeWorkspace}
      />
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <BarChart3 className="h-6 w-6 text-primary" />
            Minor Spending Analytics
          </h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Period utilization, category breakdown, and daily expenditure curve across linked minor workspaces.
          </p>
        </div>

        <div className="flex items-center gap-2">
          {dash && dash.linked_minors.length > 0 && (
            <select
              aria-label="Filter minor workspace"
              value={selectedMinorId}
              onChange={(e) => setSelectedMinorId(e.target.value)}
              className="h-9 rounded-lg border border-input bg-background px-3 text-xs"
            >
              <option value="">All Linked Minors</option>
              {dash.linked_minors.map((m) => (
                <option key={m.minor_workspace_id} value={m.minor_workspace_id}>
                  {m.minor_workspace_name}
                </option>
              ))}
            </select>
          )}
          <Button variant="outline" size="sm" onClick={() => void load()} disabled={loading}>
            <RefreshCw className={`h-3.5 w-3.5 mr-1.5 ${loading ? "animate-spin" : ""}`} /> Refresh
          </Button>
        </div>
      </div>

      {error && (
        <div role="alert" className="rounded-xl border border-destructive/40 bg-destructive/10 px-4 py-3 text-xs text-destructive">
          {error}
        </div>
      )}

      {loading ? (
        <div className="space-y-4">
          <Skeleton className="h-32 rounded-xl" />
          <Skeleton className="h-64 rounded-xl" />
        </div>
      ) : !dash || dash.linked_minors.length === 0 ? (
        <EmptyState
          icon={BarChart3}
          title="No linked minors to analyze"
          description="Link an authorized minor workspace first to view spending limits and trends."
        />
      ) : (
        <>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {dash.linked_minors.map((m) => (
              <Card key={m.link_id} className="p-5 space-y-3 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-sm">{m.minor_workspace_name}</span>
                  <Badge variant="outline">
                    Monthly cap: {formatINR(m.policies.monthly_limit_minor / 100)}
                  </Badge>
                </div>
                <div className="grid grid-cols-3 gap-2 font-mono">
                  <div>
                    <p className="text-[10px] text-muted-foreground">Today</p>
                    <p className="font-semibold">{formatINR(m.spending_summary.daily_spent_minor / 100)}</p>
                  </div>
                  <div>
                    <p className="text-[10px] text-muted-foreground">7 Days</p>
                    <p className="font-semibold">{formatINR(m.spending_summary.weekly_spent_minor / 100)}</p>
                  </div>
                  <div>
                    <p className="text-[10px] text-muted-foreground">This Month</p>
                    <p className="font-semibold">{formatINR(m.spending_summary.monthly_spent_minor / 100)}</p>
                  </div>
                </div>
              </Card>
            ))}
          </div>

          <Card className="p-5 space-y-3">
            <h2 className="text-sm font-semibold">Recent Daily Outflow Trend</h2>
            {dailyTrend.length === 0 ? (
              <p className="text-xs text-muted-foreground">No recent debit transactions available to chart.</p>
            ) : (
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={dailyTrend}>
                    <CartesianGrid strokeDasharray="3 3" stroke={RECHARTS_GRID_STROKE} opacity={0.55} />
                    <XAxis
                      dataKey="date"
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
                    <Line type="monotone" dataKey="spend" name="Daily Spend" stroke="#38bdf8" strokeWidth={2.5} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}
          </Card>

          <Card className="p-5 space-y-3">
            <h2 className="text-sm font-semibold">Category Breakdown (Current Month)</h2>
            {dash.category_breakdown.length === 0 ? (
              <p className="text-xs text-muted-foreground">No settled minor spend recorded this month.</p>
            ) : (
              <div className="space-y-2">
                {dash.category_breakdown.map((c) => (
                  <div key={c.category_name} className="flex items-center justify-between text-xs py-1.5 border-b border-border last:border-0">
                    <span className="font-medium">{c.category_name}</span>
                    <span className="font-mono font-semibold">{formatINR(c.total_minor / 100)}</span>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </>
      )}
    </div>
  );
}
