"use client";

import * as React from "react";
import Link from "next/link";
import {
  Wallet,
  Receipt,
  ArrowUpRight,
  ArrowDownRight,
  ShieldAlert,
  Sparkles,
  Plus,
  RefreshCw,
} from "lucide-react";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/components/providers/auth-provider";
import { apiRequest, commonApi, workspaceApi, type WorkspaceAccount } from "@/lib/api";

function formatInrMinor(minor: number) {
  return new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" }).format(minor / 100);
}

function formatInr(amount: number) {
  return new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" }).format(amount);
}

export default function PersonalDashboardPage() {
  const { activeWorkspace } = useAuth();
  const [accounts, setAccounts] = React.useState<WorkspaceAccount[]>([]);
  const [summary, setSummary] = React.useState<{
    total_income: number;
    total_expense: number;
    net_savings: number;
    savings_rate_pct: number;
  } | null>(null);
  const [txCount, setTxCount] = React.useState<number>(0);
  const [loading, setLoading] = React.useState(true);

  const loadData = React.useCallback(async () => {
    if (!activeWorkspace || activeWorkspace.workspace_type !== "personal") {
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const [accs, dash, txs] = await Promise.all([
        workspaceApi.getAccounts(activeWorkspace.id),
        apiRequest<{
          kpis: {
            total_income: number;
            total_expense: number;
            net_savings: number;
            savings_rate_pct: number;
          };
        }>("/api/proxy/dashboard/summary", { workspaceId: activeWorkspace.id }).catch(() => null),
        commonApi.listTransactions(activeWorkspace.id).catch(() => ({ items: [], total: 0 })),
      ]);
      setAccounts(accs);
      setSummary(
        dash?.kpis ?? {
          total_income: 0,
          total_expense: 0,
          net_savings: 0,
          savings_rate_pct: 0,
        }
      );
      setTxCount(txs.total || 0);
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace]);

  React.useEffect(() => {
    loadData();
  }, [loadData]);

  if (activeWorkspace && activeWorkspace.workspace_type !== "personal") {
    return (
      <Card className="p-8 max-w-xl mx-auto text-center space-y-3 border-destructive/40">
        <ShieldAlert className="h-8 w-8 text-destructive mx-auto" />
        <Badge variant="destructive">403 — Personal Workspace View</Badge>
        <h1 className="text-lg font-bold">
          This dashboard belongs to Personal Finance, while {activeWorkspace.name} is{" "}
          {activeWorkspace.workspace_type}
        </h1>
        <p className="text-xs text-muted-foreground">
          Switch back to your Personal Finance workspace or open your active workspace&apos;s home dashboard.
        </p>
        <div className="flex justify-center gap-2 pt-2">
          <Link href="/select-workspace">
            <Button size="sm">Switch Workspace</Button>
          </Link>
        </div>
      </Card>
    );
  }

  const totalBalanceMinor = accounts.reduce((acc, item) => acc + (item.available_balance_minor || 0), 0);

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Personal Finance Dashboard</h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Live workspace summary for <strong>{activeWorkspace?.name ?? "Personal"}</strong> • Synthetic local ledger
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={loadData} disabled={loading} className="gap-1.5">
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
          </Button>
          <Link href="/accounts">
            <Button size="sm" className="gap-1.5">
              <Plus className="h-3.5 w-3.5" /> Add Account
            </Button>
          </Link>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <Card className="p-4 space-y-1.5">
          <div className="flex items-center justify-between text-xs text-muted-foreground">
            <span>Total Balance</span>
            <Wallet className="h-4 w-4 text-primary" />
          </div>
          <p className="text-xl font-bold font-mono">{formatInrMinor(totalBalanceMinor)}</p>
          <p className="text-[11px] text-muted-foreground">{accounts.length} active account(s)</p>
        </Card>

        <Card className="p-4 space-y-1.5">
          <div className="flex items-center justify-between text-xs text-muted-foreground">
            <span>Recorded Income</span>
            <ArrowUpRight className="h-4 w-4 text-emerald-500" />
          </div>
          <p className="text-xl font-bold font-mono">{formatInr(summary?.total_income ?? 0)}</p>
          <p className="text-[11px] text-muted-foreground">Verified credits in workspace</p>
        </Card>

        <Card className="p-4 space-y-1.5">
          <div className="flex items-center justify-between text-xs text-muted-foreground">
            <span>Recorded Expenses</span>
            <ArrowDownRight className="h-4 w-4 text-rose-500" />
          </div>
          <p className="text-xl font-bold font-mono">{formatInr(summary?.total_expense ?? 0)}</p>
          <p className="text-[11px] text-muted-foreground">{txCount} posted transaction(s)</p>
        </Card>

        <Card className="p-4 space-y-1.5">
          <div className="flex items-center justify-between text-xs text-muted-foreground">
            <span>Net Savings</span>
            <Sparkles className="h-4 w-4 text-indigo-500" />
          </div>
          <p className="text-xl font-bold font-mono">{formatInr(summary?.net_savings ?? 0)}</p>
          <p className="text-[11px] text-muted-foreground">
            Savings rate: {(summary?.savings_rate_pct ?? 0).toFixed(1)}%
          </p>
        </Card>
      </div>

      {txCount === 0 && (
        <Card className="p-6 space-y-3 border-dashed">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <h2 className="text-sm font-semibold">Workspace Ledger Ready — No Transactions Yet</h2>
            <Badge variant="outline">T1.3 Active Foundation</Badge>
          </div>
          <p className="text-xs text-muted-foreground leading-relaxed">
            Your isolated Personal Finance workspace is active. You can create simulated accounts under Accounts now, or generate the synthetic demo dataset in Settings. Automated UPI statement ingestion (CSV/XLSX/PDF) and live categorization pipelines arrive in Phase P0-2 (T2.1–T2.3).
          </p>
          <div className="flex flex-wrap gap-2 pt-1">
            <Link href="/accounts">
              <Button size="sm" variant="outline" className="gap-1.5">
                <Wallet className="h-3.5 w-3.5" /> Manage Accounts
              </Button>
            </Link>
            <Link href="/transactions">
              <Button size="sm" variant="outline" className="gap-1.5">
                <Receipt className="h-3.5 w-3.5" /> View Ledger
              </Button>
            </Link>
            <Link href="/settings">
              <Button size="sm" variant="outline">Settings & Demo Seed</Button>
            </Link>
          </div>
        </Card>
      )}
    </div>
  );
}
