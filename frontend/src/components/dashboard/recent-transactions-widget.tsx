"use client";

import * as React from "react";
import Link from "next/link";
import {
  Car,
  Film,
  HeartPulse,
  Home,
  Package,
  Receipt,
  ShoppingBag,
  ShoppingCart,
  Sparkles,
  Tag,
  Utensils,
  Zap,
} from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { ApiError, apiRequest } from "@/lib/api";
import { cn } from "@/lib/utils";
import { formatInrFromRupees } from "./formatters";

export interface TransactionCategoryItem {
  id: string;
  name: string;
  slug?: string;
  color?: string;
  icon?: string;
  is_income?: boolean;
}

export interface DashboardTransactionItem {
  id: string;
  date: string;
  amount_minor: number;
  signed_amount_minor: number;
  amount: number;
  direction: string;
  payee_merchant?: string;
  description?: string;
  vpa?: string;
  needs_review?: boolean;
  status?: string;
  category?: TransactionCategoryItem | null;
}

function formatSmartTxTime(iso: string): string {
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return iso.slice(0, 10);
  const now = new Date();
  const sameDay =
    dt.getFullYear() === now.getFullYear() &&
    dt.getMonth() === now.getMonth() &&
    dt.getDate() === now.getDate();

  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);
  const isYesterday =
    dt.getFullYear() === yesterday.getFullYear() &&
    dt.getMonth() === yesterday.getMonth() &&
    dt.getDate() === yesterday.getDate();

  const timeStr = dt.toLocaleTimeString("en-IN", {
    hour: "numeric",
    minute: "2-digit",
  });
  if (sameDay) return `Today, ${timeStr}`;
  if (isYesterday) return `Yesterday, ${timeStr}`;
  return `${dt.toLocaleDateString("en-IN", { month: "short", day: "numeric" })}, ${timeStr}`;
}

function getCategoryIcon(name?: string) {
  const lower = (name || "").toLowerCase();
  if (lower.includes("food") || lower.includes("dining")) return Utensils;
  if (lower.includes("grocer")) return ShoppingCart;
  if (lower.includes("shop")) return ShoppingBag;
  if (lower.includes("transport") || lower.includes("travel")) return Car;
  if (lower.includes("bill") || lower.includes("utilit")) return Zap;
  if (lower.includes("hous") || lower.includes("rent")) return Home;
  if (lower.includes("entertain") || lower.includes("ott")) return Film;
  if (lower.includes("health") || lower.includes("med")) return HeartPulse;
  if (lower.includes("business")) return Package;
  return Receipt;
}

