"use client";

import * as React from "react";
import { Calculator, RefreshCw } from "lucide-react";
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
import { Skeleton } from "@/components/ui/skeleton";
import { WorkspaceRestrictedCard } from "@/components/workspace/workspace-guard";
import { ApiError, businessApi, type BusinessPnlResponse } from "@/lib/api";
import {
  RECHARTS_AXIS_STROKE,
  RECHARTS_GRID_STROKE,
  RECHARTS_TICK_STYLE,
  RECHARTS_TOOLTIP_STYLE,
} from "@/lib/chart-theme";
import { formatINR } from "@/lib/utils";

export default function BusinessProfitLossPage() {
  const { activeWorkspace } = useAuth();
  const [periodDays, setPeriodDays] = React.useState(30);
  const [basis, setBasis] = React.useState<"accrual" | "cash">("accrual");
  const [data, setData] = React.useState<BusinessPnlResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  const load = React.useCallback(async () => {
    if (!activeWorkspace || activeWorkspace.workspace_type !== "business") {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const res = await businessApi.getProfitLoss(activeWorkspace.id, periodDays, basis);
      setData(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to compute P&L statement.");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace, periodDays, basis]);

  React.useEffect(() => {
    void load();
  }, [load]);

  if (activeWorkspace && activeWorkspace.workspace_type !== "business") {
    return (
      <WorkspaceRestrictedCard
        title="Profit and Loss Intelligence"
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
            <Calculator className="h-6 w-6 text-primary" />
            Profit &amp; Loss Statement
          </h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Tax-excluded Revenue, COGS, Gross Margin, Operating Expenses, and Cash vs. Accrual reconciliation.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {(["accrual", "cash"] as const).map((b) => (
            <Button
              key={b}
              size="sm"
              variant={basis === b ? "default" : "outline"}
              onClick={() => setBasis(b)}
            >
              {b === "accrual" ? "Accrual Basis" : "Cash Basis"}
            </Button>
          ))}
          {[30, 90, 180, 365].map((d) => (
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
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <Card className="p-4 space-y-1">
              <p className="text-xs text-muted-foreground">Net Revenue ({basis})</p>
              <p className="text-2xl font-bold text-emerald-600">{formatINR(data.selected.net_revenue_minor)}</p>
              <p className="text-[11px] text-muted-foreground">
                vs prior: {data.comparison.revenue_change_pct >= 0 ? "+" : ""}
                {data.comparison.revenue_change_pct}%
              </p>
            </Card>
            <Card className="p-4 space-y-1">
              <p className="text-xs text-muted-foreground">Cost of Goods Sold (COGS)</p>
              <p className="text-2xl font-bold">{formatINR(data.selected.cogs_minor)}</p>
              <p className="text-[11px] text-muted-foreground">Gross profit: {formatINR(data.selected.gross_profit_minor)}</p>
            </Card>
            <Card className="p-4 space-y-1">
              <p className="text-xs text-muted-foreground">Operating Expenses</p>
              <p className="text-2xl font-bold text-rose-600">{formatINR(data.selected.operating_expenses_minor)}</p>
              <p className="text-[11px] text-muted-foreground">Excludes transfers &amp; internal reversals</p>
            </Card>
            <Card className="p-4 space-y-1">
              <p className="text-xs text-muted-foreground">Net Operating Profit</p>
              <p className={`text-2xl font-bold ${data.selected.net_profit_minor >= 0 ? "text-emerald-600" : "text-rose-600"}`}>
                {formatINR(data.selected.net_profit_minor)}
              </p>
              <Badge variant={data.selected.net_margin_pct >= 0 ? "income" : "destructive"}>
                Margin {data.selected.net_margin_pct.toFixed(1)}%
              </Badge>
            </Card>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <Card className="p-5 lg:col-span-2 space-y-4">
              <h2 className="text-sm font-semibold">Revenue, OpEx &amp; Net Profit Trend ({periodDays}d)</h2>
              {data.line_series.length === 0 ? (
                <p className="py-12 text-center text-xs text-muted-foreground border border-dashed rounded-lg">
                  No operational revenue or expense entries recorded in this period.
                </p>
              ) : (
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={data.line_series}>
                      <CartesianGrid strokeDasharray="3 3" stroke={RECHARTS_GRID_STROKE} opacity={0.5} />
                      <XAxis dataKey="date" stroke={RECHARTS_AXIS_STROKE} tick={RECHARTS_TICK_STYLE} />
                      <YAxis stroke={RECHARTS_AXIS_STROKE} tick={RECHARTS_TICK_STYLE} tickFormatter={(v) => `₹${v}`} />
                      <Tooltip contentStyle={RECHARTS_TOOLTIP_STYLE} formatter={(val: number) => `₹${Number(val).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`} />
                      <Line type="monotone" dataKey={basis === "cash" ? "cash_revenue" : "revenue"} name="Net Revenue" stroke="#10b981" strokeWidth={2} dot={false} />
                      <Line type="monotone" dataKey="expenses" name="Operating Expenses" stroke="#f43f5e" strokeWidth={2} dot={false} />
                      <Line type="monotone" dataKey="net_profit" name="Net Profit" stroke="#6366f1" strokeWidth={2} dot={false} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              )}
            </Card>

            <Card className="p-5 space-y-4 text-xs">
              <h2 className="text-sm font-semibold">P&amp;L Line Breakdown &amp; GST Separation</h2>
              <div className="space-y-2 divide-y">
                <div className="pt-1 flex justify-between">
                  <span>Gross Accrual Revenue</span>
                  <strong>{formatINR(data.accrual.gross_revenue_minor)}</strong>
                </div>
                <div className="pt-2 flex justify-between text-muted-foreground">
                  <span>Less Discounts</span>
                  <span>-{formatINR(data.accrual.discounts_minor)}</span>
                </div>
                <div className="pt-2 flex justify-between">
                  <span>Net Revenue ({basis})</span>
                  <strong>{formatINR(data.selected.net_revenue_minor)}</strong>
                </div>
                <div className="pt-2 flex justify-between text-muted-foreground">
                  <span>Less COGS</span>
                  <span>-{formatINR(data.selected.cogs_minor)}</span>
                </div>
                <div className="pt-2 flex justify-between">
                  <span>Gross Profit ({data.selected.gross_margin_pct.toFixed(1)}%)</span>
                  <strong>{formatINR(data.selected.gross_profit_minor)}</strong>
                </div>
                <div className="pt-2 flex justify-between text-muted-foreground">
                  <span>Less Operating Expenses</span>
                  <span>-{formatINR(data.selected.operating_expenses_minor)}</span>
                </div>
                <div className="pt-2 flex justify-between font-bold text-sm">
                  <span>Net Profit</span>
                  <span>{formatINR(data.selected.net_profit_minor)}</span>
                </div>
              </div>

              <div className="border-t pt-3 space-y-1.5">
                <p className="font-semibold text-muted-foreground">GST Tax Position (Excluded from Revenue)</p>
                <div className="flex justify-between">
                  <span>Output GST Collected</span>
                  <span>{formatINR(data.tax_summary.output_gst_minor)}</span>
                </div>
                <div className="flex justify-between">
                  <span>Input GST on Payables</span>
                  <span>{formatINR(data.tax_summary.input_gst_minor)}</span>
                </div>
                <div className="flex justify-between font-semibold">
                  <span>Net GST Liability</span>
                  <span>{formatINR(data.tax_summary.net_gst_liability_minor)}</span>
                </div>
              </div>
            </Card>
          </div>
        </>
      ) : null}
    </div>
  );
}
