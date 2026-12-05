"use client";

import * as React from "react";
import {
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Lightbulb,
  Loader2,
  PiggyBank,
  Sparkles,
  Target,
} from "lucide-react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  analyticsApi,
  ApiError,
  budgetsApi,
  goalsApi,
  type AnalyticsResponse,
  type BudgetSuggestionItem,
  type RecommendationItem,
  type WorkspaceSummary,
} from "@/lib/api";
import { formatINR } from "@/lib/utils";

const PIPELINE_STAGES = [
  "Statement / AA Feed",
  "Parsing & Validation",
  "Duplicate Guard",
  "ML Categorization",
  "Ledger Settlement",
  "Financial Intelligence",
];

export function AnalyzeSummaryStep({
  workspace,
  onBack,
  onFinish,
}: {
  workspace: WorkspaceSummary;
  onBack: () => void;
  onFinish: () => Promise<void> | void;
}) {
  const [analytics, setAnalytics] = React.useState<AnalyticsResponse | null>(null);
  const [recommendations, setRecommendations] = React.useState<RecommendationItem[]>([]);
  const [budgetSuggestions, setBudgetSuggestions] = React.useState<BudgetSuggestionItem[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [confirmingId, setConfirmingId] = React.useState<string | null>(null);
  const [confirmedIds, setConfirmedIds] = React.useState<string[]>([]);
  const [finishing, setFinishing] = React.useState(false);

  const loadAnalysis = React.useCallback(async () => {
    setLoading(true);
    try {
      const [an, rec, sugg] = await Promise.all([
        analyticsApi.getAnalytics(workspace.id, "monthly").catch(() => null),
        analyticsApi.getRecommendations(workspace.id).catch(() => ({ recommendations: [] })),
        workspace.workspace_type === "personal"
          ? budgetsApi.suggestions(workspace.id).catch(() => ({ suggestions: [] }))
          : Promise.resolve({ suggestions: [] }),
      ]);
      setAnalytics(an);
      setRecommendations(rec.recommendations || []);
      setBudgetSuggestions(sugg.suggestions || []);
    } finally {
      setLoading(false);
    }
  }, [workspace.id, workspace.workspace_type]);

  React.useEffect(() => {
    void loadAnalysis();
  }, [loadAnalysis]);

  const handleConfirmGoal = async (rec: RecommendationItem) => {
    if (!rec.suggested_goal) return;
    setConfirmingId(rec.id);
    try {
      await goalsApi.create(workspace.id, {
        name: rec.suggested_goal.name,
        target_amount_minor: rec.suggested_goal.target_amount_minor,
        target_date: rec.suggested_goal.target_date,
        priority: rec.suggested_goal.priority,
      });
      setConfirmedIds((prev) => [...prev, rec.id]);
      toast.success(`Goal "${rec.suggested_goal.name}" created with explicit confirmation.`);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Could not create recommended goal.");
    } finally {
      setConfirmingId(null);
    }
  };

  const handleConfirmBudget = async (s: BudgetSuggestionItem) => {
    const key = `sugg-${s.category_id}`;
    setConfirmingId(key);
    try {
      await budgetsApi.createOrUpdate(workspace.id, {
        category_id: s.category_id,
        monthly_limit_minor: s.suggested_budget_minor,
      });
      setConfirmedIds((prev) => [...prev, key]);
      toast.success(`Monthly budget set for ${s.category_name}.`);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Could not apply budget limit.");
    } finally {
      setConfirmingId(null);
    }
  };

  const handleOpenDashboard = async () => {
    setFinishing(true);
    try {
      await onFinish();
    } finally {
      setFinishing(false);
    }
  };

  return (
    <Card className="p-6 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-lg font-bold tracking-tight flex items-center gap-2">
            <Sparkles className="h-5 w-5 text-primary" />
            Automated Financial Intelligence Ready
          </h2>
          <p className="text-xs text-muted-foreground">
            Transactions inside <strong>{workspace.name}</strong> passed validation, deduplication, ML categorization, and deterministic ledger computation.
          </p>
        </div>
        <Badge variant="income" className="gap-1">
          <CheckCircle2 className="h-3 w-3" /> Pipeline Complete
        </Badge>
      </div>

      {/* Pipeline visual */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2">
        {PIPELINE_STAGES.map((stage) => (
          <div key={stage} className="rounded-xl border border-emerald-500/30 bg-emerald-500/5 px-3 py-2 text-[11px] font-medium flex items-center gap-1.5">
            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500 shrink-0" />
            <span className="truncate">{stage}</span>
          </div>
        ))}
      </div>

      {loading ? (
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <Skeleton className="h-24 rounded-xl" />
          <Skeleton className="h-24 rounded-xl" />
          <Skeleton className="h-24 rounded-xl" />
        </div>
      ) : (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
            <Card className="p-4 space-y-1 bg-secondary/20">
              <p className="text-[11px] text-muted-foreground">Settled Transactions</p>
              <p className="text-xl font-bold">{analytics?.transaction_count ?? 0}</p>
            </Card>
            <Card className="p-4 space-y-1 bg-secondary/20">
              <p className="text-[11px] text-muted-foreground">30d Inflows</p>
              <p className="text-xl font-bold text-emerald-600">{formatINR(analytics?.total_income_minor ?? 0)}</p>
            </Card>
            <Card className="p-4 space-y-1 bg-secondary/20">
              <p className="text-[11px] text-muted-foreground">30d Expenses</p>
              <p className="text-xl font-bold">{formatINR(analytics?.total_expenses_minor ?? 0)}</p>
            </Card>
            <Card className="p-4 space-y-1 bg-secondary/20">
              <p className="text-[11px] text-muted-foreground">Savings Rate</p>
              <p className="text-xl font-bold text-primary">
                {analytics?.savings_rate_pct !== null && analytics?.savings_rate_pct !== undefined
                  ? `${analytics.savings_rate_pct}%`
                  : "Pending Income"}
              </p>
            </Card>
          </div>

          {budgetSuggestions.length > 0 && (
            <div className="space-y-2.5">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground flex items-center gap-1.5">
                <PiggyBank className="h-4 w-4 text-primary" /> Recommended Category Budgets (Optional Confirmation)
              </h3>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {budgetSuggestions.slice(0, 4).map((s) => {
                  const key = `sugg-${s.category_id}`;
                  const done = confirmedIds.includes(key);
                  return (
                    <div key={key} className="rounded-xl border p-3.5 flex items-center justify-between gap-3 text-xs">
                      <div>
                        <p className="font-semibold">{s.category_name}</p>
                        <p className="text-muted-foreground">
                          Suggested monthly cap: <strong>{formatINR(s.suggested_budget_minor)}</strong>
                        </p>
                      </div>
                      <Button
                        size="xs"
                        variant={done ? "secondary" : "outline"}
                        disabled={done || confirmingId === key}
                        onClick={() => void handleConfirmBudget(s)}
                      >
                        {done ? "Applied" : confirmingId === key ? "Saving..." : "Confirm Budget"}
                      </Button>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {recommendations.length > 0 && (
            <div className="space-y-2.5">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground flex items-center gap-1.5">
                <Lightbulb className="h-4 w-4 text-primary" /> AI &amp; Goal Recommendations
              </h3>
              <div className="space-y-2">
                {recommendations.slice(0, 4).map((rec) => {
                  const done = confirmedIds.includes(rec.id);
                  return (
                    <div key={rec.id} className="rounded-xl border p-3.5 flex flex-wrap items-center justify-between gap-3 text-xs">
                      <div className="space-y-0.5 max-w-xl">
                        <p className="font-semibold">{rec.title}</p>
                        <p className="text-muted-foreground">{rec.description}</p>
                      </div>
                      {rec.suggested_goal && (
                        <Button
                          size="xs"
                          disabled={done || confirmingId === rec.id}
                          onClick={() => void handleConfirmGoal(rec)}
                          className="gap-1"
                        >
                          <Target className="h-3.5 w-3.5" />
                          {done ? "Goal Created" : confirmingId === rec.id ? "Creating..." : "Confirm & Create Goal"}
                        </Button>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </>
      )}

      <div className="flex items-center justify-between pt-2">
        <Button type="button" variant="outline" onClick={onBack} className="gap-1.5 rounded-xl">
          <ArrowLeft className="h-4 w-4" /> Back
        </Button>
        <Button type="button" onClick={() => void handleOpenDashboard()} disabled={finishing} className="gap-1.5 rounded-xl">
          {finishing && <Loader2 className="h-4 w-4 animate-spin" />}
          Open {workspace.workspace_type.charAt(0).toUpperCase() + workspace.workspace_type.slice(1)} Dashboard
          <ArrowRight className="h-4 w-4" />
        </Button>
      </div>
    </Card>
  );
}
