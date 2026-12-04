"use client";

import { WorkspaceModulePage } from "@/components/workspace/module-status-card";

export default function SubscriptionsPage() {
  return (
    <WorkspaceModulePage
      title="Subscriptions & Recurring Payments"
      description="Automatic detection of recurring mandates, OTT subscriptions, and utility bills."
      allowedWorkspaces={["personal"]}
      scheduledTask="T3.1"
      plannedCapabilities={[
        "Cadence detection (monthly, quarterly, annual) over historical ledgers",
        "Upcoming debit calendar and total recurring commitment summary",
        "Price-hike alerts when a recurring bill exceeds historical baseline",
        "Pause or cancel reminder tracking",
      ]}
    />
  );
}
