"use client";

import * as React from "react";
import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Calculator,
  FileText,
  IndianRupee,
  Package,
  RefreshCw,
  ShoppingBag,
  Sparkles,
  TrendingUp,
  Users,
} from "lucide-react";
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
import { ApiError, businessApi, type BusinessDashboardResponse } from "@/lib/api";
import {
  RECHARTS_AXIS_STROKE,
  RECHARTS_GRID_STROKE,
  RECHARTS_TICK_STYLE,
  RECHARTS_TOOLTIP_STYLE,
} from "@/lib/chart-theme";
import { formatINR } from "@/lib/utils";

export default function BusinessOverviewPage() {
  const { activeWorkspace } = useAuth();
  const [data, setData] = React.useState<BusinessDashboardResponse | null>(null);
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
      const res = await businessApi.getOverview(activeWorkspace.id);
      setData(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load business overview.");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace]);

  React.useEffect(() => {
    void load();
  }, [load]);

  if (activeWorkspace && activeWorkspace.workspace_type !== "business") {
    return (
      <WorkspaceRestrictedCard
        title="Business Dashboard"
        allowedWorkspaces={["business"]}
        activeWorkspace={activeWorkspace}
      />
    );
  }

  const kpis = data?.kpis;
  const recommendations = data?.intelligence?.recommendations ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <TrendingUp className="h-6 w-6 text-primary" />
            {data?.business_name || activeWorkspace?.name || "Business Operations"}
          </h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Consolidated cash position, 30-day sales &amp; P&amp;L, inventory valuation, receivables/payables, and operational intelligence.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link href="/business/sales">
            <Button size="sm">
              <ShoppingBag className="h-3.5 w-3.5 mr-1.5" /> Record Sale
            </Button>
          </Link>
          <Link href="/business/invoices">
            <Button variant="outline" size="sm">
              <FileText className="h-3.5 w-3.5 mr-1.5" /> New Invoice
            </Button>
          </Link>
          <Button variant="outline" size="sm" onClick={() => void load()} disabled={loading}>
            <RefreshCw className={`h-3.5 w-3.5 mr-1.5 ${loading ? "animate-spin" : ""}`} /> Refresh
          </Button>
        </div>
      </div>

      {error && (
        <Card className="p-4 border-destructive/40 bg-destructive/5 text-sm text-destructive flex items-center justify-between">
          <span>{error}</span>
          <Button size="sm" variant="outline" onClick={() => void load()}>
            Retry
          </Button>
        </Card>
      )}

      {loading && !data ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {Array.from({ length: 8 }).map((_, i) => (
            <Skeleton key={i} className="h-24 w-full" />
          ))}
        </div>
      ) : kpis ? (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <Card className="p-4 space-y-1">
              <p className="text-xs text-muted-foreground flex items-center justify-between">
                Cash Balance <IndianRupee className="h-3.5 w-3.5 text-primary" />
              </p>
              <p className="text-2xl font-bold">{formatINR(kpis.cash_balance_minor)}</p>
              <p className="text-[11px] text-muted-foreground">Active business accounts</p>
            </Card>
            <Card className="p-4 space-y-1">
              <p className="text-xs text-muted-foreground">30d Net Revenue (Excl. GST)</p>
              <p className="text-2xl font-bold text-emerald-600">{formatINR(kpis.monthly_sales_minor)}</p>
              <p className="text-[11px] text-muted-foreground">COGS: {formatINR(kpis.cogs_minor)}</p>
            </Card>
            <Card className="p-4 space-y-1">
              <p className="text-xs text-muted-foreground">30d Net Profit</p>
              <p className={`text-2xl font-bold ${kpis.net_profit_minor >= 0 ? "text-emerald-600" : "text-rose-600"}`}>
                {formatINR(kpis.net_profit_minor)}
              </p>
              <p className="text-[11px] text-muted-foreground">OpEx: {formatINR(kpis.monthly_expenses_minor)}</p>
            </Card>
            <Card className="p-4 space-y-1">
              <p className="text-xs text-muted-foreground">Inventory Cost Value</p>
              <p className="text-2xl font-bold">{formatINR(kpis.inventory_valuation_minor)}</p>
              <div className="flex gap-1.5 pt-0.5">
                {kpis.out_of_stock_count > 0 && (
                  <Badge variant="destructive">{kpis.out_of_stock_count} out of stock</Badge>
                )}
                {kpis.low_stock_count > 0 && (
                  <Badge variant="warning">{kpis.low_stock_count} low stock</Badge>
                )}
                {kpis.out_of_stock_count === 0 && kpis.low_stock_count === 0 && (
                  <Badge variant="income">Stock healthy</Badge>
                )}
              </div>
            </Card>
            <Card className="p-4 space-y-1">
              <p className="text-xs text-muted-foreground">Pending Receivables</p>
              <p className="text-xl font-bold">{formatINR(kpis.pending_receivables_minor)}</p>
              <p className="text-[11px] text-amber-600">
                Overdue: {formatINR(kpis.overdue_receivables_minor)}
              </p>
            </Card>
            <Card className="p-4 space-y-1">
              <p className="text-xs text-muted-foreground">Pending Payables</p>
              <p className="text-xl font-bold">{formatINR(kpis.pending_payables_minor)}</p>
              <p className="text-[11px] text-muted-foreground">Supplier dues</p>
            </Card>
            <Card className="p-4 space-y-1">
              <p className="text-xs text-muted-foreground">Output GST Collected</p>
              <p className="text-xl font-bold">{formatINR(data.tax_summary.output_gst_minor)}</p>
              <p className="text-[11px] text-muted-foreground">Tracked separately from revenue</p>
            </Card>
            <Card className="p-4 space-y-1">
              <p className="text-xs text-muted-foreground">Net Margin</p>
              <p className="text-xl font-bold">{data.intelligence.margin_health.net_margin_pct.toFixed(1)}%</p>
              <p className="text-[11px] text-muted-foreground">
                Gross margin: {data.intelligence.margin_health.gross_margin_pct.toFixed(1)}%
              </p>
            </Card>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <Card className="p-5 lg:col-span-2 space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-sm font-semibold">Revenue vs Expenses &amp; Net Profit Trend (30d)</h2>
                  <p className="text-xs text-muted-foreground">Tax-excluded accrual operational trajectory</p>
                </div>
                <Link href="/business/profit-loss">
                  <Button variant="ghost" size="sm" className="text-xs">
                    Full P&amp;L <ArrowRight className="h-3 w-3 ml-1" />
                  </Button>
                </Link>
              </div>
              {data.pnl_trend.length === 0 ? (
                <div className="h-60 flex flex-col items-center justify-center text-center text-xs text-muted-foreground border border-dashed rounded-lg">
                  <Activity className="h-6 w-6 mb-2 opacity-60" />
                  No sales or operating expenses recorded in the last 30 days yet.
                </div>
              ) : (
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={data.pnl_trend}>
                      <CartesianGrid strokeDasharray="3 3" stroke={RECHARTS_GRID_STROKE} opacity={0.5} />
                      <XAxis dataKey="date" stroke={RECHARTS_AXIS_STROKE} tick={RECHARTS_TICK_STYLE} />
                      <YAxis stroke={RECHARTS_AXIS_STROKE} tick={RECHARTS_TICK_STYLE} tickFormatter={(v) => `₹${v}`} />
                      <Tooltip contentStyle={RECHARTS_TOOLTIP_STYLE} formatter={(val: number) => `₹${Number(val).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`} />
                      <Line type="monotone" dataKey="revenue" name="Net Revenue" stroke="#10b981" strokeWidth={2} dot={false} />
                      <Line type="monotone" dataKey="expenses" name="OpEx" stroke="#f43f5e" strokeWidth={2} dot={false} />
                      <Line type="monotone" dataKey="net_profit" name="Net Profit" stroke="#6366f1" strokeWidth={2} dot={false} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              )}
            </Card>

            <Card className="p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold flex items-center gap-1.5">
                  <Sparkles className="h-4 w-4 text-primary" /> Business Intelligence
                </h2>
                <Badge variant="neutral">{recommendations.length} alerts</Badge>
              </div>
              {recommendations.length === 0 ? (
                <p className="text-xs text-muted-foreground py-6 text-center">
                  All inventory, receivables, margins, and cash reserves look healthy right now.
                </p>
              ) : (
                <div className="space-y-2.5 max-h-64 overflow-y-auto pr-1">
                  {recommendations.map((rec) => (
                    <Link
                      key={rec.code}
                      href={rec.action_route || "/business"}
                      className="block p-3 rounded-lg border hover:bg-muted/40 transition-colors space-y-1"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-semibold flex items-center gap-1">
                          <AlertTriangle className="h-3.5 w-3.5 text-amber-500 shrink-0" />
                          {rec.title}
                        </span>
                        <Badge variant={rec.severity === "high" ? "destructive" : "warning"}>
                          {rec.severity}
                        </Badge>
                      </div>
                      <p className="text-[11px] text-muted-foreground">{rec.description}</p>
                    </Link>
                  ))}
                </div>
              )}
            </Card>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <Card className="p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold">Recent Sales</h2>
                <Link href="/business/sales" className="text-xs text-primary hover:underline">
                  View all
                </Link>
              </div>
              {data.recent_sales.length === 0 ? (
                <p className="text-xs text-muted-foreground py-4">No sales recorded yet.</p>
              ) : (
                <div className="divide-y text-xs">
                  {data.recent_sales.map((s) => (
                    <div key={s.id} className="py-2.5 flex items-center justify-between gap-2">
                      <div>
                        <p className="font-medium">{s.sale_number || s.id.slice(0, 8)}</p>
                        <p className="text-muted-foreground">{s.party_name || "Walk-in Customer"}</p>
                      </div>
                      <div className="text-right">
                        <p className="font-semibold">{formatINR(s.net_amount_minor)}</p>
                        <Badge variant={s.status === "reversed" ? "destructive" : s.payment_status === "paid" ? "income" : "warning"}>
                          {s.status === "reversed" ? "reversed" : s.payment_status}
                        </Badge>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </Card>

            <Card className="p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold">Recent Invoices</h2>
                <Link href="/business/invoices" className="text-xs text-primary hover:underline">
                  View all
                </Link>
              </div>
              {data.recent_invoices.length === 0 ? (
                <p className="text-xs text-muted-foreground py-4">No invoices created yet.</p>
              ) : (
                <div className="divide-y text-xs">
                  {data.recent_invoices.map((inv) => (
                    <div key={inv.id} className="py-2.5 flex items-center justify-between gap-2">
                      <div>
                        <p className="font-medium">{inv.invoice_number}</p>
                        <p className="text-muted-foreground">
                          {inv.party_name || "Party"} · {inv.invoice_type}
                        </p>
                      </div>
                      <div className="text-right">
                        <p className="font-semibold">{formatINR(inv.total_amount_minor)}</p>
                        <Badge variant={inv.status === "paid" ? "income" : inv.status === "overdue" ? "destructive" : "warning"}>
                          {inv.status}
                        </Badge>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
            {[
              { label: "Sales", href: "/business/sales", icon: ShoppingBag },
              { label: "Inventory", href: "/business/inventory", icon: Package },
              { label: "Invoices", href: "/business/invoices", icon: FileText },
              { label: "Parties", href: "/business/customers", icon: Users },
              { label: "Profit & Loss", href: "/business/profit-loss", icon: Calculator },
              { label: "Cash Flow", href: "/business/cash-flow", icon: Activity },
            ].map((item) => {
              const Icon = item.icon;
              return (
                <Link key={item.href} href={item.href}>
                  <Card className="p-3.5 hover:border-primary/50 transition-colors flex items-center gap-2.5">
                    <Icon className="h-4 w-4 text-primary shrink-0" />
                    <span className="text-xs font-medium">{item.label}</span>
                  </Card>
                </Link>
              );
            })}
          </div>
        </>
      ) : null}
    </div>
  );
}
