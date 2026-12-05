"use client";

import * as React from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ClipboardCheck,
  Coins,
  Link2,
  RefreshCw,
  Send,
  ShieldAlert,
  Wallet,
} from "lucide-react";
import { toast } from "sonner";
import { useAuth } from "@/components/providers/auth-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { WorkspaceRestrictedCard } from "@/components/workspace/workspace-guard";
import {
  ApiError,
  parentMinorApi,
  transactionsApi,
  type CategoryRecord,
  type MinorDashboardResponse,
} from "@/lib/api";
import { formatDate, formatINR } from "@/lib/utils";

export default function MinorDashboardPage() {
  const { activeWorkspace } = useAuth();
  const [dash, setDash] = React.useState<MinorDashboardResponse | null>(null);
  const [categories, setCategories] = React.useState<CategoryRecord[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  const [payee, setPayee] = React.useState("");
  const [amountInr, setAmountInr] = React.useState("");
  const [catId, setCatId] = React.useState("");
  const [purposeNote, setPurposeNote] = React.useState("");
  const [paying, setPaying] = React.useState(false);

  const load = React.useCallback(async () => {
    if (!activeWorkspace || activeWorkspace.workspace_type !== "minor") {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const [d, cats] = await Promise.all([
        parentMinorApi.getMinorDashboard(activeWorkspace.id),
        transactionsApi.getCategories(activeWorkspace.id),
      ]);
      setDash(d);
      setCategories((cats || []).filter((c) => !c.is_income));
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load Minor dashboard.");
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

  if (activeWorkspace && activeWorkspace.workspace_type !== "minor") {
    return (
      <WorkspaceRestrictedCard
        title="Minor Finance Dashboard"
        allowedWorkspaces={["minor"]}
        activeWorkspace={activeWorkspace}
      />
    );
  }

  const handleSimulatedPayment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeWorkspace || !dash) return;
    const accId = dash.accounts[0]?.id;
    const rupees = Number(amountInr);
    if (!accId || !payee.trim() || !Number.isFinite(rupees) || rupees <= 0) {
      toast.error("Enter merchant name, positive amount in INR, and ensure an active account exists.");
      return;
    }
    setPaying(true);
    try {
      const res = await parentMinorApi.submitMinorPayment(activeWorkspace.id, {
        account_id: accId,
        amount_minor: Math.round(rupees * 100),
        payee_merchant: payee.trim(),
        category_id: catId || undefined,
        purpose_note: purposeNote.trim() || undefined,
      });
      if (res.requires_approval) {
        toast.warning(`Payment held (${formatINR(rupees)}) — sent to your parent for approval.`);
      } else {
        toast.success(`Payment of ${formatINR(rupees)} settled successfully.`);
      }
      setPayee("");
      setAmountInr("");
      setPurposeNote("");
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Payment blocked or failed.");
    } finally {
      setPaying(false);
    }
  };

  const handleCancelPending = async (paymentId: string) => {
    if (!activeWorkspace) return;
    try {
      await parentMinorApi.cancelMinorPayment(activeWorkspace.id, paymentId);
      toast.success("Pending payment cancelled & held balance released.");
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Could not cancel payment.");
    }
  };

  const thresholdRupees = (dash?.spending_controls.approval_threshold_minor || 300_000) / 100;
  const enteredRupees = Number(amountInr) || 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <Coins className="h-6 w-6 text-primary" />
            {activeWorkspace?.name || "Minor Finance"}
          </h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Track available vs. held allowance funds, submit simulated UPI payments, and monitor spending caps.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" size="sm" onClick={() => void load()} disabled={loading}>
            <RefreshCw className={`h-3.5 w-3.5 mr-1.5 ${loading ? "animate-spin" : ""}`} /> Refresh
          </Button>
          <Link href="/minor/approvals">
            <Button variant="outline" size="sm" className="gap-1.5">
              <ClipboardCheck className="h-4 w-4" /> Approvals ({dash?.pending_approvals.length || 0})
            </Button>
          </Link>
          <Link href="/minor/parent-link">
            <Button variant="outline" size="sm" className="gap-1.5">
              <Link2 className="h-4 w-4" /> Parent Link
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
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <Skeleton className="h-28 rounded-xl" />
          <Skeleton className="h-28 rounded-xl" />
          <Skeleton className="h-28 rounded-xl" />
        </div>
      ) : dash ? (
        <>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <Card className="p-5 space-y-1.5">
              <div className="flex items-center justify-between text-xs text-muted-foreground">
                <span>Available Spendable Balance</span>
                <Wallet className="h-4 w-4 text-primary" />
              </div>
              <p className="text-2xl font-bold font-mono tabular-nums">
                {formatINR(dash.balances.available_balance_minor / 100)}
              </p>
              <p className="text-[11px] text-muted-foreground">
                Posted: {formatINR(dash.balances.posted_balance_minor / 100)} · Held:{" "}
                {formatINR(dash.balances.held_balance_minor / 100)}
              </p>
            </Card>

            <Card className="p-5 space-y-1.5">
              <div className="flex items-center justify-between text-xs text-muted-foreground">
                <span>Approval Threshold & Monthly Cap</span>
                <ShieldAlert className="h-4 w-4 text-emerald-500" />
              </div>
              <p className="text-2xl font-bold font-mono tabular-nums">
                {formatINR(dash.spending_controls.approval_threshold_minor / 100)}
              </p>
              <p className="text-[11px] text-muted-foreground">
                Spent this month: {formatINR(dash.spending_controls.monthly_spent_minor / 100)} /{" "}
                {dash.spending_controls.monthly_limit_minor !== null
                  ? formatINR(dash.spending_controls.monthly_limit_minor / 100)
                  : "Uncapped"}
              </p>
            </Card>

            <Card className="p-5 space-y-1.5">
              <div className="flex items-center justify-between text-xs text-muted-foreground">
                <span>Allowance Period</span>
                <Coins className="h-4 w-4 text-primary" />
              </div>
              <p className="text-2xl font-bold font-mono tabular-nums">
                {formatINR(dash.allowance.configured_allowance_minor / 100)}
              </p>
              <p className="text-[11px] text-muted-foreground">
                Received: {formatINR(dash.allowance.received_in_period_minor / 100)} ({dash.allowance.frequency})
              </p>
            </Card>
          </div>

          <Card className="p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold flex items-center gap-1.5">
                <Send className="h-4 w-4 text-primary" /> Make a Simulated Payment
              </h2>
              {dash.spending_controls.is_paused && (
                <Badge variant="destructive">Controls Paused by Parent</Badge>
              )}
            </div>

            <form onSubmit={handleSimulatedPayment} className="grid grid-cols-1 sm:grid-cols-5 gap-3 items-end">
              <div className="space-y-1">
                <label htmlFor="mp-payee" className="text-[11px] font-medium text-muted-foreground">Merchant / Payee</label>
                <Input
                  id="mp-payee"
                  placeholder="Enter merchant or payee name"
                  value={payee}
                  onChange={(e) => setPayee(e.target.value)}
                  className="h-9 text-xs"
                />
              </div>
              <div className="space-y-1">
                <label htmlFor="mp-amt" className="text-[11px] font-medium text-muted-foreground">Amount (INR ₹)</label>
                <Input
                  id="mp-amt"
                  type="number"
                  min="1"
                  step="1"
                  placeholder="Enter amount (INR)"
                  value={amountInr}
                  onChange={(e) => setAmountInr(e.target.value)}
                  className="h-9 text-xs font-mono"
                />
              </div>
              <div className="space-y-1">
                <label htmlFor="mp-cat" className="text-[11px] font-medium text-muted-foreground">Category</label>
                <select
                  id="mp-cat"
                  value={catId}
                  onChange={(e) => setCatId(e.target.value)}
                  className="w-full h-9 rounded-lg border border-input bg-background px-2.5 text-xs"
                >
                  <option value="">Auto-Categorize</option>
                  {categories.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="space-y-1">
                <label htmlFor="mp-note" className="text-[11px] font-medium text-muted-foreground">Purpose Note</label>
                <Input
                  id="mp-note"
                  placeholder="Enter optional note"
                  value={purposeNote}
                  onChange={(e) => setPurposeNote(e.target.value)}
                  className="h-9 text-xs"
                />
              </div>
              <Button type="submit" size="sm" className="h-9" disabled={paying || dash.spending_controls.is_paused}>
                {paying ? "Submitting..." : enteredRupees > thresholdRupees ? "Request Approval" : "Pay Now"}
              </Button>
            </form>

            {enteredRupees > thresholdRupees && (
              <p className="text-xs text-amber-500 flex items-center gap-1.5">
                <AlertTriangle className="h-3.5 w-3.5" />
                Amounts above {formatINR(thresholdRupees)} reserve funds as a hold and notify your linked parent for approval.
              </p>
            )}
          </Card>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <Card className="p-5 space-y-3">
              <h2 className="text-sm font-semibold">Pending Approval Requests ({dash.pending_approvals.length})</h2>
              {dash.pending_approvals.length === 0 ? (
                <p className="text-xs text-muted-foreground">No payments waiting on parent review.</p>
              ) : (
                <div className="space-y-2.5">
                  {dash.pending_approvals.map((req) => (
                    <div key={req.id} className="rounded-xl border border-amber-500/30 p-3 flex items-center justify-between gap-2 text-xs">
                      <div>
                        <p className="font-semibold">{req.payee_merchant}</p>
                        <p className="text-muted-foreground">
                          {formatINR(req.amount_minor / 100)} · {req.purpose_note}
                        </p>
                      </div>
                      {req.transaction_id && (
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => void handleCancelPending(req.transaction_id!)}
                        >
                          Cancel Hold
                        </Button>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </Card>

            <Card className="p-5 space-y-3">
              <h2 className="text-sm font-semibold">Financial Habits & Tips</h2>
              {dash.literacy_guidance.length === 0 ? (
                <p className="text-xs text-muted-foreground">Keep tracking allowances and savings goals to build healthy money habits.</p>
              ) : (
                <div className="space-y-2.5">
                  {dash.literacy_guidance.map((tip, i) => (
                    <div key={i} className="rounded-xl border border-border p-3 text-xs space-y-0.5">
                      <p className="font-semibold text-primary">{tip.title}</p>
                      <p className="text-muted-foreground">{tip.message}</p>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          </div>

          <Card className="p-5 space-y-3">
            <h2 className="text-sm font-semibold">Recent Activity</h2>
            {dash.recent_transactions.length === 0 ? (
              <p className="text-xs text-muted-foreground">No transactions yet in this minor workspace.</p>
            ) : (
              <div className="divide-y divide-border">
                {dash.recent_transactions.slice(0, 10).map((tx) => (
                  <div key={tx.id} className="py-2 flex items-center justify-between text-xs">
                    <div>
                      <p className="font-medium">{tx.payee_merchant}</p>
                      <p className="text-[11px] text-muted-foreground">
                        {formatDate(tx.date)} · {tx.status}
                      </p>
                    </div>
                    <span className={`font-mono font-semibold ${tx.direction === "credit" ? "text-emerald-500" : ""}`}>
                      {tx.direction === "credit" ? "+" : "-"}
                      {formatINR(tx.amount_minor / 100)}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </>
      ) : null}
    </div>
  );
}
