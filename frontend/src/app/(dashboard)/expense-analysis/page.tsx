"use client";

import { WorkspaceModulePage } from "@/components/workspace/module-status-card";

export default function ExpenseAnalysisPage() {
  return (
    <WorkspaceModulePage
      title="Expense Analysis"
      description="Monthly outflow breakdown, category distribution, and merchant concentration for Personal Finance."
      allowedWorkspaces={["personal"]}
      scheduledTask="T3.2"
      plannedCapabilities={[
        "Monthly and category-wise expense breakdowns calculated in paise",
        "Merchant-level spend distribution and month-over-month comparisons",
        "Needs-review queue for ambiguous UPI peer/merchant descriptions",
        "CSV and JSON export synced with categorized transactions",
      ]}
    />
  );
}
