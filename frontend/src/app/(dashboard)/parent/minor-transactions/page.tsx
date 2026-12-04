"use client";

import * as React from "react";
import Link from "next/link";
import { Receipt, ShieldAlert } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/components/providers/auth-provider";
import { workspaceApi, ApiError } from "@/lib/api";

function formatInr(minorUnits: unknown) {
  return new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" }).format(
    Number(minorUnits || 0) / 100
  );
}

export default function ParentMinorTransactionsPage() {
  const { activeWorkspace } = useAuth();
  const [minors, setMinors] = React.useState<Array<Record<string, unknown>>>([]);
  const [selectedMinorId, setSelectedMinorId] = React.useState<string | null>(null);
  const [overview, setOverview] = React.useState<Awaited<ReturnType<typeof workspaceApi.getLinkedMinorOverview>> | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (!activeWorkspace || activeWorkspace.workspace_type !== "parent") {
      setLoading(false);
      return;
    }
    setLoading(true);
    workspaceApi
      .listLinkedMinors(activeWorkspace.id)
      .then((list) => {
        setMinors(list);
        if (list.length > 0) {
          setSelectedMinorId(String(list[0].minor_workspace_id));
        }
      })
      .catch((err) => setError(err instanceof ApiError ? err.detail : "Failed to load linked minors"))
      .finally(() => setLoading(false));
  }, [activeWorkspace]);

  React.useEffect(() => {
    if (!activeWorkspace || activeWorkspace.workspace_type !== "parent" || !selectedMinorId) {
      setOverview(null);
      return;
    }
    workspaceApi
      .getLinkedMinorOverview(activeWorkspace.id, selectedMinorId)
      .then((res) => setOverview(res))
      .catch((err) => setError(err instanceof ApiError ? err.detail : "Failed to load minor overview"));
  }, [activeWorkspace, selectedMinorId]);

  if (activeWorkspace && activeWorkspace.workspace_type !== "parent") {
    return (
      <Card className="p-8 max-w-xl mx-auto text-center space-y-3 border-destructive/40">
        <ShieldAlert className="h-8 w-8 text-destructive mx-auto" />
        <Badge variant="destructive">403 — Parent Workspace Required</Badge>
        <h1 className="text-lg font-bold">Minor Transactions is restricted to Parent Workspaces</h1>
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
          <Receipt className="h-6 w-6 text-sky-500" />
          Minor Transactions Oversight
        </h1>
        <p className="text-xs text-muted-foreground mt-0.5">
          View balances and recent activity strictly through authorized, accepted parent-minor links.
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-destructive/30 bg-destructive/10 px-4 py-3 text-xs text-destructive">
          {error}
        </div>
      )}

      {loading ? (
        <div className="h-32 rounded-xl border border-border bg-card animate-pulse" />
      ) : minors.length === 0 ? (
        <Card className="p-8 text-center space-y-3">
          <p className="text-sm font-medium">No authorized minor workspaces linked</p>
          <p className="text-xs text-muted-foreground">
            Create an invitation from Linked Minors and have the minor workspace accept it to monitor transactions here.
          </p>
          <Link href="/parent/minors">
            <Button size="sm">Go to Linked Minors</Button>
          </Link>
        </Card>
      ) : (
        <div className="space-y-4">
          <div className="flex flex-wrap gap-2">
            {minors.map((m) => {
              const id = String(m.minor_workspace_id);
              return (
                <Button
                  key={id}
                  size="sm"
                  variant={selectedMinorId === id ? "default" : "outline"}
                  onClick={() => setSelectedMinorId(id)}
                >
                  {String(m.minor_workspace_name)}
                </Button>
              );
            })}
          </div>

          {overview && (
            <Card className="p-5 space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-base font-semibold">{overview.minor_workspace_name}</h2>
                  <p className="text-xs text-muted-foreground">
                    Approval threshold: {formatInr(overview.approval_threshold_minor)} • Monthly limit:{" "}
                    {formatInr(overview.monthly_limit_minor)}
                  </p>
                </div>
                <Badge variant="outline">{overview.accounts.length} account(s)</Badge>
              </div>

              {overview.recent_transactions.length === 0 ? (
                <p className="text-xs text-muted-foreground py-4">
                  No recorded transactions for this minor workspace yet.
                </p>
              ) : (
                <div className="divide-y divide-border">
                  {overview.recent_transactions.map((tx) => (
                    <div key={tx.id} className="py-2.5 flex items-center justify-between text-xs">
                      <div>
                        <p className="font-medium">{tx.payee_merchant}</p>
                        <p className="text-[11px] text-muted-foreground">{tx.date.slice(0, 10)}</p>
                      </div>
                      <div className="text-right">
                        <p className="font-mono font-semibold">{formatInr(tx.amount_minor)}</p>
                        <p className="text-[10px] uppercase text-muted-foreground">{tx.status}</p>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
