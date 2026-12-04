"use client";

import * as React from "react";
import { Plus, Users } from "lucide-react";
import { toast } from "sonner";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { EmptyState } from "@/components/ui/empty-state";
import { useAuth } from "@/components/providers/auth-provider";
import { ApiError, workspaceApi } from "@/lib/api";
import { formatINR } from "@/lib/utils";
import { WorkspaceModulePage } from "@/components/workspace/module-status-card";

export default function ParentMinorsPage() {
  const { activeWorkspace } = useAuth();
  const [minors, setMinors] = React.useState<Array<Record<string, unknown>>>([]);
  const [minorWsId, setMinorWsId] = React.useState("");
  const [thresholdRupees, setThresholdRupees] = React.useState("3000");
  const [submitting, setSubmitting] = React.useState(false);

  const loadMinors = React.useCallback(async () => {
    if (!activeWorkspace || activeWorkspace.workspace_type !== "parent") return;
    try {
      const list = await workspaceApi.listLinkedMinors(activeWorkspace.id);
      setMinors(list);
    } catch {
      setMinors([]);
    }
  }, [activeWorkspace]);

  React.useEffect(() => {
    void loadMinors();
  }, [loadMinors]);

  if (activeWorkspace && activeWorkspace.workspace_type !== "parent") {
    return (
      <WorkspaceModulePage
        title="Linked Minors"
        description="Parent minor management."
        allowedWorkspaces={["parent"]}
        scheduledTask="T1.3"
        plannedCapabilities={[]}
      />
    );
  }

  const handleInvite = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeWorkspace || !minorWsId.trim()) return;
    setSubmitting(true);
    try {
      const created = await workspaceApi.createParentMinorLink(activeWorkspace.id, {
        minor_workspace_id: minorWsId.trim(),
        approval_threshold_minor: Math.round(Number(thresholdRupees || 3000) * 100),
      });
      toast.success(`Link invite created (${String(created.id)}). Waiting for Minor acceptance.`);
      setMinorWsId("");
      await loadMinors();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Could not create link");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Linked Minor Accounts</h1>
        <p className="text-xs text-muted-foreground mt-0.5">
          Link minor workspaces with explicit minor acceptance. Unaccepted invites do not grant data visibility.
        </p>
      </div>

      <Card className="p-5 space-y-3">
        <h2 className="text-sm font-semibold">Send Parent–Minor Link Invite</h2>
        <form onSubmit={handleInvite} className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
          <Input
            value={minorWsId}
            onChange={(e) => setMinorWsId(e.target.value)}
            placeholder="Target Minor Workspace ID"
            className="font-mono"
            required
          />
          <Input
            type="number"
            min="0"
            value={thresholdRupees}
            onChange={(e) => setThresholdRupees(e.target.value)}
            placeholder="Approval threshold (₹3,000)"
          />
          <Button type="submit" size="sm" disabled={submitting} className="gap-1.5">
            <Plus className="h-4 w-4" />
            {submitting ? "Sending..." : "Invite Minor Workspace"}
          </Button>
        </form>
      </Card>

      {minors.length === 0 ? (
        <EmptyState
          icon={Users}
          title="No active linked minors yet"
          description="Once a Minor workspace accepts your link ID, their account balance, limits, and ₹3,000 threshold controls will appear here."
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {minors.map((m) => (
            <Card key={String(m.link_id)} className="p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="font-bold text-sm">{String(m.minor_workspace_name)}</h3>
                <Badge variant="income">Active</Badge>
              </div>
              <div className="grid grid-cols-2 gap-3 text-xs">
                <div className="rounded-lg border p-2.5">
                  <span className="text-muted-foreground block">Posted Balance</span>
                  <strong className="font-mono">
                    {formatINR(Number(m.posted_balance_minor || 0) / 100)}
                  </strong>
                </div>
                <div className="rounded-lg border p-2.5">
                  <span className="text-muted-foreground block">Approval Threshold</span>
                  <strong className="font-mono">
                    {formatINR(Number(m.approval_threshold_minor || 300000) / 100)}
                  </strong>
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
