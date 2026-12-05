"use client";

import * as React from "react";
import { FileImage, Receipt, Trash2, CheckCircle2 } from "lucide-react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { ApiError, receiptsApi, type ReceiptRecord } from "@/lib/api";
import { formatINR } from "@/lib/utils";

export function ReceiptUploadPanel({ workspaceId }: { workspaceId: string }) {
  const [receipts, setReceipts] = React.useState<ReceiptRecord[]>([]);
  const [file, setFile] = React.useState<File | null>(null);
  const [aiConsent, setAiConsent] = React.useState(false);
  const [noteHint, setNoteHint] = React.useState("");
  const [uploading, setUploading] = React.useState(false);

  const load = React.useCallback(async () => {
    try {
      const res = await receiptsApi.list(workspaceId);
      setReceipts(res.receipts || []);
    } catch {
      // ignore initial load error
    }
  }, [workspaceId]);

  React.useEffect(() => {
    void load();
  }, [load]);

  const handleUpload = async () => {
    if (!file) {
      toast.error("Please choose a JPEG, PNG, WebP, or PDF receipt.");
      return;
    }
    setUploading(true);
    try {
      const created = await receiptsApi.upload(workspaceId, file, aiConsent, noteHint || undefined);
      toast.success(`Analyzed receipt from ${created.merchant_name || created.file_name}`);
      setFile(null);
      setNoteHint("");
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Receipt upload failed.");
    } finally {
      setUploading(false);
    }
  };

  const handleDelete = async (id: string) => {
    try {
      await receiptsApi.remove(workspaceId, id);
      toast.success("Receipt deleted.");
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Could not delete receipt.");
    }
  };

  return (
    <Card className="p-6 space-y-4">
      <div className="flex items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <Receipt className="h-5 w-5 text-primary" />
            <h2 className="text-lg font-semibold">Receipt Intelligence & Line-Item Splitting</h2>
          </div>
          <p className="text-sm text-muted-foreground mt-1">
            Upload JPEG, PNG, WebP, or PDF receipts to extract line items and split transactions without double-counting.
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-3 items-end">
        <div className="space-y-1.5">
          <label className="text-xs font-medium text-muted-foreground">Receipt File</label>
          <Input
            type="file"
            accept="image/jpeg,image/png,image/webp,application/pdf"
            onChange={(e) => setFile(e.target.files?.[0] || null)}
          />
        </div>
        <div className="space-y-1.5">
          <label className="text-xs font-medium text-muted-foreground">Optional Text / Item Hint</label>
          <Input
            value={noteHint}
            onChange={(e) => setNoteHint(e.target.value)}
            placeholder="e.g. Milk Rs. 200, Medicine Rs. 400"
          />
        </div>
        <div className="flex items-center justify-between gap-3">
          <label className="flex items-center gap-2 text-xs text-muted-foreground cursor-pointer">
            <input
              type="checkbox"
              checked={aiConsent}
              onChange={(e) => setAiConsent(e.target.checked)}
              className="rounded border-input"
            />
            Allow Gemini Vision extraction
          </label>
          <Button onClick={handleUpload} disabled={uploading || !file}>
            {uploading ? "Analyzing..." : "Upload Receipt"}
          </Button>
        </div>
      </div>

      {receipts.length > 0 && (
        <div className="space-y-2 pt-2 border-t">
          {receipts.slice(0, 5).map((r) => (
            <div key={r.id} className="flex items-center justify-between gap-3 rounded-lg border p-3 text-sm">
              <div className="flex items-center gap-3 min-w-0">
                <FileImage className="h-4 w-4 text-muted-foreground shrink-0" />
                <div className="min-w-0">
                  <p className="font-medium truncate">{r.merchant_name || r.file_name}</p>
                  <p className="text-xs text-muted-foreground">
                    {r.items?.length || 0} item(s) • Total {formatINR(r.total_minor)} • {r.extraction_provider || "parsed"}
                  </p>
                </div>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <Badge variant={r.status === "confirmed" ? "default" : "outline"} className="gap-1">
                  {r.status === "confirmed" && <CheckCircle2 className="h-3 w-3" />}
                  {r.status}
                </Badge>
                <Button variant="ghost" size="icon" onClick={() => handleDelete(r.id)} aria-label="Delete receipt">
                  <Trash2 className="h-4 w-4 text-muted-foreground" />
                </Button>
              </div>
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}
