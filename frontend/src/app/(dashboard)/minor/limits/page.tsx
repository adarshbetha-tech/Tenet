"use client";

import * as React from "react";
import Link from "next/link";
import { ShieldAlert, Lock } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/components/providers/auth-provider";
import { workspaceApi, ApiError } from "@/lib/api";

function formatInr(minorUnits: unknown) {
  const num = Number(minorUnits || 0) / 100;
  return new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" }).format(num);
}

export default function MinorLimitsPage() {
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
      .catch((err) => setError(err instanceof ApiError ? err.detail : "Failed to load spending limits"))
      .finally(() => setLoading(false));
  }, [activeWorkspace]);

  if (activeWorkspace && activeWorkspace.workspace_type !== "minor") {
    return (
      <Card className="p-8 max-w-xl mx-auto text-center space-y-3 border-destructive/40">
        <ShieldAlert className="h-8 w-8 text-destructive mx-auto" />
        <Badge variant="destructive">403 — Minor Workspace Required</Badge>
        <h1 className="text-lg font-bold">Spending Limits is restricted to Minor Workspaces</h1>
        <Link href="/select-workspace">
          <Button size="sm">Switch Workspace</Button>
        </Link>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
          <Lock className="h-6 w-6 text-emerald-500" />
          Spending Limits & Guardrails
        </h1>
        <p className="text-xs text-muted-foreground mt-0.5">
          Server-enforced monthly caps, approval thresholds, and merchant restrictions from your authorized parent link.
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-destructive/30 bg-destructive/10 px-4 py-3 text-xs text-destructive">
          {error}
        </div>
      )}

      {loading ? (
        <div className="h-32 rounded-xl border border-border bg-card animate-pulse" />
      ) : permissions.length === 0 ? (
        <Card className="p-8 text-center space-y-2">
          <p className="text-sm font-medium">No active parental spending controls</p>
          <p className="text-xs text-muted-foreground">
            Once an authorized parent link is active, your daily cap, monthly limit, and approval threshold (e.g., ₹3,000) will appear here.
          </p>
        </Card>
      ) : (
        <div className="space-y-4">
          {permissions.map((perm) => {
            const blocklist = Array.isArray(perm.merchant_blocklist) ? perm.merchant_blocklist : [];
            return (
              <Card key={String(perm.link_id)} className="p-5 space-y-4">
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                  <div>
                    <p className="text-[11px] font-mono uppercase text-muted-foreground">Daily Limit</p>
                    <p className="text-lg font-bold font-mono">{formatInr(perm.daily_limit_minor)}</p>
                  </div>
                  <div>
                    <p className="text-[11px] font-mono uppercase text-muted-foreground">Monthly Limit</p>
                    <p className="text-lg font-bold font-mono">{formatInr(perm.monthly_limit_minor)}</p>
                  </div>
                  <div>
                    <p className="text-[11px] font-mono uppercase text-muted-foreground">Parent Approval Threshold</p>
                    <p className="text-lg font-bold font-mono">{formatInr(perm.approval_threshold_minor)}</p>
                  </div>
                </div>
                <div className="border-t border-border pt-3">
                  <p className="text-[11px] font-mono uppercase text-muted-foreground mb-1.5">
                    Blocked Merchant Categories
                  </p>
                  {blocklist.length === 0 ? (
                    <p className="text-xs text-muted-foreground">None configured.</p>
                  ) : (
                    <div className="flex flex-wrap gap-1.5">
                      {blocklist.map((m) => (
                        <Badge key={String(m)} variant="destructive" className="text-[11px]">
                          {String(m)}
                        </Badge>
                      ))}
                    </div>
                  )}
                </div>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
