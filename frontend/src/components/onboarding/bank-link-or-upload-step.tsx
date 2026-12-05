"use client";

import * as React from "react";
import {
  ArrowLeft,
  ArrowRight,
  Building2,
  CheckCircle2,
  FileSpreadsheet,
  KeyRound,
  Link2,
  Loader2,
  RefreshCw,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { toast } from "sonner";
import { StatementUploader } from "@/components/import/statement-uploader";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  aaApi,
  ApiError,
  workspaceApi,
  type BankConsentRecord,
  type DiscoveredBankAccount,
  type WorkspaceAccount,
  type WorkspaceSummary,
} from "@/lib/api";
import { formatINR } from "@/lib/utils";
import { cn } from "@/lib/utils";

export function BankLinkOrUploadStep({
  workspace,
  bankName,
  accountType,
  ifscPrefix,
  defaultHolderName,
  onBack,
  onCompleted,
}: {
  workspace: WorkspaceSummary;
  bankName: string;
  accountType: string;
  ifscPrefix?: string;
  defaultHolderName?: string;
  onBack: () => void;
  onCompleted: () => void;
}) {
  const [mode, setMode] = React.useState<"aa" | "upload">("aa");
  const [accounts, setAccounts] = React.useState<WorkspaceAccount[]>([]);
  const [discovered, setDiscovered] = React.useState<DiscoveredBankAccount[]>([]);
  const [selectedRef, setSelectedRef] = React.useState<string>("");
  const [holderName, setHolderName] = React.useState(defaultHolderName || "");
  const [nickname, setNickname] = React.useState("");
  const [ifscCode, setIfscCode] = React.useState(ifscPrefix ? `${ifscPrefix}0000412` : "");
  const [manualDigits, setManualDigits] = React.useState("");

  const [consent, setConsent] = React.useState<BankConsentRecord | null>(null);
  const [discovering, setDiscovering] = React.useState(false);
  const [working, setWorking] = React.useState(false);
  const [syncDone, setSyncDone] = React.useState(false);
  const [uploadDone, setUploadDone] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const isMinorRole = workspace.role === "minor_member";

  const loadWorkspaceAccounts = React.useCallback(async () => {
    try {
      const list = await workspaceApi.getAccounts(workspace.id);
      setAccounts(list);
    } catch {
      // Ignore transient read error
    }
  }, [workspace.id]);

  const runDiscovery = React.useCallback(async () => {
    setDiscovering(true);
    setError(null);
    try {
      const res = await aaApi.discover(workspace.id, {
        bank_name: bankName,
        account_type: accountType,
      });
      setDiscovered(res.accounts || []);
      if (res.accounts?.[0]) {
        setSelectedRef(res.accounts[0].account_ref);
        if (!ifscCode && res.accounts[0].ifsc_code) {
          setIfscCode(res.accounts[0].ifsc_code);
        }
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Could not discover eligible accounts.");
    } finally {
      setDiscovering(false);
    }
  }, [workspace.id, bankName, accountType, ifscCode]);

  React.useEffect(() => {
    void loadWorkspaceAccounts();
    void runDiscovery();
  }, [loadWorkspaceAccounts, runDiscovery]);

  const chosenDiscovered = discovered.find((d) => d.account_ref === selectedRef) || discovered[0] || null;

  const handleInitiateConsent = async () => {
    setWorking(true);
    setError(null);
    try {
      const res = await aaApi.initiateConsent(workspace.id, {
        bank_name: bankName,
        account_type: chosenDiscovered?.account_type || accountType,
        selected_account_ref: chosenDiscovered?.account_ref,
        selected_account_mask: chosenDiscovered?.masked_number || (manualDigits ? `XX${manualDigits.slice(-4)}` : undefined),
        account_holder_name: holderName.trim() || undefined,
        ifsc_code: ifscCode.trim() || chosenDiscovered?.ifsc_code,
        nickname: nickname.trim() || undefined,
      });
      setConsent(res);
      toast.info("Read-only consent request initiated. Review and approve in sandbox consent step.");
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to initiate consent session.");
    } finally {
      setWorking(false);
    }
  };

  const handleConsentDecision = async (decision: "approved" | "rejected" | "expired" | "failed") => {
    if (!consent) return;
    setWorking(true);
    setError(null);
    try {
      const updated = await aaApi.decideConsent(workspace.id, consent.id, {
        decision,
        selected_account_ref: chosenDiscovered?.account_ref,
        selected_account_mask: chosenDiscovered?.masked_number,
        reason:
          decision === "rejected"
            ? "User declined consent in sandbox."
            : decision === "failed"
            ? "Simulated provider authorization timeout."
            : undefined,
      });
      setConsent(updated);
      if (decision === "approved") {
        toast.success("Consent approved! Synchronizing statement transactions...");
        const syncRes = await aaApi.syncConsent(workspace.id, updated.id);
        setConsent(syncRes.consent);
        setSyncDone(true);
        await loadWorkspaceAccounts();
        toast.success(syncRes.message);
      } else {
        toast.warning(`Consent status updated: ${decision}`);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Consent update or sync failed.");
    } finally {
      setWorking(false);
    }
  };

  const handleRegisterManualAccountForUpload = async () => {
    if (isMinorRole) {
      toast.info("Using your Minor Workspace account for statement import.");
      return;
    }
    setWorking(true);
    setError(null);
    try {
      const last4 = manualDigits.replace(/\D/g, "").slice(-4) || chosenDiscovered?.masked_number?.slice(-4) || "1001";
      await workspaceApi.createAccount(workspace.id, {
        account_name: nickname.trim() || `${bankName} (${accountType.replace("_", " ").toUpperCase()})`,
        bank_name: bankName,
        account_number_mask: `XX${last4}`,
        account_type: accountType,
        initial_balance_minor: 0,
        nickname: nickname.trim() || undefined,
        account_holder_name: holderName.trim() || undefined,
        ifsc_code: ifscCode.trim() || undefined,
        connection_source: "statement_upload",
      });
      toast.success("Bank account shell created. Now upload your statement below.");
      await loadWorkspaceAccounts();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to save bank account.");
    } finally {
      setWorking(false);
    }
  };

  return (
    <div className="space-y-5">
      <Card className="p-6 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-lg font-bold tracking-tight">Link Bank Account or Upload Statement</h2>
            <p className="text-xs text-muted-foreground">
              Selected: <strong>{bankName}</strong> · Type:{" "}
              <strong>{accountType.replace("_", " ").toUpperCase()}</strong>
            </p>
          </div>
          <Badge variant="outline" className="gap-1 text-[10px]">
            <ShieldCheck className="h-3 w-3 text-emerald-500" /> Zero Passwords or PINs Collected
          </Badge>
        </div>

        {/* Strict security boundary disclosure */}
        <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/5 px-3.5 py-2.5 text-xs text-muted-foreground flex items-start gap-2">
          <KeyRound className="h-4 w-4 text-emerald-500 shrink-0 mt-0.5" />
          <span>
            FinSight prefers read-only Account Aggregator discovery or user-uploaded statements. Never enter internet banking passwords, ATM PINs, UPI PINs, or debit card CVVs.
          </span>
        </div>

        {/* Account details inputs (optional/minimal) */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
          <div className="space-y-1">
            <label htmlFor="acc-holder" className="font-semibold">Account Holder Name</label>
            <Input
              id="acc-holder"
              value={holderName}
              onChange={(e) => setHolderName(e.target.value)}
              placeholder="Account holder name"
              className="h-9 rounded-xl text-xs"
            />
          </div>
          <div className="space-y-1">
            <label htmlFor="acc-nickname" className="font-semibold">Account Nickname (Optional)</label>
            <Input
              id="acc-nickname"
              value={nickname}
              onChange={(e) => setNickname(e.target.value)}
              placeholder="e.g. Salary HDFC / Business Current"
              className="h-9 rounded-xl text-xs"
            />
          </div>
          <div className="space-y-1">
            <label htmlFor="acc-ifsc" className="font-semibold">IFSC Code (Optional)</label>
            <Input
              id="acc-ifsc"
              value={ifscCode}
              onChange={(e) => setIfscCode(e.target.value.toUpperCase())}
              placeholder="e.g. HDFC0000412"
              className="h-9 rounded-xl font-mono text-xs"
            />
          </div>
        </div>

        {/* Two clear mode selector buttons */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <button
            type="button"
            onClick={() => setMode("aa")}
            className={cn(
              "rounded-xl border p-4 text-left transition-all flex items-start gap-3",
              mode === "aa" ? "border-primary bg-primary/5 ring-2 ring-primary/30" : "border-border hover:bg-secondary/40"
            )}
          >
            <Link2 className="h-5 w-5 text-primary shrink-0 mt-0.5" />
            <div>
              <div className="flex items-center gap-2">
                <p className="text-sm font-semibold">1. Connect Bank Account</p>
                <Badge variant="secondary" className="text-[10px]">AA Sandbox</Badge>
              </div>
              <p className="text-xs text-muted-foreground mt-0.5">
                Discover accounts, approve read-only consent, and import deterministic sample transactions.
              </p>
            </div>
          </button>

          <button
            type="button"
            onClick={() => setMode("upload")}
            className={cn(
              "rounded-xl border p-4 text-left transition-all flex items-start gap-3",
              mode === "upload" ? "border-primary bg-primary/5 ring-2 ring-primary/30" : "border-border hover:bg-secondary/40"
            )}
          >
            <FileSpreadsheet className="h-5 w-5 text-primary shrink-0 mt-0.5" />
            <div>
              <p className="text-sm font-semibold">2. Upload Bank Statement</p>
              <p className="text-xs text-muted-foreground mt-0.5">
                Drag and drop CSV or Excel statements with automatic bank detection &amp; deduplication.
              </p>
            </div>
          </button>
        </div>

        {error && (
          <div role="alert" className="rounded-xl border border-destructive/40 bg-destructive/10 px-3.5 py-2.5 text-xs text-destructive">
            {error}
          </div>
        )}

        {mode === "aa" ? (
          <div className="space-y-4 rounded-2xl border border-border/80 bg-secondary/20 p-4 sm:p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-sm font-semibold flex items-center gap-1.5">
                  <Building2 className="h-4 w-4 text-primary" />
                  Provider Account Discovery (Simulated Sandbox)
                </h3>
                <p className="text-xs text-muted-foreground">
                  Simulated read-only Account Aggregator feed — clearly labeled for sandbox demonstration, never modifying real banks.
                </p>
              </div>
              <Button variant="outline" size="xs" onClick={() => void runDiscovery()} disabled={discovering}>
                <RefreshCw className={`h-3 w-3 mr-1 ${discovering ? "animate-spin" : ""}`} /> Re-discover
              </Button>
            </div>

            {discovering ? (
              <div className="text-xs text-muted-foreground flex items-center gap-2 py-3">
                <Loader2 className="h-4 w-4 animate-spin" /> Discovering eligible masked accounts...
              </div>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {discovered.map((acc) => {
                  const active = selectedRef === acc.account_ref;
                  return (
                    <button
                      key={acc.account_ref}
                      type="button"
                      onClick={() => setSelectedRef(acc.account_ref)}
                      className={cn(
                        "rounded-xl border p-3.5 text-left transition-all bg-card",
                        active ? "border-primary ring-2 ring-primary/30" : "border-border hover:border-primary/40"
                      )}
                    >
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-semibold">{acc.bank_name}</span>
                        <Badge variant="outline" className="text-[10px]">{acc.masked_number}</Badge>
                      </div>
                      <p className="text-[11px] text-muted-foreground mt-1">
                        Type: {acc.account_type.replace("_", " ").toUpperCase()} · IFSC: {acc.ifsc_code}
                      </p>
                      <p className="text-[10px] text-amber-500 mt-1">{acc.provider_label}</p>
                    </button>
                  );
                })}
              </div>
            )}

            {!consent ? (
              <Button type="button" onClick={() => void handleInitiateConsent()} disabled={working || discovering} className="gap-1.5 rounded-xl">
                {working && <Loader2 className="h-4 w-4 animate-spin" />}
                Initiate Read-Only AA Consent
              </Button>
            ) : (
              <div className="rounded-xl border border-primary/40 bg-card p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="text-xs font-semibold">
                      Consent Handle: <span className="font-mono">{consent.consent_handle}</span>
                    </p>
                    <p className="text-[11px] text-muted-foreground">
                      Provider: {consent.provider_name} · Account: {consent.selected_account_mask}
                    </p>
                  </div>
                  <Badge
                    variant={
                      consent.status === "approved"
                        ? "income"
                        : consent.status === "pending"
                        ? "warning"
                        : "destructive"
                    }
                  >
                    {consent.status.toUpperCase()}
                  </Badge>
                </div>

                {consent.status === "pending" && (
                  <div className="space-y-2.5">
                    <p className="text-xs text-muted-foreground">
                      Sandbox Consent Redirect Review: Authorize FinSight to read masked transactions for this simulated account.
                    </p>
                    <div className="flex flex-wrap gap-2">
                      <Button size="sm" disabled={working} onClick={() => void handleConsentDecision("approved")} className="gap-1.5">
                        {working ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <CheckCircle2 className="h-3.5 w-3.5" />}
                        Approve Consent &amp; Sync
                      </Button>
                      <Button size="sm" variant="outline" disabled={working} onClick={() => void handleConsentDecision("rejected")} className="gap-1.5">
                        <XCircle className="h-3.5 w-3.5" /> Reject Consent
                      </Button>
                    </div>
                  </div>
                )}

                {consent.status === "approved" && syncDone && (
                  <div className="text-xs text-emerald-600 dark:text-emerald-400 flex items-center gap-1.5 font-medium">
                    <CheckCircle2 className="h-4 w-4" />
                    Transactions synchronized, categorized, and ledger-reconciled cleanly!
                  </div>
                )}

                {(consent.status === "rejected" || consent.status === "expired" || consent.status === "failed") && (
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-destructive">
                    <span>{consent.error_reason || `Consent ended in '${consent.status}' state.`}</span>
                    <Button size="xs" variant="outline" onClick={() => setConsent(null)}>
                      Try New Consent
                    </Button>
                  </div>
                )}
              </div>
            )}
          </div>
        ) : (
          <div className="space-y-4">
            {accounts.length === 0 && !isMinorRole && (
              <div className="rounded-xl border border-border bg-secondary/20 p-4 flex flex-wrap items-center justify-between gap-3 text-xs">
                <div className="space-y-1 flex-1 min-w-[200px]">
                  <p className="font-semibold">Create Masked Bank Account Shell (Optional)</p>
                  <p className="text-muted-foreground">
                    Enter last 4 digits so imported transactions attach to {bankName}. Never enter full banking PINs.
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <Input
                    value={manualDigits}
                    onChange={(e) => setManualDigits(e.target.value.replace(/\D/g, "").slice(0, 4))}
                    placeholder="Last 4 digits"
                    maxLength={4}
                    className="h-9 w-28 font-mono text-xs"
                  />
                  <Button size="sm" variant="outline" disabled={working} onClick={() => void handleRegisterManualAccountForUpload()}>
                    Save Account
                  </Button>
                </div>
              </div>
            )}

            <StatementUploader
              workspaceId={workspace.id}
              accounts={accounts}
              defaultBankHint={bankName.toLowerCase().includes("hdfc") ? "hdfc" : bankName.toLowerCase().includes("icici") ? "icici" : bankName.toLowerCase().includes("state bank") ? "sbi" : ""}
              onImported={() => {
                setUploadDone(true);
                void loadWorkspaceAccounts();
              }}
            />
          </div>
        )}

        {accounts.length > 0 && (
          <div className="rounded-xl border border-border/80 bg-muted/20 p-3.5 space-y-2">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
              Connected Accounts in {workspace.name}
            </p>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              {accounts.map((acc) => (
                <div key={acc.id} className="rounded-lg border bg-card px-3 py-2 flex items-center justify-between text-xs">
                  <div>
                    <p className="font-semibold">{acc.account_name}</p>
                    <p className="text-[11px] text-muted-foreground">
                      {acc.bank_name} · {acc.account_number_mask}
                    </p>
                  </div>
                  <span className="font-mono font-semibold">{formatINR(acc.posted_balance_minor)}</span>
                </div>
              ))}
            </div>
          </div>
        )}

        <div className="flex items-center justify-between pt-2">
          <Button type="button" variant="outline" onClick={onBack} className="gap-1.5 rounded-xl">
            <ArrowLeft className="h-4 w-4" /> Back
          </Button>
          <Button
            type="button"
            onClick={onCompleted}
            disabled={!syncDone && !uploadDone && accounts.length === 0}
            className="gap-1.5 rounded-xl"
          >
            {syncDone || uploadDone ? "Analyze Transactions & Insights" : "Continue to Analysis"}
            <ArrowRight className="h-4 w-4" />
          </Button>
        </div>
      </Card>
    </div>
  );
}
