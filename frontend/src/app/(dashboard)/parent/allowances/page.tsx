"use client";

import * as React from "react";
import Link from "next/link";
import { CheckCircle2, Coins, ShieldAlert } from "lucide-react";
import { toast } from "sonner";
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

export default function ParentAllowancesPage() {
  const { activeWorkspace } = useAuth();
  const [minors, setMinors] = React.useState<Array<Record<string, unknown>>>([]);
  const [loading, setLoading] = React.useState(true);
  const [drafts, setDrafts] = React.useState<Record<string, string>>({});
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
      const nextDrafts: Record<string, string> = {};
      for (const m of list) {
        nextDrafts[String(m.link_id)] = String(Math.round(Number(m.allowance_amount_minor || 0) / 100));
      }
      setDrafts(nextDrafts);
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
        <h1 className="text-lg font-bold">Manage Allowances is restricted to Parent Workspaces</h1>
        <Link href="/select-workspace">
          <Button size="sm">Switch Workspace</Button>
        </Link>
      </Card>
    );
  }

  const handleSave = async (linkId: string) => {
    if (!activeWorkspace) return;
    const rupees = Math.max(0, Math.round(Number(drafts[linkId] || "0")));
    setSavingId(linkId);
    try {
      await workspaceApi.updateParentMinorLink(activeWorkspace.id, linkId, {
        allowance_amount_minor: rupees * 100,
      });
      toast.success("Allowance updated");
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to update allowance");
    } finally {
      setSavingId(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <Coins className="h-6 w-6 text-sky-500" />
            Manage Allowances
          </h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Configure allowance amounts (stored as integer paise) for authorized linked minors.
          </p>
        </div>
        <Link href="/parent/minors">
          <Button variant="outline" size="sm">Manage Linked Minors</Button>
        </Link>
      </div>

      {loading ? (
        <div className="h-32 rounded-xl border border-border bg-card animate-pulse" />
      ) : minors.length === 0 ? (
        <Card className="p-8 text-center space-y-3">
          <p className="text-sm font-medium">No active linked minor accounts</p>
          <p className="text-xs text-muted-foreground">
            Link a minor workspace from Linked Minors to configure their allowance.
          </p>
          <Link href="/parent/minors">
            <Button size="sm">Open Linked Minors</Button>
          </Link>
        </Card>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {minors.map((m) => {
            const linkId = String(m.link_id);
            return (
              <Card key={linkId} className="p-5 space-y-4">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm font-semibold">{String(m.minor_workspace_name)}</p>
                    <p className="text-[11px] font-mono text-muted-foreground">
                      Current Allowance: {formatInr(m.allowance_amount_minor)}
                    </p>
                  </div>
                  <CheckCircle2 className="h-4 w-4 text-primary" aria-label="Active" />
                </div>
                <div className="flex items-end gap-2">
                  <div className="flex-1 space-y-1">
                    <label className="text-[11px] font-mono uppercase text-muted-foreground">
                      Allowance (₹ INR)
                    </label>
                    <input
                      type="number"
                      min={0}
                      value={drafts[linkId] ?? "0"}
                      onChange={(e) => setDrafts((prev) => ({ ...prev, [linkId]: e.target.value }))}
                      className="w-full rounded-lg border border-input bg-background px-3 py-2 text-xs font-mono outline-none focus:ring-2 focus:ring-ring"
                    />
                  </div>
                  <Button
                    size="sm"
                    disabled={savingId === linkId}
                    onClick={() => handleSave(linkId)}
                  >
                    {savingId === linkId ? "Saving..." : "Update"}
                  </Button>
                </div>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
