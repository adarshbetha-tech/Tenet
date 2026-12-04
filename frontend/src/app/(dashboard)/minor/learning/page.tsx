"use client";

import { WorkspaceModulePage } from "@/components/workspace/module-status-card";

export default function MinorLearningPage() {
  return (
    <WorkspaceModulePage
      title="Financial Learning"
      description="Age-appropriate budgeting lessons, savings challenges, and smart spending literacy."
      allowedWorkspaces={["minor"]}
      scheduledTask="T6.4"
      plannedCapabilities={[
        "Interactive budgeting and compound savings bite-sized lessons",
        "Allowance allocation guidance (Needs vs. Wants vs. Savings)",
        "Age-appropriate terminology tailored for minor workspaces",
        "Milestone badges earned from hitting real savings goals",
      ]}
    />
  );
}
