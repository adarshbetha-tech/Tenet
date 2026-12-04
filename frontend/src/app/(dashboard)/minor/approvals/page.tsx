"use client";

import { WorkspaceModulePage } from "@/components/workspace/module-status-card";

export default function MinorApprovalsPage() {
  return (
    <WorkspaceModulePage
      title="Approval Requests"
      description="Track high-value or restricted simulated purchases sent to your linked parent."
      allowedWorkspaces={["minor"]}
      scheduledTask="T4.2"
      plannedCapabilities={[
        "Automatic hold & approval request creation when exceeding ₹3,000 (or configured threshold)",
        "Real-time status tracking: Pending, Approved, or Rejected",
        "Atomic ledger settlement upon parental approval",
        "Instant in-app notifications when a parent reviews a request",
      ]}
    />
  );
}
