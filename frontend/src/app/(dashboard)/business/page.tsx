"use client";

import * as React from "react";
import Link from "next/link";
import { Building2, Wallet, ShieldAlert, ArrowRight } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/components/providers/auth-provider";
import { workspaceApi, type WorkspaceAccount } from "@/lib/api";

function formatInrMinor(minor: number) {
  return new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" }).format(minor / 100);
}

export default function BusinessDashboardPage() {
  const { activeWorkspace } = useAuth();
  const [accounts, setAccounts] = React.useState<WorkspaceAccount[]>([]);
  const [loading, setLoading] = React.useState(true);

  React.useEffect(() => {
    if (!activeWorkspace || activeWorkspace.workspace_type !== "business") {
      setLoading(false);
      return;
    }
    setLoading(true);
    workspaceApi
      .getAccounts(activeWorkspace.id)
      .then((res) => setAccounts(res))
      .catch(() => setAccounts([]))
      .finally(() => setLoading(false));
  }, [activeWorkspace]);

  if (activeWorkspace && activeWorkspace.workspace_type !== "business") {
    return (
      <Card className="p-8 max-w-xl mx-auto text-center space-y-3 border-destructive/40">
        <ShieldAlert className="h-8 w-8 text-destructive mx-auto" />
        <Badge variant="destructive">403 — Business Workspace Required</Badge>
        <h1 className="text-lg font-bold">Business Overview is restricted to Business Workspaces</h1>
        <p className="text-xs text-muted-foreground">
          Your active workspace (<strong>{activeWorkspace.name}</strong>) is a {activeWorkspace.workspace_type} workspace.
        </p>
        <Link href="/select-workspace">
          <Button size="sm">Switch Workspace</Button>
        </Link>
      </Card>
    );
  }

  const totalMinor = accounts.reduce((sum, a) => sum + (a.available_balance_minor || 0), 0);

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <Building2 className="h-6 w-6 text-amber-500" />
            Business Finance Overview
          </h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Active workspace: <strong>{activeWorkspace?.name ?? "Business"}</strong>
          </p>
        </div>
        <Link href="/accounts">
          <Button size="sm" className="gap-1.5">
            <Wallet className="h-3.5 w-3.5" /> Business Accounts
          </Button>
        </Link>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <Card className="p-5">
          <p className="text-xs text-muted-foreground">Total Business Cash</p>
          <p className="text-2xl font-bold font-mono mt-1">
            {loading ? "..." : formatInrMinor(totalMinor)}
          </p>
          <p className="text-[11px] text-muted-foreground mt-1">{accounts.length} account(s)</p>
        </Card>
        <Card className="p-5">
          <p className="text-xs text-muted-foreground">Sales & Invoices</p>
          <p className="text-sm font-semibold mt-1">Scheduled in T5.2</p>
          <Link href="/business/invoices" className="text-xs text-primary inline-flex items-center gap-1 mt-2 hover:underline">
            View Invoices Roadmap <ArrowRight className="h-3 w-3" />
          </Link>
        </Card>
        <Card className="p-5">
          <p className="text-xs text-muted-foreground">Inventory & P&L</p>
          <p className="text-sm font-semibold mt-1">Scheduled in T5.2</p>
          <Link href="/business/profit-loss" className="text-xs text-primary inline-flex items-center gap-1 mt-2 hover:underline">
            View P&L Roadmap <ArrowRight className="h-3 w-3" />
          </Link>
        </Card>
      </div>

      <Card className="p-6 space-y-2 border-dashed">
        <Badge variant="outline">Isolated Business Workspace Active</Badge>
        <p className="text-xs text-muted-foreground leading-relaxed">
          All business sales, inventory movements, GST invoices, and cash-flow calculations run strictly isolated inside this workspace. Full operational Business ERP endpoints (Sales, Inventory, Invoices, P&amp;L) ship in Phase P0-5 (T5.1–T5.2).
        </p>
      </Card>
    </div>
  );
}
