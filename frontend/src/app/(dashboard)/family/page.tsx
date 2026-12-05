"use client";

import * as React from "react";
import Link from "next/link";
import { toast } from "sonner";
import {
  CheckCircle2,
  Coins,
  Plus,
  RefreshCw,
  ShieldCheck,
  UserPlus,
  Users,
  Wallet,
} from "lucide-react";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/ui/empty-state";
import { useAuth } from "@/components/providers/auth-provider";
import { ApiError, familyApi, type FamilyOverviewResponse } from "@/lib/api";
import { formatAccountTypeLabel } from "@/lib/account-types";
import { formatDate, formatINR } from "@/lib/utils";

export default function FamilyFinancePage() {
  const { user, activeWorkspace } = useAuth();
  const [data, setData] = React.useState<FamilyOverviewResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  // Add Member form
  const [memberName, setMemberName] = React.useState("");
  const [memberRole, setMemberRole] = React.useState("spouse");
  const [memberTargetInr, setMemberTargetInr] = React.useState("");
  const [addingMember, setAddingMember] = React.useState(false);

  // Add Shared Expense form
  const [expTitle, setExpTitle] = React.useState("");
  const [expCategory, setExpCategory] = React.useState("Household");
  const [expAmountInr, setExpAmountInr] = React.useState("");
  const [expAccountId, setExpAccountId] = React.useState("");
  const [expMembersCsv, setExpMembersCsv] = React.useState("");
  const [creatingExpense, setCreatingExpense] = React.useState(false);

  const [recordingId, setRecordingId] = React.useState<string | null>(null);

  const load = React.useCallback(async () => {
    if (!activeWorkspace) return;
    setLoading(true);
    setError(null);
    try {
      const ov = await familyApi.getOverview(activeWorkspace.id);
      setData(ov);
      if (!expMembersCsv && user?.full_name) {
        setExpMembersCsv(user.full_name);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load Family Finance data.");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace, expMembersCsv, user?.full_name]);

  React.useEffect(() => {
    void load();
  }, [load]);

  const handleAddMember = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeWorkspace || memberName.trim().length < 2) return;
    setAddingMember(true);
    try {
      const targetMinor = Math.max(0, Math.round((Number.parseFloat(memberTargetInr || "0") || 0) * 100));
      await familyApi.addMember(activeWorkspace.id, {
        full_name: memberName.trim(),
        role: memberRole,
        monthly_contribution_target_minor: targetMinor,
      });
      toast.success(`Added ${memberName.trim()} to Family tracking.`);
      setMemberName("");
      setMemberTargetInr("");
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Could not add member.");
    } finally {
      setAddingMember(false);
    }
  };

  const handleCreateSharedExpense = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeWorkspace) return;
    const totalMinor = Math.round((Number.parseFloat(expAmountInr || "0") || 0) * 100);
    if (totalMinor <= 0) {
      toast.error("Enter a valid positive expense amount.");
      return;
    }
    const memberNames = expMembersCsv
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    if (memberNames.length === 0) {
      toast.error("Enter at least one family member name (comma-separated).");
      return;
    }

    setCreatingExpense(true);
    try {
      await familyApi.createSharedExpense(activeWorkspace.id, {
        title: expTitle.trim(),
        category_name: expCategory.trim() || "Household",
        total_amount_minor: totalMinor,
        account_id: expAccountId || null,
        split_mode: "equal",
        shares: memberNames.map((name) => ({
          member_name: name,
          member_role: name.toLowerCase() === (user?.full_name || "").toLowerCase() ? "owner" : "member",
          already_contributed_minor: 0,
        })),
      });
      toast.success("Shared expense split across family members.");
      setExpTitle("");
      setExpAmountInr("");
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Could not create shared expense.");
    } finally {
      setCreatingExpense(false);
    }
  };

  const handleRecordContribution = async (contribId: string, remainingMinor: number) => {
    if (!activeWorkspace || remainingMinor <= 0) return;
    setRecordingId(contribId);
    try {
      await familyApi.recordContribution(activeWorkspace.id, contribId, remainingMinor, "Settled from Family Hub");
      toast.success("Contribution recorded.");
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Could not record contribution.");
    } finally {
      setRecordingId(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <Users className="h-6 w-6 text-primary" />
            Family &amp; Joint Finance
          </h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Track family/joint bank accounts, household members, shared expenses, and individual contribution settlements.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Link href="/accounts">
            <Button size="xs" variant="outline">
              Classify Family / Joint Accounts
            </Button>
          </Link>
          <Link href="/parent">
            <Button size="xs" variant="outline" className="gap-1">
              <ShieldCheck className="h-3.5 w-3.5" /> Parent Controls
            </Button>
          </Link>
          <Button size="xs" variant="outline" onClick={() => void load()} disabled={loading} className="gap-1">
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
          </Button>
        </div>
      </div>

      {error && (
        <Card className="p-4 border-destructive/40 bg-destructive/10 text-destructive text-xs">
          {error}
        </Card>
      )}

      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          <Skeleton className="h-28 rounded-xl" />
          <Skeleton className="h-28 rounded-xl" />
          <Skeleton className="h-28 rounded-xl" />
          <Skeleton className="h-28 rounded-xl" />
        </div>
      ) : data && (
        <>
          {/* KPI Summary */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <Card className="p-4 space-y-1">
              <p className="text-[11px] uppercase tracking-wider text-muted-foreground font-semibold">
                Family &amp; Joint Balance
              </p>
              <p className="text-2xl font-bold font-mono tabular-nums">
                {formatINR(data.family_balance)}
              </p>
              <p className="text-[11px] text-muted-foreground">
                Across {data.summary.shared_accounts_count} classified account(s)
              </p>
            </Card>
            <Card className="p-4 space-y-1">
              <p className="text-[11px] uppercase tracking-wider text-muted-foreground font-semibold">
                Shared Expenses
              </p>
              <p className="text-2xl font-bold font-mono tabular-nums">
                {formatINR(data.summary.total_shared_expenses)}
              </p>
              <p className="text-[11px] text-muted-foreground">
                {data.shared_expenses.length} tracked expense(s)
              </p>
            </Card>
            <Card className="p-4 space-y-1">
              <p className="text-[11px] uppercase tracking-wider text-muted-foreground font-semibold">
                Contributed So Far
              </p>
              <p className="text-2xl font-bold font-mono tabular-nums text-emerald-500">
                {formatINR(data.summary.total_contributed)}
              </p>
              <p className="text-[11px] text-muted-foreground">
                {data.summary.members_tracked} member(s) tracked
              </p>
            </Card>
            <Card className="p-4 space-y-1">
              <p className="text-[11px] uppercase tracking-wider text-muted-foreground font-semibold">
                Pending Contributions
              </p>
              <p className="text-2xl font-bold font-mono tabular-nums text-amber-500">
                {formatINR(data.summary.total_pending)}
              </p>
              <p className="text-[11px] text-muted-foreground">
                Outstanding household splits
              </p>
            </Card>
          </div>

          {/* Shared Accounts + Member Contributions */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            <Card className="lg:col-span-5 p-5 space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold flex items-center gap-2">
                  <Wallet className="h-4 w-4 text-primary" /> Family &amp; Joint Accounts
                </h2>
                <Link href="/accounts" className="text-xs text-primary hover:underline">
                  Manage
                </Link>
              </div>
              {data.shared_accounts.length === 0 ? (
                <p className="text-xs text-muted-foreground py-3">
                  No accounts classified as Family or Joint yet. Reclassify an account under{" "}
                  <Link href="/accounts" className="text-primary underline">
                    Bank Accounts
                  </Link>
                  .
                </p>
              ) : (
                <div className="space-y-2.5">
                  {data.shared_accounts.map((acc) => (
                    <div
                      key={acc.id}
                      className="rounded-xl border border-border p-3 flex items-center justify-between gap-2"
                    >
                      <div className="min-w-0">
                        <p className="text-xs font-semibold truncate">{acc.account_name}</p>
                        <p className="text-[11px] text-muted-foreground font-mono">
                          {acc.bank_name} &bull; {acc.account_number_mask} &bull;{" "}
                          {formatAccountTypeLabel(acc.account_type)}
                        </p>
                      </div>
                      <div className="text-right shrink-0">
                        <p className="text-xs font-bold font-mono tabular-nums">
                          {formatINR(acc.posted_balance_minor / 100)}
                        </p>
                        <Badge variant="outline" className="text-[10px] capitalize">
                          {acc.ownership_type || "family"}
                        </Badge>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              <div className="pt-3 border-t border-border space-y-3">
                <h3 className="text-xs font-semibold flex items-center gap-1.5">
                  <UserPlus className="h-3.5 w-3.5 text-primary" /> Add Member Contribution Target
                </h3>
                <form onSubmit={handleAddMember} className="space-y-2">
                  <div className="grid grid-cols-2 gap-2">
                    <Input
                      value={memberName}
                      onChange={(e) => setMemberName(e.target.value)}
                      placeholder="Enter member name"
                      required
                    />
                    <select
                      value={memberRole}
                      onChange={(e) => setMemberRole(e.target.value)}
                      className="h-9 rounded-lg border border-input bg-background px-2 text-xs"
                    >
                      <option value="spouse">Spouse / Partner</option>
                      <option value="parent">Parent</option>
                      <option value="member">Family Member</option>
                      <option value="dependent">Dependent</option>
                    </select>
                  </div>
                  <div className="flex gap-2">
                    <Input
                      type="number"
                      min="0"
                      step="0.01"
                      value={memberTargetInr}
                      onChange={(e) => setMemberTargetInr(e.target.value)}
                      placeholder="Enter monthly contribution target (INR)"
                    />
                    <Button type="submit" size="sm" disabled={addingMember}>
                      {addingMember ? "Adding..." : "Add"}
                    </Button>
                  </div>
                </form>
              </div>
            </Card>

            {/* Record Shared Expense + Member Contribution Summary */}
            <Card className="lg:col-span-7 p-5 space-y-5">
              <div>
                <h2 className="text-sm font-semibold flex items-center gap-2">
                  <Plus className="h-4 w-4 text-primary" /> Record Shared Family Expense
                </h2>
                <p className="text-xs text-muted-foreground mt-0.5">
                  Automatically splits the expense equally across listed members in exact paise precision.
                </p>
              </div>

              <form onSubmit={handleCreateSharedExpense} className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <Input
                  value={expTitle}
                  onChange={(e) => setExpTitle(e.target.value)}
                  placeholder="Enter shared expense title"
                  required
                />
                <Input
                  type="number"
                  min="1"
                  step="0.01"
                  value={expAmountInr}
                  onChange={(e) => setExpAmountInr(e.target.value)}
                  placeholder="Enter total expense amount (INR)"
                  required
                />
                <Input
                  value={expCategory}
                  onChange={(e) => setExpCategory(e.target.value)}
                  placeholder="Enter expense category"
                />
                <select
                  value={expAccountId}
                  onChange={(e) => setExpAccountId(e.target.value)}
                  className="h-9 rounded-lg border border-input bg-background px-2.5 text-xs"
                >
                  <option value="">No specific account linked</option>
                  {data.shared_accounts.map((acc) => (
                    <option key={acc.id} value={acc.id}>
                      {acc.account_name} ({acc.account_number_mask})
                    </option>
                  ))}
                </select>
                <div className="sm:col-span-2 flex flex-col sm:flex-row gap-2">
                  <Input
                    value={expMembersCsv}
                    onChange={(e) => setExpMembersCsv(e.target.value)}
                    placeholder="Enter member names separated by commas"
                    required
                  />
                  <Button type="submit" size="sm" disabled={creatingExpense} className="shrink-0">
                    {creatingExpense ? "Splitting..." : "Split & Record"}
                  </Button>
                </div>
              </form>

              {/* Member Contribution Breakdown */}
              <div className="pt-3 border-t border-border space-y-2.5">
                <h3 className="text-xs font-semibold flex items-center gap-1.5">
                  <Coins className="h-3.5 w-3.5 text-primary" /> Member Contribution Summary
                </h3>
                {data.member_contributions_summary.length === 0 ? (
                  <p className="text-xs text-muted-foreground">
                    Add a member target or shared expense to track individual contributions.
                  </p>
                ) : (
                  <div className="space-y-2.5">
                    {data.member_contributions_summary.map((m) => {
                      const pct =
                        m.total_share_minor > 0
                          ? Math.min(100, Math.round((m.total_contributed_minor / m.total_share_minor) * 100))
                          : 100;
                      return (
                        <div key={m.member_name} className="space-y-1">
                          <div className="flex items-center justify-between text-xs">
                            <span className="font-medium">
                              {m.member_name}{" "}
                              <span className="text-[10px] text-muted-foreground capitalize">
                                ({m.member_role})
                              </span>
                            </span>
                            <span className="font-mono text-[11px]">
                              {formatINR(m.total_contributed)} / {formatINR(m.total_share)} ({pct}%)
                            </span>
                          </div>
                          <Progress value={pct} className="h-2" />
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            </Card>
          </div>

          {/* Shared Expenses List with Per-Member Settlement Buttons */}
          <Card className="p-5 space-y-4">
            <h2 className="text-sm font-semibold">Shared Expenses &amp; Member Settlements</h2>
            {data.shared_expenses.length === 0 ? (
              <EmptyState
                icon={Users}
                title="No shared expenses recorded yet"
                description="Use the form above to record household bills, groceries, rent, or shared travel expenses."
              />
            ) : (
              <div className="space-y-3">
                {data.shared_expenses.map((exp) => (
                  <div key={exp.id} className="rounded-xl border border-border p-4 space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="text-sm font-semibold">{exp.title}</span>
                          <Badge variant={exp.status === "settled" ? "secondary" : "outline"} className="text-[10px] capitalize">
                            {exp.status}
                          </Badge>
                        </div>
                        <p className="text-[11px] text-muted-foreground">
                          {exp.category_name} &bull; Paid by {exp.paid_by_name} &bull; {formatDate(exp.expense_date)}
                        </p>
                      </div>
                      <div className="text-right font-mono">
                        <p className="text-sm font-bold">{formatINR(exp.total_amount)}</p>
                        <p className="text-[11px] text-muted-foreground">
                          Settled: {formatINR(exp.contributed)}
                        </p>
                      </div>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
                      {exp.contributions.map((c) => (
                        <div
                          key={c.id}
                          className="rounded-lg bg-secondary/30 border border-border/60 p-2.5 flex items-center justify-between gap-2 text-xs"
                        >
                          <div className="min-w-0">
                            <p className="font-medium truncate">{c.member_name}</p>
                            <p className="text-[11px] font-mono text-muted-foreground">
                              {formatINR(c.contributed)} / {formatINR(c.target_share)}
                            </p>
                          </div>
                          {c.status === "settled" ? (
                            <Badge variant="secondary" className="text-[10px] gap-1 shrink-0">
                              <CheckCircle2 className="h-3 w-3 text-emerald-500" /> Settled
                            </Badge>
                          ) : (
                            <Button
                              size="xs"
                              variant="outline"
                              disabled={recordingId === c.id}
                              onClick={() => void handleRecordContribution(c.id, c.remaining_minor)}
                            >
                              {recordingId === c.id ? "Saving..." : "Mark Paid"}
                            </Button>
                          )}
                        </div>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </>
      )}
    </div>
  );
}
