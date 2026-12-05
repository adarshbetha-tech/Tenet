"use client";

import * as React from "react";
import { Archive, BellRing, PiggyBank, Plus, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { useAuth } from "@/components/providers/auth-provider";
import { Badge } from "@/components/ui/badge";
import { BudgetBar } from "@/components/ui/budget-bar";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { WorkspaceRestrictedCard } from "@/components/workspace/workspace-guard";
import {
  ApiError,
  budgetsApi,
  transactionsApi,
  type BudgetSuggestionItem,
  type BudgetsListResponse,
  type CategoryRecord,
} from "@/lib/api";
import { formatINR } from "@/lib/utils";

export default function BudgetsPage() {
  const { activeWorkspace } = useAuth();
  const [data, setData] = React.useState<BudgetsListResponse | null>(null);
  const [suggestions, setSuggestions] = React.useState<BudgetSuggestionItem[]>([]);
  const [categories, setCategories] = React.useState<CategoryRecord[]>([]);
  const [includeArchived, setIncludeArchived] = React.useState(false);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  const [categoryId, setCategoryId] = React.useState<string>("");
  const [limitInr, setLimitInr] = React.useState("");
  const [warnPct, setWarnPct] = React.useState("80");
  const [critPct, setCritPct] = React.useState("100");
  const [submitting, setSubmitting] = React.useState(false);

  const load = React.useCallback(async () => {
    if (!activeWorkspace || activeWorkspace.workspace_type !== "personal") {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const [budgetRes, suggRes, catRes] = await Promise.all([
        budgetsApi.list(activeWorkspace.id, includeArchived),
        budgetsApi.suggestions(activeWorkspace.id),
        transactionsApi.getCategories(activeWorkspace.id),
      ]);
      setData(budgetRes);
      setSuggestions(suggRes.suggestions || []);
      setCategories((catRes || []).filter((c) => !c.is_income));
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load budgets.");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace, includeArchived]);

  React.useEffect(() => {
    void load();
  }, [load]);

  if (activeWorkspace && activeWorkspace.workspace_type !== "personal") {
    return (
      <WorkspaceRestrictedCard
        title="Budgets"
        allowedWorkspaces={["personal"]}
        activeWorkspace={activeWorkspace}
      />
    );
  }

  const handleSaveBudget = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeWorkspace) return;
    const rupees = Number(limitInr);
    if (!Number.isFinite(rupees) || rupees <= 0) {
      toast.error("Enter a valid positive budget amount in INR.");
      return;
    }
    setSubmitting(true);
    try {
      await budgetsApi.createOrUpdate(activeWorkspace.id, {
        category_id: categoryId || null,
        monthly_limit_minor: Math.round(rupees * 100),
        warning_threshold_pct: Math.min(100, Math.max(1, Number(warnPct) || 80)),
        critical_threshold_pct: Math.min(200, Math.max(1, Number(critPct) || 100)),
      });
      toast.success("Budget saved and alert thresholds synced.");
      setLimitInr("");
      setCategoryId("");
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Could not save budget.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleApplySuggestion = async (s: BudgetSuggestionItem) => {
    if (!activeWorkspace) return;
    try {
      await budgetsApi.createOrUpdate(activeWorkspace.id, {
        category_id: s.category_id,
        monthly_limit_minor: s.suggested_budget_minor,
      });
      toast.success(`Applied suggested budget for ${s.category_name}`);
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to apply suggestion");
    }
  };

  const handleArchive = async (budgetId: string, label: string) => {
    if (!activeWorkspace) return;
    try {
      await budgetsApi.archive(activeWorkspace.id, budgetId);
      toast.success(`Archived ${label}`);
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to archive budget");
    }
  };

  const handleEvaluateAlerts = async () => {
    if (!activeWorkspace) return;
    try {
      const res = await budgetsApi.evaluateAlerts(activeWorkspace.id);
      toast.success(`Evaluated budgets (${res.triggered_count} new alert(s) triggered).`);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Could not evaluate alerts.");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <PiggyBank className="h-6 w-6 text-primary" />
            Monthly & Category Budgets
          </h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Track monthly burn vs. limits with 80%/100% alerts and adaptive median-based suggestions.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => setIncludeArchived((v) => !v)}
          >
            {includeArchived ? "Hide Archived" : "Show Archived"}
          </Button>
          <Button variant="outline" size="sm" onClick={() => void handleEvaluateAlerts()} className="gap-1.5">
            <BellRing className="h-3.5 w-3.5" /> Evaluate Alerts
          </Button>
        </div>
      </div>

      {error && (
        <div role="alert" className="rounded-xl border border-destructive/40 bg-destructive/10 px-4 py-3 text-xs text-destructive">
          {error}
        </div>
      )}

      {data && (
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <Card className="p-4 space-y-1">
            <p className="text-[11px] font-mono uppercase text-muted-foreground">Total Budgeted ({data.month})</p>
            <p className="text-2xl font-bold font-mono tabular-nums">{formatINR(data.summary.total_budgeted_minor / 100)}</p>
            <p className="text-[11px] text-muted-foreground">
              Day {data.elapsed_days} of {data.days_in_month} ({data.remaining_days} left)
            </p>
          </Card>
          <Card className="p-4 space-y-1">
            <p className="text-[11px] font-mono uppercase text-muted-foreground">Month-to-Date Spend</p>
            <p className="text-2xl font-bold font-mono tabular-nums">{formatINR(data.summary.total_spent_minor / 100)}</p>
            <p className="text-[11px] text-muted-foreground">
              {data.summary.overall_percentage.toFixed(1)}% utilized
            </p>
          </Card>
          <Card className="p-4 space-y-1">
            <p className="text-[11px] font-mono uppercase text-muted-foreground">Remaining & Daily Safe Cap</p>
            <p className="text-2xl font-bold font-mono tabular-nums text-emerald-500">
              {formatINR(data.summary.total_remaining_minor / 100)}
            </p>
            <p className="text-[11px] text-muted-foreground">
              Daily allowance: {formatINR(data.summary.suggested_daily_limit_minor / 100)}/day
            </p>
          </Card>
        </div>
      )}

      <Card className="p-5 space-y-4">
        <h2 className="text-sm font-semibold flex items-center gap-1.5">
          <Plus className="h-4 w-4 text-primary" /> Create or Update Budget
        </h2>
        <form onSubmit={handleSaveBudget} className="grid grid-cols-1 sm:grid-cols-5 gap-3 items-end">
          <div className="sm:col-span-2 space-y-1">
            <label htmlFor="budget-cat" className="text-[11px] font-medium text-muted-foreground">
              Scope (Overall or Category)
            </label>
            <select
              id="budget-cat"
              value={categoryId}
              onChange={(e) => setCategoryId(e.target.value)}
              className="w-full h-9 rounded-lg border border-input bg-background px-3 text-xs"
            >
              <option value="">Monthly Overall Budget</option>
              {categories.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </div>
          <div className="space-y-1">
            <label htmlFor="budget-limit" className="text-[11px] font-medium text-muted-foreground">
              Limit (INR ₹)
            </label>
            <Input
              id="budget-limit"
              type="number"
              min="1"
              step="1"
              placeholder="Enter monthly budget limit (INR)"
              value={limitInr}
              onChange={(e) => setLimitInr(e.target.value)}
              className="h-9 text-xs font-mono"
            />
          </div>
          <div className="grid grid-cols-2 gap-2">
            <div className="space-y-1">
              <label htmlFor="budget-warn" className="text-[11px] font-medium text-muted-foreground">Warn %</label>
              <Input
                id="budget-warn"
                type="number"
                min="1"
                max="100"
                value={warnPct}
                onChange={(e) => setWarnPct(e.target.value)}
                className="h-9 text-xs font-mono"
              />
            </div>
            <div className="space-y-1">
              <label htmlFor="budget-crit" className="text-[11px] font-medium text-muted-foreground">Crit %</label>
              <Input
                id="budget-crit"
                type="number"
                min="1"
                max="200"
                value={critPct}
                onChange={(e) => setCritPct(e.target.value)}
                className="h-9 text-xs font-mono"
              />
            </div>
          </div>
          <Button type="submit" size="sm" className="h-9" disabled={submitting}>
            {submitting ? "Saving..." : "Save Budget"}
          </Button>
        </form>
      </Card>

      {loading ? (
        <div className="space-y-3">
          <Skeleton className="h-24 rounded-xl" />
          <Skeleton className="h-24 rounded-xl" />
        </div>
      ) : !data || (!data.monthly_budget && data.items.length === 0) ? (
        <EmptyState
          icon={PiggyBank}
          title="No budgets configured yet"
          description="Set a Monthly Overall budget or category limit above to track spend utilization in real time."
        />
      ) : (
        <div className="space-y-4">
          {data.monthly_budget && (
            <Card className="p-5 space-y-3 border-primary/30">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Badge variant="default">Monthly Overall</Badge>
                  <Badge variant={data.monthly_budget.status === "over_budget" ? "destructive" : "outline"}>
                    Projected: {formatINR(data.monthly_budget.projected_month_end_minor / 100)}
                  </Badge>
                </div>
                {data.monthly_budget.id && (
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => void handleArchive(data.monthly_budget!.id!, "Monthly Overall")}
                  >
                    <Archive className="h-3.5 w-3.5 mr-1" /> Archive
                  </Button>
                )}
              </div>
              <BudgetBar
                category={data.monthly_budget.name}
                spent={data.monthly_budget.current_spent_minor / 100}
                allocated={data.monthly_budget.monthly_limit_minor / 100}
              />
            </Card>
          )}

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {data.items.map((b) => (
              <Card key={b.id || b.category_id || b.name} className="p-5 space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5">
                    <Badge variant={b.is_explicit_budget ? "secondary" : "outline"}>
                      {b.is_explicit_budget ? "Custom" : "Default"}
                    </Badge>
                    <Badge variant={b.status === "over_budget" ? "destructive" : b.status === "warning" ? "warning" : "outline"}>
                      Risk: {b.overspending_risk}
                    </Badge>
                  </div>
                  {b.id && (
                    <Button
                      variant="ghost"
                      size="sm"
                      aria-label={`Archive ${b.category_name} budget`}
                      title={`Archive ${b.category_name} budget`}
                      onClick={() => void handleArchive(b.id!, b.category_name)}
                    >
                      <Archive className="h-3.5 w-3.5" aria-hidden="true" />
                    </Button>
                  )}
                </div>
                <BudgetBar
                  category={b.category_name}
                  spent={b.current_spent_minor / 100}
                  allocated={b.monthly_limit_minor / 100}
                />
                <div className="flex items-center justify-between text-[11px] text-muted-foreground">
                  <span>Projected EOM: {formatINR(b.projected_month_end_minor / 100)}</span>
                  <span>Daily Cap: {formatINR(b.suggested_daily_limit_minor / 100)}/d</span>
                </div>
              </Card>
            ))}
          </div>
        </div>
      )}

      {suggestions.length > 0 && (
        <Card className="p-5 space-y-3">
          <h2 className="text-sm font-semibold flex items-center gap-1.5">
            <Sparkles className="h-4 w-4 text-primary" /> Adaptive 90-Day Budget Suggestions
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {suggestions.map((s) => (
              <div
                key={s.category_id}
                className="rounded-xl border border-border p-3.5 flex items-center justify-between gap-3"
              >
                <div className="space-y-0.5">
                  <p className="text-xs font-semibold">{s.category_name}</p>
                  <p className="text-[11px] text-muted-foreground">{s.rationale}</p>
                  <p className="text-xs font-mono text-primary">
                    Suggested: {formatINR(s.suggested_budget_minor / 100)}
                  </p>
                </div>
                <Button size="sm" variant="outline" onClick={() => void handleApplySuggestion(s)}>
                  Apply
                </Button>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}
