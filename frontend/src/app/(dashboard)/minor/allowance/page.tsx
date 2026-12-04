"use client";

import * as React from "react";
import Link from "next/link";
import { CheckCircle2, Coins, ShieldAlert, Link2 } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/components/providers/auth-provider";
import { workspaceApi, ApiError } from "@/lib/api";

function formatInr(minorUnits: unknown) {
  const num = Number(minorUnits || 0) / 100;
  return new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" }).format(num);
}

export default function MinorAllowancePage() {
  const { activeWorkspace } = useAuth();
  const [permissions, setPermissions] = React.useState<Array<Record<string, unknown>>>([]);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (!activeWorkspace || activeWorkspace.workspace_type !== "minor") {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    workspaceApi
      .getMinorPermissions(activeWorkspace.id)
      .then((res) => setPermissions(res))
      .catch((err) => setError(err instanceof ApiError ? err.detail : "Failed to load allowance data"))
      .finally(() => setLoading(false));
  }, [activeWorkspace]);

  if (activeWorkspace && activeWorkspace.workspace_type !== "minor") {
    return (
      <Card className="p-8 max-w-xl mx-auto text-center space-y-3 border-destructive/40">
        <ShieldAlert className="h-8 w-8 text-destructive mx-auto" />
        <Badge variant="destructive">403 — Minor Workspace Required</Badge>
        <h1 className="text-lg font-bold">My Allowance is restricted to Minor Workspaces</h1>
        <Link href="/select-workspace">
          <Button size="sm">Switch Workspace</Button>
        </Link>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <Coins className="h-6 w-6 text-emerald-500" />
            My Allowance
          </h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Active allowance schedules granted through authorized parent links.
          </p>
        </div>
        <Link href="/minor/parent-link">
          <Button variant="outline" size="sm" className="gap-1.5">
            <Link2 className="h-3.5 w-3.5" /> Manage Parent Link
          </Button>
        </Link>
      </div>

      {error && (
        <div className="rounded-lg border border-destructive/30 bg-destructive/10 px-4 py-3 text-xs text-destructive">
          {error}
        </div>
      )}

      {loading ? (
        <div className="h-32 rounded-xl border border-border bg-card animate-pulse" />
      ) : permissions.length === 0 ? (
        <Card className="p-8 text-center space-y-3">
          <p className="text-sm font-medium">No active allowance configured yet</p>
          <p className="text-xs text-muted-foreground max-w-md mx-auto">
            Accept an invitation from an authorized parent workspace under Linked Parent to view your allowance schedule here.
          </p>
          <Link href="/minor/parent-link">
            <Button size="sm">Open Linked Parent Setup</Button>
          </Link>
        </Card>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {permissions.map((perm) => (
            <Card key={String(perm.link_id)} className="p-5 space-y-3">
              <div className="flex items-center justify-between">
                <CheckCircle2 className="h-4 w-4 text-primary" aria-label="Active Link" />
                <span className="text-[11px] font-mono text-muted-foreground uppercase">
                  {String(perm.allowance_frequency || "monthly")}
                </span>
              </div>
              <div>
                <p className="text-xs text-muted-foreground">Configured Allowance</p>
                <p className="text-2xl font-bold font-mono">{formatInr(perm.allowance_amount_minor)}</p>
              </div>
              <p className="text-[11px] text-muted-foreground">
                Parent Workspace ID: <span className="font-mono">{String(perm.parent_workspace_id)}</span>
              </p>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
