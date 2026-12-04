"use client";

import { WorkspaceModulePage } from "@/components/workspace/module-status-card";

export default function AssistantPage() {
  return (
    <WorkspaceModulePage
      title="AI Financial Assistant"
      description="Grounded Q&A assistant backed by workspace-isolated deterministic financial data."
      allowedWorkspaces={["personal", "minor", "parent", "business"]}
      scheduledTask="T6.3"
      plannedCapabilities={[
        "Natural-language financial explanations grounded in verified Python/SQL sums",
        "Strict workspace context isolation with RBAC permission verification",
        "Role-appropriate educational guidance for Minor workspaces",
        "Honest fallback explanations when AI API keys are unconfigured",
      ]}
    />
  );
}
