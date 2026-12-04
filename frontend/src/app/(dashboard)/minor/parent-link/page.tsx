"use client";

import * as React from "react";
import { CheckCircle2, Link2, ShieldAlert } from "lucide-react";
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

export default function MinorParentLinkPage() {
  const { activeWorkspace } = useAuth();
  const [perms, setPerms] = React.useState<Array<Record<string, unknown>>>([]);
  const [linkIdInput, setLinkIdInput] = React.useState("");
  const [accepting, setAccepting] = React.useState(false);

  const load = React.useCallback(async () => {
    if (!activeWorkspace || activeWorkspace.workspace_type !== "minor") return;
    try {
      const data = await workspaceApi.getMinorPermissions(activeWorkspace.id);
      setPerms(data);
    } catch {
      setPerms([]);
    }
  }, [activeWorkspace]);

  React.useEffect(() => {
    void load();
  }, [load]);

  if (activeWorkspace && activeWorkspace.workspace_type !== "minor") {
    return (
      <WorkspaceModulePage
        title="Linked Parent"
        description="Minor parent-link consent management."
        allowedWorkspaces={["minor"]}
        scheduledTask="T1.3"
        plannedCapabilities={[]}
      />
    );
  }

  const handleAccept = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeWorkspace || !linkIdInput.trim()) return;
    setAccepting(true);
    try {
      await workspaceApi.acceptParentLink(activeWorkspace.id, linkIdInput.trim());
      toast.success("Parent–Minor link accepted!");
      setLinkIdInput("");
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Unable to accept link ID");
    } finally {
      setAccepting(false);
    }
  };

  return (
    <div className="space-y-6 max-w-3xl">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Linked Parent & Permissions</h1>
        <p className="text-xs text-muted-foreground mt-0.5">
          Accept pending Parent link invitations and review parent-configured limits (read-only for Minor members).
        </p>
      </div>

      <Card className="p-5 space-y-3">
        <h2 className="text-sm font-semibold">Accept Pending Parent Link Invite</h2>
        <p className="text-xs text-muted-foreground">
          Your Minor Workspace ID: <code className="font-mono bg-muted px-1.5 py-0.5 rounded">{activeWorkspace?.id}</code>
        </p>
        <form onSubmit={handleAccept} className="flex gap-2">
          <Input
            value={linkIdInput}
            onChange={(e) => setLinkIdInput(e.target.value)}
            placeholder="Paste Link ID shared by Parent"
            className="text-xs font-mono"
            required
          />
          <Button type="submit" size="sm" disabled={accepting} className="gap-1.5 shrink-0">
            <CheckCircle2 className="h-4 w-4" />
            {accepting ? "Accepting..." : "Accept Link"}
          </Button>
        </form>
      </Card>

      {perms.length === 0 ? (
        <EmptyState
          icon={Link2}
          title="No active parent link"
          description="Parents cannot view your balance or transactions until you accept a link invitation."
        />
      ) : (
        <div className="space-y-4">
          {perms.map((p) => (
            <Card key={String(p.link_id)} className="p-5 space-y-3">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <ShieldAlert className="h-4 w-4 text-primary" />
                  <span className="font-semibold text-sm">Active Parental Controls</span>
                </div>
                <Badge variant="income">Active Link</Badge>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
                <div className="rounded-lg border p-3">
                  <span className="text-muted-foreground block">Allowance</span>
                  <strong className="font-mono">{formatINR(Number(p.allowance_amount_minor || 0) / 100)}</strong>
                </div>
                <div className="rounded-lg border p-3">
                  <span className="text-muted-foreground block">Monthly Limit</span>
                  <strong className="font-mono">{formatINR(Number(p.monthly_limit_minor || 0) / 100)}</strong>
                </div>
                <div className="rounded-lg border p-3">
                  <span className="text-muted-foreground block">Approval Threshold</span>
                  <strong className="font-mono">{formatINR(Number(p.approval_threshold_minor || 0) / 100)}</strong>
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
