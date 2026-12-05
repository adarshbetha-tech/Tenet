"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowUpRight, FileSpreadsheet, Landmark, Link2, Plus, RefreshCw, ShieldOff, Wallet } from "lucide-react";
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
import {
  aaApi,
  ApiError,
  workspaceApi,
  type AccountOwnershipType,
  type BankConsentRecord,
  type WorkspaceAccount,
} from "@/lib/api";
import {
  ACCOUNT_TYPE_OPTIONS,
  OWNERSHIP_OPTIONS,
  formatAccountTypeLabel,
  getOwnershipMeta,
} from "@/lib/account-types";
import { formatDate, formatINR } from "@/lib/utils";

export default function AccountsPage() {
  const { activeWorkspace, refreshSession } = useAuth();
  const [accounts, setAccounts] = React.useState<WorkspaceAccount[]>([]);
  const [consents, setConsents] = React.useState<BankConsentRecord[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [ownershipFilter, setOwnershipFilter] = React.useState<AccountOwnershipType | "all">("all");

  const [dialogOpen, setDialogOpen] = React.useState(false);
  const [accName, setAccName] = React.useState("");
  const [bankName, setBankName] = React.useState("");
  const [mask, setMask] = React.useState("");
  const [accType, setAccType] = React.useState("savings");
  const [ownType, setOwnType] = React.useState<AccountOwnershipType>("personal");
  const [openingBalanceInr, setOpeningBalanceInr] = React.useState("");
  const [creating, setCreating] = React.useState(false);
  const [updatingId, setUpdatingId] = React.useState<string | null>(null);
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
        workspaceApi.getAccounts(activeWorkspace.id, {
          ownershipType: ownershipFilter,
        }),
        aaApi.listConsents(activeWorkspace.id).catch(() => []),
      ]);
      setAccounts(data);
      setConsents(Array.isArray(consentList) ? consentList : []);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load accounts");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace, ownershipFilter]);

  React.useEffect(() => {
    void loadAccounts();
  }, [loadAccounts]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeWorkspace) return;
    const balanceMinor = Math.max(0, Math.round((Number.parseFloat(openingBalanceInr || "0") || 0) * 100));
    setCreating(true);
    try {
      await workspaceApi.createAccount(activeWorkspace.id, {
        account_name: accName.trim(),
        bank_name: bankName.trim(),
        account_number_mask: mask.trim(),
        account_type: accType,
        ownership_type: ownType,
        initial_balance_minor: balanceMinor,
        is_demo: false,
      });
      toast.success("Bank account connected.");
      setDialogOpen(false);
      setAccName("");
      setBankName("");
      setMask("");
      setOpeningBalanceInr("");
      await Promise.all([loadAccounts(), refreshSession()]);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Could not add account");
    } finally {
      setCreating(false);
    }
  };

  const handleReclassify = async (
    accountId: string,
    patch: { ownership_type?: AccountOwnershipType; account_type?: string }
  ) => {
    if (!activeWorkspace) return;
    setUpdatingId(accountId);
    try {
      await workspaceApi.updateAccount(activeWorkspace.id, accountId, patch);
      toast.success("Account classification updated.");
      await Promise.all([loadAccounts(), refreshSession()]);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to update account classification");
    } finally {
      setUpdatingId(null);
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

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <Landmark className="h-6 w-6 text-primary" />
            Bank Accounts &amp; Ownership
          </h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Classify each bank account individually (Personal, Family, or Joint) across Savings, Current, Salary, Joint, FD, and RD accounts.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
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
                    Connect Bank Account
                  </Button>
                }
              />
              <DialogContent>
                <DialogHeader>
                  <DialogTitle>Add &amp; Classify Bank Account</DialogTitle>
                  <DialogDescription>
                    Add an account to {activeWorkspace?.name} with its exact account type and ownership classification.
                  </DialogDescription>
                </DialogHeader>
                <form onSubmit={handleCreate} className="space-y-3.5">
                  <div className="space-y-1 text-xs">
                    <label className="font-semibold">Account Label</label>
                    <Input
                      value={accName}
                      onChange={(e) => setAccName(e.target.value)}
                      placeholder="Enter bank account label"
                      required
                    />
                  </div>
                  <div className="grid grid-cols-2 gap-3">
                    <div className="space-y-1 text-xs">
                      <label className="font-semibold">Bank Name</label>
                      <Input
                        value={bankName}
                        onChange={(e) => setBankName(e.target.value)}
                        placeholder="Enter bank name"
                        required
                      />
                    </div>
                    <div className="space-y-1 text-xs">
                      <label className="font-semibold">Account Number / Last 4 Digits</label>
                      <Input
                        value={mask}
                        onChange={(e) => setMask(e.target.value)}
                        placeholder="Enter bank account number"
                        required
                      />
                    </div>
                  </div>

                  <div className="grid grid-cols-2 gap-3 text-xs">
                    <div className="space-y-1">
                      <label className="font-semibold">Account Type</label>
                      <select
                        value={accType}
                        onChange={(e) => setAccType(e.target.value)}
                        className="w-full h-9 rounded-lg border border-input bg-background px-2.5 text-xs"
                      >
                        {ACCOUNT_TYPE_OPTIONS.map((opt) => (
                          <option key={opt.value} value={opt.value}>
                            {opt.label}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div className="space-y-1">
                      <label className="font-semibold">Ownership</label>
                      <select
                        value={ownType}
                        onChange={(e) => setOwnType(e.target.value as AccountOwnershipType)}
                        className="w-full h-9 rounded-lg border border-input bg-background px-2.5 text-xs"
                      >
                        {OWNERSHIP_OPTIONS.map((opt) => (
                          <option key={opt.value} value={opt.value}>
                            {opt.label}
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>

                  <div className="space-y-1 text-xs">
                    <label className="font-semibold">Opening Balance (INR)</label>
                    <Input
                      type="number"
                      min="0"
                      step="0.01"
                      value={openingBalanceInr}
                      onChange={(e) => setOpeningBalanceInr(e.target.value)}
                      placeholder="Enter opening balance (INR)"
                    />
                  </div>

                  <DialogFooter>
                    <DialogClose render={<Button type="button" variant="outline">Cancel</Button>} />
                    <Button type="submit" disabled={creating}>
                      {creating ? "Connecting..." : "Connect Account"}
                    </Button>
                  </DialogFooter>
                </form>
              </DialogContent>
            </Dialog>
          )}
        </div>
      </div>

      {/* Ownership Filters */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-1.5">
          {(["all", "personal", "family", "joint"] as const).map((item) => (
            <Button
              key={item}
              size="xs"
              variant={ownershipFilter === item ? "default" : "outline"}
              onClick={() => setOwnershipFilter(item)}
              className="capitalize"
            >
              {item === "all" ? "All Ownership" : item}
            </Button>
          ))}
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
          title="No matching accounts found"
          description="Connect a bank account or clear filters to view your linked accounts."
        />
      ) : (
        <Card className="p-4 overflow-x-auto">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Account</TableHead>
                <TableHead>Institution</TableHead>
                <TableHead>Account Type</TableHead>
                <TableHead>Ownership</TableHead>
                <TableHead>Source</TableHead>
                <TableHead className="text-right">Available Balance</TableHead>
                <TableHead className="text-right">Posted Balance</TableHead>
                <TableHead className="text-right">Transactions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {accounts.map((acc) => {
                const ownMeta = getOwnershipMeta(acc.ownership_type);
                return (
                  <TableRow key={acc.id}>
                    <TableCell className="font-medium">
                      <div>{acc.account_name}</div>
                      <div className="font-mono text-[11px] text-muted-foreground">
                        {acc.account_number_mask}
                      </div>
                    </TableCell>
                    <TableCell>{acc.bank_name}</TableCell>
                    <TableCell>
                      {canCreate ? (
                        <select
                          aria-label={`Account type for ${acc.account_name}`}
                          value={acc.account_type}
                          disabled={updatingId === acc.id}
                          onChange={(e) =>
                            void handleReclassify(acc.id, { account_type: e.target.value })
                          }
                          className="h-8 rounded-lg border border-input bg-background px-2 text-xs"
                        >
                          {ACCOUNT_TYPE_OPTIONS.map((opt) => (
                            <option key={opt.value} value={opt.value}>
                              {opt.label}
                            </option>
                          ))}
                        </select>
                      ) : (
                        <span>{formatAccountTypeLabel(acc.account_type)}</span>
                      )}
                    </TableCell>
                    <TableCell>
                      {canCreate ? (
                        <select
                          aria-label={`Ownership for ${acc.account_name}`}
                          value={acc.ownership_type || "personal"}
                          disabled={updatingId === acc.id}
                          onChange={(e) =>
                            void handleReclassify(acc.id, {
                              ownership_type: e.target.value as AccountOwnershipType,
                            })
                          }
                          className="h-8 rounded-lg border border-input bg-background px-2 text-xs"
                        >
                          {OWNERSHIP_OPTIONS.map((opt) => (
                            <option key={opt.value} value={opt.value}>
                              {opt.label}
                            </option>
                          ))}
                        </select>
                      ) : (
                        <Badge variant="outline" className={`text-[10px] ${ownMeta.badgeClass}`}>
                          {ownMeta.label}
                        </Badge>
                      )}
                    </TableCell>
                    <TableCell>
                      <Badge variant="secondary" className="text-[10px]">
                        {acc.integration_provider === "aa_sandbox" ? "Bank Adapter" : "Connected"}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-right font-mono tabular-nums">
                      {formatINR(acc.available_balance_minor / 100)}
                    </TableCell>
                    <TableCell className="text-right font-mono tabular-nums font-semibold">
                      {formatINR(acc.posted_balance_minor / 100)}
                    </TableCell>
                    <TableCell className="text-right">
                      <Link
                        href={`/transactions?account_id=${encodeURIComponent(acc.id)}`}
                        className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline"
                      >
                        Ledger <ArrowUpRight className="h-3 w-3" />
                      </Link>
                    </TableCell>
                  </TableRow>
                );
              })}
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
