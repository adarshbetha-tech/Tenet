"use client";

import * as React from "react";
import { AlertTriangle, CheckCircle2, RefreshCw, ShieldAlert } from "lucide-react";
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
  parentMinorApi,
  transactionsApi,
  type AnomalyItem,
  type TransactionRecord,
} from "@/lib/api";
import { formatDate, formatINR } from "@/lib/utils";

export default function UnusualSpendingPage() {
  const { activeWorkspace } = useAuth();
  const [lookbackDays, setLookbackDays] = React.useState(30);
  const [statAnomalies, setStatAnomalies] = React.useState<AnomalyItem[]>([]);
  const [flaggedTxs, setFlaggedTxs] = React.useState<TransactionRecord[]>([]);
  const [minorAlerts, setMinorAlerts] = React.useState<TransactionRecord[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [busyId, setBusyId] = React.useState<string | null>(null);

  const load = React.useCallback(async () => {
    if (!activeWorkspace) return;
    setLoading(true);
    setError(null);
    try {
      const [anomRes, txRes, parentDash] = await Promise.all([
        analyticsApi.getAnomalies(activeWorkspace.id, lookbackDays),
        transactionsApi.list(activeWorkspace.id, { limit: 100 }),
        activeWorkspace.workspace_type === "parent"
          ? parentMinorApi.getParentDashboard(activeWorkspace.id)
          : Promise.resolve(null),
      ]);
      setStatAnomalies(anomRes.items || []);
      setFlaggedTxs((txRes.items || []).filter((t) => Boolean(t.anomaly_severity)));
      setMinorAlerts(parentDash?.anomaly_alerts || []);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to inspect unusual spending.");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace, lookbackDays]);

  React.useEffect(() => {
    void load();
  }, [load]);

  React.useEffect(() => {
    const onLiveEvent = () => {
      void load();
    };
    window.addEventListener("finsight:notification", onLiveEvent);
    return () => window.removeEventListener("finsight:notification", onLiveEvent);
  }, [load]);

  const handleReview = async (
    txId: string,
    decision: "confirmed_expected" | "acknowledged_unusual" | "escalated"
  ) => {
    if (!activeWorkspace) return;
    setBusyId(txId);
    try {
      await transactionsApi.reviewAnomaly(activeWorkspace.id, txId, { decision });
      toast.success(`Marked anomaly as ${decision.replace("_", " ")}`);
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Could not record anomaly review.");
    } finally {
      setBusyId(null);
    }
  };

  const reviewableMap = new Map<string, TransactionRecord>();
  for (const t of flaggedTxs) reviewableMap.set(t.id, t);

  const isViewer = activeWorkspace?.role === "viewer";

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <AlertTriangle className="h-6 w-6 text-amber-500" />
            Unusual Spending & Anomaly Review
          </h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Statistical IQR/Z-score outliers, odd-hour signals, and multivariate Isolation Forest alerts.
            Anomalies flag unusual patterns for review—never assuming fraud.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <select
            aria-label="Lookback window"
            value={lookbackDays}
            onChange={(e) => setLookbackDays(Number(e.target.value))}
            className="h-9 rounded-lg border border-input bg-background px-3 text-xs"
          >
            <option value={7}>Last 7 Days</option>
            <option value={30}>Last 30 Days</option>
            <option value={90}>Last 90 Days</option>
            <option value={365}>Last 12 Months</option>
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
      ) : (
        <div className="space-y-6">
          {activeWorkspace?.workspace_type === "parent" && (
            <Card className="p-5 space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold flex items-center gap-1.5">
                  <ShieldAlert className="h-4 w-4 text-amber-500" /> Linked Minor Anomaly Alerts ({minorAlerts.length})
                </h2>
              </div>
              {minorAlerts.length === 0 ? (
                <p className="text-xs text-muted-foreground">No unusual spending alerts across linked minors.</p>
              ) : (
                <div className="divide-y divide-border">
                  {minorAlerts.map((a) => (
                    <div key={a.id} className="py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs">
                      <div className="space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-semibold text-sm">{a.payee_merchant}</span>
                          <Badge variant={a.anomaly_severity === "high" ? "destructive" : "warning"}>
                            {a.anomaly_severity}
                          </Badge>
                          {a.is_historical_import && <Badge variant="outline">Historical Import Finding</Badge>}
                          <Badge variant="outline">{a.anomaly_review_status || "pending"}</Badge>
                        </div>
                        <p className="text-muted-foreground">
                          {formatDate(a.date)} · {a.anomaly_explanation}
                        </p>
                      </div>
                      <span className="font-mono font-bold text-sm">{formatINR(a.amount_minor / 100)}</span>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          )}

          {flaggedTxs.length > 0 && (
            <Card className="p-5 space-y-4">
              <h2 className="text-sm font-semibold">Workspace Automatic Anomaly Findings ({flaggedTxs.length})</h2>
              <div className="divide-y divide-border">
                {flaggedTxs.map((tx) => (
                  <div key={tx.id} className="py-3 flex flex-col lg:flex-row lg:items-center justify-between gap-3 text-xs">
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-semibold text-sm">{tx.payee_merchant}</span>
                        <Badge variant={tx.anomaly_severity === "high" ? "destructive" : "warning"}>
                          {tx.anomaly_severity} (score {tx.anomaly_score ?? "-"})
                        </Badge>
                        <Badge variant="outline">{tx.anomaly_review_status || "pending"}</Badge>
                        {tx.source === "import" && <Badge variant="outline">Historical Import</Badge>}
                      </div>
                      <p className="text-muted-foreground">
                        {formatDate(tx.date)} · {tx.anomaly_explanation}
                      </p>
                    </div>

                    <div className="flex flex-wrap items-center gap-2 shrink-0">
                      <span className="font-mono font-bold text-sm mr-2">{formatINR(tx.amount_minor / 100)}</span>
                      {!isViewer && (
                        <>
                          <Button
                            size="sm"
                            variant="outline"
                            disabled={busyId === tx.id}
                            onClick={() => void handleReview(tx.id, "confirmed_expected")}
                            className="h-8 gap-1"
                          >
                            <CheckCircle2 className="h-3.5 w-3.5" /> Confirm Expected
                          </Button>
                          <Button
                            size="sm"
                            variant="outline"
                            disabled={busyId === tx.id}
                            onClick={() => void handleReview(tx.id, "acknowledged_unusual")}
                            className="h-8"
                          >
                            Acknowledge Unusual
                          </Button>
                        </>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </Card>
          )}

          <Card className="p-5 space-y-4">
            <h2 className="text-sm font-semibold">
              Statistical Outliers & Odd-Hour Activity ({statAnomalies.length} in last {lookbackDays}d)
            </h2>
            {statAnomalies.length === 0 ? (
              <EmptyState
                icon={CheckCircle2}
                title="No unusual activity in lookback window"
                description="All transactions in this window fall within normal historical baselines and daytime patterns."
              />
            ) : (
              <div className="divide-y divide-border">
                {statAnomalies.map((item) => {
                  const txObj = reviewableMap.get(item.transaction_id);
                  return (
                    <div key={item.transaction_id} className="py-3 flex flex-col lg:flex-row lg:items-center justify-between gap-3 text-xs">
                      <div className="space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-semibold text-sm">{item.payee_merchant}</span>
                          <Badge variant={item.severity === "high" ? "destructive" : "warning"}>
                            {item.anomaly_type} · {item.severity}
                          </Badge>
                          <Badge variant="outline">{item.category_name}</Badge>
                          {txObj?.anomaly_review_status && (
                            <Badge variant="secondary">Review: {txObj.anomaly_review_status}</Badge>
                          )}
                        </div>
                        <p className="text-muted-foreground">
                          {formatDate(item.date)} · {item.reason}
                          {item.z_score ? ` (z=${item.z_score})` : ""}
                        </p>
                      </div>

                      <div className="flex items-center gap-2 shrink-0">
                        <span className="font-mono font-bold text-sm mr-2">
                          {formatINR(item.amount_minor / 100)}
                        </span>
                        {!isViewer && (
                          <Button
                            size="sm"
                            variant="outline"
                            className="h-8"
                            disabled={busyId === item.transaction_id}
                            onClick={() => void handleReview(item.transaction_id, "confirmed_expected")}
                          >
                            Confirm Expected
                          </Button>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </Card>
        </div>
      )}
    </div>
  );
}
