"use client";

import * as React from "react";
import {
  AlertCircle,
  CheckCircle2,
  FileSpreadsheet,
  Loader2,
  ShieldAlert,
  UploadCloud,
} from "lucide-react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  ApiError,
  importApi,
  transactionsApi,
  type CategoryRecord,
  type ImportPreviewResponse,
  type WorkspaceAccount,
} from "@/lib/api";
import { formatINR } from "@/lib/utils";
import { cn } from "@/lib/utils";

export function StatementUploader({
  workspaceId,
  accounts,
  defaultAccountId,
  defaultBankHint,
  onImported,
}: {
  workspaceId: string;
  accounts: WorkspaceAccount[];
  defaultAccountId?: string;
  defaultBankHint?: string;
  onImported?: (result: Record<string, unknown>) => void;
}) {
  const [accountId, setAccountId] = React.useState(defaultAccountId || accounts[0]?.id || "");
  const [bankOverride, setBankOverride] = React.useState(defaultBankHint || "");
  const [selectedFile, setSelectedFile] = React.useState<File | null>(null);
  const [dragging, setDragging] = React.useState(false);
  const [progressPct, setProgressPct] = React.useState(0);
  const [preview, setPreview] = React.useState<ImportPreviewResponse | null>(null);
  const [applyToBalance, setApplyToBalance] = React.useState(false);
  const [skipExactDuplicates, setSkipExactDuplicates] = React.useState(true);
  const [ambiguousDecisions, setAmbiguousDecisions] = React.useState<Record<string, "include" | "skip">>({});
  const [working, setWorking] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [feedback, setFeedback] = React.useState<string | null>(null);

  // Post-import inline category review for flagged rows
  const [reviewRows, setReviewRows] = React.useState<
    Array<{
      id: string;
      payee_merchant: string;
      amount_minor: number;
      direction: string;
      category_name?: string | null;
      confidence?: number;
    }>
  >([]);
  const [categories, setCategories] = React.useState<CategoryRecord[]>([]);
  const [savingReviewId, setSavingReviewId] = React.useState<string | null>(null);
  const fileInputRef = React.useRef<HTMLInputElement | null>(null);

  React.useEffect(() => {
    if (!accountId && (defaultAccountId || accounts[0]?.id)) {
      setAccountId(defaultAccountId || accounts[0]?.id || "");
    }
  }, [defaultAccountId, accounts, accountId]);

  const acceptFile = (file: File | null) => {
    setError(null);
    setFeedback(null);
    if (!file) {
      setSelectedFile(null);
      return;
    }
    const lower = file.name.toLowerCase();
    if (lower.endsWith(".pdf")) {
      setSelectedFile(null);
      setError(
        "PDF statement parsing is not enabled for reliable automated extraction. Please upload CSV (.csv) or Excel (.xlsx, .xls)."
      );
      return;
    }
    if (!lower.endsWith(".csv") && !lower.endsWith(".xlsx") && !lower.endsWith(".xls")) {
      setSelectedFile(null);
      setError("Unsupported file format. Only .csv, .xlsx, and .xls bank statements are supported.");
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      setSelectedFile(null);
      setError("File exceeds the 10 MB maximum upload limit.");
      return;
    }
    setSelectedFile(file);
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    setDragging(false);
    const file = e.dataTransfer.files?.[0] || null;
    acceptFile(file);
  };

  const handlePreviewUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFile) {
      setError("Please select or drop a CSV or Excel statement file.");
      return;
    }
    setWorking(true);
    setProgressPct(30);
    setError(null);
    setFeedback(null);
    setReviewRows([]);

    try {
      setProgressPct(65);
      const res = await importApi.uploadPreview(
        workspaceId,
        selectedFile,
        accountId || undefined,
        bankOverride || undefined
      );
      setProgressPct(100);
      setPreview(res);
      setApplyToBalance(Boolean(res.recommended_apply_to_balance));
      const initialAmb: Record<string, "include" | "skip"> = {};
      for (const r of res.rows) {
        if (r.duplicate_status === "ambiguous_duplicate") {
          initialAmb[String(r.row_index)] = "include";
        }
      }
      setAmbiguousDecisions(initialAmb);
      setFeedback(
        `Parsed ${res.total_rows} transactions (${res.detected_bank}). Review duplicates & categories before confirming.`
      );
    } catch (err) {
      setProgressPct(0);
      setError(err instanceof ApiError ? err.detail : "Statement validation or parsing failed.");
    } finally {
      setWorking(false);
    }
  };

  const handleConfirmBatch = async () => {
    if (!preview) return;
    setWorking(true);
    setError(null);
    setFeedback(null);
    try {
      const res = await importApi.confirmBatch(workspaceId, preview.ingest_id, {
        apply_to_balance: applyToBalance,
        skip_exact_duplicates: skipExactDuplicates,
        ambiguous_decisions: ambiguousDecisions,
      });
      const inserted = Number(res.inserted_count ?? res.row_count ?? 0);
      const needsRevCount = Number(res.needs_review_count ?? 0);
      toast.success(`Imported ${inserted} transactions safely.`);
      setFeedback(
        `Confirmed batch: ${inserted} transactions persisted (${preview.exact_duplicate_count} exact duplicates handled).`
      );
      setPreview(null);
      setSelectedFile(null);
      setProgressPct(0);

      if (needsRevCount > 0) {
        try {
          const [revList, catList] = await Promise.all([
            transactionsApi.list(workspaceId, { needs_review: true, limit: 15 }),
            transactionsApi.getCategories(workspaceId),
          ]);
          setReviewRows((revList.items || []) as unknown as typeof reviewRows);
          setCategories(catList || []);
        } catch {
          // Non-blocking review fetch
        }
      }

      if (onImported) {
        onImported(res);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to confirm import batch.");
    } finally {
      setWorking(false);
    }
  };

  const handleQuickCategoryFix = async (txId: string, categoryId: string) => {
    if (!categoryId) return;
    setSavingReviewId(txId);
    try {
      await transactionsApi.reviewCategory(workspaceId, txId, {
        action: "correct",
        category_id: categoryId,
        remember_rule: true,
      });
      setReviewRows((prev) => prev.filter((r) => r.id !== txId));
      toast.success("Category updated & merchant rule learned.");
      if (onImported) {
        onImported({ category_updated: true });
      }
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to update category.");
    } finally {
      setSavingReviewId(null);
    }
  };

  return (
    <div className="space-y-4">
      {error && (
        <div
          role="alert"
          className="rounded-xl border border-destructive/40 bg-destructive/10 px-3.5 py-2.5 text-xs text-destructive flex items-start gap-2"
        >
          <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
          <span>{error}</span>
        </div>
      )}
      {feedback && (
        <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 px-3.5 py-2.5 text-xs text-emerald-700 dark:text-emerald-300 flex items-center gap-2">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          <span>{feedback}</span>
        </div>
      )}

      <Card className="p-5 space-y-4">
        <form onSubmit={handlePreviewUpload} className="space-y-4">
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={handleDrop}
            onClick={() => fileInputRef.current?.click()}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                fileInputRef.current?.click();
              }
            }}
            className={cn(
              "border-2 border-dashed rounded-2xl p-6 text-center cursor-pointer transition-all",
              dragging
                ? "border-primary bg-primary/10"
                : selectedFile
                ? "border-emerald-500/60 bg-emerald-500/5"
                : "border-border/80 hover:border-primary/60 hover:bg-secondary/30"
            )}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept=".csv,.xlsx,.xls"
              className="hidden"
              onChange={(e) => acceptFile(e.target.files?.[0] || null)}
            />
            <div className="mx-auto h-11 w-11 rounded-xl bg-primary/10 text-primary flex items-center justify-center mb-3">
              {selectedFile ? <FileSpreadsheet className="h-5 w-5" /> : <UploadCloud className="h-5 w-5" />}
            </div>
            {selectedFile ? (
              <div className="space-y-1">
                <p className="text-sm font-semibold text-foreground">{selectedFile.name}</p>
                <p className="text-xs text-muted-foreground">
                  {(selectedFile.size / 1024).toFixed(1)} KB · Ready for dry-run validation
                </p>
              </div>
            ) : (
              <div className="space-y-1">
                <p className="text-sm font-semibold">
                  Drag &amp; drop bank statement here, or click to browse
                </p>
                <p className="text-xs text-muted-foreground">
                  Supports CSV, Excel (.xlsx, .xls) up to 10 MB · Auto-detects SBI, HDFC, ICICI, Axis &amp; Generic formats
                </p>
              </div>
            )}
          </div>

          {working && progressPct > 0 && (
            <div className="space-y-1">
              <div className="h-1.5 w-full rounded-full bg-secondary overflow-hidden">
                <div
                  className="h-full bg-primary transition-all duration-300"
                  style={{ width: `${progressPct}%` }}
                />
              </div>
              <p className="text-[11px] text-muted-foreground">Validating, parsing, and deduplicating rows...</p>
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 items-center">
            {accounts.length > 0 && (
              <select
                aria-label="Target bank account"
                className="h-10 rounded-xl border border-input bg-background px-3 text-xs"
                value={accountId}
                onChange={(e) => setAccountId(e.target.value)}
              >
                {accounts.map((acc) => (
                  <option key={acc.id} value={acc.id}>
                    {acc.account_name} ({formatINR(acc.posted_balance_minor)})
                  </option>
                ))}
              </select>
            )}
            <select
              aria-label="Bank statement format"
              className="h-10 rounded-xl border border-input bg-background px-3 text-xs"
              value={bankOverride}
              onChange={(e) => setBankOverride(e.target.value)}
            >
              <option value="">Auto-detect Bank Format</option>
              <option value="hdfc">HDFC Bank</option>
              <option value="icici">ICICI Bank</option>
              <option value="sbi">State Bank of India (SBI)</option>
              <option value="axis">Axis Bank</option>
              <option value="indian_bank">Indian Bank</option>
              <option value="generic">Generic CSV / Excel</option>
            </select>
            <Button type="submit" disabled={working || !selectedFile} className="h-10 rounded-xl gap-1.5">
              {working ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
              {working ? "Parsing..." : "Preview Statement"}
            </Button>
          </div>
        </form>
      </Card>

      {preview && (
        <Card className="p-5 space-y-4 border-primary/40">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="space-y-1">
              <h3 className="text-sm font-semibold">
                Import Preview &amp; Deduplication — {preview.file_name}
              </h3>
              <div className="flex flex-wrap gap-2 text-xs text-muted-foreground">
                <span>Bank: <strong className="text-foreground">{preview.detected_bank}</strong></span>
                {preview.statement_period && (
                  <span>
                    Period: <strong className="text-foreground">{preview.statement_period.start_date}</strong> to{" "}
                    <strong className="text-foreground">{preview.statement_period.end_date}</strong>
                  </span>
                )}
                <span>Total: <strong>{preview.total_rows}</strong></span>
                <span className="text-emerald-600 dark:text-emerald-400">New: <strong>{preview.new_rows_count}</strong></span>
                <span className="text-amber-600 dark:text-amber-400">Duplicates: <strong>{preview.exact_duplicate_count}</strong></span>
                <span>Ambiguous: <strong>{preview.ambiguous_duplicate_count}</strong></span>
              </div>
            </div>
            <div className="flex gap-2">
              <Button size="sm" variant="ghost" onClick={() => setPreview(null)}>
                Discard
              </Button>
              <Button size="sm" disabled={working} onClick={() => void handleConfirmBatch()}>
                {working ? <Loader2 className="h-3.5 w-3.5 mr-1.5 animate-spin" /> : <CheckCircle2 className="h-3.5 w-3.5 mr-1.5" />}
                Confirm Import
              </Button>
            </div>
          </div>

          <div className="p-3 rounded-xl border bg-muted/30 flex flex-col sm:flex-row gap-4 text-xs">
            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={applyToBalance}
                onChange={(e) => setApplyToBalance(e.target.checked)}
              />
              <span>Apply imported net delta to account balance</span>
              {!preview.recommended_apply_to_balance && (
                <span className="text-amber-500 inline-flex items-center gap-1">
                  <ShieldAlert className="h-3.5 w-3.5" /> Historical backfill safety (default OFF for funded accounts)
                </span>
              )}
            </label>
            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={skipExactDuplicates}
                onChange={(e) => setSkipExactDuplicates(e.target.checked)}
              />
              <span>Skip exact duplicates automatically</span>
            </label>
          </div>

          <div className="overflow-x-auto max-h-80">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b text-left text-muted-foreground">
                  <th className="py-2 pr-3">Date</th>
                  <th className="py-2 pr-3">Merchant</th>
                  <th className="py-2 pr-3 text-right">Amount</th>
                  <th className="py-2 pr-3">AI Category</th>
                  <th className="py-2 pr-3">Dedupe Status</th>
                  <th className="py-2">Decision</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {preview.rows.slice(0, 50).map((row) => (
                  <tr key={row.row_index}>
                    <td className="py-2 pr-3 whitespace-nowrap">{row.date.slice(0, 10)}</td>
                    <td className="py-2 pr-3 font-medium">{row.payee_merchant}</td>
                    <td className={`py-2 pr-3 text-right font-semibold whitespace-nowrap ${row.direction === "credit" ? "text-emerald-600" : ""}`}>
                      {row.direction === "credit" ? "+" : "-"}
                      {formatINR(row.amount_minor)}
                    </td>
                    <td className="py-2 pr-3">
                      <Badge variant={row.needs_category_review ? "warning" : "secondary"}>
                        {row.suggested_category || "Needs Review"} ({Math.round((row.confidence || 0) * 100)}%)
                      </Badge>
                    </td>
                    <td className="py-2 pr-3">
                      <Badge
                        variant={
                          row.duplicate_status === "exact_duplicate"
                            ? "destructive"
                            : row.duplicate_status === "ambiguous_duplicate"
                            ? "warning"
                            : "income"
                        }
                      >
                        {row.duplicate_status.replace("_", " ")}
                      </Badge>
                    </td>
                    <td className="py-2">
                      {row.duplicate_status === "ambiguous_duplicate" ? (
                        <select
                          aria-label={`Decision for row ${row.row_index}`}
                          className="h-7 rounded border bg-background px-2 text-xs"
                          value={ambiguousDecisions[String(row.row_index)] || "include"}
                          onChange={(e) =>
                            setAmbiguousDecisions((prev) => ({
                              ...prev,
                              [String(row.row_index)]: e.target.value as "include" | "skip",
                            }))
                          }
                        >
                          <option value="include">Include (Flagged)</option>
                          <option value="skip">Skip Duplicate</option>
                        </select>
                      ) : (
                        <span className="text-muted-foreground">
                          {row.duplicate_status === "exact_duplicate" && skipExactDuplicates ? "Skip" : "Import"}
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {reviewRows.length > 0 && (
        <Card className="p-5 space-y-3 border-amber-500/40 bg-amber-500/5">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold">Low-Confidence Transactions Ready for Review</h3>
              <p className="text-xs text-muted-foreground">
                Assign the right category once and FinSight remembers the merchant rule for future statements.
              </p>
            </div>
            <Badge variant="warning">{reviewRows.length} Needs Review</Badge>
          </div>
          <div className="space-y-2">
            {reviewRows.slice(0, 5).map((tx) => (
              <div key={tx.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-card p-3 text-xs">
                <div>
                  <p className="font-semibold">{tx.payee_merchant}</p>
                  <p className="text-muted-foreground">
                    {tx.direction === "credit" ? "+" : "-"}
                    {formatINR(tx.amount_minor)}
                  </p>
                </div>
                <select
                  aria-label={`Assign category for ${tx.payee_merchant}`}
                  disabled={savingReviewId === tx.id}
                  defaultValue=""
                  onChange={(e) => void handleQuickCategoryFix(tx.id, e.target.value)}
                  className="h-8 rounded-lg border bg-background px-2.5 text-xs"
                >
                  <option value="" disabled>
                    Select Category...
                  </option>
                  {categories.map((cat) => (
                    <option key={cat.id} value={cat.id}>
                      {cat.name}
                    </option>
                  ))}
                </select>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}
