"use client";

import * as React from "react";
import { AlertTriangle, RefreshCw, SlidersHorizontal, TrendingUp } from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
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
import { DigitalTwinPanel } from "@/components/intelligence/digital-twin-panel";
import { analyticsApi, ApiError, type ForecastResponse } from "@/lib/api";
import { formatINR } from "@/lib/utils";

export default function ForecastsPage() {
  const { activeWorkspace } = useAuth();
  const [whatIfPct, setWhatIfPct] = React.useState(0);
  const [reserveRupees, setReserveRupees] = React.useState("10000");
  const [data, setData] = React.useState<ForecastResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  const load = React.useCallback(async () => {
    if (!activeWorkspace || activeWorkspace.workspace_type !== "personal") {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    const reserveMinor = Math.max(0, Math.round((Number(reserveRupees) || 0) * 100));
    try {
      const res = await analyticsApi.getForecast(activeWorkspace.id, whatIfPct, reserveMinor);
      setData(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to compute cash-flow forecast.");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace, whatIfPct, reserveRupees]);

  React.useEffect(() => {
    void load();
  }, [load]);

  if (activeWorkspace && activeWorkspace.workspace_type !== "personal") {
    return (
      <WorkspaceRestrictedCard
        title="Cash-Flow Forecasts"
        allowedWorkspaces={["personal"]}
        activeWorkspace={activeWorkspace}
      />
    );
  }

  const horizonEntries = ["7d", "30d", "90d"]
    .map((key) => ({ key, h: data?.horizons?.[key] }))
    .filter((item) => Boolean(item.h));

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <TrendingUp className="h-6 w-6 text-primary" />
            Cash-Flow Forecasts (7d / 30d / 90d)
          </h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Empirical EWMA + rolling discretionary burn combined with scheduled recurring cash flows and 90% confidence spread.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={() => void load()} disabled={loading}>
          <RefreshCw className={`h-3.5 w-3.5 mr-1.5 ${loading ? "animate-spin" : ""}`} /> Recalculate
        </Button>
      </div>

      <Card className="p-5 space-y-4">
        <div className="flex items-center gap-2 text-sm font-semibold">
          <SlidersHorizontal className="h-4 w-4 text-primary" /> What-If Simulation & Safety Reserve
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 items-center">
          <div className="space-y-1.5">
            <div className="flex items-center justify-between text-xs">
              <span>Adjust Discretionary Spend</span>
              <Badge variant="outline" className="font-mono">
                {whatIfPct > 0 ? `${whatIfPct}% reduction` : whatIfPct < 0 ? `${Math.abs(whatIfPct)}% increase` : "Baseline (0%)"}
              </Badge>
            </div>
            <input
              aria-label="What-If Discretionary Spend Adjustment"
              type="range"
              min={-50}
              max={50}
              step={5}
              value={whatIfPct}
              onChange={(e) => setWhatIfPct(Number(e.target.value))}
              className="w-full accent-primary"
            />
          </div>

          <div className="space-y-1">
            <label htmlFor="reserve-inr" className="text-xs font-medium">
              Low-Balance Safety Reserve Threshold (INR ₹)
            </label>
            <Input
              id="reserve-inr"
              type="number"
              min="0"
              step="500"
              value={reserveRupees}
              onChange={(e) => setReserveRupees(e.target.value)}
              className="h-9 max-w-xs font-mono text-xs"
            />
          </div>
        </div>
      </Card>

      {error && (
        <div role="alert" className="rounded-xl border border-destructive/40 bg-destructive/10 px-4 py-3 text-xs text-destructive">
          {error}
        </div>
      )}

      {loading ? (
        <div className="space-y-4">
          <Skeleton className="h-32 rounded-xl" />
          <Skeleton className="h-72 rounded-xl" />
        </div>
      ) : data?.insufficient_data ? (
        <Card className="p-6 space-y-3 border-amber-500/30 bg-amber-500/5">
          <Badge variant="warning">Insufficient Historical Data Guard</Badge>
          <h2 className="text-base font-semibold">More transaction history required for forecast simulation</h2>
          <p className="text-xs text-muted-foreground">{data.reason}</p>
          <div className="flex flex-wrap gap-4 text-xs font-mono pt-1">
            <span>Transactions: {data.transactions_observed} / 3 minimum</span>
            <span>Distinct days: {data.distinct_days_observed} / 7 minimum</span>
            <span>Current liquid balance: {formatINR((data.current_balance_minor || 0) / 100)}</span>
          </div>
        </Card>
      ) : data ? (
        <>
          {data.shortage_warning.has_shortage && (
            <div className="rounded-xl border border-destructive/40 bg-destructive/10 px-4 py-3 text-xs flex items-start gap-2.5 text-destructive">
              <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
              <div>
                <p className="font-semibold">Projected Reserve Shortage Warning</p>
                <p>{data.shortage_warning.advice}</p>
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {horizonEntries.map(({ key, h }) => {
              if (!h) return null;
              return (
                <Card key={key} className="p-5 space-y-2.5">
                  <div className="flex items-center justify-between">
                    <Badge variant="outline" className="font-mono uppercase">{h.horizon_days}-Day Horizon</Badge>
                    <Badge variant={h.low_balance_warning.has_shortage ? "destructive" : "income"}>
                      {h.low_balance_warning.has_shortage ? "Shortage Risk" : "Healthy"}
                    </Badge>
                  </div>
                  <div>
                    <p className="text-[11px] text-muted-foreground">Projected Ending Balance</p>
                    <p className="text-2xl font-bold font-mono tabular-nums">
                      {formatINR(h.projected_ending_balance_minor / 100)}
                    </p>
                    <p className="text-[11px] text-muted-foreground font-mono">
                      90% CI: {formatINR(h.confidence_range_minor.low / 100)} – {formatINR(h.confidence_range_minor.high / 100)}
                    </p>
                  </div>
                  <div className="border-t border-border pt-2 grid grid-cols-2 gap-2 text-[11px]">
                    <div>
                      <span className="text-muted-foreground">Exp. Income:</span>{" "}
                      <span className="font-mono text-emerald-500">{formatINR(h.expected_income_minor / 100)}</span>
                    </div>
                    <div>
                      <span className="text-muted-foreground">Exp. Spend:</span>{" "}
                      <span className="font-mono text-rose-500">{formatINR(h.total_projected_expense_minor / 100)}</span>
                    </div>
                  </div>
                </Card>
              );
            })}
          </div>

          <Card className="p-5 space-y-3">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-semibold">30-Day Balance Projection & 90% Confidence Band</h2>
                <p className="text-xs text-muted-foreground">
                  Daily discretionary burn baseline: {formatINR((data.daily_burn_rate_minor || 0) / 100)}/day
                </p>
              </div>
              <Badge variant="outline" className="font-mono text-[10px]">{data.methodology}</Badge>
            </div>

            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={data.timeline}>
                  <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" opacity={0.45} />
                  <XAxis dataKey="date" stroke="hsl(var(--muted-foreground))" fontSize={11} />
                  <YAxis
                    stroke="hsl(var(--muted-foreground))"
                    fontSize={11}
                    tickFormatter={(v) => `₹${Math.round(Number(v)).toLocaleString("en-IN")}`}
                  />
                  <Tooltip
                    formatter={(v: unknown) => formatINR(Number(v || 0))}
                    contentStyle={{
                      backgroundColor: "hsl(var(--card))",
                      borderColor: "hsl(var(--border))",
                      borderRadius: "0.75rem",
                      fontSize: "12px",
                    }}
                  />
                  <ReferenceLine
                    y={data.shortage_warning.threshold}
                    stroke="#f59e0b"
                    strokeDasharray="4 4"
                    label={{ value: "Reserve", fill: "#f59e0b", fontSize: 10 }}
                  />
                  <Line type="monotone" dataKey="high_balance" name="90% High" stroke="#10b981" strokeDasharray="3 3" dot={false} />
                  <Line type="monotone" dataKey="median_balance" name="Median Forecast" stroke="#38bdf8" strokeWidth={2.5} dot={false} />
                  <Line type="monotone" dataKey="low_balance" name="90% Low" stroke="#f43f5e" strokeDasharray="3 3" dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </Card>
        </>
      ) : null}

      {activeWorkspace && (
        <DigitalTwinPanel
          workspaceId={activeWorkspace.id}
          workspaceType={activeWorkspace.workspace_type}
        />
      )}
    </div>
  );
}
