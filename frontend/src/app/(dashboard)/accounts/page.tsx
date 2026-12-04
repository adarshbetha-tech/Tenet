"use client";

import * as React from "react";
import { Plus, RefreshCw, Wallet } from "lucide-react";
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
import { ApiError, workspaceApi, type WorkspaceAccount } from "@/lib/api";
import { formatINR } from "@/lib/utils";

export default function AccountsPage() {
  const { activeWorkspace } = useAuth();
  const [accounts, setAccounts] = React.useState<WorkspaceAccount[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [dialogOpen, setDialogOpen] = React.useState(false);
  const [accName, setAccName] = React.useState("");
  const [bankName, setBankName] = React.useState("");
  const [mask, setMask] = React.useState("");
  const [creating, setCreating] = React.useState(false);

  const canCreate =
    activeWorkspace &&
    ["owner", "parent_guardian", "business_manager"].includes(activeWorkspace.role);

  const loadAccounts = React.useCallback(async () => {
    if (!activeWorkspace) return;
    setLoading(true);
    setError(null);
    try {
      const data = await workspaceApi.getAccounts(activeWorkspace.id);
      setAccounts(data);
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
      });
      toast.success("Simulated account added.");
      setDialogOpen(false);
      setAccName("");
      setBankName("");
      await loadAccounts();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Could not add account");
    } finally {
      setCreating(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Workspace Accounts</h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Simulated INR accounts isolated inside <strong>{activeWorkspace?.name}</strong> (integer paise precision).
          </p>
        </div>

        {canCreate && (
          <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
            <DialogTrigger
              render={
                <Button size="sm" className="gap-1.5">
                  <Plus className="h-4 w-4" />
                  Add Simulated Account
                </Button>
              }
            />
            <DialogContent>
              <DialogHeader>
                <DialogTitle>Add Simulated Account</DialogTitle>
                <DialogDescription>
                  Creates a synthetic account scoped strictly to {activeWorkspace?.name}.
                </DialogDescription>
              </DialogHeader>
              <form onSubmit={handleCreate} className="space-y-4">
                <div className="space-y-1.5 text-xs">
                  <label className="font-semibold">Account Label</label>
                  <Input
                    value={accName}
                    onChange={(e) => setAccName(e.target.value)}
                    placeholder="Enter account label"
                    required
                  />
                </div>
                <div className="space-y-1.5 text-xs">
                  <label className="font-semibold">Bank Name</label>
                  <Input
                    value={bankName}
                    onChange={(e) => setBankName(e.target.value)}
                    placeholder="Enter bank name"
                    required
                  />
                </div>
                <div className="space-y-1.5 text-xs">
                  <label className="font-semibold">Masked Number</label>
                  <Input
                    value={mask}
                    onChange={(e) => setMask(e.target.value)}
                    placeholder="Enter masked account number"
                    required
                  />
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
          description="Add a simulated account to track available and posted balances."
        />
      ) : (
        <Card className="p-4">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Account</TableHead>
                <TableHead>Institution</TableHead>
                <TableHead>Mask</TableHead>
                <TableHead>Type</TableHead>
                <TableHead className="text-right">Available Balance</TableHead>
                <TableHead className="text-right">Posted Balance</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {accounts.map((acc) => (
                <TableRow key={acc.id}>
                  <TableCell className="font-medium">
                    {acc.account_name}{" "}
                    {acc.is_simulated && <Badge variant="secondary" className="ml-1 text-[10px]">Simulated</Badge>}
                  </TableCell>
                  <TableCell>{acc.bank_name}</TableCell>
                  <TableCell className="font-mono text-xs">{acc.account_number_mask}</TableCell>
                  <TableCell className="capitalize">{acc.account_type}</TableCell>
                  <TableCell className="text-right font-mono tabular-nums">
                    {formatINR(acc.available_balance_minor / 100)}
                  </TableCell>
                  <TableCell className="text-right font-mono tabular-nums font-semibold">
                    {formatINR(acc.posted_balance_minor / 100)}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Card>
      )}
    </div>
  );
}
