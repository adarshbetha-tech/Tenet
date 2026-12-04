"use client";

import { WorkspaceModulePage } from "@/components/workspace/module-status-card";

export default function BusinessInventoryPage() {
  return (
    <WorkspaceModulePage
      title="Inventory Management"
      description="SKU stock tracking, unit costs, low-stock threshold alerts, and movement ledgers."
      allowedWorkspaces={["business"]}
      scheduledTask="T5.2"
      plannedCapabilities={[
        "Create and manage business SKUs with integer cost and selling prices",
        "Immutable inventory_movements log for restocks, sales, and adjustments",
        "Automated low-stock alerts surfaced in the Notification Center",
        "Inventory valuation and fast/slow-moving item summaries",
      ]}
    />
  );
}