export function RecentTransactionsWidget({
  transactions,
  categories,
  workspaceId,
  loading,
  onReload,
}: {
  transactions: DashboardTransactionItem[];
  categories: TransactionCategoryItem[];
  workspaceId?: string | null;
  loading?: boolean;
  onReload: () => Promise<void> | void;
}) {
  const [typeFilter, setTypeFilter] = React.useState<"all" | "debit" | "credit" | "review">("all");
  const [categoryFilter, setCategoryFilter] = React.useState<string>("all");
  const [taggingTxId, setTaggingTxId] = React.useState<string | null>(null);
  const [seeding, setSeeding] = React.useState(false);

  const filtered = React.useMemo(() => {
    return transactions.filter((tx) => {
      if (typeFilter === "debit" && tx.direction !== "debit") return false;
      if (typeFilter === "credit" && tx.direction !== "credit") return false;
      if (typeFilter === "review" && !tx.needs_review && tx.category) return false;
      if (categoryFilter !== "all" && tx.category?.id !== categoryFilter) return false;
      return true;
    });
  }, [transactions, typeFilter, categoryFilter]);

  const handleAssignCategory = async (txId: string, catId: string) => {
    if (!workspaceId || !catId) return;
    try {
      await apiRequest(`/api/proxy/transactions/${encodeURIComponent(txId)}`, {
        method: "PATCH",
        workspaceId,
        body: JSON.stringify({ category_id: catId }),
      });
      setTaggingTxId(null);
      toast.success("Transaction category updated");
      await onReload();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Could not update category");
    }
  };

  const handleSeedDemo = async () => {
    if (!workspaceId) return;
    setSeeding(true);
    try {
      await apiRequest("/api/proxy/demo/seed", {
        method: "POST",
        workspaceId,
      });
      toast.success("Synthetic 6-month INR dataset loaded");
      await onReload();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Could not load demo dataset");
    } finally {
      setSeeding(false);
    }
  };

  return (
    <section
      aria-label="Recent Transactions"
      className="rounded-2xl border border-border/90 bg-card p-4 sm:p-5 shadow-fintech-card flex flex-col space-y-4"
    >
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-[11px] font-bold tracking-[0.12em] uppercase text-muted-foreground">
          Recent Transactions
        </h2>
        <Link
          href="/transactions"
          className="text-[11px] font-bold tracking-wider uppercase text-primary hover:underline"
        >
          See All
        </Link>
      </div>

      {/* Dual Filter Controls */}
      <div className="grid grid-cols-2 gap-2">
        <select
          aria-label="Filter transaction type"
          value={typeFilter}
          onChange={(e) =>
            setTypeFilter(e.target.value as "all" | "debit" | "credit" | "review")
          }
          className="h-8 rounded-lg border border-border bg-secondary/60 px-2.5 text-[11px] font-medium text-foreground outline-none focus:ring-1 focus:ring-primary"
        >
          <option value="all">All transactions</option>
          <option value="debit">Expenses only</option>
          <option value="credit">Income only</option>
          <option value="review">Needs tag / review</option>
        </select>

        <select
          aria-label="Filter by category"
          value={categoryFilter}
          onChange={(e) => setCategoryFilter(e.target.value)}
          className="h-8 rounded-lg border border-border bg-secondary/60 px-2.5 text-[11px] font-medium text-foreground outline-none focus:ring-1 focus:ring-primary"
        >
          <option value="all">All categories</option>
          {categories.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
      </div>

      {/* Transactions Feed */}
      <div className="space-y-2.5 flex-1">
        {loading ? (
          <div className="space-y-2.5">
            {Array.from({ length: 5 }).map((_, i) => (
              <div key={i} className="h-16 rounded-xl bg-secondary/50 animate-pulse" />
            ))}
          </div>
        ) : filtered.length === 0 ? (
          <div className="rounded-xl border border-dashed border-border p-5 text-center space-y-3 my-4">
            <Receipt className="h-6 w-6 text-primary mx-auto opacity-80" />
            <div className="space-y-1">
              <p className="text-xs font-semibold">No transactions yet</p>
              <p className="text-[11px] text-muted-foreground leading-relaxed">
                Load sample transactions or open your ledger to get started.
              </p>
            </div>
            <div className="flex flex-col gap-2">
              <Button
                type="button"
                size="sm"
                onClick={() => void handleSeedDemo()}
                disabled={seeding}
                className="gap-1.5 text-xs"
              >
                <Sparkles className="h-3.5 w-3.5" />
                {seeding ? "Loading..." : "Load Sample Transactions"}
              </Button>
              <Link href="/transactions" className="text-[11px] text-primary hover:underline">
                Go to Transactions Ledger &rarr;
              </Link>
            </div>
          </div>
        ) : (
          filtered.slice(0, 8).map((tx) => {
            const isCredit = tx.direction === "credit" || tx.signed_amount_minor > 0;
            const displayAmount =
              typeof tx.signed_amount_minor === "number"
                ? tx.signed_amount_minor / 100
                : tx.amount;
            const formattedSigned = `${isCredit ? "+" : "-"}${formatInrFromRupees(
              Math.abs(displayAmount)
            )}`;
            const CatIcon = getCategoryIcon(tx.category?.name);
            const showTagAction = !tx.category || tx.needs_review;

            return (
              <div
                key={tx.id}
                className="p-3 rounded-xl border border-border/75 bg-secondary/35 hover:border-primary/35 transition-colors space-y-2"
              >
                <div className="flex items-center justify-between gap-2 text-xs">
                  <span className="font-medium text-foreground truncate">
                    {tx.payee_merchant || tx.description || "Transaction"}
                  </span>
                  <span className="text-[10px] text-muted-foreground shrink-0">
                    {formatSmartTxTime(tx.date)}
                  </span>
                </div>

                <div className="flex items-center justify-between gap-2">
                  <span
                    className={cn(
                      "text-sm font-bold font-mono tabular-nums",
                      isCredit ? "text-primary" : "text-foreground"
                    )}
                  >
                    {formattedSigned}
                  </span>

                  {taggingTxId === tx.id ? (
                    <select
                      aria-label="Choose category"
                      autoFocus
                      defaultValue={tx.category?.id || ""}
                      onBlur={() => setTaggingTxId(null)}
                      onChange={(e) => void handleAssignCategory(tx.id, e.target.value)}
                      className="h-6 rounded-md border border-primary bg-background px-1.5 text-[10px] font-medium outline-none"
                    >
                      <option value="" disabled>
                        Select tag...
                      </option>
                      {categories.map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.name}
                        </option>
                      ))}
                    </select>
                  ) : showTagAction ? (
                    <button
                      type="button"
                      onClick={() => setTaggingTxId(tx.id)}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md border border-primary/50 bg-primary/12 text-primary hover:bg-primary/20 text-[10px] font-semibold transition-colors"
                    >
                      <Tag className="h-3 w-3" />
                      Tag
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={() => setTaggingTxId(tx.id)}
                      title="Click to re-tag category"
                      className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-background/80 border border-border/80 hover:border-primary/40 text-[10px] font-semibold uppercase tracking-wide text-foreground transition-colors max-w-[140px]"
                    >
                      <CatIcon className="h-3 w-3 text-primary shrink-0" />
                      <span className="truncate">{tx.category?.name}</span>
                    </button>
                  )}
                </div>
              </div>
            );
          })
        )}
      </div>
    </section>
  );
}
