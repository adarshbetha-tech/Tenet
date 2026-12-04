import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

/**
 * Merges Tailwind CSS class names conditionally without style conflicts.
 */
export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}

export interface FormatINROptions {
  compact?: boolean;
  showSign?: boolean;
  decimals?: number;
}

/**
 * Formats numeric amounts in Indian Rupee (INR) with en-IN Lakh/Crore grouping.
 */
export function formatINR(amount: number, options: FormatINROptions = {}): string {
  const { compact = false, showSign = false, decimals = 2 } = options;

  if (!Number.isFinite(amount)) {
    return "₹0.00";
  }

  const sign = amount < 0 ? "-" : showSign && amount > 0 ? "+" : "";
  const absAmount = Math.abs(amount);

  if (compact) {
    if (absAmount >= 1_00_00_000) {
      return `${sign}₹${(absAmount / 1_00_00_000).toFixed(decimals)} Cr`;
    }
    if (absAmount >= 1_00_000) {
      return `${sign}₹${(absAmount / 1_00_000).toFixed(decimals)} L`;
    }
    if (absAmount >= 1_000) {
      return `${sign}₹${(absAmount / 1_000).toFixed(1)} K`;
    }
  }

  const formatted = new Intl.NumberFormat("en-IN", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(absAmount);

  return `${sign}₹${formatted}`;
}

/**
 * Formats ISO date strings or Date instances into readable Indian locale dates.
 */
export function formatDate(dateInput: string | Date): string {
  const date = dateInput instanceof Date ? dateInput : new Date(dateInput);
  if (Number.isNaN(date.getTime())) {
    return String(dateInput);
  }
  return new Intl.DateTimeFormat("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  }).format(date);
}
