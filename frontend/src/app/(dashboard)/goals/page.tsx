"use client";

import { WorkspaceModulePage } from "@/components/workspace/module-status-card";

export default function GoalsPage() {
  return (
    <WorkspaceModulePage
      title="Financial Goals"
      description="Savings targets, milestone progress tracking, and workspace-scoped goal planning."
      allowedWorkspaces={["personal", "minor", "parent", "business"]}
      scheduledTask="T3.2 / T5.2"
      plannedCapabilities={[
        "Create and fund workspace-scoped savings, allowance, and revenue goals",
        "Exact integer paise target tracking and projected completion dates",
        "Milestone notifications upon reaching 50%, 80%, and 100%",
        "Role-appropriate recommendations tuned to workspace goals",
      ]}
    />
  );
}
