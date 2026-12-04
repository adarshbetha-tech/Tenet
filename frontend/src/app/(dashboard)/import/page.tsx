"use client";

import { WorkspaceModulePage } from "@/components/workspace/module-status-card";

export default function ImportPage() {
  return (
    <WorkspaceModulePage
      title="Statement Import Center"
      description="Upload simulated Indian bank CSV/XLSX/PDF statements with deterministic deduplication."
      allowedWorkspaces={["personal", "minor", "parent", "business"]}
      scheduledTask="T2.1"
      plannedCapabilities={[
        "Auto-detect SBI, HDFC, ICICI, Axis, and Kotak CSV/XLSX column mappings",
        "Exact integer paise normalization with preview and rollback batching",
        "SHA-256 + UPI RRN duplicate detection prior to commit",
        "Simulated Account Aggregator sandbox feed",
      ]}
    />
  );
}
