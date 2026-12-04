"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowUpRight, Check, Landmark, Plus } from "lucide-react";
import {
  Area,
  AreaChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
} from "recharts";
import type { WorkspaceAccount } from "@/lib/api";
import { cn } from "@/lib/utils";
import {
  formatInrCompactFromMinor,
  formatInrFromRupees,
  getBankAccent,
} from "./formatters";

export interface MonthlyCashflowPoint {
  label: string;
  income: number;
  expense: number;
  net: number;
}

export function BalanceHeroWidget({
  accounts,
  selectedAccountIds,
  onToggleAccount,
  savingsRatePct,
  totalIncome,
  totalExpense,
  cashflowPoints,
}: {
  accounts: WorkspaceAccount[];
  selectedAccountIds: string[];
  onToggleAccount: (id: string) => void;
  savingsRatePct: number;
  totalIncome: number;
  totalExpense: number;
  cashflowPoints: MonthlyCashflowPoint[];
}) {
  const activeAccounts = accounts.filter((a) => selectedAccountIds.includes(a.id));
  const selectedBalanceMinor = activeAccounts.reduce(
    (sum, acc) => sum + (acc.available_balance_minor || 0),
    0
  );

  // Build deterministic chart series from real monthly cash-flow history + current balance
  const chartData = React.useMemo(() => {
    const baseRupees = selectedBalanceMinor / 100;
    if (cashflowPoints.length > 0 && cashflowPoints.some((p) => p.income > 0 || p.expense > 0)) {
      let running = Math.max(
        0,
        baseRupees - cashflowPoints.reduce((acc, p) => acc + (p.net || 0), 0)
      );
      return cashflowPoints.map((pt) => {
        running = Math.max(0, running + (pt.net || 0));
        return {
          name: pt.label.split(" ")[0]?.toUpperCase() || pt.label,
          balance: Math.round(running),
          income: pt.income,
          expense: pt.expense,
        };
      });
    }

    const now = new Date();
    return Array.from({ length: 5 }, (_, idx) => {
      const dt = new Date(now.getFullYear(), now.getMonth() - (4 - idx), 1);
      return {
        name: dt.toLocaleString("en-US", { month: "short" }).toUpperCase(),
        balance: Math.round(baseRupees),
        income: 0,
        expense: 0,
      };
    });
  }, [cashflowPoints, selectedBalanceMinor]);

  const hasCashflowActivity = totalIncome > 0 || totalExpense > 0;

  return (
    <section
      aria-label="Banks and Total Balance"
      className="rounded-2xl border border-border/90 bg-card p-5 sm:p-6 shadow-fintech-card"
    >
      <div className="grid grid-cols-1 md:grid-cols-12 gap-6 items-stretch">
        {/* Left: Bank Selector List */}
        <div className="md:col-span-5 flex flex-col justify-between space-y-4 md:border-r md:border-border/70 md:pr-5">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-muted-foreground">
              <Landmark className="h-3.5 w-3.5" />
              <h2 className="text-[11px] font-bold tracking-[0.12em] uppercase">
                Banks
              </h2>
            </div>
            <Link
              href="/accounts"
              aria-label="Add or manage bank accounts"
              className="text-[11px] font-medium text-primary hover:underline inline-flex items-center gap-1"
            >
              <Plus className="h-3 w-3" /> Manage
            </Link>
          </div>

          <div className="space-y-2 flex-1">
            {accounts.length === 0 ? (
              <div className="p-3 rounded-xl border border-dashed border-border text-xs text-muted-foreground">
                No accounts linked yet. Add a simulated account under Banks.
              </div>
            ) : (
              accounts.map((acc) => {
                const isSelected = selectedAccountIds.includes(acc.id);
                const accent = getBankAccent(acc.bank_name || acc.account_name);
                return (
                  <button
                    key={acc.id}
                    type="button"
                    onClick={() => onToggleAccount(acc.id)}
                    className={cn(
                      "w-full flex items-center justify-between gap-2.5 px-3 py-2.5 rounded-xl border text-left transition-all",
                      isSelected
                        ? "bg-secondary/75 border-primary/35 shadow-sm"
                        : "bg-secondary/30 border-border/60 opacity-65 hover:opacity-100"
                    )}
                  >
                    <div className="flex items-center gap-2.5 min-w-0">
                      <span
                        className={cn(
                          "h-4 w-4 rounded flex items-center justify-center border shrink-0 transition-colors",
                          isSelected
                            ? "bg-primary border-primary text-primary-foreground"
                            : "border-muted-foreground/40 bg-background/50"
                        )}
                      >
                        {isSelected && <Check className="h-3 w-3 stroke-[3]" />}
                      </span>
                      <span
                        className={cn(
                          "h-6 w-6 rounded-full border text-[10px] font-bold flex items-center justify-center shrink-0",
                          accent.bgClass,
                          accent.textClass
                        )}
                      >
                        {accent.short}
                      </span>
                      <span className="text-xs font-medium truncate">
                        {acc.bank_name || acc.account_name}
                      </span>
                    </div>
                    <span className="text-xs font-mono font-semibold tabular-nums shrink-0">
                      {formatInrCompactFromMinor(acc.available_balance_minor || 0)}
                    </span>
                  </button>
                );
              })
            )}
          </div>
        </div>

        {/* Right: Total Balance + Smooth Gradient Area Chart */}
        <div className="md:col-span-7 flex flex-col justify-between space-y-4">
          <div>
            <div className="flex items-center gap-1.5 text-muted-foreground">
              <span className="h-4 w-4 rounded-full border border-border flex items-center justify-center text-[10px] font-bold text-primary">
                ₹
              </span>
              <span className="text-[11px] font-bold tracking-[0.12em] uppercase">
                Total Balance
              </span>
            </div>

            <p className="text-3xl sm:text-4xl font-extrabold tracking-tight font-mono tabular-nums mt-2 text-foreground">
              {formatInrCompactFromMinor(selectedBalanceMinor)}
            </p>

            <div className="flex flex-wrap items-center gap-2 mt-1.5 text-xs">
              <span className="inline-flex items-center gap-1 text-foreground font-semibold">
                <ArrowUpRight className="h-3.5 w-3.5 text-primary" />
                {hasCashflowActivity
                  ? `${savingsRatePct.toFixed(1)}% 30d savings rate`
                  : `${activeAccounts.length} active account(s) selected`}
              </span>
              {hasCashflowActivity && (
                <span className="text-muted-foreground">
                  &bull; {formatInrFromRupees(totalIncome)} in / {formatInrFromRupees(totalExpense)} out
                </span>
              )}
            </div>
          </div>

          {/* Smooth Area Sparkline Chart */}
          <div className="h-36 w-full pt-1">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={chartData} margin={{ top: 8, right: 8, left: 8, bottom: 0 }}>
                <defs>
                  <linearGradient id="bentoBalanceGradient" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="var(--bento-chart)" stopOpacity={0.42} />
                    <stop offset="100%" stopColor="var(--bento-chart)" stopOpacity={0.02} />
                  </linearGradient>
                </defs>
                <XAxis
                  dataKey="name"
                  axisLine={false}
                  tickLine={false}
                  tick={{ fill: "currentColor", fontSize: 10, opacity: 0.65 }}
                  dy={6}
                />
                <Tooltip
                  cursor={{ stroke: "var(--bento-chart)", strokeWidth: 1, strokeDasharray: "3 3" }}
                  content={({ active, payload }) => {
                    if (!active || !payload?.length) return null;
                    const pt = payload[0].payload as { name: string; balance: number };
                    return (
                      <div className="rounded-lg border border-border bg-popover px-2.5 py-1.5 text-xs shadow-fintech-elevated">
                        <p className="text-[10px] font-mono text-muted-foreground">{pt.name}</p>
                        <p className="font-mono font-bold text-foreground">
                          {formatInrFromRupees(pt.balance)}
                        </p>
                      </div>
                    );
                  }}
                />
                <Area
                  type="monotone"
                  dataKey="balance"
                  stroke="var(--bento-chart)"
                  strokeWidth={2.25}
                  fill="url(#bentoBalanceGradient)"
                  activeDot={{ r: 4, fill: "var(--bento-chart)", strokeWidth: 0 }}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </section>
  );
}
