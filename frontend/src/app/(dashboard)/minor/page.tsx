"use client";

import * as React from "react";
import Link from "next/link";
import { Coins, Link2, ShieldAlert, Wallet } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useAuth } from "@/components/providers/auth-provider";
import { workspaceApi, type WorkspaceAccount } from "@/lib/api";
import { formatINR } from "@/lib/utils";
import { WorkspaceModulePage } from "@/components/workspace/module-status-card";

export default function MinorDashboardPage() {
  const { activeWorkspace } = useAuth();
  const [accounts, setAccounts] = React.useState<WorkspaceAccount[]>([]);
  const [perms, setPerms] = React.useState<Array<Record<string, unknown>>>([]);
  const [loading, setLoading] = React.useState(true);

  React.useEffect(() => {
    if (!activeWorkspace || activeWorkspace.workspace_type !== "minor") {
      setLoading(false);
      return;
    }
    let cancelled = false;
    const load = async () => {
      setLoading(true);
      try {
        const [accs, p] = await Promise.all([
          workspaceApi.getAccounts(activeWorkspace.id),
          workspaceApi.getMinorPermissions(activeWorkspace.id),
        ]);
        if (!cancelled) {
          setAccounts(accs);
          setPerms(p);
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    };
    void load();
    return () => {
      cancelled = true;
    };
  }, [activeWorkspace]);

  if (activeWorkspace && activeWorkspace.workspace_type !== "minor") {
    return (
      <WorkspaceModulePage
        title="Minor Finance Dashboard"
        description="Dedicated Minor overview."
        allowedWorkspaces={["minor"]}
        scheduledTask="T1.3"
        plannedCapabilities={[]}
      />
    );
  }

  const totalMinor = accounts.reduce((acc, a) => acc + a.posted_balance_minor, 0);
  const activeLink = perms[0];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <Badge variant="income" className="mb-1">Minor Finance Workspace</Badge>
          <h1 className="text-2xl font-bold tracking-tight">{activeWorkspace?.name || "Minor Finance"}</h1>
          <p className="text-xs text-muted-foreground">
            Server-verified minor workspace view. Parent permissions and limits are read-only here.
          </p>
        </div>
        <Link href="/minor/parent-link">
          <Button variant="outline" size="sm" className="gap-1.5">
            <Link2 className="h-4 w-4" />
            Manage Parent Link
          </Button>
        </Link>
      </div>

      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <Skeleton className="h-28 rounded-xl" />
          <Skeleton className="h-28 rounded-xl" />
          <Skeleton className="h-28 rounded-xl" />
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <Card className="p-5 space-y-1.5">
            <div className="flex items-center justify-between text-xs text-muted-foreground">
              <span>Account Balance</span>
              <Wallet className="h-4 w-4 text-primary" />
            </div>
            <p className="text-2xl font-bold font-mono tabular-nums">{formatINR(totalMinor / 100)}</p>
            <p className="text-[11px] text-muted-foreground">{accounts.length} workspace account(s)</p>
          </Card>

          <Card className="p-5 space-y-1.5">
            <div className="flex items-center justify-between text-xs text-muted-foreground">
              <span>Digital Allowance</span>
              <Coins className="h-4 w-4 text-emerald-500" />
            </div>
            <p className="text-2xl font-bold font-mono tabular-nums">
              {activeLink ? formatINR(Number(activeLink.allowance_amount_minor || 0) / 100) : "Not Linked"}
            </p>
            <p className="text-[11px] text-muted-foreground">
              {activeLink ? `Cycle: ${String(activeLink.allowance_frequency || "monthly")}` : "Accept a parent link invite to receive allowance settings"}
            </p>
          </Card>

          <Card className="p-5 space-y-1.5">
            <div className="flex items-center justify-between text-xs text-muted-foreground">
              <span>Approval Threshold</span>
              <ShieldAlert className="h-4 w-4 text-amber-500" />
            </div>
            <p className="text-2xl font-bold font-mono tabular-nums">
              {activeLink ? formatINR(Number(activeLink.approval_threshold_minor ?? 300000) / 100) : "₹3,000.00 (Default)"}
            </p>
            <p className="text-[11px] text-muted-foreground">Requests above threshold require Parent approval (T4.2)</p>
          </Card>
        </div>
      )}
    </div>
  );
}
