"use client";

import { WorkspaceModulePage } from "@/components/workspace/module-status-card";

export default function ParentApprovalsPage() {
  return (
    <WorkspaceModulePage
      title="Pending Approvals"
      description="Approve or reject simulated minor spend requests exceeding the configured approval threshold (₹3,000 initial demo default)."
      allowedWorkspaces={["parent"]}
      scheduledTask="T4.2"
      plannedCapabilities={[
        "Real-time approval queue for restricted or threshold-exceeding minor requests",
        "One-click Approve / Reject actions with audit trail logging",
        "Configurable threshold enforcement backed by atomic database holds",
        "Live in-app notification triggers for both parent and minor workspaces",
      ]}
    />
  );
}
