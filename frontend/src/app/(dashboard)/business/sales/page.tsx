"use client";

import * as React from "react";
import { Plus, RefreshCw, RotateCcw, ShoppingBag } from "lucide-react";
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
import {
  ApiError,
  businessApi,
  workspaceApi,
  type BusinessPartyRecord,
  type BusinessSaleRecord,
  type InventoryItemRecord,
  type WorkspaceAccount,
} from "@/lib/api";
import {
  RECHARTS_AXIS_STROKE,
  RECHARTS_GRID_STROKE,
  RECHARTS_TICK_STYLE,
  RECHARTS_TOOLTIP_STYLE,
} from "@/lib/chart-theme";
import { formatINR } from "@/lib/utils";

export default function BusinessSalesPage() {
  const { activeWorkspace } = useAuth();
  const [sales, setSales] = React.useState<BusinessSaleRecord[]>([]);
  const [items, setItems] = React.useState<InventoryItemRecord[]>([]);
  const [parties, setParties] = React.useState<BusinessPartyRecord[]>([]);
  const [accounts, setAccounts] = React.useState<WorkspaceAccount[]>([]);
  const [granularity, setGranularity] = React.useState<"daily" | "weekly" | "monthly">("daily");
  const [report, setReport] = React.useState<{
    summary: {
      completed_orders: number;
      taxable_revenue_minor: number;
      tax_collected_minor: number;
      net_sales_minor: number;
      cogs_minor: number;
      gross_profit_minor: number;
    };
    line_series: Array<{ period: string; taxable_revenue: number; gross_profit: number; orders: number }>;
  } | null>(null);
  const [statusFilter, setStatusFilter] = React.useState("");
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [feedback, setFeedback] = React.useState<string | null>(null);

  // Record Sale form state
  const [selectedItemId, setSelectedItemId] = React.useState("");
  const [quantity, setQuantity] = React.useState("1");
  const [discountRupees, setDiscountRupees] = React.useState("0");
  const [paymentMode, setPaymentMode] = React.useState("upi");
  const [paymentStatus, setPaymentStatus] = React.useState<"paid" | "partial" | "unpaid">("paid");
  const [paidRupees, setPaidRupees] = React.useState("");
  const [partyId, setPartyId] = React.useState("");
  const [accountId, setAccountId] = React.useState("");
  const [createInvoice, setCreateInvoice] = React.useState(false);
  const [submitting, setSubmitting] = React.useState(false);

  const load = React.useCallback(async () => {
    if (!activeWorkspace || activeWorkspace.workspace_type !== "business") {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const [salesRes, repRes, invRes, partyRes, accRes] = await Promise.all([
        businessApi.listSales(activeWorkspace.id, {
          payment_status: statusFilter || undefined,
        }),
        businessApi.getSalesReport(activeWorkspace.id, granularity, 30),
        businessApi.getInventory(activeWorkspace.id),
        businessApi.listParties(activeWorkspace.id, { party_type: "customer" }),
        workspaceApi.getAccounts(activeWorkspace.id),
      ]);
      setSales(salesRes.sales);
      setReport(repRes);
      setItems(invRes.items);
      setParties(partyRes.parties);
      setAccounts(accRes);
      if (!selectedItemId && invRes.items.length > 0) {
        setSelectedItemId(invRes.items[0].id);
      }
      if (!accountId && accRes.length > 0) {
        setAccountId(accRes[0].id);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load business sales.");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace, granularity, statusFilter, selectedItemId, accountId]);

  React.useEffect(() => {
    void load();
  }, [load]);

  if (activeWorkspace && activeWorkspace.workspace_type !== "business") {
    return (
      <WorkspaceRestrictedCard
        title="Business Sales Management"
        allowedWorkspaces={["business"]}
        activeWorkspace={activeWorkspace}
      />
    );
  }

  const chosenItem = items.find((i) => i.id === selectedItemId);
  const qtyNum = Math.max(1, Math.round(Number(quantity) || 1));
  const discMinor = Math.max(0, Math.round((Number(discountRupees) || 0) * 100));
  const grossMinor = chosenItem ? qtyNum * chosenItem.selling_price_minor : 0;
  const taxableMinor = Math.max(0, grossMinor - discMinor);
  const estTaxMinor = chosenItem ? Math.round((taxableMinor * chosenItem.gst_rate_bps) / 10000) : 0;
  const estTotalMinor = taxableMinor + estTaxMinor;

  async function handleRecordSale(e: React.FormEvent) {
    e.preventDefault();
    if (!activeWorkspace || !selectedItemId) {
      setError("Please select an inventory product SKU to sell.");
      return;
    }
    setSubmitting(true);
    setError(null);
    setFeedback(null);
    try {
      const res = await businessApi.createSale(activeWorkspace.id, {
        party_id: partyId || undefined,
        account_id: accountId || undefined,
        payment_mode: paymentMode,
        payment_status: paymentStatus,
        paid_amount_minor:
          paymentStatus === "partial" ? Math.round((Number(paidRupees) || 0) * 100) : undefined,
        discount_amount_minor: discMinor,
        create_invoice: createInvoice && Boolean(partyId),
        items: [{ inventory_item_id: selectedItemId, quantity: qtyNum }],
      });
      setFeedback(
        `Recorded sale ${res.sale.sale_number} for ${formatINR(res.sale.net_amount_minor)}. Inventory & ledger updated.`
      );
      setQuantity("1");
      setDiscountRupees("0");
      setPaidRupees("");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to record sale.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleReverseSale(saleId: string) {
    if (!activeWorkspace) return;
    setError(null);
    setFeedback(null);
    try {
      const res = await businessApi.reverseSale(activeWorkspace.id, saleId, "Reversed from Business Sales UI");
      setFeedback(`Reversed sale ${res.sale.sale_number} and restored stock & ledger balances.`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to reverse sale.");
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <ShoppingBag className="h-6 w-6 text-primary" />
            Business Sales
          </h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Record paid, partial, or credit sales with automatic inventory deduction, GST split, and safe reversals.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={() => void load()} disabled={loading}>
          <RefreshCw className={`h-3.5 w-3.5 mr-1.5 ${loading ? "animate-spin" : ""}`} /> Refresh
        </Button>
      </div>

      {error && (
        <Card className="p-3 border-destructive/40 bg-destructive/5 text-xs text-destructive">{error}</Card>
      )}
      {feedback && (
        <Card className="p-3 border-emerald-500/40 bg-emerald-500/5 text-xs text-emerald-700 dark:text-emerald-300">
          {feedback}
        </Card>
      )}

      {report && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <Card className="p-4 space-y-1">
            <p className="text-xs text-muted-foreground">Completed Sales Orders (30d)</p>
            <p className="text-2xl font-bold">{report.summary.completed_orders}</p>
          </Card>
          <Card className="p-4 space-y-1">
            <p className="text-xs text-muted-foreground">Taxable Revenue</p>
            <p className="text-2xl font-bold text-emerald-600">{formatINR(report.summary.taxable_revenue_minor)}</p>
          </Card>
          <Card className="p-4 space-y-1">
            <p className="text-xs text-muted-foreground">Gross Profit (Rev - COGS)</p>
            <p className="text-2xl font-bold">{formatINR(report.summary.gross_profit_minor)}</p>
          </Card>
          <Card className="p-4 space-y-1">
            <p className="text-xs text-muted-foreground">Output GST Collected</p>
            <p className="text-2xl font-bold">{formatINR(report.summary.tax_collected_minor)}</p>
          </Card>
        </div>
      )}

      <Card className="p-5 space-y-4">
        <h2 className="text-sm font-semibold flex items-center gap-1.5">
          <Plus className="h-4 w-4 text-primary" /> Record Business Sale
        </h2>
        <form onSubmit={handleRecordSale} className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <select
            className="h-9 rounded-md border bg-background px-3 text-xs"
            value={selectedItemId}
            onChange={(e) => setSelectedItemId(e.target.value)}
            required
          >
            <option value="">Select Inventory Product...</option>
            {items.map((it) => (
              <option key={it.id} value={it.id}>
                {it.sku} — {it.name} ({it.quantity_on_hand} avail · {formatINR(it.selling_price_minor)})
              </option>
            ))}
          </select>
          <Input type="number" min="1" placeholder="Quantity" value={quantity} onChange={(e) => setQuantity(e.target.value)} required />
          <Input type="number" step="0.01" min="0" placeholder="Discount (INR)" value={discountRupees} onChange={(e) => setDiscountRupees(e.target.value)} />
          <select
            className="h-9 rounded-md border bg-background px-3 text-xs"
            value={paymentMode}
            onChange={(e) => setPaymentMode(e.target.value)}
          >
            <option value="upi">UPI</option>
            <option value="bank_transfer">Bank Transfer</option>
            <option value="cash">Cash</option>
            <option value="card">Card</option>
            <option value="credit">Credit</option>
          </select>

          <select
            className="h-9 rounded-md border bg-background px-3 text-xs"
            value={paymentStatus}
            onChange={(e) => setPaymentStatus(e.target.value as "paid" | "partial" | "unpaid")}
          >
            <option value="paid">Paid in Full</option>
            <option value="partial">Partially Paid</option>
            <option value="unpaid">Unpaid (Credit Receivable)</option>
          </select>

          <select
            className="h-9 rounded-md border bg-background px-3 text-xs"
            value={partyId}
            onChange={(e) => setPartyId(e.target.value)}
          >
            <option value="">Walk-in Customer (optional)</option>
            {parties.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>

          <select
            className="h-9 rounded-md border bg-background px-3 text-xs"
            value={accountId}
            onChange={(e) => setAccountId(e.target.value)}
          >
            {accounts.map((acc) => (
              <option key={acc.id} value={acc.id}>
                {acc.account_name} ({formatINR(acc.posted_balance_minor)})
              </option>
            ))}
          </select>

          <div className="flex items-center justify-between gap-2">
            {paymentStatus === "partial" ? (
              <Input
                type="number"
                step="0.01"
                min="1"
                placeholder="Paid Now (INR)"
                value={paidRupees}
                onChange={(e) => setPaidRupees(e.target.value)}
                required
              />
            ) : (
              <label className="flex items-center gap-1.5 text-xs">
                <input
                  type="checkbox"
                  checked={createInvoice}
                  onChange={(e) => setCreateInvoice(e.target.checked)}
                  disabled={!partyId}
                />
                Generate Linked Invoice
              </label>
            )}
            <Button type="submit" disabled={submitting || items.length === 0}>
              {submitting ? "Posting..." : "Complete Sale"}
            </Button>
          </div>
        </form>
        {chosenItem && (
          <div className="text-xs text-muted-foreground flex flex-wrap gap-4 pt-1 border-t">
            <span>Subtotal: {formatINR(grossMinor)}</span>
            <span>Taxable: {formatINR(taxableMinor)}</span>
            <span>GST ({chosenItem.gst_rate_pct}%): {formatINR(estTaxMinor)}</span>
            <span className="font-semibold text-foreground">Total Payable: {formatINR(estTotalMinor)}</span>
          </div>
        )}
      </Card>

      <Card className="p-5 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <h2 className="text-sm font-semibold">Sales Revenue &amp; Gross Profit Trend</h2>
          <div className="flex gap-1.5">
            {(["daily", "weekly", "monthly"] as const).map((g) => (
              <Button
                key={g}
                size="sm"
                variant={granularity === g ? "default" : "outline"}
                onClick={() => setGranularity(g)}
              >
                {g.charAt(0).toUpperCase() + g.slice(1)}
              </Button>
            ))}
          </div>
        </div>
        {!report || report.line_series.length === 0 ? (
          <p className="py-10 text-center text-xs text-muted-foreground border border-dashed rounded-lg">
            Record a business sale to populate the revenue chart.
          </p>
        ) : (
          <div className="h-60 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={report.line_series}>
                <CartesianGrid strokeDasharray="3 3" stroke={RECHARTS_GRID_STROKE} opacity={0.5} />
                <XAxis dataKey="period" stroke={RECHARTS_AXIS_STROKE} tick={RECHARTS_TICK_STYLE} />
                <YAxis stroke={RECHARTS_AXIS_STROKE} tick={RECHARTS_TICK_STYLE} tickFormatter={(v) => `₹${v}`} />
                <Tooltip contentStyle={RECHARTS_TOOLTIP_STYLE} formatter={(val: number) => `₹${Number(val).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`} />
                <Line type="monotone" dataKey="taxable_revenue" name="Taxable Revenue" stroke="#10b981" strokeWidth={2} />
                <Line type="monotone" dataKey="gross_profit" name="Gross Profit" stroke="#6366f1" strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </Card>

      <Card className="p-5 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <h2 className="text-sm font-semibold">Sales History</h2>
          <div className="flex gap-1.5">
            {[
              { label: "All", val: "" },
              { label: "Paid", val: "paid" },
              { label: "Partial", val: "partial" },
              { label: "Unpaid", val: "unpaid" },
            ].map((f) => (
              <Button
                key={f.label}
                size="sm"
                variant={statusFilter === f.val ? "default" : "outline"}
                onClick={() => setStatusFilter(f.val)}
              >
                {f.label}
              </Button>
            ))}
          </div>
        </div>

        {loading && sales.length === 0 ? (
          <Skeleton className="h-36 w-full" />
        ) : sales.length === 0 ? (
          <p className="py-8 text-center text-xs text-muted-foreground">No sales recorded matching filter.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b text-left text-muted-foreground">
                  <th className="py-2 pr-3">Sale #</th>
                  <th className="py-2 pr-3">Customer / Items</th>
                  <th className="py-2 pr-3 text-right">Taxable</th>
                  <th className="py-2 pr-3 text-right">GST</th>
                  <th className="py-2 pr-3 text-right">Total</th>
                  <th className="py-2 pr-3 text-right">Paid</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {sales.map((s) => (
                  <tr key={s.id}>
                    <td className="py-2.5 pr-3 font-mono font-semibold">{s.sale_number || s.id.slice(0, 8)}</td>
                    <td className="py-2.5 pr-3">
                      <p className="font-medium">{s.party_name || "Walk-in Customer"}</p>
                      <p className="text-muted-foreground">
                        {s.items.map((it) => `${it.item_name} x${it.quantity}`).join(", ")}
                      </p>
                    </td>
                    <td className="py-2.5 pr-3 text-right">{formatINR(s.taxable_amount_minor)}</td>
                    <td className="py-2.5 pr-3 text-right">{formatINR(s.tax_amount_minor)}</td>
                    <td className="py-2.5 pr-3 text-right font-semibold">{formatINR(s.net_amount_minor)}</td>
                    <td className="py-2.5 pr-3 text-right">{formatINR(s.paid_amount_minor)}</td>
                    <td className="py-2.5 pr-3">
                      <Badge
                        variant={
                          s.status === "reversed"
                            ? "destructive"
                            : s.payment_status === "paid"
                            ? "income"
                            : "warning"
                        }
                      >
                        {s.status === "reversed" ? "reversed" : s.payment_status}
                      </Badge>
                    </td>
                    <td className="py-2.5 text-right">
                      {s.status !== "reversed" && (
                        <Button size="sm" variant="ghost" onClick={() => void handleReverseSale(s.id)}>
                          <RotateCcw className="h-3.5 w-3.5 mr-1" /> Reverse
                        </Button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
