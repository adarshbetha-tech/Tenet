"use client";

import { WorkspaceModulePage } from "@/components/workspace/module-status-card";

export default function BusinessCashFlowPage() {
  return (
    <WorkspaceModulePage
      title="Business Cash Flow Forecasting"
      description="30/60/90-day operating liquidity outlook incorporating receivables and payables."
      allowedWorkspaces={["business"]}
      scheduledTask="T5.2"
      plannedCapabilities={[
        "Deterministic cash inflow/outflow projections in integer paise",
        "Expected collections from open invoices and recurring supplier payouts",
        "Low-cash runway alert thresholds",
        "Scenario testing for inventory restock timing",
      ]}
    />
  );
}
