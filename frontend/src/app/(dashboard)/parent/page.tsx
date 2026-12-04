"use client";

import * as React from "react";
import Link from "next/link";
import { ShieldCheck, Users, Wallet } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useAuth } from "@/components/providers/auth-provider";
import { workspaceApi, type WorkspaceAccount } from "@/lib/api";
import { formatINR } from "@/lib/utils";
import { WorkspaceModulePage } from "@/components/workspace/module-status-card";

export default function ParentDashboardPage() {
  const { activeWorkspace } = useAuth();
  const [accounts, setAccounts] = React.useState<WorkspaceAccount[]>([]);
  const [minors, setMinors] = React.useState<Array<Record<string, unknown>>>([]);
  const [loading, setLoading] = React.useState(true);

  React.useEffect(() => {
    if (!activeWorkspace || activeWorkspace.workspace_type !== "parent") {
      setLoading(false);
      return;
    }
    let cancelled = false;
    const load = async () => {
      setLoading(true);
      try {
        const [accs, linked] = await Promise.all([
          workspaceApi.getAccounts(activeWorkspace.id),
          workspaceApi.listLinkedMinors(activeWorkspace.id),
        ]);
        if (!cancelled) {
          setAccounts(accs);
          setMinors(linked);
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

  if (activeWorkspace && activeWorkspace.workspace_type !== "parent") {
    return (
      <WorkspaceModulePage
        title="Parent Finance Dashboard"
        description="Dedicated Parent oversight dashboard."
        allowedWorkspaces={["parent"]}
        scheduledTask="T1.3"
        plannedCapabilities={[]}
      />
    );
  }

  const totalMinorBal = accounts.reduce((acc, a) => acc + a.posted_balance_minor, 0);

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <Badge variant="upi" className="mb-1">Parent Finance Workspace</Badge>
          <h1 className="text-2xl font-bold tracking-tight">{activeWorkspace?.name || "Parent Finance"}</h1>
          <p className="text-xs text-muted-foreground">
            Authorized oversight for explicitly linked minor accounts (default approval threshold ₹3,000).
          </p>
        </div>
        <Link href="/parent/minors">
          <Button size="sm" className="gap-1.5">
            <Users className="h-4 w-4" />
            Manage Linked Minors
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
              <span>Parent Account Balance</span>
              <Wallet className="h-4 w-4 text-primary" />
            </div>
            <p className="text-2xl font-bold font-mono tabular-nums">{formatINR(totalMinorBal / 100)}</p>
            <p className="text-[11px] text-muted-foreground">{accounts.length} account(s)</p>
          </Card>

          <Card className="p-5 space-y-1.5">
            <div className="flex items-center justify-between text-xs text-muted-foreground">
              <span>Active Linked Minors</span>
              <Users className="h-4 w-4 text-emerald-500" />
            </div>
            <p className="text-2xl font-bold font-mono tabular-nums">{minors.length}</p>
            <p className="text-[11px] text-muted-foreground">Only accepted active links appear here</p>
          </Card>

          <Card className="p-5 space-y-1.5">
            <div className="flex items-center justify-between text-xs text-muted-foreground">
              <span>Real-Time Approvals</span>
              <ShieldCheck className="h-4 w-4 text-sky-500" />
            </div>
            <p className="text-sm font-semibold">Pending Approval Inbox & WebSockets</p>
            <p className="text-[11px] text-muted-foreground">Live WS alert stream & atomic approve/reject scheduled in T4.1/T4.2</p>
          </Card>
        </div>
      )}
    </div>
  );
}
