"use client";

import * as React from "react";
import Link from "next/link";
import { CheckCircle2, Coins, RefreshCw, Send } from "lucide-react";
import { toast } from "sonner";
import { useAuth } from "@/components/providers/auth-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { WorkspaceRestrictedCard } from "@/components/workspace/workspace-guard";
import {
  ApiError,
  parentMinorApi,
  workspaceApi,
  type AllowanceAllocationRecord,
  type WorkspaceAccount,
} from "@/lib/api";
import { formatDate, formatINR } from "@/lib/utils";

export default function ParentAllowancesPage() {
  const { activeWorkspace } = useAuth();
  const [minors, setMinors] = React.useState<Array<Record<string, unknown>>>([]);
  const [parentAccounts, setParentAccounts] = React.useState<WorkspaceAccount[]>([]);
  const [history, setHistory] = React.useState<AllowanceAllocationRecord[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [drafts, setDrafts] = React.useState<Record<string, string>>({});
  const [transferAmounts, setTransferAmounts] = React.useState<Record<string, string>>({});
  const [savingId, setSavingId] = React.useState<string | null>(null);
  const [transferringId, setTransferringId] = React.useState<string | null>(null);
  const [processingDue, setProcessingDue] = React.useState(false);

  const load = React.useCallback(async () => {
    if (!activeWorkspace || activeWorkspace.workspace_type !== "parent") {
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const [list, accs, dash] = await Promise.all([
        workspaceApi.listLinkedMinors(activeWorkspace.id),
        workspaceApi.getAccounts(activeWorkspace.id),
        parentMinorApi.getParentDashboard(activeWorkspace.id),
      ]);
      setMinors(list);
      setParentAccounts(accs);
      setHistory(dash.allowance_history || []);
      const nextDrafts: Record<string, string> = {};
      const nextTransfers: Record<string, string> = {};
      for (const m of list) {
        const lid = String(m.link_id);
        const defRupees = String(Math.round(Number(m.allowance_amount_minor || 0) / 100));
        nextDrafts[lid] = defRupees;
        nextTransfers[lid] = defRupees === "0" ? "1000" : defRupees;
      }
      setDrafts(nextDrafts);
      setTransferAmounts(nextTransfers);
    } catch {
      setMinors([]);
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace]);

  React.useEffect(() => {
    void load();
  }, [load]);

  if (activeWorkspace && activeWorkspace.workspace_type !== "parent") {
    return (
      <WorkspaceRestrictedCard
        title="Manage Allowances"
        allowedWorkspaces={["parent"]}
        activeWorkspace={activeWorkspace}
      />
    );
  }

  const handleSave = async (linkId: string) => {
    if (!activeWorkspace) return;
    const rupees = Math.max(0, Math.round(Number(drafts[linkId] || "0")));
    setSavingId(linkId);
    try {
      await workspaceApi.updateParentMinorLink(activeWorkspace.id, linkId, {
        allowance_amount_minor: rupees * 100,
      });
      toast.success("Scheduled allowance amount updated.");
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to update allowance");
    } finally {
      setSavingId(null);
    }
  };

  const handleTransferNow = async (linkId: string, minorWsId: string, minorName: string) => {
    if (!activeWorkspace || parentAccounts.length === 0) {
      toast.error("Active parent source account required to transfer allowance.");
      return;
    }
    const rupees = Number(transferAmounts[linkId] || "0");
    if (!Number.isFinite(rupees) || rupees <= 0) {
      toast.error("Enter a positive allowance transfer amount in INR.");
      return;
    }
    setTransferringId(linkId);
    try {
      await parentMinorApi.allocateAllowance(activeWorkspace.id, minorWsId, {
        parent_account_id: parentAccounts[0].id,
        amount_minor: Math.round(rupees * 100),
        allocation_type: "manual",
        notes: `Manual allowance transfer to ${minorName}`,
      });
      toast.success(`Transferred ${formatINR(rupees)} allowance to ${minorName}.`);
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Allowance transfer failed.");
    } finally {
      setTransferringId(null);
    }
  };

  const handleProcessDue = async () => {
    if (!activeWorkspace || parentAccounts.length === 0) return;
    setProcessingDue(true);
    try {
      const res = await parentMinorApi.processDueAllowances(activeWorkspace.id, parentAccounts[0].id);
      toast.success(`Processed due allowances (${res.processed_count} evaluated).`);
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to process due allowances.");
    } finally {
      setProcessingDue(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <Coins className="h-6 w-6 text-sky-500" />
            Manage Allowances
          </h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Configure scheduled allowance caps and execute atomic parent-to-minor allowance transfers.
          </p>
        </div>
        <div className="flex items-center gap-2">
          {parentAccounts.length > 0 && minors.length > 0 && (
            <Button variant="outline" size="sm" onClick={() => void handleProcessDue()} disabled={processingDue}>
              <RefreshCw className={`h-3.5 w-3.5 mr-1.5 ${processingDue ? "animate-spin" : ""}`} />
              Process Due Allowances
            </Button>
          )}
          <Link href="/parent/minors">
            <Button variant="outline" size="sm">Manage Linked Minors</Button>
          </Link>
        </div>
      </div>

      {loading ? (
        <div className="h-32 rounded-xl border border-border bg-card animate-pulse" />
      ) : minors.length === 0 ? (
        <Card className="p-8 text-center space-y-3">
          <p className="text-sm font-medium">No active linked minor accounts</p>
          <p className="text-xs text-muted-foreground">
            Link a minor workspace from Linked Minors to configure or send allowances.
          </p>
          <Link href="/parent/minors">
            <Button size="sm">Open Linked Minors</Button>
          </Link>
        </Card>
      ) : (
        <>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {minors.map((m) => {
              const linkId = String(m.link_id);
              const minorWsId = String(m.minor_workspace_id);
              const minorName = String(m.minor_workspace_name);
              return (
                <Card key={linkId} className="p-5 space-y-4">
                  <div className="flex items-center justify-between">
                    <div>
                      <p className="text-sm font-semibold">{minorName}</p>
                      <p className="text-[11px] font-mono text-muted-foreground">
                        Configured Allowance: {formatINR(Number(m.allowance_amount_minor || 0) / 100)}
                      </p>
                    </div>
                    <CheckCircle2 className="h-4 w-4 text-primary" aria-label="Active" />
                  </div>

                  <div className="flex items-end gap-2">
                    <div className="flex-1 space-y-1">
                      <label className="text-[11px] font-mono uppercase text-muted-foreground">
                        Default Recurring Cap (₹ INR)
                      </label>
                      <Input
                        type="number"
                        min={0}
                        value={drafts[linkId] ?? "0"}
                        onChange={(e) => setDrafts((prev) => ({ ...prev, [linkId]: e.target.value }))}
                        className="h-9 text-xs font-mono"
                      />
                    </div>
                    <Button size="sm" disabled={savingId === linkId} onClick={() => void handleSave(linkId)}>
                      {savingId === linkId ? "Saving..." : "Save Cap"}
                    </Button>
                  </div>

                  <div className="pt-3 border-t border-border flex items-end gap-2">
                    <div className="flex-1 space-y-1">
                      <label className="text-[11px] font-mono uppercase text-muted-foreground">
                        Send Allowance Now (₹ INR)
                      </label>
                      <Input
                        type="number"
                        min={1}
                        value={transferAmounts[linkId] ?? "1000"}
                        onChange={(e) => setTransferAmounts((prev) => ({ ...prev, [linkId]: e.target.value }))}
                        className="h-9 text-xs font-mono"
                      />
                    </div>
                    <Button
                      size="sm"
                      variant="secondary"
                      disabled={transferringId === linkId}
                      onClick={() => void handleTransferNow(linkId, minorWsId, minorName)}
                      className="gap-1.5"
                    >
                      <Send className="h-3.5 w-3.5" />
                      {transferringId === linkId ? "Sending..." : "Transfer"}
                    </Button>
                  </div>
                </Card>
              );
            })}
          </div>

          {history.length > 0 && (
            <Card className="p-5 space-y-3">
              <h2 className="text-sm font-semibold">Recent Allowance Transfers</h2>
              <div className="divide-y divide-border text-xs">
                {history.map((h) => (
                  <div key={h.id} className="py-2 flex items-center justify-between gap-2">
                    <div>
                      <div className="flex items-center gap-2">
                        <Badge variant="outline" className="text-[10px]">{h.allocation_type}</Badge>
                        <span>{h.notes || "Allowance Transfer"}</span>
                      </div>
                      <p className="text-[11px] text-muted-foreground">
                        {h.created_at ? formatDate(h.created_at) : ""} · {h.frequency}
                      </p>
                    </div>
                    <span className="font-mono font-semibold text-emerald-500">
                      {formatINR(h.amount_minor / 100)}
                    </span>
                  </div>
                ))}
              </div>
            </Card>
          )}
        </>
      )}
    </div>
  );
}
