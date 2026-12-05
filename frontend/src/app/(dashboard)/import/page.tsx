"use client";

import * as React from "react";
import { FileSpreadsheet, RefreshCw, RotateCcw } from "lucide-react";
import { useAuth } from "@/components/providers/auth-provider";
import { StatementUploader } from "@/components/import/statement-uploader";
import { ReceiptUploadPanel } from "@/components/intelligence/receipt-upload-panel";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  ApiError,
  importApi,
  workspaceApi,
  type ImportHistoryItem,
  type WorkspaceAccount,
} from "@/lib/api";

export default function ImportPage() {
  const { activeWorkspace } = useAuth();
  const [accounts, setAccounts] = React.useState<WorkspaceAccount[]>([]);
  const [history, setHistory] = React.useState<ImportHistoryItem[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [reversingId, setReversingId] = React.useState<string | null>(null);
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
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load statement import data.");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace]);

  React.useEffect(() => {
    void load();
  }, [load]);

  async function handleReverseBatch(ingestId: string) {
    if (!activeWorkspace) return;
    setReversingId(ingestId);
    setError(null);
    setFeedback(null);
    try {
      await importApi.reverseBatch(activeWorkspace.id, ingestId);
      setFeedback("Import batch safely reversed. You may re-upload a corrected file cleanly.");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to reverse import batch.");
    } finally {
      setReversingId(null);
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

      {activeWorkspace && (
        <StatementUploader
          workspaceId={activeWorkspace.id}
          accounts={accounts}
          onImported={() => {
            void load();
          }}
        />
      )}

      <Card className="p-5 space-y-3">
        <h2 className="text-sm font-semibold">Import &amp; Sync History</h2>
        {loading && history.length === 0 ? (
          <Skeleton className="h-32 w-full" />
        ) : history.length === 0 ? (
          <p className="text-xs text-muted-foreground py-6 text-center">No statement imports or AA syncs recorded yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b text-left text-muted-foreground">
                  <th className="py-2 pr-3">File / Source</th>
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
                      {h.status !== "reversed" && h.status !== "preview" && h.file_type !== "aa_sandbox" && (
                        <Button
                          size="sm"
                          variant="ghost"
                          disabled={reversingId === h.id}
                          onClick={() => void handleReverseBatch(h.id)}
                        >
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

      {activeWorkspace && <ReceiptUploadPanel workspaceId={activeWorkspace.id} />}
    </div>
  );
}
