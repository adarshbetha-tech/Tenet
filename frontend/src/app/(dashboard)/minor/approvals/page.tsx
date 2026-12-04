"use client";

import * as React from "react";
import { ClipboardCheck, RefreshCw, Send, XCircle } from "lucide-react";
import { toast } from "sonner";
import { useAuth } from "@/components/providers/auth-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { WorkspaceRestrictedCard } from "@/components/workspace/workspace-guard";
import {
  ApiError,
  parentMinorApi,
  type ApprovalRequestRecord,
  type TransactionRecord,
  workspaceApi,
  type WorkspaceAccount,
} from "@/lib/api";
import { formatDate, formatINR } from "@/lib/utils";

type MinorPaymentRow = TransactionRecord & { approval_request: ApprovalRequestRecord | null };

export default function MinorApprovalsPage() {
  const { activeWorkspace } = useAuth();
  const [payments, setPayments] = React.useState<MinorPaymentRow[]>([]);
  const [accounts, setAccounts] = React.useState<WorkspaceAccount[]>([]);
  const [statusFilter, setStatusFilter] = React.useState<string>("");
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  const [payee, setPayee] = React.useState("");
  const [amountInr, setAmountInr] = React.useState("");
  const [note, setNote] = React.useState("");
  const [submitting, setSubmitting] = React.useState(false);
  const [cancellingId, setCancellingId] = React.useState<string | null>(null);

  const load = React.useCallback(async () => {
    if (!activeWorkspace || activeWorkspace.workspace_type !== "minor") {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const [rows, accs] = await Promise.all([
        parentMinorApi.listMinorPayments(activeWorkspace.id, statusFilter || undefined),
        workspaceApi.getAccounts(activeWorkspace.id),
      ]);
      setPayments(rows || []);
      setAccounts(accs || []);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load approval requests.");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace, statusFilter]);

  React.useEffect(() => {
    void load();
  }, [load]);

  React.useEffect(() => {
    const onLive = () => {
      void load();
    };
    window.addEventListener("finsight:notification", onLive);
    return () => window.removeEventListener("finsight:notification", onLive);
  }, [load]);

  if (activeWorkspace && activeWorkspace.workspace_type !== "minor") {
    return (
      <WorkspaceRestrictedCard
        title="Minor Approval Requests"
        allowedWorkspaces={["minor"]}
        activeWorkspace={activeWorkspace}
      />
    );
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeWorkspace || accounts.length === 0) return;
    const rupees = Number(amountInr);
    if (!payee.trim() || !Number.isFinite(rupees) || rupees <= 0) {
      toast.error("Enter a payee name and valid positive INR amount.");
      return;
    }
    setSubmitting(true);
    try {
      const res = await parentMinorApi.submitMinorPayment(activeWorkspace.id, {
        account_id: accounts[0].id,
        amount_minor: Math.round(rupees * 100),
        payee_merchant: payee.trim(),
        purpose_note: note.trim() || undefined,
      });
      toast.success(
        res.requires_approval
          ? "Submitted payment hold for parent approval."
          : "Payment fell within your threshold and settled immediately."
      );
      setPayee("");
      setAmountInr("");
      setNote("");
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Could not submit payment.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleCancel = async (paymentId: string) => {
    if (!activeWorkspace) return;
    setCancellingId(paymentId);
    try {
      await parentMinorApi.cancelMinorPayment(activeWorkspace.id, paymentId);
      toast.success("Cancelled pending request & released held balance.");
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to cancel payment.");
    } finally {
      setCancellingId(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <ClipboardCheck className="h-6 w-6 text-primary" />
            Payment Approvals & Simulated Spend
          </h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Track pending, approved, rejected, cancelled, and expired payments in real time.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <select
            aria-label="Filter payment status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="h-9 rounded-lg border border-input bg-background px-3 text-xs"
          >
            <option value="">All Statuses</option>
            <option value="pending_approval">Pending Approval</option>
            <option value="succeeded">Approved / Settled</option>
            <option value="rejected">Rejected</option>
            <option value="cancelled">Cancelled</option>
            <option value="expired">Expired</option>
          </select>
          <Button variant="outline" size="sm" onClick={() => void load()} disabled={loading}>
            <RefreshCw className={`h-3.5 w-3.5 mr-1.5 ${loading ? "animate-spin" : ""}`} /> Refresh
          </Button>
        </div>
      </div>

      {error && (
        <div role="alert" className="rounded-xl border border-destructive/40 bg-destructive/10 px-4 py-3 text-xs text-destructive">
          {error}
        </div>
      )}

      <Card className="p-5 space-y-3">
        <h2 className="text-sm font-semibold flex items-center gap-1.5">
          <Send className="h-4 w-4 text-primary" /> Submit New Payment / Approval Request
        </h2>
        <form onSubmit={handleSubmit} className="grid grid-cols-1 sm:grid-cols-4 gap-3 items-end">
          <Input placeholder="Merchant / Payee" value={payee} onChange={(e) => setPayee(e.target.value)} className="h-9 text-xs" />
          <Input
            type="number"
            min="1"
            step="1"
            placeholder="Amount (INR ₹)"
            value={amountInr}
            onChange={(e) => setAmountInr(e.target.value)}
            className="h-9 text-xs font-mono"
          />
          <Input placeholder="Purpose / reason" value={note} onChange={(e) => setNote(e.target.value)} className="h-9 text-xs" />
          <Button type="submit" size="sm" className="h-9" disabled={submitting}>
            {submitting ? "Submitting..." : "Submit Payment"}
          </Button>
        </form>
      </Card>

      {loading ? (
        <div className="space-y-3">
          <Skeleton className="h-24 rounded-xl" />
          <Skeleton className="h-24 rounded-xl" />
        </div>
      ) : payments.length === 0 ? (
        <EmptyState
          icon={ClipboardCheck}
          title="No payment requests in this view"
          description="Submit a simulated payment above to test auto-settlement vs. parent approval holds."
        />
      ) : (
        <div className="space-y-3">
          {payments.map((p) => (
            <Card key={p.id} className="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs">
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-semibold text-sm">{p.payee_merchant}</span>
                  <Badge
                    variant={
                      p.status === "pending_approval"
                        ? "warning"
                        : p.status === "succeeded"
                        ? "income"
                        : "destructive"
                    }
                  >
                    {p.status}
                  </Badge>
                </div>
                <p className="text-muted-foreground">
                  {formatDate(p.date)}
                  {p.approval_request?.purpose_note ? ` · ${p.approval_request.purpose_note}` : ""}
                  {p.approval_request?.parent_note ? ` · Parent: "${p.approval_request.parent_note}"` : ""}
                </p>
              </div>
              <div className="flex items-center gap-3 shrink-0">
                <span className="font-mono font-bold text-sm">{formatINR(p.amount_minor / 100)}</span>
                {p.status === "pending_approval" && (
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={cancellingId === p.id}
                    onClick={() => void handleCancel(p.id)}
                    className="gap-1"
                  >
                    <XCircle className="h-3.5 w-3.5" /> Cancel
                  </Button>
                )}
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
