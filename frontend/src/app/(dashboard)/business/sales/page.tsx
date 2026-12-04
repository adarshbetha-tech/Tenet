"use client";

import { WorkspaceModulePage } from "@/components/workspace/module-status-card";

export default function BusinessSalesPage() {
  return (
    <WorkspaceModulePage
      title="Sales Management"
      description="Record orders, track gross sales revenue, and link settlements to business accounts."
      allowedWorkspaces={["business"]}
      scheduledTask="T5.2"
      plannedCapabilities={[
        "Point-of-sale and order logging persisted in business_sales",
        "GST rate and taxable subtotal breakdowns in exact integer paise",
        "Automatic inventory stock deduction when linked SKUs sell",
        "Daily and monthly revenue summaries strictly isolated to Business workspaces",
      ]}
    />
  );
}
