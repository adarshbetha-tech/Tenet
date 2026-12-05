"use client";

import * as React from "react";
import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  HeartPulse,
  Lightbulb,
  RefreshCw,
  Repeat,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import { useAuth } from "@/components/providers/auth-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";
import {
  analyticsApi,
  ApiError,
  proactiveApi,
  type AnomalyItem,
  type ForecastResponse,
  type HealthScoreResponse,
  type ProactiveInsightRecord,
  type RecommendationItem,
  type RecurringPatternItem,
} from "@/lib/api";
import { formatINR } from "@/lib/utils";

export default function InsightsPage() {
  const { activeWorkspace } = useAuth();
  const [health, setHealth] = React.useState<HealthScoreResponse | null>(null);
  const [forecast, setForecast] = React.useState<ForecastResponse | null>(null);
  const [anomalies, setAnomalies] = React.useState<AnomalyItem[]>([]);
  const [recurring, setRecurring] = React.useState<RecurringPatternItem[]>([]);
  const [recs, setRecs] = React.useState<RecommendationItem[]>([]);
  const [proactive, setProactive] = React.useState<ProactiveInsightRecord[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  const load = React.useCallback(async () => {
    if (!activeWorkspace) return;
    setLoading(true);
    setError(null);
    try {
      const [h, f, a, r, rec, pro] = await Promise.all([
        analyticsApi.getHealthScore(activeWorkspace.id),
        analyticsApi.getForecast(activeWorkspace.id),
        analyticsApi.getAnomalies(activeWorkspace.id, 30),
        analyticsApi.getRecurring(activeWorkspace.id),
        analyticsApi.getRecommendations(activeWorkspace.id),
        proactiveApi.getInsights(activeWorkspace.id, true).catch(() => ({ workspace_id: activeWorkspace.id, total: 0, insights: [] })),
      ]);
      setHealth(h);
      setForecast(f);
      setAnomalies(a.items || []);
      setRecurring(r || []);
      setRecs(rec.recommendations || []);
      setProactive(pro.insights || []);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load AI financial insights.");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace]);

  React.useEffect(() => {
    void load();
  }, [load]);

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <Sparkles className="h-6 w-6 text-primary" />
            AI Financial Insights
          </h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Deterministic workspace health score, anomaly signals, recurring rhythms, and cash-flow outlook.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={() => void load()} disabled={loading}>
          <RefreshCw className={`h-3.5 w-3.5 mr-1.5 ${loading ? "animate-spin" : ""}`} /> Refresh
        </Button>
      </div>

      {error && (
        <div role="alert" className="rounded-xl border border-destructive/40 bg-destructive/10 px-4 py-3 text-xs text-destructive">
          {error}
        </div>
      )}

      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <Skeleton className="h-44 rounded-xl" />
          <Skeleton className="h-44 rounded-xl" />
          <Skeleton className="h-44 rounded-xl" />
          <Skeleton className="h-44 rounded-xl" />
        </div>
      ) : (
        <>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <Card className="p-5 space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold flex items-center gap-1.5">
                  <HeartPulse className="h-4 w-4 text-primary" /> Financial Health Score
                </h2>
                {health?.score !== null && health?.score !== undefined && (
                  <Badge variant={health.score >= 70 ? "income" : health.score >= 45 ? "warning" : "destructive"}>
                    {health.score} / 100
                  </Badge>
                )}
              </div>

              {health?.status !== "ok" || health.score === null ? (
                <p className="text-xs text-muted-foreground">
                  {health?.message || "Record transactions in this workspace to unlock your 4-factor Financial Health Score."}
                </p>
              ) : (
                <div className="space-y-3">
                  {health.factors.map((f) => {
                    const pct = f.max_score > 0 ? Math.round((f.score / f.max_score) * 100) : 0;
                    return (
                      <div key={f.name} className="space-y-1">
                        <div className="flex items-center justify-between text-xs">
                          <span className="font-medium">
                            {f.name} {f.value ? <span className="text-muted-foreground">({f.value})</span> : null}
                          </span>
                          <span className="font-mono font-semibold">
                            {f.score} / {f.max_score}
                          </span>
                        </div>
                        <div className="h-2 w-full rounded-full bg-secondary overflow-hidden">
                          <div className="h-full rounded-full bg-primary" style={{ width: `${pct}%` }} />
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </Card>

            <Card className="p-5 space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold flex items-center gap-1.5">
                  <TrendingUp className="h-4 w-4 text-primary" /> 30-Day Forecast Snapshot
                </h2>
                <Link href="/forecasts">
                  <Button variant="ghost" size="sm" className="text-xs gap-1">
                    Open Simulator <ArrowRight className="h-3 w-3" />
                  </Button>
                </Link>
              </div>

              {forecast?.insufficient_data ? (
                <div className="space-y-2 text-xs text-muted-foreground">
                  <Badge variant="outline">Insufficient Data</Badge>
                  <p>{forecast.reason}</p>
                  <p className="font-mono text-[11px]">
                    Observed: {forecast.transactions_observed} txns · {forecast.distinct_days_observed} distinct days
                  </p>
                </div>
              ) : forecast ? (
                <div className="grid grid-cols-2 gap-3 text-xs">
                  <div className="rounded-xl border border-border p-3">
                    <p className="text-muted-foreground">Current Liquid Balance</p>
                    <p className="text-lg font-bold font-mono mt-0.5">
                      {formatINR((forecast.current_balance_minor || 0) / 100)}
                    </p>
                  </div>
                  <div className="rounded-xl border border-border p-3">
                    <p className="text-muted-foreground">Projected 30d Balance</p>
                    <p className="text-lg font-bold font-mono mt-0.5 text-primary">
                      {formatINR(forecast.month_end_balance)}
                    </p>
                  </div>
                  <div className="col-span-2 rounded-xl border border-border/80 bg-secondary/30 px-3 py-2.5">
                    <p className="font-medium flex items-center gap-1.5">
                      <Activity className="h-3.5 w-3.5 text-primary" /> {forecast.shortage_warning.advice}
                    </p>
                  </div>
                </div>
              ) : null}
            </Card>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <Card className="p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold flex items-center gap-1.5">
                  <AlertTriangle className="h-4 w-4 text-amber-500" /> Recent Anomalies ({anomalies.length})
                </h2>
                <Link href="/unusual-spending">
                  <Button variant="ghost" size="sm" className="text-xs gap-1">
                    Review All <ArrowRight className="h-3 w-3" />
                  </Button>
                </Link>
              </div>
              {anomalies.length === 0 ? (
                <p className="text-xs text-muted-foreground">No statistical or odd-hour anomalies detected in the last 30 days.</p>
              ) : (
                <div className="divide-y divide-border">
                  {anomalies.slice(0, 4).map((a) => (
                    <div key={a.transaction_id} className="py-2.5 flex items-center justify-between gap-2 text-xs">
                      <div className="min-w-0">
                        <p className="font-medium truncate">{a.payee_merchant}</p>
                        <p className="text-[11px] text-muted-foreground truncate">{a.reason}</p>
                      </div>
                      <span className="font-mono font-semibold shrink-0">{formatINR(a.amount_minor / 100)}</span>
                    </div>
                  ))}
                </div>
              )}
            </Card>

            <Card className="p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold flex items-center gap-1.5">
                  <Lightbulb className="h-4 w-4 text-primary" /> Top Explainable Recommendations ({recs.length})
                </h2>
                <Link href="/recommendations">
                  <Button variant="ghost" size="sm" className="text-xs gap-1">
                    View All <ArrowRight className="h-3 w-3" />
                  </Button>
                </Link>
              </div>
              {recs.length === 0 ? (
                <EmptyState
                  icon={Repeat}
                  title="Insights ready when activity grows"
                  description={`Detected ${recurring.length} recurring pattern(s). Add more workspace transactions for deeper guidance.`}
                  className="p-5"
                />
              ) : (
                <div className="space-y-2.5">
                  {recs.slice(0, 4).map((r) => (
                    <div key={r.id} className="rounded-xl border border-border p-3 space-y-1 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold">{r.title}</span>
                        <Badge variant={r.severity === "high" ? "destructive" : "outline"} className="text-[10px]">
                          {r.severity}
                        </Badge>
                      </div>
                      <p className="text-muted-foreground">{r.description}</p>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          </div>

          {proactive.length > 0 && activeWorkspace && (
            <Card className="p-5 space-y-3">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-sm font-semibold flex items-center gap-2">
                  <Sparkles className="h-4 w-4 text-primary" /> Proactive Financial Alerts ({proactive.length})
                </h2>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {proactive.map((ins) => (
                  <div key={ins.id} className="rounded-xl border border-border p-3.5 space-y-2 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold">{ins.title}</span>
                      <Badge variant={ins.priority === "critical" || ins.priority === "high" ? "destructive" : "outline"} className="text-[10px]">
                        {ins.priority}
                      </Badge>
                    </div>
                    <p className="text-muted-foreground">{ins.summary}</p>
                    <p className="text-foreground/80">Action: {ins.recommended_action}</p>
                    <div className="flex items-center gap-2 pt-1">
                      <Button
                        size="sm"
                        variant="outline"
                        className="h-7 text-[11px]"
                        onClick={async () => {
                          await proactiveApi.resolve(activeWorkspace.id, ins.id);
                          setProactive((prev) => prev.filter((x) => x.id !== ins.id));
                        }}
                      >
                        Resolve
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        className="h-7 text-[11px]"
                        onClick={async () => {
                          await proactiveApi.dismiss(activeWorkspace.id, ins.id);
                          setProactive((prev) => prev.filter((x) => x.id !== ins.id));
                        }}
                      >
                        Dismiss
                      </Button>
                    </div>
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
