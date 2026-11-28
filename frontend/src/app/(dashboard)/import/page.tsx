"use client";

import * as React from "react";
import {
  UploadCloud,
  FileSpreadsheet,
  CheckCircle2,
  AlertTriangle,
  RotateCcw,
  Sparkles,
  Link2,
  Building2,
  Clock,
  ArrowRight,
  ShieldAlert,
  FileText,
  Info,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { formatINR, formatDate } from "@/lib/utils";

interface ImportBatch {
  id: string;
  file_name: string;
  bank_detected: string;
  row_count: number;
  duplicate_count: number;
  status: "processed" | "rolled_back";
  created_at: string;
}

export default function ImportCenterPage() {
  const [selectedFile, setSelectedFile] = React.useState<File | null>(null);
  const [detectedBank, setDetectedBank] = React.useState<string>("Auto-Detect");
  const [isDryRun, setIsDryRun] = React.useState(true);
  const [dryRunResult, setDryRunResult] = React.useState<any | null>(null);
  const [isUploading, setIsUploading] = React.useState(false);

  // Account Aggregator Modal state
  const [showAAModal, setShowAAModal] = React.useState(false);
  const [aaConsentStatus, setAaConsentStatus] = React.useState<"initial" | "requesting" | "ready" | "connected">("initial");

  // Sample History
  const [importHistory, setImportHistory] = React.useState<ImportBatch[]>([
    {
      id: "ing_001",
      file_name: "sbi_statement_nov2026.csv",
      bank_detected: "SBI (State Bank of India)",
      row_count: 8,
      duplicate_count: 0,
      status: "processed",
      created_at: "2026-11-28T10:30:00Z",
    },
    {
      id: "ing_002",
      file_name: "hdfc_salary_account_q3.xlsx",
      bank_detected: "HDFC Bank",
      row_count: 14,
      duplicate_count: 2,
      status: "processed",
      created_at: "2026-11-20T14:15:00Z",
    },
  ]);

  // Handle mock file selection
  const handleFileDrop = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      const file = e.target.files[0];
      setSelectedFile(file);
      // Auto-detect based on file name or simple heuristics
      const name = file.name.toLowerCase();
      if (name.includes("sbi")) setDetectedBank("SBI (State Bank of India)");
      else if (name.includes("hdfc")) setDetectedBank("HDFC Bank");
      else if (name.includes("icici")) setDetectedBank("ICICI Bank");
      else if (name.includes("axis")) setDetectedBank("Axis Bank");
      else if (name.includes("indian")) setDetectedBank("Indian Bank");
      else setDetectedBank("Generic Column Mapping");

      // Auto run dry-run calculation
      setDryRunResult({
        total_rows: 9,
        new_rows: 8,
        duplicates: 1,
        duplicate_reason: "Same 12-digit UPI reference #432190882001 already recorded in database",
      });
    }
  };

  // Commit Import
  const handleCommitImport = () => {
    if (!selectedFile) return;
    setIsUploading(true);
    setTimeout(() => {
      const newBatch: ImportBatch = {
        id: `ing_${Date.now()}`,
        file_name: selectedFile.name,
        bank_detected: detectedBank,
        row_count: dryRunResult ? dryRunResult.new_rows : 8,
        duplicate_count: dryRunResult ? dryRunResult.duplicates : 1,
        status: "processed",
        created_at: new Date().toISOString(),
      };
      setImportHistory((prev) => [newBatch, ...prev]);
      setSelectedFile(null);
      setDryRunResult(null);
      setIsUploading(false);
      alert("Statement successfully ingested and reconciled! Raw payload archived.");
    }, 800);
  };

  // Undo Import
  const handleUndo = (id: string) => {
    if (confirm("Are you sure you want to rollback this import? All transactions from this file will be soft-deleted.")) {
      setImportHistory((prev) =>
        prev.map((batch) => (batch.id === id ? { ...batch, status: "rolled_back" } : batch))
      );
    }
  };

  // AA Connect Simulation
  const handleConnectAA = () => {
    setAaConsentStatus("requesting");
    setTimeout(() => {
      setAaConsentStatus("ready");
    }, 1200);
  };

  const handleApproveAA = () => {
    setAaConsentStatus("connected");
    setTimeout(() => {
      setShowAAModal(false);
      setImportHistory((prev) => [
        {
          id: `ing_aa_${Date.now()}`,
          file_name: "Setu Account Aggregator Sync (Live Sandbox)",
          bank_detected: "NBFC-AA Sandbox",
          row_count: 4,
          duplicate_count: 0,
          status: "processed",
          created_at: new Date().toISOString(),
        },
        ...prev,
      ]);
    }, 1000);
  };

  return (
    <div className="space-y-8 animate-in fade-in-50 duration-300">
      {/* Top Header */}
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-foreground">Import & Ingest Center</h1>
        <p className="text-xs text-muted-foreground mt-0.5">
          Ingest statements across SBI, HDFC, ICICI, Axis, Indian Bank, or simulate Account Aggregator sync.
        </p>
      </div>

      {/* Grid: Statement Upload vs Account Aggregator Sandbox */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Main Upload Dropzone */}
        <Card className="lg:col-span-2 p-6 space-y-5">
          <div className="flex items-center justify-between pb-3 border-b">
            <div>
              <h2 className="text-base font-bold text-foreground">1. Upload Bank Statement</h2>
              <p className="text-xs text-muted-foreground">Upload CSV, XLSX or PDF. Never enter your UPI PIN or netbanking password.</p>
            </div>
            <Badge variant="upi">Raw Payload Archived</Badge>
          </div>

          {/* Drag & Drop Zone */}
          <div className="border-2 border-dashed border-border rounded-xl p-8 text-center hover:border-primary transition-colors bg-secondary/20">
            <input
              type="file"
              id="statement-upload"
              accept=".csv,.xlsx,.xls"
              onChange={handleFileDrop}
              className="hidden"
            />
            <label
              htmlFor="statement-upload"
              className="cursor-pointer flex flex-col items-center justify-center space-y-3"
            >
              <div className="h-12 w-12 rounded-full bg-primary/10 text-primary flex items-center justify-center">
                <UploadCloud className="h-6 w-6" />
              </div>
              <div className="space-y-1">
                <p className="text-sm font-semibold text-foreground">
                  {selectedFile ? selectedFile.name : "Click to select or drag & drop bank statement"}
                </p>
                <p className="text-xs text-muted-foreground">
                  Supported formats: SBI, HDFC, ICICI, Axis, Indian Bank (CSV, Excel)
                </p>
              </div>
              <span className="text-xs px-3 py-1.5 rounded-lg bg-secondary text-secondary-foreground font-medium border border-border">
                Browse Files
              </span>
            </label>
          </div>

          {/* Dry Run Preview Summary if file selected */}
          {dryRunResult && (
            <div className="p-4 rounded-xl bg-secondary/50 border border-border space-y-3 animate-in fade-in-50">
              <div className="flex items-center justify-between">
                <div className="flex items-center space-x-2">
                  <Sparkles className="w-4 h-4 text-primary" />
                  <span className="text-xs font-bold uppercase tracking-wider text-foreground">
                    Auto-Detected: {detectedBank}
                  </span>
                </div>
                <Badge variant="warning">Dry-Run Preview</Badge>
              </div>

              <div className="grid grid-cols-3 gap-3 text-center pt-1">
                <div className="p-2.5 rounded-lg bg-background border">
                  <p className="text-xs text-muted-foreground">Total Rows</p>
                  <p className="text-lg font-bold tabular-nums text-foreground">{dryRunResult.total_rows}</p>
                </div>
                <div className="p-2.5 rounded-lg bg-emerald-500/10 border border-emerald-500/20">
                  <p className="text-xs text-emerald-600 dark:text-emerald-400 font-medium">New Rows</p>
                  <p className="text-lg font-bold tabular-nums text-emerald-600 dark:text-emerald-400">
                    +{dryRunResult.new_rows}
                  </p>
                </div>
                <div className="p-2.5 rounded-lg bg-amber-500/10 border border-amber-500/20">
                  <p className="text-xs text-amber-600 dark:text-amber-400 font-medium">Duplicate Skipped</p>
                  <p className="text-lg font-bold tabular-nums text-amber-600 dark:text-amber-400">
                    {dryRunResult.duplicates}
                  </p>
                </div>
              </div>

              {dryRunResult.duplicates > 0 && (
                <div className="flex items-start space-x-2 text-[11px] text-amber-600 dark:text-amber-400 bg-amber-500/5 p-2 rounded border border-amber-500/10">
                  <Info className="w-3.5 h-3.5 shrink-0 mt-0.5" />
                  <span>Deduplication: {dryRunResult.duplicate_reason}</span>
                </div>
              )}

              <div className="flex items-center justify-end space-x-2 pt-2">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => {
                    setSelectedFile(null);
                    setDryRunResult(null);
                  }}
                >
                  Discard
                </Button>
                <Button size="sm" onClick={handleCommitImport} disabled={isUploading}>
                  {isUploading ? "Ingesting & Archiving..." : "Commit & Reconcile"}
                </Button>
              </div>
            </div>
          )}
        </Card>

        {/* Account Aggregator Sandbox Card */}
        <Card className="p-6 flex flex-col justify-between space-y-4">
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-mono font-semibold text-primary uppercase">
                RBI Framework
              </span>
              <Badge variant="secondary">Coming soon / Sandbox</Badge>
            </div>
            <h2 className="text-base font-bold text-foreground">Account Aggregator (AA)</h2>
            <p className="text-xs text-muted-foreground leading-relaxed">
              Connect via RBI-licensed Account Aggregators (Setu / OneMoney / Anumati) to pull verified financial information without scraping or manual uploads.
            </p>
          </div>

          <div className="p-3 rounded-xl bg-secondary/40 border border-border/80 space-y-2 text-xs">
            <div className="flex items-center space-x-2 text-foreground font-semibold">
              <Building2 className="w-4 h-4 text-indigo-500" />
              <span>Simulated Sandbox Environment</span>
            </div>
            <p className="text-[11px] text-muted-foreground">
              Try the 1-click test flow with mock HDFC, SBI and ICICI banking consent handles.
            </p>
          </div>

          <Button
            variant="outline"
            onClick={() => setShowAAModal(true)}
            className="w-full text-xs font-semibold"
          >
            Launch AA Sandbox Demo <ArrowRight className="w-3.5 h-3.5 ml-1.5" />
          </Button>
        </Card>
      </div>

      {/* Import History Table */}
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-bold text-foreground">Import History & Audit Log</h2>
          <span className="text-xs text-muted-foreground">Every statement can be safely undone</span>
        </div>

        <Card className="overflow-hidden border shadow-sm">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm border-collapse">
              <thead>
                <tr className="border-b bg-muted/40 text-[11px] font-semibold text-muted-foreground uppercase tracking-wider">
                  <th className="py-3 px-4">Date Uploaded</th>
                  <th className="py-3 px-4">Statement / Batch</th>
                  <th className="py-3 px-4">Detected Format</th>
                  <th className="py-3 px-4 text-center">New / Duplicates</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4 text-center">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/60">
                {importHistory.map((batch) => (
                  <tr key={batch.id} className="hover:bg-muted/30 transition-colors">
                    <td className="py-3 px-4 text-xs font-medium text-muted-foreground whitespace-nowrap">
                      {formatDate(batch.created_at)}
                    </td>
                    <td className="py-3 px-4 font-semibold text-foreground text-sm">
                      <div className="flex items-center space-x-2">
                        <FileSpreadsheet className="w-4 h-4 text-indigo-500" />
                        <span>{batch.file_name}</span>
                      </div>
                    </td>
                    <td className="py-3 px-4 text-xs text-muted-foreground font-mono">
                      {batch.bank_detected}
                    </td>
                    <td className="py-3 px-4 text-center tabular-nums text-xs font-semibold">
                      <span className="text-emerald-600 dark:text-emerald-400">+{batch.row_count}</span>
                      {batch.duplicate_count > 0 && (
                        <span className="text-muted-foreground text-[10px] ml-1">
                          ({batch.duplicate_count} skipped)
                        </span>
                      )}
                    </td>
                    <td className="py-3 px-4">
                      {batch.status === "processed" ? (
                        <Badge variant="income" className="text-[10px] px-1.5 py-0">
                          <CheckCircle2 className="w-3 h-3 mr-1" /> Reconciled
                        </Badge>
                      ) : (
                        <Badge variant="neutral" className="text-[10px] px-1.5 py-0">
                          <RotateCcw className="w-3 h-3 mr-1" /> Rolled Back
                        </Badge>
                      )}
                    </td>
                    <td className="py-3 px-4 text-center">
                      {batch.status === "processed" && (
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => handleUndo(batch.id)}
                          className="h-7 text-xs text-rose-600 hover:text-rose-700 hover:bg-rose-50 dark:hover:bg-rose-950/20"
                        >
                          <RotateCcw className="w-3 h-3 mr-1" /> Undo Batch
                        </Button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      </div>

      {/* Account Aggregator Sandbox Modal */}
      {showAAModal && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4">
          <Card className="w-full max-w-md p-6 space-y-4 bg-background shadow-fintech-elevated">
            <div className="flex items-center justify-between pb-2 border-b">
              <div>
                <h3 className="text-base font-bold text-foreground">Account Aggregator Sandbox</h3>
                <p className="text-[11px] text-muted-foreground font-mono">Setu / OneMoney FIU Mock</p>
              </div>
              <Badge variant="secondary">Sandbox Mode</Badge>
            </div>

            {aaConsentStatus === "initial" && (
              <div className="space-y-4 text-xs">
                <p className="text-muted-foreground leading-relaxed">
                  In production, your phone number receives an OTP consent request from your chosen Account Aggregator. For this sandbox preview, click below to generate a mock consent token.
                </p>
                <div className="p-3 bg-secondary rounded-lg font-mono text-[11px]">
                  Phone: +91-98******10 &bull; Frequency: Periodic
                </div>
                <div className="flex justify-end space-x-2 pt-2">
                  <Button variant="outline" size="sm" onClick={() => setShowAAModal(false)}>
                    Cancel
                  </Button>
                  <Button size="sm" onClick={handleConnectAA}>
                    Request Mock Consent
                  </Button>
                </div>
              </div>
            )}

            {aaConsentStatus === "requesting" && (
              <div className="py-8 text-center space-y-3">
                <div className="h-8 w-8 rounded-full border-2 border-primary border-t-transparent animate-spin mx-auto" />
                <p className="text-xs text-muted-foreground font-medium">Negotiating consent handle with AA provider...</p>
              </div>
            )}

            {aaConsentStatus === "ready" && (
              <div className="space-y-4 text-xs">
                <div className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-600 dark:text-emerald-400">
                  <p className="font-semibold">Consent Token Generated!</p>
                  <p className="text-[11px] mt-0.5 font-mono">Handle: aa_consent_sbx_89f023a1</p>
                </div>
                <p className="text-muted-foreground">
                  Ready to pull 4 simulated UPI & salary transactions from HDFC and ICICI accounts.
                </p>
                <div className="flex justify-end space-x-2 pt-2">
                  <Button size="sm" onClick={handleApproveAA}>
                    Fetch & Reconcile Feed
                  </Button>
                </div>
              </div>
            )}

            {aaConsentStatus === "connected" && (
              <div className="py-6 text-center space-y-2">
                <CheckCircle2 className="w-10 h-10 text-emerald-500 mx-auto" />
                <p className="text-sm font-bold text-foreground">Sandbox Feed Synced!</p>
                <p className="text-xs text-muted-foreground">4 transactions imported into your Ledger.</p>
              </div>
            )}
          </Card>
        </div>
      )}
    </div>
  );
}
