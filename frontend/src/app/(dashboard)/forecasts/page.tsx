"use client";

import { WorkspaceModulePage } from "@/components/workspace/module-status-card";

export default function ForecastsPage() {
  return (
    <WorkspaceModulePage
      title="Income & Expense Forecasts"
      description="Deterministic 30/60/90-day balance projections and shortage warnings."
      allowedWorkspaces={["personal"]}
      scheduledTask="T6.1"
      plannedCapabilities={[
        "30/60/90-day cash balance projections using exact paise arithmetic",
        "Incorporates confirmed recurring subscriptions and expected salary credits",
        "What-if simulation sliders for planned discretionary purchases",
        "Low-balance threshold warnings prior to upcoming bills",
      ]}
    />
  );
}
