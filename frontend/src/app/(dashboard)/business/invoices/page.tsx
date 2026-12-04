"use client";

import * as React from "react";
import { Download, FileText, IndianRupee, Plus, Printer, RefreshCw } from "lucide-react";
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
  type BusinessInvoiceRecord,
  type BusinessPartyRecord,
  type WorkspaceAccount,
} from "@/lib/api";
import { formatINR } from "@/lib/utils";

export default function BusinessInvoicesPage() {
  const { activeWorkspace } = useAuth();
  const [invoices, setInvoices] = React.useState<BusinessInvoiceRecord[]>([]);
  const [parties, setParties] = React.useState<BusinessPartyRecord[]>([]);
  const [accounts, setAccounts] = React.useState<WorkspaceAccount[]>([]);
  const [aging, setAging] = React.useState<{
    receivables_buckets_minor: Record<string, number>;
    payables_buckets_minor: Record<string, number>;
  } | null>(null);
  const [typeFilter, setTypeFilter] = React.useState("");
  const [statusFilter, setStatusFilter] = React.useState("");
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [feedback, setFeedback] = React.useState<string | null>(null);

  // Create invoice state
  const [partyId, setPartyId] = React.useState("");
  const [invoiceNumber, setInvoiceNumber] = React.useState(() => `INV-${Date.now().toString().slice(-6)}`);
  const [invoiceType, setInvoiceType] = React.useState<"receivable" | "payable">("receivable");
  const [supplyType, setSupplyType] = React.useState<"intra_state" | "inter_state">("intra_state");
  const [gstPct, setGstPct] = React.useState("18");
  const [dueDate, setDueDate] = React.useState(() => {
    const d = new Date();
    d.setDate(d.getDate() + 14);
    return d.toISOString().slice(0, 10);
  });
  const [itemDesc, setItemDesc] = React.useState("");
  const [itemQty, setItemQty] = React.useState("1");
  const [itemPriceRupees, setItemPriceRupees] = React.useState("");
  const [submitting, setSubmitting] = React.useState(false);

  // Payment & Printable view state
  const [payInvId, setPayInvId] = React.useState<string | null>(null);
  const [payRupees, setPayRupees] = React.useState("");
  const [payMode, setPayMode] = React.useState("upi");
  const [payAccountId, setPayAccountId] = React.useState("");
  const [printInv, setPrintInv] = React.useState<BusinessInvoiceRecord | null>(null);

  const load = React.useCallback(async () => {
    if (!activeWorkspace || activeWorkspace.workspace_type !== "business") {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const [invList, partyRes, accRes, agingRes] = await Promise.all([
        businessApi.listInvoices(activeWorkspace.id, {
          invoice_type: typeFilter || undefined,
          status: statusFilter || undefined,
        }),
        businessApi.listParties(activeWorkspace.id),
        workspaceApi.getAccounts(activeWorkspace.id),
        businessApi.getAgingReport(activeWorkspace.id),
      ]);
      setInvoices(invList);
      setParties(partyRes.parties);
      setAccounts(accRes);
      setAging(agingRes);
      if (!partyId && partyRes.parties.length > 0) setPartyId(partyRes.parties[0].id);
      if (!payAccountId && accRes.length > 0) setPayAccountId(accRes[0].id);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load invoices.");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace, typeFilter, statusFilter, partyId, payAccountId]);

  React.useEffect(() => {
    void load();
  }, [load]);

  if (activeWorkspace && activeWorkspace.workspace_type !== "business") {
    return (
      <WorkspaceRestrictedCard
        title="Invoices & GST Billing"
        allowedWorkspaces={["business"]}
        activeWorkspace={activeWorkspace}
      />
    );
  }

  async function handleCreateInvoice(e: React.FormEvent) {
    e.preventDefault();
    if (!activeWorkspace || !partyId) {
      setError("Please create or select a customer/supplier party first.");
      return;
    }
    setSubmitting(true);
    setError(null);
    setFeedback(null);
    try {
      const res = await businessApi.createInvoice(activeWorkspace.id, {
        party_id: partyId,
        invoice_number: invoiceNumber.trim(),
        invoice_type: invoiceType,
        supply_type: supplyType,
        gst_rate_bps: Math.round((Number(gstPct) || 0) * 100),
        due_date: new Date(`${dueDate}T23:59:59Z`).toISOString(),
        status: "issued",
        items: [
          {
            description: itemDesc.trim(),
            quantity: Math.max(1, Math.round(Number(itemQty) || 1)),
            unit_price_minor: Math.round((Number(itemPriceRupees) || 0) * 100),
          },
        ],
      });
      setFeedback(`Issued invoice ${res.invoice.invoice_number} for ${formatINR(res.invoice.total_amount_minor)}.`);
      setInvoiceNumber(`INV-${Date.now().toString().slice(-6)}`);
      setItemDesc("");
      setItemPriceRupees("");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to create invoice.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleRecordPayment(inv: BusinessInvoiceRecord) {
    if (!activeWorkspace) return;
    const amtMinor = Math.round((Number(payRupees) || 0) * 100);
    if (amtMinor <= 0) {
      setError("Payment amount must be positive.");
      return;
    }
    setError(null);
    setFeedback(null);
    try {
      const res = await businessApi.recordInvoicePayment(activeWorkspace.id, inv.id, {
        amount_minor: amtMinor,
        account_id: payAccountId || undefined,
        payment_mode: payMode,
      });
      setFeedback(
        `Recorded payment of ${formatINR(amtMinor)} on ${res.invoice.invoice_number} (status: ${res.invoice.status}).`
      );
      setPayInvId(null);
      setPayRupees("");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to record invoice payment.");
    }
  }

  async function handleDownloadGstCsv() {
    if (!activeWorkspace) return;
    const res = await fetch("/api/proxy/business/export-gst-csv", {
      headers: { "X-Workspace-Id": activeWorkspace.id },
    });
    if (!res.ok) {
      setError("Failed to export GST CSV.");
      return;
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "gst_sales_export.csv";
    a.click();
    URL.revokeObjectURL(url);
  }

  const estSubMinor = Math.round((Number(itemQty) || 1) * (Number(itemPriceRupees) || 0) * 100);
  const estTaxMinor = Math.round((estSubMinor * (Number(gstPct) || 0)) / 100);

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <FileText className="h-6 w-6 text-primary" />
            Invoicing &amp; GST Billing
          </h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Generate GST invoices (CGST/SGST or IGST), record partial or full settlements, and track overdue aging.
          </p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" size="sm" onClick={() => void handleDownloadGstCsv()}>
            <Download className="h-3.5 w-3.5 mr-1.5" /> Export GST CSV
          </Button>
          <Button variant="outline" size="sm" onClick={() => void load()} disabled={loading}>
            <RefreshCw className={`h-3.5 w-3.5 mr-1.5 ${loading ? "animate-spin" : ""}`} /> Refresh
          </Button>
        </div>
      </div>

      {error && (
        <Card className="p-3 border-destructive/40 bg-destructive/5 text-xs text-destructive">{error}</Card>
      )}
      {feedback && (
        <Card className="p-3 border-emerald-500/40 bg-emerald-500/5 text-xs text-emerald-700 dark:text-emerald-300">
          {feedback}
        </Card>
      )}

      {aging && (
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
          {[
            { label: "Current Due", val: aging.receivables_buckets_minor.current || 0 },
            { label: "0–30d Overdue", val: aging.receivables_buckets_minor["0_30"] || 0 },
            { label: "31–60d Overdue", val: aging.receivables_buckets_minor["31_60"] || 0 },
            { label: "61–90d Overdue", val: aging.receivables_buckets_minor["61_90"] || 0 },
            { label: "90+ Days Overdue", val: aging.receivables_buckets_minor["90_plus"] || 0 },
          ].map((b) => (
            <Card key={b.label} className="p-3.5 space-y-1">
              <p className="text-[11px] text-muted-foreground">{b.label} (AR)</p>
              <p className="text-lg font-bold">{formatINR(b.val)}</p>
            </Card>
          ))}
        </div>
      )}

      <Card className="p-5 space-y-4">
        <h2 className="text-sm font-semibold flex items-center gap-1.5">
          <Plus className="h-4 w-4 text-primary" /> Create &amp; Issue GST Invoice
        </h2>
        <form onSubmit={handleCreateInvoice} className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <select
            className="h-9 rounded-md border bg-background px-3 text-xs"
            value={partyId}
            onChange={(e) => setPartyId(e.target.value)}
            required
          >
            <option value="">Select Party...</option>
            {parties.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name} ({p.party_type})
              </option>
            ))}
          </select>
          <Input placeholder="Invoice #" value={invoiceNumber} onChange={(e) => setInvoiceNumber(e.target.value)} required />
          <select
            className="h-9 rounded-md border bg-background px-3 text-xs"
            value={invoiceType}
            onChange={(e) => setInvoiceType(e.target.value as "receivable" | "payable")}
          >
            <option value="receivable">Receivable (Customer Sales)</option>
            <option value="payable">Payable (Supplier Bill)</option>
          </select>
          <select
            className="h-9 rounded-md border bg-background px-3 text-xs"
            value={supplyType}
            onChange={(e) => setSupplyType(e.target.value as "intra_state" | "inter_state")}
          >
            <option value="intra_state">Intra-State (CGST + SGST)</option>
            <option value="inter_state">Inter-State (IGST)</option>
          </select>

          <Input placeholder="Line Item Description" value={itemDesc} onChange={(e) => setItemDesc(e.target.value)} required />
          <Input type="number" min="1" placeholder="Quantity" value={itemQty} onChange={(e) => setItemQty(e.target.value)} required />
          <Input type="number" step="0.01" min="0" placeholder="Unit Price (INR)" value={itemPriceRupees} onChange={(e) => setItemPriceRupees(e.target.value)} required />
          <div className="flex gap-2">
            <Input type="number" step="0.01" min="0" max="50" placeholder="GST %" value={gstPct} onChange={(e) => setGstPct(e.target.value)} />
            <Input type="date" value={dueDate} onChange={(e) => setDueDate(e.target.value)} required />
            <Button type="submit" disabled={submitting || parties.length === 0} className="shrink-0">
              {submitting ? "Issuing..." : "Issue"}
            </Button>
          </div>
        </form>
        <div className="text-xs text-muted-foreground flex flex-wrap gap-4 border-t pt-2">
          <span>Taxable Subtotal: {formatINR(estSubMinor)}</span>
          {supplyType === "intra_state" ? (
            <span>CGST + SGST: {formatINR(Math.floor(estTaxMinor / 2))} + {formatINR(estTaxMinor - Math.floor(estTaxMinor / 2))}</span>
          ) : (
            <span>IGST: {formatINR(estTaxMinor)}</span>
          )}
          <span className="font-semibold text-foreground">Invoice Total: {formatINR(estSubMinor + estTaxMinor)}</span>
        </div>
      </Card>

      {printInv && (
        <Card className="p-6 border-primary/50 space-y-4">
          <div className="flex items-start justify-between">
            <div>
              <Badge variant="upi">Printable GST Tax Invoice Summary</Badge>
              <h2 className="text-lg font-bold mt-1">{printInv.invoice_number}</h2>
              <p className="text-xs text-muted-foreground">
                Party: {printInv.party_name} {printInv.party_gstin ? `· GSTIN ${printInv.party_gstin}` : ""}
              </p>
            </div>
            <div className="flex gap-2">
              <Button size="sm" onClick={() => window.print()}>
                <Printer className="h-3.5 w-3.5 mr-1.5" /> Print
              </Button>
              <Button size="sm" variant="ghost" onClick={() => setPrintInv(null)}>
                Close
              </Button>
            </div>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs border-y py-3">
            <div>Taxable: <strong>{formatINR(printInv.taxable_value_minor)}</strong></div>
            <div>
              {printInv.supply_type === "inter_state"
                ? `IGST: ${formatINR(printInv.igst_minor)}`
                : `CGST ${formatINR(printInv.cgst_minor)} + SGST ${formatINR(printInv.sgst_minor)}`}
            </div>
            <div>Total: <strong>{formatINR(printInv.total_amount_minor)}</strong></div>
            <div>Balance Due: <strong>{formatINR(printInv.balance_due_minor)}</strong></div>
          </div>
        </Card>
      )}

      <Card className="p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold">Invoices Ledger</h2>
          <div className="flex flex-wrap gap-1.5">
            {["", "receivable", "payable"].map((t) => (
              <Button
                key={t || "all-types"}
                size="sm"
                variant={typeFilter === t ? "default" : "outline"}
                onClick={() => setTypeFilter(t)}
              >
                {t ? t.charAt(0).toUpperCase() + t.slice(1) : "All Types"}
              </Button>
            ))}
            {["", "issued", "partially_paid", "paid", "overdue"].map((st) => (
              <Button
                key={st || "all-status"}
                size="sm"
                variant={statusFilter === st ? "default" : "outline"}
                onClick={() => setStatusFilter(st)}
              >
                {st ? st.replace("_", " ") : "All Statuses"}
              </Button>
            ))}
          </div>
        </div>

        {loading && invoices.length === 0 ? (
          <Skeleton className="h-40 w-full" />
        ) : invoices.length === 0 ? (
          <p className="py-8 text-center text-xs text-muted-foreground">No invoices found.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b text-left text-muted-foreground">
                  <th className="py-2 pr-3">Invoice #</th>
                  <th className="py-2 pr-3">Party / Type</th>
                  <th className="py-2 pr-3 text-right">Taxable</th>
                  <th className="py-2 pr-3 text-right">GST</th>
                  <th className="py-2 pr-3 text-right">Total</th>
                  <th className="py-2 pr-3 text-right">Balance Due</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {invoices.map((inv) => (
                  <React.Fragment key={inv.id}>
                    <tr>
                      <td className="py-2.5 pr-3 font-mono font-semibold">{inv.invoice_number}</td>
                      <td className="py-2.5 pr-3">
                        <p className="font-medium">{inv.party_name}</p>
                        <p className="text-muted-foreground">
                          {inv.invoice_type} · {inv.supply_type === "inter_state" ? "IGST" : "CGST+SGST"}
                        </p>
                      </td>
                      <td className="py-2.5 pr-3 text-right">{formatINR(inv.taxable_value_minor)}</td>
                      <td className="py-2.5 pr-3 text-right">{formatINR(inv.tax_amount_minor)}</td>
                      <td className="py-2.5 pr-3 text-right font-semibold">{formatINR(inv.total_amount_minor)}</td>
                      <td className="py-2.5 pr-3 text-right font-semibold">{formatINR(inv.balance_due_minor)}</td>
                      <td className="py-2.5 pr-3">
                        <Badge
                          variant={
                            inv.status === "paid"
                              ? "income"
                              : inv.status === "overdue"
                              ? "destructive"
                              : "warning"
                          }
                        >
                          {inv.status.replace("_", " ")}
                        </Badge>
                      </td>
                      <td className="py-2.5 text-right space-x-1">
                        {inv.balance_due_minor > 0 && inv.status !== "cancelled" && (
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => {
                              setPayInvId(payInvId === inv.id ? null : inv.id);
                              setPayRupees((inv.balance_due_minor / 100).toFixed(2));
                            }}
                          >
                            <IndianRupee className="h-3 w-3 mr-1" /> Pay
                          </Button>
                        )}
                        <Button size="sm" variant="ghost" onClick={() => setPrintInv(inv)}>
                          <Printer className="h-3.5 w-3.5" />
                        </Button>
                      </td>
                    </tr>
                    {payInvId === inv.id && (
                      <tr className="bg-muted/30">
                        <td colSpan={8} className="p-3">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-medium">Settle {inv.invoice_number}:</span>
                            <Input
                              type="number"
                              step="0.01"
                              min="1"
                              className="w-32 h-8"
                              value={payRupees}
                              onChange={(e) => setPayRupees(e.target.value)}
                            />
                            <select
                              className="h-8 rounded-md border bg-background px-2 text-xs"
                              value={payMode}
                              onChange={(e) => setPayMode(e.target.value)}
                            >
                              <option value="upi">UPI</option>
                              <option value="bank_transfer">Bank Transfer</option>
                              <option value="cash">Cash</option>
                            </select>
                            <select
                              className="h-8 rounded-md border bg-background px-2 text-xs"
                              value={payAccountId}
                              onChange={(e) => setPayAccountId(e.target.value)}
                            >
                              {accounts.map((acc) => (
                                <option key={acc.id} value={acc.id}>
                                  {acc.account_name}
                                </option>
                              ))}
                            </select>
                            <Button size="sm" onClick={() => void handleRecordPayment(inv)}>
                              Post Settlement
                            </Button>
                            <Button size="sm" variant="ghost" onClick={() => setPayInvId(null)}>
                              Cancel
                            </Button>
                          </div>
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
