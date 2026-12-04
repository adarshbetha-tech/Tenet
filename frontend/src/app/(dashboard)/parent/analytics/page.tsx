"use client";

import { WorkspaceModulePage } from "@/components/workspace/module-status-card";

export default function ParentAnalyticsPage() {
  return (
    <WorkspaceModulePage
      title="Spending Analytics"
      description="Consolidated allowance burn rate, category trends, and anomaly summary across linked minor accounts."
      allowedWorkspaces={["parent"]}
      scheduledTask="T4.2"
      plannedCapabilities={[
        "Cross-minor spending breakdown strictly via authorized parent_minor_links",
        "Monthly allowance utilization vs. configured spending limits",
        "Merchant category concentration and unusual time-of-day flags",
        "Exportable family financial summary reports",
      ]}
    />
  );
}
