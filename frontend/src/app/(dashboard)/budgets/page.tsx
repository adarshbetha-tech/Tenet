"use client";

import { WorkspaceModulePage } from "@/components/workspace/module-status-card";

export default function BudgetsPage() {
  return (
    <WorkspaceModulePage
      title="Budgets & Thresholds"
      description="Category spending caps, burn-rate alerts, and budget vs. actual variance tracking."
      allowedWorkspaces={["personal", "minor", "parent", "business"]}
      scheduledTask="T3.2"
      plannedCapabilities={[
        "Create category budgets denominated in integer paise",
        "Automated 80% warning and 100% breach alerts via Notification Center",
        "Strict workspace isolation between Personal, Minor, Parent, and Business budgets",
        "Month-over-month adherence tracking",
      ]}
    />
  );
}
