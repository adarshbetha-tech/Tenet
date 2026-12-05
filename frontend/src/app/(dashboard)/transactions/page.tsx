"use client";

import * as React from "react";
import { useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Download,
  Filter,
  Landmark,
  Receipt,
  RefreshCw,
  RotateCcw,
  Search,
  Tag,
} from "lucide-react";
import { toast } from "sonner";
import { useAuth } from "@/components/providers/auth-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import {
  ApiError,
  buildTransactionFilterQuery,
  transactionsApi,
  workspaceApi,
  type AccountOwnershipType,
  type CategoryRecord,
  type TransactionFilterParams,
  type TransactionRecord,
  type WorkspaceAccount,
} from "@/lib/api";
import {
  ACCOUNT_TYPE_OPTIONS,
  OWNERSHIP_OPTIONS,
  formatAccountTypeLabel,
  getOwnershipMeta,
} from "@/lib/account-types";
import { formatDate, formatINR } from "@/lib/utils";

type FlagFilter = "all" | "needs_review" | "flagged" | "anomaly";
type SortOrder = "date_desc" | "date_asc" | "amount_desc" | "amount_asc";

function TransactionsLedgerContent() {
  const { activeWorkspace } = useAuth();
  const searchParams = useSearchParams();

  const [items, setItems] = React.useState<TransactionRecord[]>([]);
  const [accounts, setAccounts] = React.useState<WorkspaceAccount[]>([]);
  const [categories, setCategories] = React.useState<CategoryRecord[]>([]);
  const [total, setTotal] = React.useState(0);
  const [pages, setPages] = React.useState(1);
  const [page, setPage] = React.useState(1);
  const [summary, setSummary] = React.useState<{
    total_debit_minor: number;
    total_credit_minor: number;
    net_minor: number;
  }>({ total_debit_minor: 0, total_credit_minor: 0, net_minor: 0 });

  // Multi-dimensional filters (account + transaction attributes)
  const [query, setQuery] = React.useState("");
  const [accountId, setAccountId] = React.useState(() => searchParams.get("account_id") || "");
  const [ownershipType, setOwnershipType] = React.useState<AccountOwnershipType | "all">(() => {
    const raw = searchParams.get("ownership_type");
    return raw === "personal" || raw === "family" || raw === "joint" ? raw : "all";
  });
  const [accountType, setAccountType] = React.useState(() => searchParams.get("account_type") || "all");
  const [categoryId, setCategoryId] = React.useState(() => searchParams.get("category_id") || "");
  const [txnType, setTxnType] = React.useState("");
  const [statusFilter, setStatusFilter] = React.useState("");
  const [flagFilter, setFlagFilter] = React.useState<FlagFilter>(() =>
    searchParams.get("needs_review") === "true" ? "needs_review" : "all"
  );
  const [startDate, setStartDate] = React.useState("");
  const [endDate, setEndDate] = React.useState("");
  const [minAmount, setMinAmount] = React.useState("");
  const [maxAmount, setMaxAmount] = React.useState("");
  const [sortBy, setSortBy] = React.useState<SortOrder>("date_desc");

  const [loading, setLoading] = React.useState(true);
  const [exporting, setExporting] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [busyId, setBusyId] = React.useState<string | null>(null);

  const isViewer = activeWorkspace?.role === "viewer";

  const buildFilterParams = React.useCallback(
    (targetPage: number): TransactionFilterParams => {
      const minVal = minAmount.trim() ? Number(minAmount) : undefined;
      const maxVal = maxAmount.trim() ? Number(maxAmount) : undefined;
      return {
        search: query.trim() || undefined,
        account_id: accountId || undefined,
        ownership_type: ownershipType !== "all" ? ownershipType : undefined,
        account_type: accountType !== "all" ? accountType : undefined,
        category_id: categoryId || undefined,
        txn_type: txnType || undefined,
        status: statusFilter || undefined,
        needs_review: flagFilter === "needs_review" ? true : undefined,
        is_flagged: flagFilter === "flagged" ? true : undefined,
        anomaly_only: flagFilter === "anomaly" ? true : undefined,
        start_date: startDate || undefined,
        end_date: endDate || undefined,
        min_amount: minVal !== undefined && !Number.isNaN(minVal) && minVal >= 0 ? minVal : undefined,
        max_amount: maxVal !== undefined && !Number.isNaN(maxVal) && maxVal >= 0 ? maxVal : undefined,
        sort_by: sortBy,
        limit: 50,
        page: targetPage,
      };
    },
    [
      query,
      accountId,
      ownershipType,
      accountType,
      categoryId,
      txnType,
      statusFilter,
      flagFilter,
      startDate,
      endDate,
      minAmount,
      maxAmount,
      sortBy,
    ]
  );

  // Sync account filter if user selects an ownership/account type that excludes the selected account
  const filteredAccountsDropdown = React.useMemo(() => {
    return accounts.filter((acc) => {
      if (ownershipType !== "all" && (acc.ownership_type || "personal") !== ownershipType) {
        return false;
      }
      if (accountType !== "all" && acc.account_type !== accountType) {
        return false;
      }
      return true;
    });
  }, [accounts, ownershipType, accountType]);

  React.useEffect(() => {
    setPage(1);
  }, [
    activeWorkspace?.id,
    query,
    accountId,
    ownershipType,
    accountType,
    categoryId,
    txnType,
    statusFilter,
    flagFilter,
    startDate,
    endDate,
    minAmount,
    maxAmount,
    sortBy,
  ]);

  const loadMetadata = React.useCallback(async () => {
    if (!activeWorkspace) return;
    try {
      const [accs, cats] = await Promise.all([
        workspaceApi.getAccounts(activeWorkspace.id),
        transactionsApi.getCategories(activeWorkspace.id),
      ]);
      setAccounts(Array.isArray(accs) ? accs : []);
      setCategories(Array.isArray(cats) ? cats : []);
    } catch {
      setAccounts([]);
    }
  }, [activeWorkspace]);

  React.useEffect(() => {
    void loadMetadata();
  }, [loadMetadata]);

  const loadTransactions = React.useCallback(async () => {
    if (!activeWorkspace) return;
    setLoading(true);
    setError(null);
    try {
      const res = await transactionsApi.list(activeWorkspace.id, buildFilterParams(page));
      setItems(res.items || []);
      setTotal(res.total || 0);
      setPages(res.pages || 1);
      setSummary(
        res.summary || {
          total_debit_minor: 0,
          total_credit_minor: 0,
          net_minor: 0,
        }
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load transactions.");
      setItems([]);
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace, buildFilterParams, page]);

  React.useEffect(() => {
    void loadTransactions();
  }, [loadTransactions]);

  const handleCategoryChange = async (tx: TransactionRecord, newCatId: string) => {
    if (!activeWorkspace || !newCatId || isViewer) return;
    setBusyId(tx.id);
    try {
      await transactionsApi.patchTransaction(activeWorkspace.id, tx.id, {
        category_id: newCatId,
        remember_rule: true,
        resolve_review: true,
      });
      toast.success("Category updated & workspace preference saved.");
      await loadTransactions();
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
      await loadTransactions();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to submit anomaly review.");
    } finally {
      setBusyId(null);
    }
  };

  const handleExportFilteredCsv = async () => {
    if (!activeWorkspace) return;
    setExporting(true);
    try {
      const qs = buildTransactionFilterQuery(buildFilterParams(1), { includePagination: false });
      const headers = new Headers();
      headers.set("X-Workspace-Id", activeWorkspace.id);
      const res = await fetch(`/api/proxy/transactions/export${qs ? `?${qs}` : ""}`, {
        method: "GET",
        headers,
        credentials: "same-origin",
        cache: "no-store",
      });
      if (!res.ok) throw new Error("Export failed");
      const csvText = await res.text();
      const blob = new Blob([csvText], { type: "text/csv;charset=utf-8;" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `finsight_filtered_transactions.csv`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      toast.success("Exported filtered transactions CSV.");
    } catch {
      toast.error("Could not export transactions CSV.");
    } finally {
      setExporting(false);
    }
  };

  const hasActiveFilters = Boolean(
    query.trim() ||
      accountId ||
      ownershipType !== "all" ||
      accountType !== "all" ||
      categoryId ||
      txnType ||
      statusFilter ||
      flagFilter !== "all" ||
      startDate ||
      endDate ||
      minAmount.trim() ||
      maxAmount.trim() ||
      sortBy !== "date_desc"
  );

  const handleResetFilters = () => {
    setQuery("");
    setAccountId("");
    setOwnershipType("all");
    setAccountType("all");
    setCategoryId("");
    setTxnType("");
    setStatusFilter("");
    setFlagFilter("all");
    setStartDate("");
    setEndDate("");
    setMinAmount("");
    setMaxAmount("");
    setSortBy("date_desc");
    setPage(1);
  };

  const selectedAccountObj = accounts.find((a) => a.id === accountId) || null;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <Receipt className="h-6 w-6 text-primary" />
            Transactions Ledger
          </h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            {selectedAccountObj ? (
              <>
                Showing activity for{" "}
                <strong className="text-foreground">
                  {selectedAccountObj.bank_name} &bull; {selectedAccountObj.account_name} (
                  {selectedAccountObj.account_number_mask})
                </strong>{" "}
                &middot; {total} matching
              </>
            ) : (
              <>
                Workspace-isolated feed for{" "}
                <strong className="text-foreground">{activeWorkspace?.name}</strong> ({total}{" "}
                matching)
              </>
            )}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => void handleExportFilteredCsv()}
            disabled={exporting || loading}
            className="gap-1.5"
          >
            <Download className="h-3.5 w-3.5" />
            {exporting ? "Exporting..." : "Export CSV"}
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => void loadTransactions()}
            disabled={loading}
            className="gap-1.5"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </Button>
        </div>
      </div>

      {/* Filtered Summary Strip */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <Card className="p-3.5 space-y-1">
          <p className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground">
            Matching Entries
          </p>
          <p className="text-lg font-bold font-mono tabular-nums">{total}</p>
        </Card>
        <Card className="p-3.5 space-y-1">
          <p className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground">
            Filtered Debits
          </p>
          <p className="text-lg font-bold font-mono tabular-nums text-rose-500">
            {formatINR((summary.total_debit_minor || 0) / 100)}
          </p>
        </Card>
        <Card className="p-3.5 space-y-1">
          <p className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground">
            Filtered Credits
          </p>
          <p className="text-lg font-bold font-mono tabular-nums text-emerald-500">
            {formatINR((summary.total_credit_minor || 0) / 100)}
          </p>
        </Card>
        <Card className="p-3.5 space-y-1">
          <p className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground">
            Net Flow
          </p>
          <p className="text-lg font-bold font-mono tabular-nums">
            {formatINR((summary.net_minor || 0) / 100, { showSign: true })}
          </p>
        </Card>
      </div>

      {/* Multi-Attribute Account & Transaction Filters */}
      <Card className="p-4 space-y-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-xs font-semibold">
            <Filter className="h-3.5 w-3.5 text-primary" />
            <span>Filter by Bank Account, Classification &amp; Transaction Details</span>
          </div>
          {hasActiveFilters && (
            <Button
              type="button"
              size="xs"
              variant="ghost"
              onClick={handleResetFilters}
              className="gap-1 text-muted-foreground hover:text-foreground"
            >
              <RotateCcw className="h-3 w-3" />
              Clear All Filters
            </Button>
          )}
        </div>

        {/* Row 1: Search + Account + Ownership + Account Type */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5">
          <div className="relative">
            <Search className="h-3.5 w-3.5 text-muted-foreground absolute left-3 top-2.5 pointer-events-none" />
            <Input
              aria-label="Search transactions"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search merchant, VPA, UPI ref, bank, or notes"
              className="h-9 pl-8 text-xs"
            />
          </div>

          <select
            aria-label="Filter by bank account"
            value={accountId}
            onChange={(e) => setAccountId(e.target.value)}
            className="h-9 rounded-lg border border-input bg-background px-2.5 text-xs"
          >
            <option value="">All Bank Accounts ({accounts.length})</option>
            {filteredAccountsDropdown.map((acc) => (
              <option key={acc.id} value={acc.id}>
                {acc.bank_name} — {acc.account_name} ({acc.account_number_mask})
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by account ownership"
            value={ownershipType}
            onChange={(e) => {
              const nextOwn = e.target.value as AccountOwnershipType | "all";
              setOwnershipType(nextOwn);
              if (accountId) {
                const current = accounts.find((a) => a.id === accountId);
                if (current && nextOwn !== "all" && (current.ownership_type || "personal") !== nextOwn) {
                  setAccountId("");
                }
              }
            }}
            className="h-9 rounded-lg border border-input bg-background px-2.5 text-xs"
          >
            <option value="all">All Ownership Scopes</option>
            {OWNERSHIP_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label} Accounts
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by bank account type"
            value={accountType}
            onChange={(e) => {
              const nextType = e.target.value;
              setAccountType(nextType);
              if (accountId) {
                const current = accounts.find((a) => a.id === accountId);
                if (current && nextType !== "all" && current.account_type !== nextType) {
                  setAccountId("");
                }
              }
            }}
            className="h-9 rounded-lg border border-input bg-background px-2.5 text-xs"
          >
            <option value="all">All Account Types</option>
            {ACCOUNT_TYPE_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>

        {/* Row 2: Category + Direction + Status + Review/Anomaly + Sort */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-2.5">
          <select
            aria-label="Filter by category"
            value={categoryId}
            onChange={(e) => setCategoryId(e.target.value)}
            className="h-9 rounded-lg border border-input bg-background px-2.5 text-xs"
          >
            <option value="">All Categories</option>
            <option value="uncategorized">Uncategorized Only</option>
            {categories.map((cat) => (
              <option key={cat.id} value={cat.id}>
                {cat.name}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter direction"
            value={txnType}
            onChange={(e) => setTxnType(e.target.value)}
            className="h-9 rounded-lg border border-input bg-background px-2.5 text-xs"
          >
            <option value="">All Types (Debit &amp; Credit)</option>
            <option value="debit">Expenses (Debit)</option>
            <option value="credit">Income (Credit)</option>
          </select>

          <select
            aria-label="Filter status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="h-9 rounded-lg border border-input bg-background px-2.5 text-xs"
          >
            <option value="">All Statuses</option>
            <option value="succeeded">Succeeded</option>
            <option value="pending">Pending</option>
            <option value="reversed">Reversed</option>
          </select>

          <select
            aria-label="Filter flags and review"
            value={flagFilter}
            onChange={(e) => setFlagFilter(e.target.value as FlagFilter)}
            className="h-9 rounded-lg border border-input bg-background px-2.5 text-xs"
          >
            <option value="all">All Review &amp; Risk States</option>
            <option value="needs_review">Needs Category Review</option>
            <option value="flagged">Flagged / Possible Duplicate</option>
            <option value="anomaly">Detected Anomalies</option>
          </select>

          <select
            aria-label="Sort transactions"
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as SortOrder)}
            className="h-9 rounded-lg border border-input bg-background px-2.5 text-xs"
          >
            <option value="date_desc">Sort: Newest First</option>
            <option value="date_asc">Sort: Oldest First</option>
            <option value="amount_desc">Sort: Highest Amount</option>
            <option value="amount_asc">Sort: Lowest Amount</option>
          </select>
        </div>

        {/* Row 3: Date Range + Amount Range */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
          <div className="space-y-1">
            <label htmlFor="tx-start-date" className="text-[11px] text-muted-foreground block">
              From Date
            </label>
            <Input
              id="tx-start-date"
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              className="h-9 text-xs"
            />
          </div>
          <div className="space-y-1">
            <label htmlFor="tx-end-date" className="text-[11px] text-muted-foreground block">
              To Date
            </label>
            <Input
              id="tx-end-date"
              type="date"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
              className="h-9 text-xs"
            />
          </div>
          <div className="space-y-1">
            <label htmlFor="tx-min-amt" className="text-[11px] text-muted-foreground block">
              Min Amount (INR)
            </label>
            <Input
              id="tx-min-amt"
              type="number"
              min="0"
              step="1"
              value={minAmount}
              onChange={(e) => setMinAmount(e.target.value)}
              placeholder="Enter minimum amount"
              className="h-9 text-xs font-mono"
            />
          </div>
          <div className="space-y-1">
            <label htmlFor="tx-max-amt" className="text-[11px] text-muted-foreground block">
              Max Amount (INR)
            </label>
            <Input
              id="tx-max-amt"
              type="number"
              min="0"
              step="1"
              value={maxAmount}
              onChange={(e) => setMaxAmount(e.target.value)}
              placeholder="Enter maximum amount"
              className="h-9 text-xs font-mono"
            />
          </div>
        </div>
      </Card>

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-destructive/40 bg-destructive/10 px-4 py-3 text-xs text-destructive"
        >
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
          description="Try widening your date, amount, or bank account filters to view activity in this workspace."
          actionLabel={hasActiveFilters ? "Clear Filters" : undefined}
          onAction={hasActiveFilters ? handleResetFilters : undefined}
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="divide-y divide-border">
            {items.map((tx) => {
              const isCredit = tx.direction === "credit";
              const ownMeta = tx.account ? getOwnershipMeta(tx.account.ownership_type) : null;
              return (
                <div
                  key={tx.id}
                  className="px-4 py-3.5 flex flex-col lg:flex-row lg:items-center justify-between gap-3 text-xs"
                >
                  <div className="min-w-0 space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold text-sm">{tx.payee_merchant}</span>
                      <Badge variant="outline" className="text-[10px] capitalize">
                        {tx.status}
                      </Badge>
                      {tx.account && ownMeta && (
                        <button
                          type="button"
                          onClick={() => setAccountId(tx.account?.id || "")}
                          title="Filter ledger to this bank account"
                          className="inline-flex items-center gap-1 rounded-full border border-border bg-secondary/60 hover:border-primary/50 px-2 py-0.5 text-[10px] font-medium transition-colors"
                        >
                          <Landmark className="h-2.5 w-2.5 text-primary" />
                          <span>
                            {tx.account.bank_name} &bull; {tx.account.account_number_mask}
                          </span>
                          <span className="text-muted-foreground">
                            ({formatAccountTypeLabel(tx.account.account_type)})
                          </span>
                          <span className={`ml-0.5 px-1.5 rounded-full border ${ownMeta.badgeClass}`}>
                            {ownMeta.label}
                          </span>
                        </button>
                      )}
                      {tx.needs_review && (
                        <Badge variant="warning" className="text-[10px]">
                          Category Needs Review
                        </Badge>
                      )}
                      {tx.is_flagged && (
                        <Badge variant="outline" className="text-[10px] border-amber-500/40 text-amber-500">
                          {tx.flag_type || "Flagged"}
                        </Badge>
                      )}
                      {tx.anomaly_severity && tx.anomaly_review_status === "pending" && (
                        <Badge variant="destructive" className="text-[10px] gap-1">
                          <AlertTriangle className="h-3 w-3" /> Anomaly ({tx.anomaly_severity})
                        </Badge>
                      )}
                    </div>

                    <p className="text-muted-foreground flex flex-wrap items-center gap-x-2 gap-y-0.5">
                      <span>{formatDate(tx.date)}</span>
                      {tx.vpa && <span>&middot; {tx.vpa}</span>}
                      {tx.upi_ref && <span className="font-mono text-[11px]">&middot; Ref {tx.upi_ref}</span>}
                      {tx.source && <span>&middot; {tx.source}</span>}
                      {tx.balance_after_minor !== null && tx.balance_after_minor !== undefined && (
                        <span className="font-mono text-[11px]">
                          &middot; Bal {formatINR(tx.balance_after_minor / 100)}
                        </span>
                      )}
                    </p>

                    {(tx.description || tx.explanation_text || tx.notes) && (
                      <p className="text-[11px] text-muted-foreground/90 truncate max-w-3xl">
                        {[tx.description, tx.explanation_text, tx.notes].filter(Boolean).join(" · ")}
                      </p>
                    )}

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
                      className={`font-mono font-bold text-sm tabular-nums min-w-[110px] text-right ${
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

          {pages > 1 && (
            <div className="px-4 py-3 border-t border-border flex items-center justify-between text-xs">
              <span className="text-muted-foreground">
                Page <strong>{page}</strong> of <strong>{pages}</strong> ({total} total)
              </span>
              <div className="flex items-center gap-2">
                <Button
                  size="xs"
                  variant="outline"
                  disabled={page <= 1 || loading}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  className="gap-1"
                >
                  <ChevronLeft className="h-3.5 w-3.5" /> Prev
                </Button>
                <Button
                  size="xs"
                  variant="outline"
                  disabled={page >= pages || loading}
                  onClick={() => setPage((p) => Math.min(pages, p + 1))}
                  className="gap-1"
                >
                  Next <ChevronRight className="h-3.5 w-3.5" />
                </Button>
              </div>
            </div>
          )}
        </Card>
      )}
    </div>
  );
}

export default function TransactionsPage() {
  return (
    <React.Suspense
      fallback={
        <div className="space-y-4">
          <Skeleton className="h-10 w-64 rounded-xl" />
          <Skeleton className="h-32 rounded-xl" />
          <Skeleton className="h-48 rounded-xl" />
        </div>
      }
    >
      <TransactionsLedgerContent />
    </React.Suspense>
  );
}
