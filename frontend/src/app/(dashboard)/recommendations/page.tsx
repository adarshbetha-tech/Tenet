"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowRight, Lightbulb, RefreshCw } from "lucide-react";
import { toast } from "sonner";
import { useAuth } from "@/components/providers/auth-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";
import {
  analyticsApi,
  ApiError,
  budgetsApi,
  goalsApi,
  type RecommendationItem,
} from "@/lib/api";

function routeForRecommendation(type: string): string {
  switch (type) {
    case "budget_adjustment":
      return "/budgets";
    case "goal_contribution":
    case "goal_suggestion":
      return "/goals";
    case "anomaly_review":
      return "/unusual-spending";
    case "cashflow_warning":
      return "/forecasts";
    default:
      return "/insights";
  }
}

export default function RecommendationsPage() {
  const { activeWorkspace } = useAuth();
  const [items, setItems] = React.useState<RecommendationItem[]>([]);
  const [severityFilter, setSeverityFilter] = React.useState<string>("all");
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [applyingId, setApplyingId] = React.useState<string | null>(null);

  const load = React.useCallback(async () => {
    if (!activeWorkspace) return;
    setLoading(true);
    setError(null);
    try {
      const res = await analyticsApi.getRecommendations(activeWorkspace.id);
      setItems(res.recommendations || []);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load recommendations.");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace]);

  React.useEffect(() => {
    void load();
  }, [load]);

  const handleQuickApplyBudget = async (rec: RecommendationItem) => {
    if (!activeWorkspace || !rec.recommended_budget_minor) return;
    setApplyingId(rec.id);
    try {
      await budgetsApi.createOrUpdate(activeWorkspace.id, {
        category_id: rec.category_id || null,
        monthly_limit_minor: rec.recommended_budget_minor,
      });
      toast.success(`Updated budget target for ${rec.category_name || "Monthly Overall"}`);
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Could not apply recommended budget.");
    } finally {
      setApplyingId(null);
    }
  };

  const handleConfirmSuggestedGoal = async (rec: RecommendationItem) => {
    if (!activeWorkspace || !rec.suggested_goal) return;
    setApplyingId(rec.id);
    try {
      await goalsApi.create(activeWorkspace.id, {
        name: rec.suggested_goal.name,
        target_amount_minor: rec.suggested_goal.target_amount_minor,
        target_date: rec.suggested_goal.target_date,
        priority: rec.suggested_goal.priority,
      });
      toast.success(`Created savings goal "${rec.suggested_goal.name}"`);
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Could not create recommended goal.");
    } finally {
      setApplyingId(null);
    }
  };

  const filtered = items.filter((r) => severityFilter === "all" || r.severity === severityFilter);

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <Lightbulb className="h-6 w-6 text-primary" />
            Personalized Recommendations
          </h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Deterministic, explainable action items derived directly from verified budgets, goals, anomalies, and cash-flow trajectories.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <select
            aria-label="Filter severity"
            value={severityFilter}
            onChange={(e) => setSeverityFilter(e.target.value)}
            className="h-9 rounded-lg border border-input bg-background px-3 text-xs"
          >
            <option value="all">All Severities</option>
            <option value="high">High</option>
            <option value="warning">Warning</option>
            <option value="info">Info</option>
            <option value="success">Healthy</option>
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

      {loading ? (
        <div className="space-y-3">
          <Skeleton className="h-28 rounded-xl" />
          <Skeleton className="h-28 rounded-xl" />
        </div>
      ) : filtered.length === 0 ? (
        <EmptyState
          icon={Lightbulb}
          title="No recommendations in this filter"
          description="As workspace spending, budgets, goals, and forecasts accumulate data, explainable recommendations appear here."
        />
      ) : (
        <div className="space-y-4">
          {filtered.map((rec) => (
            <Card key={rec.id} className="p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div className="space-y-1.5">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge
                    variant={
                      rec.severity === "high"
                        ? "destructive"
                        : rec.severity === "warning"
                        ? "warning"
                        : rec.severity === "success"
                        ? "income"
                        : "outline"
                    }
                    className="text-[10px] uppercase"
                  >
                    {rec.severity}
                  </Badge>
                  <Badge variant="outline" className="text-[10px] font-mono">
                    {rec.type}
                  </Badge>
                  <h2 className="text-sm font-semibold">{rec.title}</h2>
                </div>
                <p className="text-xs text-foreground/90">{rec.description}</p>
                <p className="text-[11px] text-muted-foreground">Why you see this: {rec.rationale}</p>
              </div>

              <div className="flex items-center gap-2 shrink-0">
                {rec.type === "budget_adjustment" && rec.recommended_budget_minor && activeWorkspace?.workspace_type === "personal" && (
                  <Button
                    size="sm"
                    disabled={applyingId === rec.id}
                    onClick={() => void handleQuickApplyBudget(rec)}
                  >
                    {applyingId === rec.id ? "Applying..." : "Apply Suggested Limit"}
                  </Button>
                )}
                {rec.suggested_goal && (
                  <Button
                    size="sm"
                    disabled={applyingId === rec.id}
                    onClick={() => void handleConfirmSuggestedGoal(rec)}
                  >
                    {applyingId === rec.id ? "Creating..." : "Confirm & Create Goal"}
                  </Button>
                )}
                <Link href={routeForRecommendation(rec.type)}>
                  <Button variant="outline" size="sm" className="gap-1">
                    {rec.action_label || "Open"} <ArrowRight className="h-3.5 w-3.5" />
                  </Button>
                </Link>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
