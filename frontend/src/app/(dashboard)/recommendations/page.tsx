"use client";

import { WorkspaceModulePage } from "@/components/workspace/module-status-card";

export default function RecommendationsPage() {
  return (
    <WorkspaceModulePage
      title="Recommendations"
      description="Explainable, role-specific financial suggestions grounded in workspace metrics."
      allowedWorkspaces={["personal", "minor", "parent", "business"]}
      scheduledTask="T6.1"
      plannedCapabilities={[
        "Rule-based deterministic spending & cash-reserve recommendations",
        "Role-tailored guidance for Personal, Minor, Parent, and Business workspaces",
        "Plain-language explanations citing exact historical metrics (zero LLM math)",
        "Actionable suggestions with impact estimates",
      ]}
    />
  );
}
