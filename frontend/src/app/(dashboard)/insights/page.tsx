"use client";

import * as React from "react";
import {
  TrendingUp,
  Sparkles,
  AlertTriangle,
  AlertCircle,
  CheckCircle2,
  Calendar,
  CreditCard,
  Repeat,
  Sliders,
  ArrowRight,
  ShieldCheck,
  ChevronRight,
  DollarSign,
  Activity,
  Zap,
} from "lucide-react";
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  ReferenceLine,
} from "recharts";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { formatINR } from "@/lib/utils";

interface RecurringItem {
  id: string;
  payee: string;
  type: "rent" | "emi" | "subscription" | "utility";
  amount: number;
  frequency: string;
  nextDue: string;
  daysRemaining: number;
  confidence: string;
}

export default function InsightsAndForecastPage() {
  const [spendReductionPct, setSpendReductionPct] = React.useState<number>(0);

  const recurringList: RecurringItem[] = [
    { id: "r1", payee: "House Landlord", type: "rent", amount: 28000, frequency: "Monthly", nextDue: "26 Dec 2026", daysRemaining: 26, confidence: "100%" },
    { id: "r2", payee: "HDFC Personal Loan EMI", type: "emi", amount: 14500, frequency: "Monthly", nextDue: "18 Dec 2026", daysRemaining: 18, confidence: "100%" },
    { id: "r3", payee: "Netflix India", type: "subscription", amount: 649, frequency: "Monthly", nextDue: "15 Dec 2026", daysRemaining: 15, confidence: "95%" },
    { id: "r4", payee: "Reliance Jio Fiber", type: "utility", amount: 666, frequency: "Monthly", nextDue: "10 Dec 2026", daysRemaining: 10, confidence: "92%" },
    { id: "r5", payee: "Spotify Premium", type: "subscription", amount: 119, frequency: "Monthly", nextDue: "22 Dec 2026", daysRemaining: 22, confidence: "98%" },
  ];

  // Dynamic Cash Flow Forecast with What-If slider calculation
  const initialBalance = 145820;
  const baseDailyBurn = 2080;
  const adjustedDailyBurn = baseDailyBurn * (1 - spendReductionPct / 100);

  const forecastData = React.useMemo(() => {
    let balance = initialBalance;
    const days = 30;
    const list = [];
    const now = new Date();

    for (let d = 1; d <= days; d++) {
      const dayDate = new Date(now.getTime() + d * 24 * 60 * 60 * 1000);
      const label = dayDate.toLocaleDateString("en-IN", { day: "numeric", month: "short" });

      // Check recurring debits on this day
      let debits = 0;
      if (d === 10) debits += 666; // Jio
      if (d === 15) debits += 649; // Netflix
      if (d === 18) debits += 14500; // Loan EMI
      if (d === 26) debits += 28000; // Rent

      balance = balance - debits - adjustedDailyBurn;
      const spread = 450 * Math.sqrt(d);

      list.push({
        day: d,
        date: label,
        median: Math.round(balance),
        upper: Math.round(balance + spread),
        lower: Math.max(0, Math.round(balance - spread)),
      });
    }
    return list;
  }, [adjustedDailyBurn]);

  const monthEndProjected = forecastData[forecastData.length - 1].median;
  const savingsGained = Math.round((baseDailyBurn - adjustedDailyBurn) * 30);
  const shortageThreshold = 20000;
  const hasShortage = monthEndProjected < shortageThreshold;

  const insightsFeed = [
    {
      id: "f1",
      type: "alert",
      badge: "High Priority",
      title: "Dining Spend Spike Detected",
      description: "Food & Dining spend is 28% higher than last week. 6 Swiggy orders totaling ₹4,210 placed in 4 days.",
      why: "Flagged because 7-day spend exceeded 1.5x your 30-day category median.",
      action: "Set Dining Cap",
    },
    {
      id: "f2",
      type: "recurring",
      badge: "Subscription Audit",
      title: "3 Active OTT Subscriptions Detected",
      description: "You are currently paying ₹1,417/month for Netflix, Prime Video, and Spotify.",
      why: "Detected consecutive monthly recurring debits with 98% interval consistency.",
      action: "Review Subscriptions",
    },
    {
      id: "f3",
      type: "runway",
      badge: "Healthy Runway",
      title: "Comfortable Emergency Buffer",
      description: `At your adjusted burn of ${formatINR(adjustedDailyBurn)}/day, your reserves give you 70+ days of emergency runway.`,
      why: "Current liquid account balance divided by estimated daily cash outflow.",
      action: "Transfer to SIP",
    },
  ];

  return (
    <div className="space-y-8 animate-in fade-in-50 duration-300">
      {/* Top Header */}
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-foreground">Cash-Flow Forecast & Insights</h1>
        <p className="text-xs text-muted-foreground mt-0.5">
          Predictive balance modeling, recurring payment grouping, and interactive scenario simulations.
        </p>
      </div>

      {/* Forecast Chart & What-If Slider Section */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Main Forecast Chart with Confidence Band */}
        <Card className="lg:col-span-2 p-6 flex flex-col justify-between space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between pb-3 border-b gap-2">
            <div>
              <div className="flex items-center space-x-2">
                <TrendingUp className="w-4 h-4 text-primary" />
                <h2 className="text-base font-bold text-foreground">30-Day Cash-Flow Projection</h2>
              </div>
              <p className="text-xs text-muted-foreground">Includes recurring EMI/rent schedules and daily burn rate</p>
            </div>

            <div className="flex items-center space-x-2">
              <Badge variant={hasShortage ? "destructive" : "income"}>
                {hasShortage ? (
                  <span className="flex items-center">
                    <AlertTriangle className="w-3 h-3 mr-1" /> Shortfall Warning
                  </span>
                ) : (
                  <span className="flex items-center">
                    <CheckCircle2 className="w-3 h-3 mr-1" /> Safe Runway
                  </span>
                )}
              </Badge>
              <span className="text-xs font-mono font-bold tabular-nums text-foreground">
                Month-End: {formatINR(monthEndProjected)}
              </span>
            </div>
          </div>

          {/* Recharts Area Chart with Confidence Band */}
          <div className="h-72 w-full pt-2">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={forecastData} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
                <defs>
                  <linearGradient id="forecastBand" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#6366F1" stopOpacity={0.25} />
                    <stop offset="95%" stopColor="#6366F1" stopOpacity={0.02} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" vertical={false} opacity={0.2} />
                <XAxis dataKey="date" tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} />
                <YAxis
                  tickFormatter={(val) => `₹${(val / 1000).toFixed(0)}k`}
                  tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }}
                />
                <Tooltip
                  formatter={(val: any) => [formatINR(val), ""]}
                  contentStyle={{
                    backgroundColor: "hsl(var(--card))",
                    border: "1px solid hsl(var(--border))",
                    borderRadius: "8px",
                    fontSize: "12px",
                  }}
                />
                <ReferenceLine y={shortageThreshold} stroke="#F43F5E" strokeDasharray="4 4" label={{ value: "Reserve Buffer (₹20k)", fill: "#F43F5E", fontSize: 10 }} />
                <Area type="monotone" dataKey="upper" stroke="none" fill="#6366F1" fillOpacity={0.08} name="Upper Band (Optimistic)" />
                <Area type="monotone" dataKey="median" stroke="#6366F1" strokeWidth={2.5} fill="url(#forecastBand)" name="Median Forecast" />
                <Area type="monotone" dataKey="lower" stroke="none" fill="#6366F1" fillOpacity={0.08} name="Lower Band (Conservative)" />
              </AreaChart>
            </ResponsiveContainer>
          </div>

          <div className="flex items-center justify-between text-xs text-muted-foreground pt-2 border-t">
            <span>Confidence interval: 90% (IQR + daily spend standard deviation)</span>
            <span className="font-mono">Reserve Buffer: {formatINR(shortageThreshold)}</span>
          </div>
        </Card>

        {/* Interactive What-If Scenario Slider */}
        <Card className="p-6 flex flex-col justify-between space-y-5">
          <div className="space-y-2">
            <div className="flex items-center space-x-2">
              <Sliders className="w-4 h-4 text-indigo-500" />
              <h2 className="text-base font-bold text-foreground">Interactive &quot;What-If&quot; Slider</h2>
            </div>
            <p className="text-xs text-muted-foreground leading-relaxed">
              Slide to simulate the effect of cutting discretionary spending (Dining, Shopping, Entertainment) on your month-end bank balance.
            </p>
          </div>

          {/* Slider Control */}
          <div className="space-y-3 p-4 rounded-xl bg-secondary/30 border border-border/80">
            <div className="flex justify-between items-center text-xs font-semibold">
              <span className="text-muted-foreground">Discretionary Spend Cut:</span>
              <span className="text-primary font-bold tabular-nums text-sm">
                {spendReductionPct}%
              </span>
            </div>

            <input
              type="range"
              min="0"
              max="50"
              step="5"
              value={spendReductionPct}
              onChange={(e) => setSpendReductionPct(Number(e.target.value))}
              className="w-full accent-primary cursor-pointer h-2 bg-secondary rounded-lg"
            />

            <div className="flex justify-between text-[10px] text-muted-foreground font-mono">
              <span>0% (Current)</span>
              <span>25% Cut</span>
              <span>50% Max</span>
            </div>
          </div>

          {/* Live Outcome Metrics */}
          <div className="space-y-2 text-xs">
            <div className="flex justify-between p-2.5 rounded-lg bg-background border">
              <span className="text-muted-foreground">New Daily Burn:</span>
              <span className="font-bold tabular-nums text-foreground">{formatINR(adjustedDailyBurn)} / day</span>
            </div>
            <div className="flex justify-between p-2.5 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-600 dark:text-emerald-400">
              <span className="font-medium">Monthly Cash Saved:</span>
              <span className="font-bold tabular-nums">+{formatINR(savingsGained)}</span>
            </div>
          </div>

          <p className="text-[11px] text-muted-foreground italic">
            💡 Cutting dining out by {spendReductionPct || 15}% retains an extra {formatINR(savingsGained || 9360)} in your savings account by month-end.
          </p>
        </Card>
      </div>

      {/* Recurring Detection Table */}
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-base font-bold text-foreground flex items-center">
              <Repeat className="w-4 h-4 mr-2 text-indigo-500" />
              Detected Recurring Payments & EMIs
            </h2>
            <p className="text-xs text-muted-foreground">
              Periodicity clustering engine automatically tracking subscriptions, loans, and rent obligations.
            </p>
          </div>
          <Badge variant="secondary">{recurringList.length} Active Recurring</Badge>
        </div>

        <Card className="overflow-hidden border shadow-sm">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm border-collapse">
              <thead>
                <tr className="border-b bg-muted/40 text-[11px] font-semibold text-muted-foreground uppercase tracking-wider">
                  <th className="py-3 px-4">Payee / Merchant</th>
                  <th className="py-3 px-4">Type</th>
                  <th className="py-3 px-4">Frequency</th>
                  <th className="py-3 px-4">Next Expected Due</th>
                  <th className="py-3 px-4">Detection Confidence</th>
                  <th className="py-3 px-4 text-right">Amount (₹)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/60">
                {recurringList.map((item) => (
                  <tr key={item.id} className="hover:bg-muted/30 transition-colors">
                    <td className="py-3 px-4 font-semibold text-foreground text-sm">
                      {item.payee}
                    </td>
                    <td className="py-3 px-4">
                      <span className="text-[10px] font-medium uppercase px-2 py-0.5 rounded bg-secondary text-secondary-foreground border border-border">
                        {item.type}
                      </span>
                    </td>
                    <td className="py-3 px-4 text-xs text-muted-foreground">
                      {item.frequency}
                    </td>
                    <td className="py-3 px-4 text-xs font-medium text-foreground whitespace-nowrap">
                      <span>{item.nextDue}</span>
                      <span className="text-muted-foreground text-[10px] ml-1.5 font-mono">
                        (in {item.daysRemaining} days)
                      </span>
                    </td>
                    <td className="py-3 px-4">
                      <Badge variant="income" className="text-[10px] px-1.5 py-0">
                        {item.confidence} Verified
                      </Badge>
                    </td>
                    <td className="py-3 px-4 text-right font-bold tabular-nums text-sm text-foreground">
                      {formatINR(item.amount)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      </div>

      {/* Explainable Financial Insights Feed */}
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-bold text-foreground flex items-center">
            <Sparkles className="w-4 h-4 mr-2 text-indigo-500" />
            AI & Rule-Based Advisory Feed
          </h2>
          <span className="text-xs text-muted-foreground">Every insight explains its analytical reason</span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {insightsFeed.map((feed) => (
            <Card
              key={feed.id}
              className={`p-5 space-y-3 border-l-4 ${
                feed.type === "alert"
                  ? "border-l-amber-500 bg-amber-500/[0.03]"
                  : feed.type === "runway"
                  ? "border-l-emerald-500 bg-emerald-500/[0.03]"
                  : "border-l-indigo-500 bg-indigo-500/[0.03]"
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold uppercase tracking-wider text-foreground">
                  {feed.title}
                </span>
                <Badge
                  variant={
                    feed.type === "alert"
                      ? "warning"
                      : feed.type === "runway"
                      ? "income"
                      : "upi"
                  }
                >
                  {feed.badge}
                </Badge>
              </div>

              <p className="text-xs text-foreground/90 leading-relaxed font-medium">
                {feed.description}
              </p>

              <div className="p-2 rounded bg-muted/60 border border-border/80 text-[11px] text-muted-foreground font-mono">
                💡 <span className="font-semibold">Why:</span> {feed.why}
              </div>

              <div className="pt-1">
                <button className="text-xs font-semibold text-primary hover:underline flex items-center">
                  {feed.action} <ArrowRight className="w-3 h-3 ml-1" />
                </button>
              </div>
            </Card>
          ))}
        </div>
      </div>
    </div>
  );
}
