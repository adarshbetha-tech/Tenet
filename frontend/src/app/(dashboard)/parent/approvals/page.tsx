"use client";

import * as React from "react";
import { CheckCircle2, ClipboardCheck, Clock, RefreshCw, XCircle } from "lucide-react";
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
  parentRiskApi,
  type ApprovalRequestRecord,
} from "@/lib/api";
import { formatDate, formatINR } from "@/lib/utils";

export default function ParentApprovalsPage() {
  const { activeWorkspace } = useAuth();
  const [approvals, setApprovals] = React.useState<ApprovalRequestRecord[]>([]);
  const [statusFilter, setStatusFilter] = React.useState<string>("pending");
  const [notes, setNotes] = React.useState<Record<string, string>>({});
  const [riskByReq, setRiskByReq] = React.useState<
    Record<string, { risk_score: number; risk_level: string; explanation: string; triggered_rules: string[] }>
  >({});
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [busyId, setBusyId] = React.useState<string | null>(null);
  const [expiring, setExpiring] = React.useState(false);

  const load = React.useCallback(async () => {
    if (!activeWorkspace || activeWorkspace.workspace_type !== "parent") {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const list = await parentMinorApi.listParentApprovals(
        activeWorkspace.id,
        statusFilter === "all" ? undefined : statusFilter
      );
      setApprovals(list || []);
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

  if (activeWorkspace && activeWorkspace.workspace_type !== "parent") {
    return (
      <WorkspaceRestrictedCard
        title="Payment Approvals Inbox"
        allowedWorkspaces={["parent"]}
        activeWorkspace={activeWorkspace}
      />
    );
  }

  const handleDecision = async (reqId: string, decision: "approved" | "rejected") => {
    if (!activeWorkspace) return;
    setBusyId(reqId);
    try {
      await parentMinorApi.decideApproval(activeWorkspace.id, reqId, {
        decision,
        parent_note: notes[reqId]?.trim() || undefined,
      });
      toast.success(decision === "approved" ? "Payment approved & settled cleanly." : "Payment rejected & hold released.");
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Approval decision failed.");
    } finally {
      setBusyId(null);
    }
  };

  const handleProcessExpiry = async () => {
    if (!activeWorkspace) return;
    setExpiring(true);
    try {
      const res = await parentMinorApi.processExpiry(activeWorkspace.id);
      toast.success(`Processed expiry check: ${res.expired_count} expired hold(s) released.`);
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to process expired holds.");
    } finally {
      setExpiring(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <ClipboardCheck className="h-6 w-6 text-primary" />
            Payment Approvals Inbox
          </h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Authorize or decline held minor payment requests atomically (idempotent single settlement).
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Filter approval status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="h-9 rounded-lg border border-input bg-background px-3 text-xs"
          >
            <option value="pending">Pending</option>
            <option value="approved">Approved</option>
            <option value="rejected">Rejected</option>
            <option value="expired">Expired</option>
            <option value="cancelled">Cancelled</option>
            <option value="all">All Requests</option>
          </select>
          <Button variant="outline" size="sm" onClick={() => void handleProcessExpiry()} disabled={expiring}>
            <Clock className="h-3.5 w-3.5 mr-1.5" /> Release Expired
          </Button>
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

      {loading ? (
        <div className="space-y-3">
          <Skeleton className="h-28 rounded-xl" />
          <Skeleton className="h-28 rounded-xl" />
        </div>
      ) : approvals.length === 0 ? (
        <EmptyState
          icon={ClipboardCheck}
          title={`No ${statusFilter === "all" ? "" : statusFilter} approval requests`}
          description="Requests exceeding your minor's configured threshold (default ₹3,000) appear here immediately via WebSocket."
        />
      ) : (
        <div className="space-y-3">
          {approvals.map((req) => (
            <Card key={req.id} className="p-5 space-y-3">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold text-base">{req.payee_merchant}</span>
                    <Badge
                      variant={
                        req.status === "pending"
                          ? "warning"
                          : req.status === "approved"
                          ? "income"
                          : "destructive"
                      }
                    >
                      {req.status}
                    </Badge>
                    <Badge variant="outline" className="text-[10px]">
                      {req.category_name}
                    </Badge>
                    <Badge variant="outline" className="text-[10px] font-mono">
                      {req.trigger_reason}
                    </Badge>
                  </div>
                  <p className="text-xs text-muted-foreground">
                    Note: {req.purpose_note} · Threshold snapshot: {formatINR(req.threshold_snapshot_minor / 100)}
                    {req.created_at ? ` · Requested ${formatDate(req.created_at)}` : ""}
                  </p>
                  {req.parent_note && (
                    <p className="text-xs text-foreground/80">Parent note: {req.parent_note}</p>
                  )}
                  {riskByReq[req.id] ? (
                    <div className="mt-2 rounded-lg border border-amber-500/30 bg-amber-500/5 p-2.5 text-xs space-y-1">
                      <div className="flex items-center gap-2 font-medium">
                        <span>Risk Score: {riskByReq[req.id].risk_score}/100 ({riskByReq[req.id].risk_level})</span>
                      </div>
                      <p className="text-muted-foreground">{riskByReq[req.id].explanation}</p>
                    </div>
                  ) : (
                    activeWorkspace && (
                      <Button
                        size="sm"
                        variant="ghost"
                        className="h-7 px-2 text-xs"
                        onClick={async () => {
                          try {
                            const assessment = await parentRiskApi.assessMinorRisk(
                              activeWorkspace.id,
                              req.minor_workspace_id,
                              req.amount_minor,
                              req.payee_merchant
                            );
                            setRiskByReq((prev) => ({ ...prev, [req.id]: assessment }));
                          } catch {
                            toast.error("Could not load risk explanation.");
                          }
                        }}
                      >
                        Explain Risk Score
                      </Button>
                    )
                  )}
                </div>

                <p className="text-2xl font-bold font-mono tabular-nums shrink-0">
                  {formatINR(req.amount_minor / 100)}
                </p>
              </div>

              {req.status === "pending" && (
                <div className="pt-3 border-t border-border flex flex-col sm:flex-row items-stretch sm:items-center gap-2">
                  <Input
                    placeholder="Optional note to minor (e.g., Approved for school books)"
                    value={notes[req.id] || ""}
                    onChange={(e) => setNotes((prev) => ({ ...prev, [req.id]: e.target.value }))}
                    className="h-9 text-xs flex-1"
                  />
                  <div className="flex items-center gap-2 shrink-0">
                    <Button
                      size="sm"
                      disabled={busyId === req.id}
                      onClick={() => void handleDecision(req.id, "approved")}
                      className="h-9 gap-1.5"
                    >
                      <CheckCircle2 className="h-4 w-4" /> Approve
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={busyId === req.id}
                      onClick={() => void handleDecision(req.id, "rejected")}
                      className="h-9 gap-1.5 text-destructive"
                    >
                      <XCircle className="h-4 w-4" /> Reject
                    </Button>
                  </div>
                </div>
              )}
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
