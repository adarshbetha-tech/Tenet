"use client";

import * as React from "react";
import { Archive, FileSpreadsheet, Plus, RefreshCw, Search, UserCheck } from "lucide-react";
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
  type BusinessInvoiceRecord,
  type BusinessPartyRecord,
  type BusinessSaleRecord,
} from "@/lib/api";
import { formatINR } from "@/lib/utils";

export default function BusinessPartiesPage() {
  const { activeWorkspace } = useAuth();
  const [parties, setParties] = React.useState<BusinessPartyRecord[]>([]);
  const [search, setSearch] = React.useState("");
  const [typeFilter, setTypeFilter] = React.useState("");
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [feedback, setFeedback] = React.useState<string | null>(null);

  // Add party state
  const [name, setName] = React.useState("");
  const [partyType, setPartyType] = React.useState<"customer" | "supplier">("customer");
  const [phone, setPhone] = React.useState("");
  const [email, setEmail] = React.useState("");
  const [gstin, setGstin] = React.useState("");
  const [submitting, setSubmitting] = React.useState(false);

  // Selected party ledger
  const [selectedLedger, setSelectedLedger] = React.useState<{
    party: BusinessPartyRecord;
    invoices: BusinessInvoiceRecord[];
    sales: BusinessSaleRecord[];
    payments: Array<{ id: string; amount_minor: number; payment_mode: string; paid_at?: string | null }>;
  } | null>(null);

  const load = React.useCallback(async () => {
    if (!activeWorkspace || activeWorkspace.workspace_type !== "business") {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const res = await businessApi.listParties(activeWorkspace.id, {
        party_type: typeFilter || undefined,
        search: search || undefined,
      });
      setParties(res.parties);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load parties.");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace, search, typeFilter]);

  React.useEffect(() => {
    void load();
  }, [load]);

  if (activeWorkspace && activeWorkspace.workspace_type !== "business") {
    return (
      <WorkspaceRestrictedCard
        title="Customers & Suppliers"
        allowedWorkspaces={["business"]}
        activeWorkspace={activeWorkspace}
      />
    );
  }

  async function handleCreateParty(e: React.FormEvent) {
    e.preventDefault();
    if (!activeWorkspace) return;
    setSubmitting(true);
    setError(null);
    setFeedback(null);
    try {
      const res = await businessApi.createParty(activeWorkspace.id, {
        name: name.trim(),
        party_type: partyType,
        phone: phone.trim() || undefined,
        email: email.trim() || undefined,
        gstin: gstin.trim() || undefined,
      });
      setFeedback(`Added ${res.party.party_type} "${res.party.name}".`);
      setName("");
      setPhone("");
      setEmail("");
      setGstin("");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to create party.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleViewLedger(partyId: string) {
    if (!activeWorkspace) return;
    setError(null);
    try {
      const res = await businessApi.getPartyLedger(activeWorkspace.id, partyId);
      setSelectedLedger(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load party ledger.");
    }
  }

  async function handleArchive(partyId: string) {
    if (!activeWorkspace) return;
    setError(null);
    setFeedback(null);
    try {
      const res = await businessApi.archiveParty(activeWorkspace.id, partyId);
      setFeedback(`Archived ${res.party.name}.`);
      if (selectedLedger?.party.id === partyId) setSelectedLedger(null);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Unable to archive party.");
    }
  }

  const totalReceivablesMinor = parties
    .filter((p) => p.net_balance_minor > 0)
    .reduce((acc, p) => acc + p.net_balance_minor, 0);
  const totalPayablesMinor = parties
    .filter((p) => p.net_balance_minor < 0)
    .reduce((acc, p) => acc + Math.abs(p.net_balance_minor), 0);

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <UserCheck className="h-6 w-6 text-primary" />
            Customers &amp; Suppliers
          </h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Track party GSTINs, receivable/payable balances, transaction ledgers, and safe archival.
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

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <Card className="p-4 space-y-1">
          <p className="text-xs text-muted-foreground">Active Parties</p>
          <p className="text-2xl font-bold">{parties.length}</p>
        </Card>
        <Card className="p-4 space-y-1">
          <p className="text-xs text-muted-foreground">Total Customer Receivables</p>
          <p className="text-2xl font-bold text-emerald-600">{formatINR(totalReceivablesMinor)}</p>
        </Card>
        <Card className="p-4 space-y-1">
          <p className="text-xs text-muted-foreground">Total Supplier Payables</p>
          <p className="text-2xl font-bold text-amber-600">{formatINR(totalPayablesMinor)}</p>
        </Card>
      </div>

      <Card className="p-5 space-y-4">
        <h2 className="text-sm font-semibold flex items-center gap-1.5">
          <Plus className="h-4 w-4 text-primary" /> Add Customer or Supplier
        </h2>
        <form onSubmit={handleCreateParty} className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          <Input placeholder="Party / Company Name" value={name} onChange={(e) => setName(e.target.value)} required />
          <select
            className="h-9 rounded-md border bg-background px-3 text-xs"
            value={partyType}
            onChange={(e) => setPartyType(e.target.value as "customer" | "supplier")}
          >
            <option value="customer">Customer</option>
            <option value="supplier">Supplier</option>
          </select>
          <Input placeholder="Phone (optional)" value={phone} onChange={(e) => setPhone(e.target.value)} />
          <Input placeholder="GSTIN (optional)" value={gstin} onChange={(e) => setGstin(e.target.value)} />
          <div className="flex gap-2">
            <Input placeholder="Email (optional)" value={email} onChange={(e) => setEmail(e.target.value)} />
            <Button type="submit" disabled={submitting} className="shrink-0">
              {submitting ? "Adding..." : "Add Party"}
            </Button>
          </div>
        </form>
      </Card>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <Card className="p-5 lg:col-span-2 space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <div className="relative flex-1 max-w-sm">
              <Search className="h-3.5 w-3.5 absolute left-3 top-3 text-muted-foreground" />
              <Input
                className="pl-8"
                placeholder="Search name, phone, or GSTIN..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
            <div className="flex gap-1.5">
              {[
                { label: "All", val: "" },
                { label: "Customers", val: "customer" },
                { label: "Suppliers", val: "supplier" },
              ].map((t) => (
                <Button
                  key={t.label}
                  size="sm"
                  variant={typeFilter === t.val ? "default" : "outline"}
                  onClick={() => setTypeFilter(t.val)}
                >
                  {t.label}
                </Button>
              ))}
            </div>
          </div>

          {loading && parties.length === 0 ? (
            <Skeleton className="h-40 w-full" />
          ) : parties.length === 0 ? (
            <p className="py-8 text-center text-xs text-muted-foreground border border-dashed rounded-lg">
              No customers or suppliers found.
            </p>
          ) : (
            <div className="divide-y text-xs">
              {parties.map((p) => (
                <div key={p.id} className="py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-sm">{p.name}</span>
                      <Badge variant={p.party_type === "customer" ? "upi" : "secondary"}>
                        {p.party_type}
                      </Badge>
                    </div>
                    <p className="text-muted-foreground mt-0.5">
                      {p.gstin ? `GSTIN: ${p.gstin}` : "No GSTIN"} {p.phone ? `· ${p.phone}` : ""}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <div className="text-right mr-2">
                      <p
                        className={`font-bold ${
                          p.net_balance_minor > 0
                            ? "text-emerald-600"
                            : p.net_balance_minor < 0
                            ? "text-amber-600"
                            : ""
                        }`}
                      >
                        {formatINR(Math.abs(p.net_balance_minor))}
                      </p>
                      <p className="text-[11px] text-muted-foreground">
                        {p.net_balance_minor > 0
                          ? "Receivable"
                          : p.net_balance_minor < 0
                          ? "Payable"
                          : "Settled"}
                      </p>
                    </div>
                    <Button size="sm" variant="outline" onClick={() => void handleViewLedger(p.id)}>
                      <FileSpreadsheet className="h-3.5 w-3.5 mr-1" /> Ledger
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      disabled={p.net_balance_minor !== 0}
                      title={p.net_balance_minor !== 0 ? "Settle balance before archiving" : "Archive party"}
                      onClick={() => void handleArchive(p.id)}
                    >
                      <Archive className="h-3.5 w-3.5" />
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>

        <Card className="p-5 space-y-3">
          <h2 className="text-sm font-semibold">Party Ledger Detail</h2>
          {!selectedLedger ? (
            <p className="text-xs text-muted-foreground py-8 text-center">
              Select &ldquo;Ledger&rdquo; on any customer or supplier to inspect invoices, sales, and payments.
            </p>
          ) : (
            <div className="space-y-4 text-xs">
              <div className="border-b pb-2">
                <p className="font-bold text-sm">{selectedLedger.party.name}</p>
                <p className="text-muted-foreground">
                  Open Balance: {formatINR(Math.abs(selectedLedger.party.net_balance_minor))} (
                  {selectedLedger.party.net_balance_minor >= 0 ? "Receivable" : "Payable"})
                </p>
              </div>
              <div>
                <p className="font-semibold mb-1">Invoices ({selectedLedger.invoices.length})</p>
                {selectedLedger.invoices.length === 0 ? (
                  <p className="text-muted-foreground">None</p>
                ) : (
                  <div className="space-y-1">
                    {selectedLedger.invoices.slice(0, 5).map((inv) => (
                      <div key={inv.id} className="flex justify-between">
                        <span>{inv.invoice_number}</span>
                        <span>
                          {formatINR(inv.total_amount_minor)} ({inv.status})
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
              <div>
                <p className="font-semibold mb-1">Payments ({selectedLedger.payments.length})</p>
                {selectedLedger.payments.length === 0 ? (
                  <p className="text-muted-foreground">None</p>
                ) : (
                  <div className="space-y-1">
                    {selectedLedger.payments.slice(0, 5).map((pay) => (
                      <div key={pay.id} className="flex justify-between">
                        <span>{pay.payment_mode.toUpperCase()}</span>
                        <span className="text-emerald-600">{formatINR(pay.amount_minor)}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
