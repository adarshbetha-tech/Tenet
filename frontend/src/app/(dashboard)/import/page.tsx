"use client";

import * as React from "react";
import { CheckCircle2, FileSpreadsheet, RefreshCw, RotateCcw, ShieldAlert, Upload } from "lucide-react";
import { useAuth } from "@/components/providers/auth-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  ApiError,
  importApi,
  workspaceApi,
  type ImportHistoryItem,
  type ImportPreviewResponse,
  type WorkspaceAccount,
} from "@/lib/api";
import { formatINR } from "@/lib/utils";

export default function ImportPage() {
  const { activeWorkspace } = useAuth();
  const [accounts, setAccounts] = React.useState<WorkspaceAccount[]>([]);
  const [history, setHistory] = React.useState<ImportHistoryItem[]>([]);
  const [accountId, setAccountId] = React.useState("");
  const [bankOverride, setBankOverride] = React.useState("");
  const [selectedFile, setSelectedFile] = React.useState<File | null>(null);
  const [preview, setPreview] = React.useState<ImportPreviewResponse | null>(null);
  const [applyToBalance, setApplyToBalance] = React.useState(false);
  const [skipExactDuplicates, setSkipExactDuplicates] = React.useState(true);
  const [ambiguousDecisions, setAmbiguousDecisions] = React.useState<Record<string, "keep" | "discard">>({});
  const [loading, setLoading] = React.useState(true);
  const [working, setWorking] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [feedback, setFeedback] = React.useState<string | null>(null);

  const load = React.useCallback(async () => {
    if (!activeWorkspace) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const [accList, histRes] = await Promise.all([
        workspaceApi.getAccounts(activeWorkspace.id),
        importApi.getHistory(activeWorkspace.id),
      ]);
      setAccounts(accList);
      setHistory(Array.isArray(histRes) ? histRes : histRes.items || []);
      if (!accountId && accList.length > 0) {
        setAccountId(accList[0].id);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load statement import data.");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace, accountId]);

  React.useEffect(() => {
    void load();
  }, [load]);

  async function handlePreviewUpload(e: React.FormEvent) {
    e.preventDefault();
    if (!activeWorkspace || !selectedFile) {
      setError("Please choose a CSV or Excel statement file.");
      return;
    }
    setWorking(true);
    setError(null);
    setFeedback(null);
    try {
      const res = await importApi.uploadPreview(
        activeWorkspace.id,
        selectedFile,
        accountId || undefined,
        bankOverride || undefined
      );
      setPreview(res);
      setApplyToBalance(Boolean(res.recommended_apply_to_balance));
      const initialAmb: Record<string, "keep" | "discard"> = {};
      for (const r of res.rows) {
        if (r.duplicate_status === "ambiguous_duplicate") {
          initialAmb[String(r.row_index)] = "keep";
        }
      }
      setAmbiguousDecisions(initialAmb);
      setFeedback(`Parsed ${res.total_rows} rows (${res.detected_bank}). Review duplicates before confirming.`);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Statement upload/validation failed.");
    } finally {
      setWorking(false);
    }
  }

  async function handleConfirmBatch() {
    if (!activeWorkspace || !preview) return;
    setWorking(true);
    setError(null);
    setFeedback(null);
    try {
      const res = await importApi.confirmBatch(activeWorkspace.id, preview.ingest_id, {
        apply_to_balance: applyToBalance,
        skip_exact_duplicates: skipExactDuplicates,
        ambiguous_decisions: ambiguousDecisions,
      });
      const inserted = Number(res.inserted_count ?? res.row_count ?? 0);
      setFeedback(`Confirmed batch: ${inserted} transactions imported cleanly.`);
      setPreview(null);
      setSelectedFile(null);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to confirm import batch.");
    } finally {
      setWorking(false);
    }
  }

  async function handleReverseBatch(ingestId: string) {
    if (!activeWorkspace) return;
    setWorking(true);
    setError(null);
    setFeedback(null);
    try {
      await importApi.reverseBatch(activeWorkspace.id, ingestId);
      setFeedback("Import batch safely reversed. You may re-upload a corrected file cleanly.");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to reverse import batch.");
    } finally {
      setWorking(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <FileSpreadsheet className="h-6 w-6 text-primary" />
            Statement Import Center
          </h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Upload bank CSV/XLSX statements with SHA-256 duplicate protection, AI categorization preview, historical balance safety, and batch rollback.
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

      <Card className="p-5 space-y-4">
        <h2 className="text-sm font-semibold flex items-center gap-1.5">
          <Upload className="h-4 w-4 text-primary" /> 1. Upload Statement for Dry-Run Preview
        </h2>
        <form onSubmit={handlePreviewUpload} className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 items-center">
          <input
            type="file"
            accept=".csv,.xlsx,.xls"
            onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
            className="text-xs file:mr-2 file:py-1.5 file:px-3 file:rounded-md file:border-0 file:bg-primary/10 file:text-primary"
          />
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
          <select
            className="h-9 rounded-md border bg-background px-3 text-xs"
            value={bankOverride}
            onChange={(e) => setBankOverride(e.target.value)}
          >
            <option value="">Auto-detect Bank Format</option>
            <option value="hdfc">HDFC</option>
            <option value="icici">ICICI</option>
            <option value="sbi">SBI</option>
            <option value="axis">Axis Bank</option>
            <option value="generic">Generic CSV/XLSX</option>
          </select>
          <Button type="submit" disabled={working || !selectedFile}>
            {working ? "Parsing..." : "Preview Statement"}
          </Button>
        </form>
      </Card>

      {preview && (
        <Card className="p-5 space-y-4 border-primary/40">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold">
                2. Preview &amp; Deduplication Review ({preview.file_name})
              </h2>
              <p className="text-xs text-muted-foreground">
                Bank detected: <strong>{preview.detected_bank}</strong> · Total rows: {preview.total_rows} · New: {preview.new_rows_count} · Exact duplicates: {preview.exact_duplicate_count} · Ambiguous: {preview.ambiguous_duplicate_count}
              </p>
            </div>
            <div className="flex gap-2">
              <Button size="sm" variant="ghost" onClick={() => setPreview(null)}>
                Discard Preview
              </Button>
              <Button size="sm" disabled={working} onClick={() => void handleConfirmBatch()}>
                <CheckCircle2 className="h-3.5 w-3.5 mr-1.5" /> Confirm Import
              </Button>
            </div>
          </div>

          <div className="p-3 rounded-lg border bg-muted/30 flex flex-col sm:flex-row gap-4 text-xs">
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={applyToBalance}
                onChange={(e) => setApplyToBalance(e.target.checked)}
              />
              Apply imported net delta to account balance
              {!preview.recommended_apply_to_balance && (
                <span className="text-amber-600 flex items-center gap-1">
                  <ShieldAlert className="h-3.5 w-3.5" /> Account already has non-zero balance (historical backfill default OFF)
                </span>
              )}
            </label>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={skipExactDuplicates}
                onChange={(e) => setSkipExactDuplicates(e.target.checked)}
              />
              Skip exact duplicates automatically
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
                    <td className="py-2 pr-3">{row.date.slice(0, 10)}</td>
                    <td className="py-2 pr-3 font-medium">{row.payee_merchant}</td>
                    <td className={`py-2 pr-3 text-right font-semibold ${row.direction === "credit" ? "text-emerald-600" : ""}`}>
                      {row.direction === "credit" ? "+" : "-"}
                      {formatINR(row.amount_minor)}
                    </td>
                    <td className="py-2 pr-3">
                      <Badge variant={row.needs_category_review ? "warning" : "secondary"}>
                        {row.suggested_category || "Uncategorized"} ({Math.round((row.confidence || 0) * 100)}%)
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
                          className="h-7 rounded border bg-background px-2 text-xs"
                          value={ambiguousDecisions[String(row.row_index)] || "keep"}
                          onChange={(e) =>
                            setAmbiguousDecisions((prev) => ({
                              ...prev,
                              [String(row.row_index)]: e.target.value as "keep" | "discard",
                            }))
                          }
                        >
                          <option value="keep">Keep (Flagged)</option>
                          <option value="discard">Discard</option>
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

      <Card className="p-5 space-y-3">
        <h2 className="text-sm font-semibold">Import History &amp; Rollback</h2>
        {loading && history.length === 0 ? (
          <Skeleton className="h-32 w-full" />
        ) : history.length === 0 ? (
          <p className="text-xs text-muted-foreground py-6 text-center">No statement imports recorded yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b text-left text-muted-foreground">
                  <th className="py-2 pr-3">File</th>
                  <th className="py-2 pr-3">Bank</th>
                  <th className="py-2 pr-3 text-right">Imported / Total</th>
                  <th className="py-2 pr-3 text-right">Duplicates</th>
                  <th className="py-2 pr-3">Balance Applied</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {history.map((h) => (
                  <tr key={h.id}>
                    <td className="py-2.5 pr-3 font-medium">{h.file_name}</td>
                    <td className="py-2.5 pr-3">{h.bank_detected}</td>
                    <td className="py-2.5 pr-3 text-right">
                      {h.row_count} / {h.total_rows}
                    </td>
                    <td className="py-2.5 pr-3 text-right">{h.duplicate_count}</td>
                    <td className="py-2.5 pr-3">{h.apply_to_balance ? "Yes" : "Historical Only"}</td>
                    <td className="py-2.5 pr-3">
                      <Badge
                        variant={
                          h.status === "reversed"
                            ? "destructive"
                            : h.status === "confirmed" || h.status === "processed"
                            ? "income"
                            : "warning"
                        }
                      >
                        {h.status}
                      </Badge>
                    </td>
                    <td className="py-2.5 text-right">
                      {h.status !== "reversed" && h.status !== "preview" && (
                        <Button size="sm" variant="ghost" disabled={working} onClick={() => void handleReverseBatch(h.id)}>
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
