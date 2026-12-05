"use client";

import * as React from "react";
import { Activity, AlertTriangle, RefreshCw } from "lucide-react";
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
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { WorkspaceRestrictedCard } from "@/components/workspace/workspace-guard";
import { ApiError, businessApi, type BusinessCashFlowResponse } from "@/lib/api";
import {
  RECHARTS_AXIS_STROKE,
  RECHARTS_GRID_STROKE,
  RECHARTS_TICK_STYLE,
  RECHARTS_TOOLTIP_STYLE,
} from "@/lib/chart-theme";
import { formatINR } from "@/lib/utils";

export default function BusinessCashFlowPage() {
  const { activeWorkspace } = useAuth();
  const [periodDays, setPeriodDays] = React.useState(30);
  const [reserveRupees, setReserveRupees] = React.useState("25000");
  const [data, setData] = React.useState<BusinessCashFlowResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  const load = React.useCallback(async () => {
    if (!activeWorkspace || activeWorkspace.workspace_type !== "business") {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    const reserveMinor = Math.max(0, Math.round((Number(reserveRupees) || 0) * 100));
    try {
      const res = await businessApi.getCashFlowProjection(activeWorkspace.id, periodDays, reserveMinor);
      setData(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load business cash flow.");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace, periodDays, reserveRupees]);

  React.useEffect(() => {
    void load();
  }, [load]);

  if (activeWorkspace && activeWorkspace.workspace_type !== "business") {
    return (
      <WorkspaceRestrictedCard
        title="Business Cash Flow"
        allowedWorkspaces={["business"]}
        activeWorkspace={activeWorkspace}
      />
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <Activity className="h-6 w-6 text-primary" />
            Business Cash Flow &amp; Runway
          </h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Track opening &amp; closing liquidity, receivable/payable working capital, and 30/60/90-day projections.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Input
            type="number"
            min="0"
            className="w-36 h-8 text-xs"
            placeholder="Reserve (INR)"
            value={reserveRupees}
            onChange={(e) => setReserveRupees(e.target.value)}
          />
          {[30, 90, 180].map((d) => (
            <Button
              key={d}
              size="sm"
              variant={periodDays === d ? "default" : "outline"}
              onClick={() => setPeriodDays(d)}
            >
              {d}d
            </Button>
          ))}
          <Button variant="outline" size="sm" onClick={() => void load()} disabled={loading}>
            <RefreshCw className={`h-3.5 w-3.5 mr-1.5 ${loading ? "animate-spin" : ""}`} /> Refresh
          </Button>
        </div>
      </div>

      {error && (
        <Card className="p-3 border-destructive/40 bg-destructive/5 text-xs text-destructive">{error}</Card>
      )}

      {loading && !data ? (
        <Skeleton className="h-64 w-full" />
      ) : data ? (
        <>
          {data.low_cash_warning && (
            <Card className="p-4 border-amber-500/40 bg-amber-500/5 flex items-center gap-3 text-xs">
              <AlertTriangle className="h-5 w-5 text-amber-500 shrink-0" />
              <div>
                <p className="font-semibold text-amber-700 dark:text-amber-300">Low Cash Reserve Alert</p>
                <p className="text-muted-foreground">{data.shortage_warning}</p>
              </div>
            </Card>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <Card className="p-4 space-y-1">
              <p className="text-xs text-muted-foreground">Closing Cash Balance</p>
              <p className="text-2xl font-bold">{formatINR(data.closing_cash_minor)}</p>
              <p className="text-[11px] text-muted-foreground">Opening ({periodDays}d ago): {formatINR(data.opening_cash_minor)}</p>
            </Card>
            <Card className="p-4 space-y-1">
              <p className="text-xs text-muted-foreground">Inflows / Outflows ({periodDays}d)</p>
              <p className="text-lg font-bold text-emerald-600">+{formatINR(data.inflows_minor)}</p>
              <p className="text-xs text-rose-600">-{formatINR(data.outflows_minor)} outflows</p>
            </Card>
            <Card className="p-4 space-y-1">
              <p className="text-xs text-muted-foreground">Net Working Capital Position</p>
              <p className={`text-2xl font-bold ${data.working_capital_net_minor >= 0 ? "text-emerald-600" : "text-amber-600"}`}>
                {formatINR(data.working_capital_net_minor)}
              </p>
              <p className="text-[11px] text-muted-foreground">
                AR {formatINR(data.pending_receivables_minor)} vs AP {formatINR(data.pending_payables_minor)}
              </p>
            </Card>
            <Card className="p-4 space-y-1">
              <p className="text-xs text-muted-foreground">Expected Cash (30d / 90d)</p>
              <p className="text-lg font-bold">{formatINR(data.expected_cash_positions["30d_minor"])}</p>
              <p className="text-[11px] text-muted-foreground">
                60d: {formatINR(data.expected_cash_positions["60d_minor"])} · 90d: {formatINR(data.expected_cash_positions["90d_minor"])}
              </p>
            </Card>
          </div>

          <Card className="p-5 space-y-4">
            <h2 className="text-sm font-semibold">Cash Inflows, Outflows &amp; Running Cash Balance</h2>
            {data.line_series.length === 0 ? (
              <p className="py-10 text-center text-xs text-muted-foreground border border-dashed rounded-lg">
                No settled ledger cash movements in the selected period.
              </p>
            ) : (
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={data.line_series}>
                    <CartesianGrid strokeDasharray="3 3" stroke={RECHARTS_GRID_STROKE} opacity={0.5} />
                    <XAxis dataKey="date" stroke={RECHARTS_AXIS_STROKE} tick={RECHARTS_TICK_STYLE} />
                    <YAxis stroke={RECHARTS_AXIS_STROKE} tick={RECHARTS_TICK_STYLE} tickFormatter={(v) => `₹${v}`} />
                    <Tooltip contentStyle={RECHARTS_TOOLTIP_STYLE} formatter={(val: number) => `₹${Number(val).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`} />
                    <Line type="monotone" dataKey="inflows" name="Cash Inflows" stroke="#10b981" strokeWidth={2} dot={false} />
                    <Line type="monotone" dataKey="outflows" name="Cash Outflows" stroke="#f43f5e" strokeWidth={2} dot={false} />
                    <Line type="monotone" dataKey="running_cash" name="Running Cash" stroke="#6366f1" strokeWidth={2} dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}
          </Card>

          <Card className="p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold">Statistical Burn-Rate Forecast</h2>
              <Badge variant={data.statistical_forecast.insufficient_data ? "warning" : "income"}>
                {data.statistical_forecast.insufficient_data ? "Insufficient History" : "EWMA Active"}
              </Badge>
            </div>
            {data.statistical_forecast.insufficient_data ? (
              <p className="text-xs text-muted-foreground">
                {data.statistical_forecast.reason ||
                  "At least 3 settled transactions across 7+ distinct days are required before enabling statistical cash-flow projections."}
              </p>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs">
                <div>
                  Daily Burn Rate: <strong>₹{data.statistical_forecast.daily_burn_rate.toLocaleString("en-IN")}</strong>
                </div>
                <div>
                  Month-End Estimate: <strong>₹{data.statistical_forecast.month_end_balance.toLocaleString("en-IN")}</strong>
                </div>
                <div>
                  Shortage Risk:{" "}
                  <strong>{data.statistical_forecast.shortage_warning?.has_shortage ? "Warning" : "Clear"}</strong>
                </div>
              </div>
            )}
          </Card>
        </>
      ) : null}
    </div>
  );
}
