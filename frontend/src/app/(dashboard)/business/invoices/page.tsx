"use client";

import { WorkspaceModulePage } from "@/components/workspace/module-status-card";

export default function BusinessInvoicesPage() {
  return (
    <WorkspaceModulePage
      title="Invoice Generation"
      description="Create GST-ready invoices, track receivables aging, and mark payments settled."
      allowedWorkspaces={["business"]}
      scheduledTask="T5.2"
      plannedCapabilities={[
        "Automated sequential invoice numbering and GST line-item calculation in paise",
        "Receivables aging buckets (Current, 1-30d, 31-60d, 60d+ overdue)",
        "Overdue invoice reminder notifications",
        "Printable invoice summary export",
      ]}
    />
  );
}
