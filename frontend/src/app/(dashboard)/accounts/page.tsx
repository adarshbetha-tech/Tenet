"use client";

import * as React from "react";
import Link from "next/link";
import { FileSpreadsheet, Link2, Plus, RefreshCw, ShieldOff, Unlink, Wallet } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/ui/empty-state";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useAuth } from "@/components/providers/auth-provider";
import { aaApi, ApiError, workspaceApi, type BankConsentRecord, type WorkspaceAccount } from "@/lib/api";
import { formatDate, formatINR } from "@/lib/utils";

export default function AccountsPage() {
  const { activeWorkspace } = useAuth();
  const [accounts, setAccounts] = React.useState<WorkspaceAccount[]>([]);
  const [consents, setConsents] = React.useState<BankConsentRecord[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [dialogOpen, setDialogOpen] = React.useState(false);
  const [accName, setAccName] = React.useState("");
  const [bankName, setBankName] = React.useState("");
  const [mask, setMask] = React.useState("");
  const [accType, setAccType] = React.useState("savings");
  const [creating, setCreating] = React.useState(false);
  const [busyId, setBusyId] = React.useState<string | null>(null);

  const canCreate =
    activeWorkspace &&
    ["owner", "parent_guardian", "business_manager"].includes(activeWorkspace.role);

  const loadAccounts = React.useCallback(async () => {
    if (!activeWorkspace) return;
    setLoading(true);
    setError(null);
    try {
      const [data, consentList] = await Promise.all([
        workspaceApi.getAccounts(activeWorkspace.id),
        aaApi.listConsents(activeWorkspace.id).catch(() => []),
      ]);
      setAccounts(data);
      setConsents(Array.isArray(consentList) ? consentList : []);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load accounts");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace]);

  React.useEffect(() => {
    void loadAccounts();
  }, [loadAccounts]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeWorkspace) return;
    setCreating(true);
    try {
      await workspaceApi.createAccount(activeWorkspace.id, {
        account_name: accName.trim(),
        bank_name: bankName.trim(),
        account_number_mask: mask.trim(),
        account_type: accType,
        connection_source: "manual",
      });
      toast.success("Masked bank account added.");
      setDialogOpen(false);
      setAccName("");
      setBankName("");
      setMask("");
      await loadAccounts();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Could not add account");
    } finally {
      setCreating(false);
    }
  };

  const handleSyncConsent = async (consentId: string) => {
    if (!activeWorkspace) return;
    setBusyId(consentId);
    try {
      const res = await aaApi.syncConsent(activeWorkspace.id, consentId);
      toast.success(res.message);
      await loadAccounts();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Sync failed");
    } finally {
      setBusyId(null);
    }
  };

  const handleRevokeConsent = async (consentId: string) => {
    if (!activeWorkspace) return;
    setBusyId(consentId);
    try {
      await aaApi.revokeConsent(activeWorkspace.id, consentId);
      toast.success("Account Aggregator consent revoked.");
      await loadAccounts();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to revoke consent");
    } finally {
      setBusyId(null);
    }
  };

  const handleDisconnectAccount = async (accountId: string) => {
    if (!activeWorkspace) return;
    setBusyId(accountId);
    try {
      await workspaceApi.disconnectAccount(activeWorkspace.id, accountId);
      toast.success("Bank connection disconnected while preserving ledger history.");
      await loadAccounts();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to disconnect account");
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Connected Bank &amp; Workspace Accounts</h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Masked INR accounts scoped inside <strong>{activeWorkspace?.name}</strong> (integer paise precision).
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <Link href={activeWorkspace ? `/onboarding?wsId=${encodeURIComponent(activeWorkspace.id)}&step=4` : "/onboarding"}>
            <Button variant="outline" size="sm" className="gap-1.5">
              <Link2 className="h-3.5 w-3.5" /> Guided Bank Connect
            </Button>
          </Link>
          <Link href="/import">
            <Button variant="outline" size="sm" className="gap-1.5">
              <FileSpreadsheet className="h-3.5 w-3.5" /> Upload Statement
            </Button>
          </Link>
          {canCreate && (
            <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
              <DialogTrigger
                render={
                  <Button size="sm" className="gap-1.5">
                    <Plus className="h-4 w-4" />
                    Add Account
                  </Button>
                }
              />
              <DialogContent>
                <DialogHeader>
                  <DialogTitle>Add Masked Bank Account</DialogTitle>
                  <DialogDescription>
                    Creates a synthetic or statement-backed account in {activeWorkspace?.name}. Never enter PINs or passwords.
                  </DialogDescription>
                </DialogHeader>
                <form onSubmit={handleCreate} className="space-y-4">
                  <div className="space-y-1.5 text-xs">
                    <label className="font-semibold">Account Label</label>
                    <Input
                      value={accName}
                      onChange={(e) => setAccName(e.target.value)}
                      placeholder="e.g. HDFC Primary Savings"
                      required
                    />
                  </div>
                  <div className="space-y-1.5 text-xs">
                    <label className="font-semibold">Bank Name</label>
                    <Input
                      value={bankName}
                      onChange={(e) => setBankName(e.target.value)}
                      placeholder="e.g. HDFC Bank, State Bank of India"
                      required
                    />
                  </div>
                  <div className="grid grid-cols-2 gap-3 text-xs">
                    <div className="space-y-1.5">
                      <label className="font-semibold">Last 4 Digits / Mask</label>
                      <Input
                        value={mask}
                        onChange={(e) => setMask(e.target.value)}
                        placeholder="e.g. XX4821"
                        required
                      />
                    </div>
                    <div className="space-y-1.5">
                      <label className="font-semibold">Account Type</label>
                      <select
                        value={accType}
                        onChange={(e) => setAccType(e.target.value)}
                        className="w-full h-9 rounded-md border bg-background px-2.5 text-xs"
                      >
                        <option value="savings">Savings</option>
                        <option value="salary">Salary</option>
                        <option value="current">Current</option>
                        <option value="business_savings">Business Savings</option>
                        <option value="minor_savings">Minor Savings</option>
                        <option value="other">Other</option>
                      </select>
                    </div>
                  </div>
                  <DialogFooter>
                    <DialogClose render={<Button type="button" variant="outline">Cancel</Button>} />
                    <Button type="submit" disabled={creating}>
                      {creating ? "Saving..." : "Create"}
                    </Button>
                  </DialogFooter>
                </form>
              </DialogContent>
            </Dialog>
          )}
        </div>
      </div>

      {error && (
        <Card className="p-4 border-destructive/40 bg-destructive/10 text-destructive flex items-center justify-between text-xs">
          <span>{error}</span>
          <Button variant="outline" size="xs" onClick={() => void loadAccounts()} className="gap-1">
            <RefreshCw className="h-3 w-3" /> Retry
          </Button>
        </Card>
      )}

      {loading ? (
        <Skeleton className="h-48 w-full rounded-xl" />
      ) : accounts.length === 0 ? (
        <EmptyState
          icon={Wallet}
          title="No accounts in this workspace"
          description="Connect a bank via Account Aggregator sandbox or upload a statement to get started."
        />
      ) : (
        <Card className="p-4">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Account</TableHead>
                <TableHead>Institution</TableHead>
                <TableHead>Mask</TableHead>
                <TableHead>Type / Source</TableHead>
                <TableHead>Status</TableHead>
                <TableHead className="text-right">Available</TableHead>
                <TableHead className="text-right">Posted</TableHead>
                <TableHead className="text-right">Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {accounts.map((acc) => (
                <TableRow key={acc.id}>
                  <TableCell className="font-medium">
                    <div>
                      <span>{acc.nickname || acc.account_name}</span>
                      {acc.is_simulated && <Badge variant="secondary" className="ml-1.5 text-[10px]">Simulated</Badge>}
                    </div>
                    {acc.last_synced_at && (
                      <p className="text-[10px] text-muted-foreground">
                        Last synced: {formatDate(acc.last_synced_at)}
                      </p>
                    )}
                  </TableCell>
                  <TableCell>{acc.bank_name}</TableCell>
                  <TableCell className="font-mono text-xs">{acc.account_number_mask}</TableCell>
                  <TableCell className="text-xs capitalize">
                    {acc.account_type.replace("_", " ")} ·{" "}
                    <span className="text-muted-foreground">{acc.connection_source || "manual"}</span>
                  </TableCell>
                  <TableCell>
                    <Badge variant={acc.connection_status === "revoked" || acc.connection_status === "disconnected" ? "destructive" : "income"} className="text-[10px]">
                      {acc.connection_status || "connected"}
                    </Badge>
                  </TableCell>
                  <TableCell className="text-right font-mono tabular-nums">
                    {formatINR(acc.available_balance_minor)}
                  </TableCell>
                  <TableCell className="text-right font-mono tabular-nums font-semibold">
                    {formatINR(acc.posted_balance_minor)}
                  </TableCell>
                  <TableCell className="text-right">
                    {acc.connection_status !== "disconnected" && (
                      <Button
                        size="xs"
                        variant="ghost"
                        disabled={busyId === acc.id}
                        onClick={() => void handleDisconnectAccount(acc.id)}
                        className="gap-1 text-muted-foreground hover:text-destructive"
                      >
                        <Unlink className="h-3 w-3" /> Disconnect
                      </Button>
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Card>
      )}

      {consents.length > 0 && (
        <Card className="p-5 space-y-3">
          <h2 className="text-sm font-semibold">Account Aggregator Consents</h2>
          <div className="space-y-2">
            {consents.map((c) => (
              <div key={c.id} className="rounded-xl border p-3.5 flex flex-wrap items-center justify-between gap-3 text-xs">
                <div>
                  <p className="font-semibold">
                    {c.bank_name} ({c.selected_account_mask || c.account_type})
                  </p>
                  <p className="text-[11px] text-muted-foreground font-mono">
                    {c.consent_handle} · {c.provider_name}
                    {c.last_synced_at ? ` · Synced ${formatDate(c.last_synced_at)}` : ""}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <Badge
                    variant={
                      c.status === "approved" ? "income" : c.status === "pending" ? "warning" : "destructive"
                    }
                  >
                    {c.status}
                  </Badge>
                  {c.status === "approved" && (
                    <>
                      <Button
                        size="xs"
                        variant="outline"
                        disabled={busyId === c.id}
                        onClick={() => void handleSyncConsent(c.id)}
                        className="gap-1"
                      >
                        <RefreshCw className="h-3 w-3" /> Sync Now
                      </Button>
                      <Button
                        size="xs"
                        variant="ghost"
                        disabled={busyId === c.id}
                        onClick={() => void handleRevokeConsent(c.id)}
                        className="gap-1 text-destructive"
                      >
                        <ShieldOff className="h-3 w-3" /> Revoke
                      </Button>
                    </>
                  )}
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}
