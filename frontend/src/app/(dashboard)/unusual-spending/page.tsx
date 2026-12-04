"use client";

import { WorkspaceModulePage } from "@/components/workspace/module-status-card";

export default function UnusualSpendingPage() {
  return (
    <WorkspaceModulePage
      title="Unusual Spending Detection"
      description="Deterministic Z-score / IQR anomaly alerts, odd-hour flags, and duplicate detection."
      allowedWorkspaces={["personal", "parent", "business"]}
      scheduledTask="T2.2 / T4.1 / T5.1"
      plannedCapabilities={[
        "Deterministic category Z-score and IQR outlier detection",
        "Fuzzy duplicate transaction detection within configurable windows",
        "Human-readable explanation strings for every anomaly flag",
        "One-click dismissal or escalation to in-app notifications",
      ]}
    />
  );
}
