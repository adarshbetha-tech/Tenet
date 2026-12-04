"use client";

import * as React from "react";
import Link from "next/link";
import {
  AlertTriangle,
  CheckCircle2,
  ClipboardCheck,
  Coins,
  RefreshCw,
  Users,
  Wallet,
  XCircle,
} from "lucide-react";
import { toast } from "sonner";
import { useAuth } from "@/components/providers/auth-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";
import { WorkspaceRestrictedCard } from "@/components/workspace/workspace-guard";
import {
  ApiError,
  parentMinorApi,
  workspaceApi,
  type ParentDashboardResponse,
  type WorkspaceAccount,
} from "@/lib/api";
import { formatDate, formatINR } from "@/lib/utils";

export default function ParentDashboardPage() {
  const { activeWorkspace } = useAuth();
  const [accounts, setAccounts] = React.useState<WorkspaceAccount[]>([]);
  const [dash, setDash] = React.useState<ParentDashboardResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [decidingId, setDecidingId] = React.useState<string | null>(null);

  const load = React.useCallback(async () => {
    if (!activeWorkspace || activeWorkspace.workspace_type !== "parent") {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const [accs, d] = await Promise.all([
        workspaceApi.getAccounts(activeWorkspace.id),
        parentMinorApi.getParentDashboard(activeWorkspace.id),
      ]);
      setAccounts(accs);
      setDash(d);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load Parent Dashboard.");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace]);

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
        title="Parent Finance Dashboard"
        allowedWorkspaces={["parent"]}
        activeWorkspace={activeWorkspace}
      />
    );
  }

  const handleDecision = async (reqId: string, decision: "approved" | "rejected") => {
    if (!activeWorkspace) return;
    setDecidingId(reqId);
    try {
      await parentMinorApi.decideApproval(activeWorkspace.id, reqId, { decision });
      toast.success(decision === "approved" ? "Payment approved and settled." : "Payment declined and held funds released.");
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Could not process approval.");
    } finally {
      setDecidingId(null);
    }
  };

  const parentAvailMinor = accounts.reduce((acc, a) => acc + (a.available_balance_minor || 0), 0);

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <Users className="h-6 w-6 text-primary" />
            {activeWorkspace?.name || "Parent Finance"}
          </h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Real-time multi-minor oversight, held approvals (default ₹3,000 threshold), allowances & unusual spend alerts.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" size="sm" onClick={() => void load()} disabled={loading}>
            <RefreshCw className={`h-3.5 w-3.5 mr-1.5 ${loading ? "animate-spin" : ""}`} /> Refresh
          </Button>
          <Link href="/parent/approvals">
            <Button size="sm" variant="outline" className="gap-1.5">
              <ClipboardCheck className="h-4 w-4" /> Approvals Inbox ({dash?.summary.pending_approvals_count || 0})
            </Button>
          </Link>
          <Link href="/parent/minors">
            <Button size="sm" className="gap-1.5">
              <Users className="h-4 w-4" /> Linked Minors
            </Button>
          </Link>
        </div>
      </div>

      {error && (
        <div role="alert" className="rounded-xl border border-destructive/40 bg-destructive/10 px-4 py-3 text-xs text-destructive">
          {error}
        </div>
      )}

      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          <Skeleton className="h-28 rounded-xl" />
          <Skeleton className="h-28 rounded-xl" />
          <Skeleton className="h-28 rounded-xl" />
          <Skeleton className="h-28 rounded-xl" />
        </div>
      ) : (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <Card className="p-5 space-y-1">
              <div className="flex items-center justify-between text-xs text-muted-foreground">
                <span>Parent Balance</span>
                <Wallet className="h-4 w-4 text-primary" />
              </div>
              <p className="text-2xl font-bold font-mono tabular-nums">{formatINR(parentAvailMinor / 100)}</p>
              <p className="text-[11px] text-muted-foreground">{accounts.length} account(s)</p>
            </Card>

            <Card className="p-5 space-y-1">
              <div className="flex items-center justify-between text-xs text-muted-foreground">
                <span>Linked Minors Available</span>
                <Users className="h-4 w-4 text-sky-500" />
              </div>
              <p className="text-2xl font-bold font-mono tabular-nums">
                {formatINR((dash?.summary.total_minor_available_minor || 0) / 100)}
              </p>
              <p className="text-[11px] text-muted-foreground">
                {dash?.summary.linked_minors_count || 0} active minor(s) · Held:{" "}
                {formatINR((dash?.summary.total_minor_held_minor || 0) / 100)}
              </p>
            </Card>

            <Card className="p-5 space-y-1">
              <div className="flex items-center justify-between text-xs text-muted-foreground">
                <span>Pending Approvals</span>
                <ClipboardCheck className="h-4 w-4 text-amber-500" />
              </div>
              <p className="text-2xl font-bold font-mono tabular-nums">
                {dash?.summary.pending_approvals_count || 0}
              </p>
              <p className="text-[11px] text-muted-foreground">Awaiting parent decision</p>
            </Card>

            <Card className="p-5 space-y-1">
              <div className="flex items-center justify-between text-xs text-muted-foreground">
                <span>Minor Anomaly Alerts</span>
                <AlertTriangle className="h-4 w-4 text-rose-500" />
              </div>
              <p className="text-2xl font-bold font-mono tabular-nums">
                {dash?.summary.anomaly_alerts_count || 0}
              </p>
              <p className="text-[11px] text-muted-foreground">Flagged across linked minors</p>
            </Card>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <Card className="p-5 space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold">Pending Approval Queue</h2>
                <Link href="/parent/approvals" className="text-xs text-primary hover:underline">
                  Full Inbox
                </Link>
              </div>
              {!dash || dash.pending_approvals.length === 0 ? (
                <EmptyState
                  icon={CheckCircle2}
                  title="No pending minor approvals"
                  description="Payments exceeding configured limits/thresholds will appear here in real time."
                  className="p-5"
                />
              ) : (
                <div className="space-y-3">
                  {dash.pending_approvals.slice(0, 5).map((req) => (
                    <div
                      key={req.id}
                      className="rounded-xl border border-amber-500/30 bg-amber-500/5 p-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs"
                    >
                      <div className="space-y-0.5">
                        <div className="flex items-center gap-2">
                          <span className="font-semibold text-sm">{req.payee_merchant}</span>
                          <Badge variant="warning">{req.trigger_reason}</Badge>
                        </div>
                        <p className="text-muted-foreground">
                          {req.category_name} · {req.purpose_note}
                        </p>
                        <p className="font-mono font-bold text-sm">{formatINR(req.amount_minor / 100)}</p>
                      </div>
                      <div className="flex items-center gap-2 shrink-0">
                        <Button
                          size="sm"
                          disabled={decidingId === req.id}
                          onClick={() => void handleDecision(req.id, "approved")}
                          className="h-8 gap-1"
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" /> Approve
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={decidingId === req.id}
                          onClick={() => void handleDecision(req.id, "rejected")}
                          className="h-8 gap-1 text-destructive"
                        >
                          <XCircle className="h-3.5 w-3.5" /> Reject
                        </Button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </Card>

            <Card className="p-5 space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold flex items-center gap-1.5">
                  <Coins className="h-4 w-4 text-primary" /> Linked Minor Accounts
                </h2>
                <Link href="/parent/allowances" className="text-xs text-primary hover:underline">
                  Manage Allowances
                </Link>
              </div>
              {!dash || dash.linked_minors.length === 0 ? (
                <EmptyState
                  icon={Users}
                  title="No active linked minors"
                  description="Invite a minor workspace under Linked Minors and have them accept the supervision link."
                  className="p-5"
                />
              ) : (
                <div className="space-y-3">
                  {dash.linked_minors.map((m) => (
                    <div key={m.link_id} className="rounded-xl border border-border p-3.5 space-y-2 text-xs">
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-sm">{m.minor_workspace_name}</span>
                        <Badge variant={m.link_status === "paused" ? "destructive" : "income"}>
                          {m.link_status}
                        </Badge>
                      </div>
                      <div className="grid grid-cols-3 gap-2 font-mono">
                        <div>
                          <p className="text-[10px] text-muted-foreground">Available</p>
                          <p className="font-semibold">{formatINR(m.balances.available_balance_minor / 100)}</p>
                        </div>
                        <div>
                          <p className="text-[10px] text-muted-foreground">Spent (Month)</p>
                          <p className="font-semibold">{formatINR(m.spending_summary.monthly_spent_minor / 100)}</p>
                        </div>
                        <div>
                          <p className="text-[10px] text-muted-foreground">Threshold</p>
                          <p className="font-semibold">{formatINR(m.policies.approval_threshold_minor / 100)}</p>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <Card className="p-5 space-y-3">
              <h2 className="text-sm font-semibold">Recent Minor Transactions</h2>
              {!dash || dash.recent_minor_transactions.length === 0 ? (
                <p className="text-xs text-muted-foreground">No minor workspace transactions recorded yet.</p>
              ) : (
                <div className="divide-y divide-border">
                  {dash.recent_minor_transactions.slice(0, 8).map((tx) => (
                    <div key={tx.id} className="py-2 flex items-center justify-between text-xs">
                      <div>
                        <p className="font-medium">{tx.payee_merchant}</p>
                        <p className="text-[11px] text-muted-foreground">
                          {formatDate(tx.date)} · {tx.status}
                        </p>
                      </div>
                      <span className="font-mono font-semibold">{formatINR(tx.amount_minor / 100)}</span>
                    </div>
                  ))}
                </div>
              )}
            </Card>

            <Card className="p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold">Unusual Minor Activity</h2>
                <Link href="/unusual-spending" className="text-xs text-primary hover:underline">
                  Inspect All
                </Link>
              </div>
              {!dash || dash.anomaly_alerts.length === 0 ? (
                <p className="text-xs text-muted-foreground">No anomalous patterns flagged across linked minors.</p>
              ) : (
                <div className="divide-y divide-border">
                  {dash.anomaly_alerts.slice(0, 6).map((a) => (
                    <div key={a.id} className="py-2 flex items-center justify-between gap-2 text-xs">
                      <div className="min-w-0">
                        <p className="font-medium truncate">
                          {a.payee_merchant} {a.is_historical_import ? "(Historical)" : ""}
                        </p>
                        <p className="text-[11px] text-muted-foreground truncate">{a.anomaly_explanation}</p>
                      </div>
                      <Badge variant={a.anomaly_severity === "high" ? "destructive" : "warning"}>
                        {formatINR(a.amount_minor / 100)}
                      </Badge>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
