"use client";

import * as React from "react";
import { Sparkles, ShieldCheck, AlertTriangle } from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  ApiError,
  simulationApi,
  type SimulationPreviewResult,
} from "@/lib/api";
import { formatINR } from "@/lib/utils";

export function DigitalTwinPanel({ workspaceId, workspaceType }: { workspaceId: string; workspaceType: string }) {
  const [templates, setTemplates] = React.useState<
    Array<{ id: string; title: string; scenario_type: string; description: string; default_params: Record<string, unknown> }>
  >([]);
  const [scenarioType, setScenarioType] = React.useState(
    workspaceType === "business" ? "delayed_customer_payment" : workspaceType === "minor" ? "minor_spend_now" : "one_time_purchase"
  );
  const [horizonDays, setHorizonDays] = React.useState<7 | 30 | 90 | 180 | 365>(90);
  const [amountRupees, setAmountRupees] = React.useState("15000");
  const [result, setResult] = React.useState<SimulationPreviewResult | null>(null);
  const [running, setRunning] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    let active = true;
    simulationApi
      .getTemplates(workspaceId)
      .then((res) => {
        if (!active) return;
        setTemplates(res.templates || []);
        if (res.templates?.length) {
          setScenarioType(res.templates[0].scenario_type);
        }
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [workspaceId]);

  const runPreview = async () => {
    setRunning(true);
    setError(null);
    try {
      const res = await simulationApi.preview(workspaceId, {
        scenario_type: scenarioType,
        horizon_days: horizonDays,
        amount_rupees: Math.max(0, Number(amountRupees) || 0),
      });
      setResult(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Could not run Financial Digital Twin preview.");
    } finally {
      setRunning(false);
    }
  };

  return (
    <Card className="p-6 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <Sparkles className="h-5 w-5 text-primary" />
            <h2 className="text-lg font-semibold">Financial Digital Twin (What-If Simulator)</h2>
            <Badge variant="outline" className="gap-1 text-xs">
              <ShieldCheck className="h-3.5 w-3.5" /> Read-Only Sandbox
            </Badge>
          </div>
          <p className="text-sm text-muted-foreground mt-1">
            Simulate purchases, savings changes, or business cash shocks without modifying any account balance or ledger.
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-4 gap-3 items-end">
        <div className="md:col-span-2 space-y-1.5">
          <label className="text-xs font-medium text-muted-foreground">Scenario</label>
          <select
            value={scenarioType}
            onChange={(e) => setScenarioType(e.target.value)}
            className="w-full h-9 rounded-md border border-input bg-background px-3 text-sm"
          >
            {templates.length > 0 ? (
              templates.map((t, idx) => (
                <option key={t.id || `${t.scenario_type}-${idx}`} value={t.scenario_type}>
                  {t.title}
                </option>
              ))
            ) : (
              <option value={scenarioType}>{scenarioType.replace(/_/g, " ")}</option>
            )}
          </select>
        </div>
        <div className="space-y-1.5">
          <label className="text-xs font-medium text-muted-foreground">Horizon (Days)</label>
          <select
            value={horizonDays}
            onChange={(e) => setHorizonDays(Number(e.target.value) as 7 | 30 | 90 | 180 | 365)}
            className="w-full h-9 rounded-md border border-input bg-background px-3 text-sm"
          >
            <option value={30}>30 days</option>
            <option value={90}>90 days</option>
            <option value={180}>180 days</option>
            <option value={365}>365 days</option>
          </select>
        </div>
        <div className="space-y-1.5">
          <label className="text-xs font-medium text-muted-foreground">Amount (₹)</label>
          <div className="flex gap-2">
            <Input
              type="number"
              min="0"
              value={amountRupees}
              onChange={(e) => setAmountRupees(e.target.value)}
              placeholder="15000"
            />
            <Button onClick={runPreview} disabled={running}>
              {running ? "Simulating..." : "Simulate"}
            </Button>
          </div>
        </div>
      </div>

      {error && <p className="text-sm text-destructive">{error}</p>}

      {result && (
        <div className="space-y-4 pt-2 border-t">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div className="rounded-lg border p-3">
              <p className="text-xs text-muted-foreground">Baseline End Balance</p>
              <p className="text-base font-semibold mt-0.5">
                {formatINR(result.baseline_projection.ending_balance_minor)}
              </p>
              <p className="text-xs text-muted-foreground">
                Runway: {result.baseline_projection.runway_days}d
              </p>
            </div>
            <div className="rounded-lg border p-3">
              <p className="text-xs text-muted-foreground">Scenario End Balance</p>
              <p className="text-base font-semibold mt-0.5">
                {formatINR(result.alternative_projection.ending_balance_minor)}
              </p>
              <p className="text-xs text-muted-foreground">
                Runway: {result.alternative_projection.runway_days}d
              </p>
            </div>
            <div className="rounded-lg border p-3">
              <p className="text-xs text-muted-foreground">Net Impact</p>
              <p className="text-base font-semibold mt-0.5">
                {formatINR(result.financial_impact.delta_end_balance_minor)}
              </p>
              <p className="text-xs text-muted-foreground">
                Data: {result.data_sufficiency.status.replace(/_/g, " ")}
              </p>
            </div>
          </div>

          {result.timeline?.length > 0 && (
            <div className="h-56 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={result.timeline}>
                  <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                  <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Line type="monotone" dataKey="baseline_balance" name="Baseline (₹)" stroke="#64748b" strokeWidth={2} dot={false} />
                  <Line type="monotone" dataKey="scenario_balance" name="Scenario (₹)" stroke="#2563eb" strokeWidth={2} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}

          {result.risk_factors?.length > 0 && (
            <div className="space-y-1.5">
              {result.risk_factors.map((rf, idx) => (
                <div key={idx} className="flex items-start gap-2 text-xs text-amber-600 dark:text-amber-400">
                  <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
                  <span>{rf.message}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </Card>
  );
}
