"use client";

import * as React from "react";
import { Receipt, Search, RefreshCw, Clock } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/components/providers/auth-provider";
import { commonApi } from "@/lib/api";

function formatInrMinorOrAmount(tx: Record<string, unknown>) {
  if (typeof tx.amount_minor === "number") {
    return new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" }).format(tx.amount_minor / 100);
  }
  const amt = Number(tx.amount || 0);
  return new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" }).format(amt);
}

export default function TransactionsPage() {
  const { activeWorkspace } = useAuth();
  const [items, setItems] = React.useState<Array<Record<string, unknown>>>([]);
  const [total, setTotal] = React.useState(0);
  const [query, setQuery] = React.useState("");
  const [loading, setLoading] = React.useState(true);

  const load = React.useCallback(async () => {
    if (!activeWorkspace) return;
    setLoading(true);
    try {
      const res = await commonApi.listTransactions(activeWorkspace.id);
      setItems(res.items || []);
      setTotal(res.total || 0);
    } catch {
      setItems([]);
      setTotal(0);
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace]);

  React.useEffect(() => {
    load();
  }, [load]);

  const filtered = items.filter((tx) => {
    if (!query.trim()) return true;
    const text = `${tx.payee_merchant || ""} ${tx.description_raw || ""} ${tx.upi_vpa || ""}`.toLowerCase();
    return text.includes(query.trim().toLowerCase());
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <Receipt className="h-6 w-6 text-primary" />
            Transactions Ledger
          </h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Workspace-isolated transaction feed for <strong>{activeWorkspace?.name}</strong> ({total} total).
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant="outline" className="gap-1 text-[11px]">
            <Clock className="h-3 w-3" /> Statement Import in T2.1
          </Badge>
          <Button variant="outline" size="sm" onClick={load} disabled={loading} className="gap-1.5">
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
          </Button>
        </div>
      </div>

      <div className="relative max-w-sm">
        <Search className="h-3.5 w-3.5 text-muted-foreground absolute left-3 top-2.5" />
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Filter by merchant, VPA or description..."
          className="w-full rounded-lg border border-input bg-background pl-8 pr-3 py-2 text-xs outline-none focus:ring-2 focus:ring-ring"
        />
      </div>

      {loading ? (
        <div className="h-36 rounded-xl border border-border bg-card animate-pulse" />
      ) : filtered.length === 0 ? (
        <Card className="p-8 text-center space-y-2">
          <p className="text-sm font-medium">No transactions recorded in this workspace</p>
          <p className="text-xs text-muted-foreground max-w-md mx-auto">
            Transactions are strictly isolated per workspace. Manual ledger entries, UPI CSV/XLSX imports, and AI categorization pipelines will populate here in Phase P0-2 (T2.1–T2.3).
          </p>
        </Card>
      ) : (
        <Card className="overflow-hidden">
          <div className="divide-y divide-border">
            {filtered.map((tx) => (
              <div key={String(tx.id)} className="px-4 py-3 flex items-center justify-between gap-4 text-xs">
                <div className="min-w-0">
                  <p className="font-medium truncate">
                    {String(tx.payee_merchant || tx.description_raw || "Transaction")}
                  </p>
                  <p className="text-[11px] text-muted-foreground font-mono">
                    {String(tx.date || "").slice(0, 10)} {tx.upi_vpa ? `• ${String(tx.upi_vpa)}` : ""}
                  </p>
                </div>
                <div className="text-right shrink-0">
                  <p className="font-mono font-semibold">{formatInrMinorOrAmount(tx)}</p>
                  <Badge variant="outline" className="text-[10px]">
                    {String(tx.status || tx.type || "posted")}
                  </Badge>
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}
