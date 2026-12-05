"use client";

import * as React from "react";
import { Building2, CheckCircle2, Coins, ShieldCheck, Users, Wallet } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import type { WorkspaceType } from "@/lib/api";
import { cn } from "@/lib/utils";

export type PrimaryWorkspaceTrack = "personal" | "parental" | "business";
export type ParentalRoleChoice = "parent" | "minor";

interface TrackCardDef {
  id: PrimaryWorkspaceTrack;
  title: string;
  subtitle: string;
  icon: React.ComponentType<{ className?: string }>;
  accentClass: string;
  highlights: string[];
}

const PRIMARY_TRACKS: TrackCardDef[] = [
  {
    id: "personal",
    title: "Personal Finance",
    subtitle: "Private salary, expenses, budgets, savings & forecasts",
    icon: Wallet,
    accentClass: "text-teal-500 bg-teal-500/10 border-teal-500/30",
    highlights: [
      "Personal income & expenses",
      "Monthly budgets & savings goals",
      "Bank accounts & subscriptions",
      "Forecasts & AI recommendations",
    ],
  },
  {
    id: "parental",
    title: "Parental Finance",
    subtitle: "Family allowances, spending limits, approvals & learning",
    icon: Users,
    accentClass: "text-sky-500 bg-sky-500/10 border-sky-500/30",
    highlights: [
      "Children's allowances & spending caps",
      "Expense monitoring & ₹3,000+ approvals",
      "Financial education modules",
      "Separate Parent & Minor roles",
    ],
  },
  {
    id: "business",
    title: "Business Finance",
    subtitle: "MSME cash flow, P&L, invoices, inventory & growth",
    icon: Building2,
    accentClass: "text-amber-500 bg-amber-500/10 border-amber-500/30",
    highlights: [
      "Business income & expenses",
      "Cash flow & accrual Profit & Loss",
      "Customers, GST invoices & inventory",
      "Forecasting & AI business insights",
    ],
  },
];

export function WorkspaceSelectionCards({
  selectedTrack,
  parentalRole,
  onSelectTrack,
  onSelectParentalRole,
}: {
  selectedTrack: PrimaryWorkspaceTrack;
  parentalRole: ParentalRoleChoice;
  onSelectTrack: (track: PrimaryWorkspaceTrack) => void;
  onSelectParentalRole: (role: ParentalRoleChoice) => void;
}) {
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {PRIMARY_TRACKS.map((card) => {
          const Icon = card.icon;
          const active = selectedTrack === card.id;
          return (
            <button
              key={card.id}
              type="button"
              onClick={() => onSelectTrack(card.id)}
              aria-pressed={active}
              className={cn(
                "text-left rounded-2xl border p-5 transition-all duration-200 flex flex-col justify-between gap-4 hover:-translate-y-0.5 hover:shadow-lg",
                active
                  ? "border-primary bg-primary/5 ring-2 ring-primary/40 shadow-md"
                  : "border-border bg-card hover:border-primary/40"
              )}
            >
              <div className="space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <div className={cn("h-11 w-11 rounded-xl border flex items-center justify-center", card.accentClass)}>
                    <Icon className="h-5 w-5" />
                  </div>
                  {active && (
                    <Badge className="gap-1">
                      <CheckCircle2 className="h-3 w-3" /> Selected
                    </Badge>
                  )}
                </div>
                <div>
                  <h3 className="text-base font-bold tracking-tight">{card.title}</h3>
                  <p className="text-xs text-muted-foreground mt-0.5">{card.subtitle}</p>
                </div>
                <ul className="space-y-1.5 pt-1">
                  {card.highlights.map((pt) => (
                    <li key={pt} className="text-[11px] text-foreground/85 flex items-center gap-2">
                      <span className="h-1.5 w-1.5 rounded-full bg-primary shrink-0" />
                      <span>{pt}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </button>
          );
        })}
      </div>

      {selectedTrack === "parental" && (
        <div className="rounded-2xl border border-sky-500/30 bg-sky-500/5 p-4 sm:p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h4 className="text-sm font-semibold">Choose Your Parental Finance Role</h4>
              <p className="text-xs text-muted-foreground">
                Parent and Minor workspaces remain strictly isolated until an authorized parent-minor consent link is accepted.
              </p>
            </div>
            <Badge variant="outline" className="gap-1 text-[10px]">
              <ShieldCheck className="h-3 w-3 text-sky-500" /> Explicit Link Authorization
            </Badge>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <button
              type="button"
              onClick={() => onSelectParentalRole("parent")}
              aria-pressed={parentalRole === "parent"}
              className={cn(
                "text-left rounded-xl border p-4 transition-all",
                parentalRole === "parent"
                  ? "border-primary bg-background ring-2 ring-primary/40"
                  : "border-border bg-card/70 hover:border-primary/40"
              )}
            >
              <div className="flex items-center justify-between mb-1">
                <span className="text-sm font-semibold flex items-center gap-1.5">
                  <Users className="h-4 w-4 text-sky-500" /> Parent / Guardian
                </span>
                {parentalRole === "parent" && <CheckCircle2 className="h-4 w-4 text-primary" />}
              </div>
              <p className="text-xs text-muted-foreground">
                Manage allowances, configure ₹3,000+ approval thresholds, monitor linked minors, and approve or reject requests.
              </p>
            </button>

            <button
              type="button"
              onClick={() => onSelectParentalRole("minor")}
              aria-pressed={parentalRole === "minor"}
              className={cn(
                "text-left rounded-xl border p-4 transition-all",
                parentalRole === "minor"
                  ? "border-primary bg-background ring-2 ring-primary/40"
                  : "border-border bg-card/70 hover:border-primary/40"
              )}
            >
              <div className="flex items-center justify-between mb-1">
                <span className="text-sm font-semibold flex items-center gap-1.5">
                  <Coins className="h-4 w-4 text-emerald-500" /> Child / Minor
                </span>
                {parentalRole === "minor" && <CheckCircle2 className="h-4 w-4 text-primary" />}
              </div>
              <p className="text-xs text-muted-foreground">
                Track allowance, build savings goals, request parent approvals, and complete financial literacy modules.
              </p>
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

export function resolveBackendWorkspaceType(
  track: PrimaryWorkspaceTrack,
  parentalRole: ParentalRoleChoice
): WorkspaceType {
  if (track === "parental") return parentalRole;
  return track;
}
