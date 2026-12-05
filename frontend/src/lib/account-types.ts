import type { AccountOwnershipType } from "@/lib/api";

export const ACCOUNT_TYPE_OPTIONS: Array<{
  value: string;
  label: string;
  description: string;
}> = [
  { value: "savings", label: "Savings Account", description: "Everyday banking, UPI & liquid reserves" },
  { value: "current", label: "Current Account", description: "High-frequency transactions or business operations" },
  { value: "salary", label: "Salary Account", description: "Primary payroll credit & monthly inflows" },
  { value: "joint", label: "Joint Account", description: "Co-held household or partner banking" },
  { value: "fixed_deposit", label: "Fixed Deposit", description: "Term deposit locked for fixed tenure & yield" },
  { value: "recurring_deposit", label: "Recurring Deposit", description: "Scheduled monthly deposit savings" },
];

export const OWNERSHIP_OPTIONS: Array<{
  value: AccountOwnershipType;
  label: string;
  description: string;
  badgeClass: string;
}> = [
  {
    value: "personal",
    label: "Personal",
    description: "Private individual finances & personal budgets",
    badgeClass: "bg-indigo-500/10 text-indigo-500 border-indigo-500/30",
  },
  {
    value: "family",
    label: "Family",
    description: "Shared household budgets, members & contributions",
    badgeClass: "bg-sky-500/10 text-sky-500 border-sky-500/30",
  },
  {
    value: "joint",
    label: "Joint",
    description: "Co-owned account shared with a partner or co-holder",
    badgeClass: "bg-emerald-500/10 text-emerald-500 border-emerald-500/30",
  },
];

export function formatAccountTypeLabel(raw?: string | null): string {
  const found = ACCOUNT_TYPE_OPTIONS.find((opt) => opt.value === raw);
  if (found) return found.label;
  return (raw || "savings").replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

export function getOwnershipMeta(raw?: string | null) {
  return (
    OWNERSHIP_OPTIONS.find((opt) => opt.value === raw) || OWNERSHIP_OPTIONS[0]
  );
}
