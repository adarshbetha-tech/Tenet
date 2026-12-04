"use client";

import { WorkspaceModulePage } from "@/components/workspace/module-status-card";

export default function InsightsPage() {
  return (
    <WorkspaceModulePage
      title="AI Financial Insights"
      description="Explainable, workspace-isolated pattern analysis and cash-flow intelligence."
      allowedWorkspaces={["personal", "minor", "parent", "business"]}
      scheduledTask="T6.1"
      plannedCapabilities={[
        "Explainable AI narrative summaries computed strictly over SQL/Python metrics",
        "Health score computation driven by savings rate, recurring burden, and volatility",
        "Workspace-tailored insight feeds for Personal, Minor, Parent, and Business",
        "Transparent calculation breakdown for every displayed metric",
      ]}
    />
  );
}
