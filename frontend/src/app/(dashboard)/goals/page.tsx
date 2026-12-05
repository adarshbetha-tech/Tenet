"use client";

import * as React from "react";
import { Archive, CheckCircle2, Plus, Target } from "lucide-react";
import { toast } from "sonner";
import { useAuth } from "@/components/providers/auth-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import {
  ApiError,
  goalsApi,
  workspaceApi,
  type GoalRecord,
  type WorkspaceAccount,
} from "@/lib/api";
import { formatDate, formatINR } from "@/lib/utils";

export default function GoalsPage() {
  const { activeWorkspace } = useAuth();
  const [goals, setGoals] = React.useState<GoalRecord[]>([]);
  const [accounts, setAccounts] = React.useState<WorkspaceAccount[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [includeArchived, setIncludeArchived] = React.useState(false);

  const [name, setName] = React.useState("");
  const [targetInr, setTargetInr] = React.useState("");
  const [currentSavedInr, setCurrentSavedInr] = React.useState("");
  const [targetDate, setTargetDate] = React.useState("");
  const [priority, setPriority] = React.useState<"high" | "medium" | "low">("medium");
  const [creating, setCreating] = React.useState(false);

  const [contribAmounts, setContribAmounts] = React.useState<Record<string, string>>({});
  const [contribAccounts, setContribAccounts] = React.useState<Record<string, string>>({});
  const [contributingId, setContributingId] = React.useState<string | null>(null);

  const load = React.useCallback(async () => {
    if (!activeWorkspace) return;
    setLoading(true);
    setError(null);
    try {
      const [gList, accList] = await Promise.all([
        goalsApi.list(activeWorkspace.id, includeArchived),
        workspaceApi.getAccounts(activeWorkspace.id),
      ]);
      setGoals(gList);
      setAccounts(accList);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load goals.");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace, includeArchived]);

  React.useEffect(() => {
    void load();
  }, [load]);

  const handleCreateGoal = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeWorkspace) return;
    const rupees = Number(targetInr);
    if (!name.trim() || !Number.isFinite(rupees) || rupees <= 0 || !targetDate) {
      toast.error("Provide a goal name, positive INR target, and target date.");
      return;
    }
    setCreating(true);
    try {
      const savedRupees = Number(currentSavedInr || "0");
      await goalsApi.create(activeWorkspace.id, {
        name: name.trim(),
        target_amount_minor: Math.round(rupees * 100),
        current_amount_minor: Number.isFinite(savedRupees) && savedRupees > 0 ? Math.round(savedRupees * 100) : 0,
        target_date: targetDate,
        priority,
      });
      toast.success(`Created savings goal "${name.trim()}"`);
      setName("");
      setTargetInr("");
      setCurrentSavedInr("");
      setTargetDate("");
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Could not create goal.");
    } finally {
      setCreating(false);
    }
  };

  const handleContribute = async (goal: GoalRecord) => {
    if (!activeWorkspace) return;
    const amountRupees = Number(contribAmounts[goal.id] || "0");
    if (!Number.isFinite(amountRupees) || amountRupees <= 0) {
      toast.error("Enter a positive contribution amount in INR.");
      return;
    }
    const chosenAccount = contribAccounts[goal.id] || accounts[0]?.id;
    setContributingId(goal.id);
    try {
      await goalsApi.contribute(activeWorkspace.id, goal.id, {
        account_id: chosenAccount,
        amount_minor: Math.round(amountRupees * 100),
      });
      toast.success(`Contributed ${formatINR(amountRupees)} toward "${goal.name}"`);
      setContribAmounts((prev) => ({ ...prev, [goal.id]: "" }));
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Goal contribution failed.");
    } finally {
      setContributingId(null);
    }
  };

  const handleArchive = async (goal: GoalRecord) => {
    if (!activeWorkspace) return;
    try {
      await goalsApi.archive(activeWorkspace.id, goal.id);
      toast.success(`Archived "${goal.name}"`);
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Could not archive goal.");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <Target className="h-6 w-6 text-primary" />
            Financial & Savings Goals
          </h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Track milestones with atomic ledger contributions and completion pace derived from real savings.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={() => setIncludeArchived((v) => !v)}>
          {includeArchived ? "Hide Archived" : "Show Archived"}
        </Button>
      </div>

      {error && (
        <div role="alert" className="rounded-xl border border-destructive/40 bg-destructive/10 px-4 py-3 text-xs text-destructive">
          {error}
        </div>
      )}

      <Card className="p-5 space-y-4">
        <h2 className="text-sm font-semibold flex items-center gap-1.5">
          <Plus className="h-4 w-4 text-primary" /> Create Savings Goal
        </h2>
        <form onSubmit={handleCreateGoal} className="grid grid-cols-1 sm:grid-cols-6 gap-3 items-end">
          <div className="sm:col-span-2 space-y-1">
            <label htmlFor="goal-name" className="text-[11px] font-medium text-muted-foreground">Goal Name</label>
            <Input
              id="goal-name"
              placeholder="Enter savings goal name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="h-9 text-xs"
            />
          </div>
          <div className="space-y-1">
            <label htmlFor="goal-target" className="text-[11px] font-medium text-muted-foreground">Target (INR ₹)</label>
            <Input
              id="goal-target"
              type="number"
              min="1"
              step="1"
              placeholder="Enter target amount (INR)"
              value={targetInr}
              onChange={(e) => setTargetInr(e.target.value)}
              className="h-9 text-xs font-mono"
            />
          </div>
          <div className="space-y-1">
            <label htmlFor="goal-saved" className="text-[11px] font-medium text-muted-foreground">Saved Now (INR ₹)</label>
            <Input
              id="goal-saved"
              type="number"
              min="0"
              step="1"
              placeholder="0"
              value={currentSavedInr}
              onChange={(e) => setCurrentSavedInr(e.target.value)}
              className="h-9 text-xs font-mono"
            />
          </div>
          <div className="space-y-1">
            <label htmlFor="goal-date" className="text-[11px] font-medium text-muted-foreground">Target Date</label>
            <Input
              id="goal-date"
              type="date"
              value={targetDate}
              onChange={(e) => setTargetDate(e.target.value)}
              className="h-9 text-xs"
            />
          </div>
          <div className="flex gap-2 items-end">
            <div className="space-y-1 flex-1">
              <label htmlFor="goal-priority" className="text-[11px] font-medium text-muted-foreground">Priority</label>
              <select
                id="goal-priority"
                value={priority}
                onChange={(e) => setPriority(e.target.value as "high" | "medium" | "low")}
                className="w-full h-9 rounded-lg border border-input bg-background px-2.5 text-xs"
              >
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </select>
            </div>
            <Button type="submit" size="sm" className="h-9" disabled={creating}>
              {creating ? "Creating..." : "Add Goal"}
            </Button>
          </div>
        </form>
      </Card>

      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <Skeleton className="h-44 rounded-xl" />
          <Skeleton className="h-44 rounded-xl" />
        </div>
      ) : goals.length === 0 ? (
        <EmptyState
          icon={Target}
          title="No savings goals yet"
          description="Create a goal above and fund it atomically from any active workspace account."
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {goals.map((g) => (
            <Card key={g.id} className="p-5 space-y-4">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2">
                    <h3 className="text-base font-semibold">{g.name}</h3>
                    <Badge variant={g.priority === "high" ? "destructive" : "outline"} className="text-[10px]">
                      {g.priority}
                    </Badge>
                    <Badge
                      variant={
                        g.status === "achieved"
                          ? "income"
                          : g.status === "on_track"
                          ? "default"
                          : "warning"
                      }
                      className="text-[10px]"
                    >
                      {g.status === "achieved" ? (
                        <span className="inline-flex items-center gap-1">
                          <CheckCircle2 className="h-3 w-3" /> Achieved
                        </span>
                      ) : g.status === "on_track" ? (
                        "On Track"
                      ) : (
                        "Delayed Pace"
                      )}
                    </Badge>
                  </div>
                  <p className="text-[11px] text-muted-foreground mt-0.5">
                    Target: {formatDate(g.target_date)} ({g.days_remaining}d left)
                    {g.estimated_completion_date ? ` · Est. finish ${formatDate(g.estimated_completion_date)}` : ""}
                  </p>
                </div>
                {g.is_active && (
                  <Button variant="ghost" size="sm" onClick={() => void handleArchive(g)} title="Archive goal">
                    <Archive className="h-3.5 w-3.5" />
                  </Button>
                )}
              </div>

              <div className="space-y-1.5">
                <div className="flex items-center justify-between text-xs tabular-nums">
                  <span className="font-mono font-semibold">{formatINR(g.current_amount_minor / 100)}</span>
                  <span className="text-muted-foreground">
                    of {formatINR(g.target_amount_minor / 100)} ({g.progress_percentage.toFixed(1)}%)
                  </span>
                </div>
                <div className="h-2.5 w-full rounded-full bg-secondary overflow-hidden">
                  <div
                    className="h-full rounded-full bg-primary transition-all duration-500"
                    style={{ width: `${Math.min(100, g.progress_percentage)}%` }}
                  />
                </div>
                <p className="text-[11px] text-muted-foreground">
                  Needed: {formatINR(g.required_monthly_contribution_minor / 100)}/mo · Workspace avg savings:{" "}
                  {formatINR(g.projected_monthly_savings_minor / 100)}/mo
                </p>
              </div>

              {g.is_active && !g.is_achieved && accounts.length > 0 && (
                <div className="pt-2 border-t border-border flex flex-wrap gap-2 items-center">
                  <select
                    aria-label={`Account for ${g.name}`}
                    value={contribAccounts[g.id] || accounts[0]?.id || ""}
                    onChange={(e) =>
                      setContribAccounts((prev) => ({ ...prev, [g.id]: e.target.value }))
                    }
                    className="h-8 rounded-lg border border-input bg-background px-2 text-xs max-w-[160px]"
                  >
                    {accounts.map((acc) => (
                      <option key={acc.id} value={acc.id}>
                        {acc.account_name} ({formatINR(acc.available_balance_minor / 100)})
                      </option>
                    ))}
                  </select>
                  <Input
                    type="number"
                    min="1"
                    step="1"
                    placeholder="Amount ₹"
                    value={contribAmounts[g.id] || ""}
                    onChange={(e) =>
                      setContribAmounts((prev) => ({ ...prev, [g.id]: e.target.value }))
                    }
                    className="h-8 w-28 text-xs font-mono"
                  />
                  <Button
                    size="sm"
                    className="h-8"
                    disabled={contributingId === g.id}
                    onClick={() => void handleContribute(g)}
                  >
                    {contributingId === g.id ? "Posting..." : "Contribute"}
                  </Button>
                </div>
              )}
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
