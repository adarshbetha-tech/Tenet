"use client";

import { WorkspaceModulePage } from "@/components/workspace/module-status-card";

export default function BusinessProfitLossPage() {
  return (
    <WorkspaceModulePage
      title="Profit and Loss Analysis"
      description="Deterministic revenue, COGS, operating expenses, and net margin reporting."
      allowedWorkspaces={["business"]}
      scheduledTask="T5.2"
      plannedCapabilities={[
        "Exact SQL/Python integer summation of revenue minus COGS and expenses",
        "Gross margin and operating profit percentages by period",
        "Expense category attribution across vendor payouts",
        "Period-over-period P&L export",
      ]}
    />
  );
}
