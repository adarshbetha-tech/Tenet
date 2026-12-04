export function formatInrCompactFromMinor(minor: number): string {
  const rupees = minor / 100;
  const hasPaise = Math.abs(minor % 100) !== 0;
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: hasPaise ? 2 : 0,
    maximumFractionDigits: hasPaise ? 2 : 0,
  }).format(rupees);
}

export function formatInrFromRupees(rupees: number): string {
  const rounded = Math.round(rupees * 100) / 100;
  const hasPaise = Math.abs(rounded - Math.trunc(rounded)) > 0.001;
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: hasPaise ? 2 : 0,
    maximumFractionDigits: hasPaise ? 2 : 0,
  }).format(rounded);
}

export function getBankAccent(bankName: string): {
  short: string;
  bgClass: string;
  textClass: string;
} {
  const lower = bankName.toLowerCase();
  if (lower.includes("hdfc")) {
    return { short: "HD", bgClass: "bg-rose-500/15 border-rose-500/35", textClass: "text-rose-400" };
  }
  if (lower.includes("sbi") || lower.includes("state bank")) {
    return { short: "SB", bgClass: "bg-sky-500/15 border-sky-500/35", textClass: "text-sky-400" };
  }
  if (lower.includes("icici")) {
    return { short: "IC", bgClass: "bg-amber-500/15 border-amber-500/35", textClass: "text-amber-400" };
  }
  if (lower.includes("axis")) {
    return { short: "AX", bgClass: "bg-fuchsia-500/15 border-fuchsia-500/35", textClass: "text-fuchsia-400" };
  }
  const letters = bankName
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase() || "")
    .join("");
  return {
    short: letters || "BK",
    bgClass: "bg-primary/15 border-primary/35",
    textClass: "text-primary",
  };
}
