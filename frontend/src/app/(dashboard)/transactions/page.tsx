"use client";

import * as React from "react";
import { AlertTriangle, CheckCircle2, Receipt, RefreshCw, Search, Tag } from "lucide-react";
import { toast } from "sonner";
import { useAuth } from "@/components/providers/auth-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";
import {
  ApiError,
  transactionsApi,
  type CategoryRecord,
  type TransactionRecord,
} from "@/lib/api";
import { formatDate, formatINR } from "@/lib/utils";

export default function TransactionsPage() {
  const { activeWorkspace } = useAuth();
  const [items, setItems] = React.useState<TransactionRecord[]>([]);
  const [categories, setCategories] = React.useState<CategoryRecord[]>([]);
  const [total, setTotal] = React.useState(0);
  const [query, setQuery] = React.useState("");
  const [txnType, setTxnType] = React.useState("");
  const [onlyReview, setOnlyReview] = React.useState(false);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [busyId, setBusyId] = React.useState<string | null>(null);

  const isViewer = activeWorkspace?.role === "viewer";

  const load = React.useCallback(async () => {
    if (!activeWorkspace) return;
    setLoading(true);
    setError(null);
    try {
      const [res, cats] = await Promise.all([
        transactionsApi.list(activeWorkspace.id, {
          search: query.trim() || undefined,
          txn_type: txnType || undefined,
          needs_review: onlyReview ? true : undefined,
          limit: 50,
        }),
        transactionsApi.getCategories(activeWorkspace.id),
      ]);
      setItems(res.items || []);
      setTotal(res.total || 0);
      setCategories(cats || []);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load transactions.");
      setItems([]);
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace, query, txnType, onlyReview]);

  React.useEffect(() => {
    void load();
  }, [load]);

  const handleCategoryChange = async (tx: TransactionRecord, categoryId: string) => {
    if (!activeWorkspace || !categoryId || isViewer) return;
    setBusyId(tx.id);
    try {
      await transactionsApi.patchTransaction(activeWorkspace.id, tx.id, {
        category_id: categoryId,
        remember_rule: true,
        resolve_review: true,
      });
      toast.success("Category updated & workspace preference saved.");
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Could not update category.");
    } finally {
      setBusyId(null);
    }
  };

  const handleReviewAnomaly = async (
    tx: TransactionRecord,
    decision: "confirmed_expected" | "acknowledged_unusual"
  ) => {
    if (!activeWorkspace || isViewer) return;
    setBusyId(tx.id);
    try {
      await transactionsApi.reviewAnomaly(activeWorkspace.id, tx.id, { decision });
      toast.success("Anomaly review status updated.");
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to submit anomaly review.");
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <Receipt className="h-6 w-6 text-primary" />
            Transactions Ledger
          </h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Workspace-isolated feed for <strong>{activeWorkspace?.name}</strong> ({total} matching).
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={() => void load()} disabled={loading} className="gap-1.5">
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
        </Button>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <div className="relative flex-1 min-w-[220px] max-w-sm">
          <Search className="h-3.5 w-3.5 text-muted-foreground absolute left-3 top-2.5" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search merchant, VPA, or narration..."
            className="w-full h-9 rounded-lg border border-input bg-background pl-8 pr-3 text-xs outline-none focus:ring-2 focus:ring-ring"
          />
        </div>
        <select
          aria-label="Filter direction"
          value={txnType}
          onChange={(e) => setTxnType(e.target.value)}
          className="h-9 rounded-lg border border-input bg-background px-3 text-xs"
        >
          <option value="">All Types</option>
          <option value="debit">Expenses (Debit)</option>
          <option value="credit">Income (Credit)</option>
        </select>
        <Button
          size="sm"
          variant={onlyReview ? "default" : "outline"}
          onClick={() => setOnlyReview((v) => !v)}
          className="h-9 text-xs"
        >
          Needs Review Only
        </Button>
      </div>

      {error && (
        <div role="alert" className="rounded-xl border border-destructive/40 bg-destructive/10 px-4 py-3 text-xs text-destructive">
          {error}
        </div>
      )}

      {loading ? (
        <div className="space-y-2">
          <Skeleton className="h-16 rounded-xl" />
          <Skeleton className="h-16 rounded-xl" />
          <Skeleton className="h-16 rounded-xl" />
        </div>
      ) : items.length === 0 ? (
        <EmptyState
          icon={Receipt}
          title="No matching transactions"
          description="Try clearing search filters or record a new transaction in this workspace."
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="divide-y divide-border">
            {items.map((tx) => {
              const isCredit = tx.direction === "credit";
              return (
                <div
                  key={tx.id}
                  className="px-4 py-3.5 flex flex-col lg:flex-row lg:items-center justify-between gap-3 text-xs"
                >
                  <div className="min-w-0 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold text-sm">{tx.payee_merchant}</span>
                      <Badge variant="outline" className="text-[10px]">
                        {tx.status}
                      </Badge>
                      {tx.needs_review && (
                        <Badge variant="warning" className="text-[10px]">
                          Category Needs Review
                        </Badge>
                      )}
                      {tx.anomaly_severity && tx.anomaly_review_status === "pending" && (
                        <Badge variant="destructive" className="text-[10px] gap-1">
                          <AlertTriangle className="h-3 w-3" /> Anomaly ({tx.anomaly_severity})
                        </Badge>
                      )}
                    </div>
                    <p className="text-muted-foreground">
                      {formatDate(tx.date)}
                      {tx.vpa ? ` · ${tx.vpa}` : ""}
                      {tx.explanation_text ? ` · ${tx.explanation_text}` : ""}
                    </p>
                    {tx.anomaly_explanation && (
                      <p className="text-[11px] text-amber-500">{tx.anomaly_explanation}</p>
                    )}
                  </div>

                  <div className="flex flex-wrap items-center gap-2 shrink-0">
                    {!isViewer && tx.status !== "reversed" && (
                      <div className="inline-flex items-center gap-1">
                        <Tag className="h-3.5 w-3.5 text-muted-foreground" />
                        <select
                          aria-label={`Category for ${tx.payee_merchant}`}
                          value={tx.category?.id || ""}
                          disabled={busyId === tx.id}
                          onChange={(e) => void handleCategoryChange(tx, e.target.value)}
                          className="h-8 rounded-lg border border-input bg-background px-2 text-[11px]"
                        >
                          <option value="">Uncategorized</option>
                          {categories.map((c) => (
                            <option key={c.id} value={c.id}>
                              {c.name}
                            </option>
                          ))}
                        </select>
                      </div>
                    )}

                    {!isViewer && tx.anomaly_severity && tx.anomaly_review_status === "pending" && (
                      <Button
                        size="sm"
                        variant="outline"
                        className="h-8 text-[11px] gap-1"
                        disabled={busyId === tx.id}
                        onClick={() => void handleReviewAnomaly(tx, "confirmed_expected")}
                      >
                        <CheckCircle2 className="h-3 w-3" /> Mark Expected
                      </Button>
                    )}

                    <span
                      className={`font-mono font-bold text-sm tabular-nums min-w-[100px] text-right ${
                        isCredit ? "text-emerald-500" : "text-foreground"
                      }`}
                    >
                      {formatINR((tx.amount_minor || 0) / 100, { showSign: true }).replace(
                        "+",
                        isCredit ? "+" : "-"
                      )}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        </Card>
      )}
    </div>
  );
}
