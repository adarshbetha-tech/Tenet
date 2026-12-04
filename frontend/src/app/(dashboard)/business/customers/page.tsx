"use client";

import { WorkspaceModulePage } from "@/components/workspace/module-status-card";

export default function BusinessCustomersPage() {
  return (
    <WorkspaceModulePage
      title="Customers & Receivables"
      description="Track business buyers, open invoice balances, and repeat payment behavior."
      allowedWorkspaces={["business"]}
      scheduledTask="T5.2"
      plannedCapabilities={[
        "Customer ledger derived from business invoices and sales records",
        "Total billed, collected, and overdue balance per customer",
        "Repeat buyer contribution metrics",
        "Quick invoice lookup by customer GSTIN or contact",
      ]}
    />
  );
}
