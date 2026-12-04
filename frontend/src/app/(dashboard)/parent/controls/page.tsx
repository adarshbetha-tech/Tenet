"use client";

import * as React from "react";
import Link from "next/link";
import { SlidersHorizontal, ShieldAlert } from "lucide-react";
import { toast } from "sonner";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/components/providers/auth-provider";
import { workspaceApi, ApiError } from "@/lib/api";

export default function ParentControlsPage() {
  const { activeWorkspace } = useAuth();
  const [minors, setMinors] = React.useState<Array<Record<string, unknown>>>([]);
  const [loading, setLoading] = React.useState(true);
  const [thresholds, setThresholds] = React.useState<Record<string, string>>({});
  const [monthlyLimits, setMonthlyLimits] = React.useState<Record<string, string>>({});
  const [savingId, setSavingId] = React.useState<string | null>(null);

  const load = React.useCallback(async () => {
    if (!activeWorkspace || activeWorkspace.workspace_type !== "parent") {
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const list = await workspaceApi.listLinkedMinors(activeWorkspace.id);
      setMinors(list);
      const tMap: Record<string, string> = {};
      const mMap: Record<string, string> = {};
      for (const item of list) {
        const lid = String(item.link_id);
        tMap[lid] = String(Math.round(Number(item.approval_threshold_minor || 300000) / 100));
        mMap[lid] = String(Math.round(Number(item.monthly_limit_minor || 0) / 100));
      }
      setThresholds(tMap);
      setMonthlyLimits(mMap);
    } catch {
      setMinors([]);
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace]);

  React.useEffect(() => {
    load();
  }, [load]);

  if (activeWorkspace && activeWorkspace.workspace_type !== "parent") {
    return (
      <Card className="p-8 max-w-xl mx-auto text-center space-y-3 border-destructive/40">
        <ShieldAlert className="h-8 w-8 text-destructive mx-auto" />
        <Badge variant="destructive">403 — Parent Workspace Required</Badge>
        <h1 className="text-lg font-bold">Spending Controls is restricted to Parent Workspaces</h1>
        <Link href="/select-workspace">
          <Button size="sm">Switch Workspace</Button>
        </Link>
      </Card>
    );
  }

  const handleSave = async (linkId: string) => {
    if (!activeWorkspace) return;
    const thresholdRupees = Math.max(0, Math.round(Number(thresholds[linkId] || "3000")));
    const monthlyRupees = Math.max(0, Math.round(Number(monthlyLimits[linkId] || "0")));
    setSavingId(linkId);
    try {
      await workspaceApi.updateParentMinorLink(activeWorkspace.id, linkId, {
        approval_threshold_minor: thresholdRupees * 100,
        monthly_limit_minor: monthlyRupees * 100,
      });
      toast.success("Spending controls updated");
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to save controls");
    } finally {
      setSavingId(null);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
          <SlidersHorizontal className="h-6 w-6 text-sky-500" />
          Spending Controls
        </h1>
        <p className="text-xs text-muted-foreground mt-0.5">
          Configure transaction approval thresholds (₹3,000 initial demonstration default) and monthly caps per minor.
        </p>
      </div>

      {loading ? (
        <div className="h-32 rounded-xl border border-border bg-card animate-pulse" />
      ) : minors.length === 0 ? (
        <Card className="p-8 text-center space-y-3">
          <p className="text-sm font-medium">No active linked minors</p>
          <p className="text-xs text-muted-foreground">Link an authorized minor workspace first to configure limits.</p>
          <Link href="/parent/minors">
            <Button size="sm">Go to Linked Minors</Button>
          </Link>
        </Card>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {minors.map((m) => {
            const lid = String(m.link_id);
            return (
              <Card key={lid} className="p-5 space-y-4">
                <div className="flex items-center justify-between">
                  <p className="text-sm font-semibold">{String(m.minor_workspace_name)}</p>
                  <Badge variant="outline">Active Controls</Badge>
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div className="space-y-1">
                    <label className="text-[11px] font-mono uppercase text-muted-foreground">
                      Approval Threshold (₹)
                    </label>
                    <input
                      type="number"
                      min={0}
                      value={thresholds[lid] ?? "3000"}
                      onChange={(e) => setThresholds((prev) => ({ ...prev, [lid]: e.target.value }))}
                      className="w-full rounded-lg border border-input bg-background px-3 py-2 text-xs font-mono outline-none focus:ring-2 focus:ring-ring"
                    />
                  </div>
                  <div className="space-y-1">
                    <label className="text-[11px] font-mono uppercase text-muted-foreground">
                      Monthly Cap (₹)
                    </label>
                    <input
                      type="number"
                      min={0}
                      value={monthlyLimits[lid] ?? "0"}
                      onChange={(e) => setMonthlyLimits((prev) => ({ ...prev, [lid]: e.target.value }))}
                      className="w-full rounded-lg border border-input bg-background px-3 py-2 text-xs font-mono outline-none focus:ring-2 focus:ring-ring"
                    />
                  </div>
                </div>
                <Button size="sm" disabled={savingId === lid} onClick={() => handleSave(lid)}>
                  {savingId === lid ? "Saving..." : "Save Controls"}
                </Button>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
