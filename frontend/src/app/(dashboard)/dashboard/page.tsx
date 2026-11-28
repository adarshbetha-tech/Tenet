"use client";

import * as React from "react";
import Link from "next/link";
import {
  ArrowUpRight,
  ArrowDownRight,
  Wallet,
  TrendingUp,
  AlertTriangle,
  Sparkles,
  CreditCard,
  Plus,
  UploadCloud,
  ChevronRight,
  Layers,
  ArrowRight,
  CheckCircle2,
  Calendar,
} from "lucide-react";
import {
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
} from "recharts";
import { Button } from "@/components/ui/button";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { KpiCard } from "@/components/ui/kpi-card";
import { BudgetBar } from "@/components/ui/budget-bar";
import { formatINR } from "@/lib/utils";

// Donut colors
const CATEGORY_COLORS = ["#F43F5E", "#10B981", "#6366F1", "#F59E0B", "#8B5CF6", "#06B6D4"];

export default function DashboardPage() {
  const [loading, setLoading] = React.useState(false);

  // Default initial demo state for immediate render
  const kpis = {
    total_income: 185000.0,
    total_expense: 62450.0,
    net_savings: 122550.0,
    savings_rate_pct: 66.2,
    month_end_forecast: 108200.0,
  };

  const categoryBreakdown = [
    { name: "Housing & Rent", amount: 28000, percentage: 44.8, color: "#6366F1" },
    { name: "Food & Dining", amount: 14850, percentage: 23.8, color: "#F43F5E" },
    { name: "Groceries & Essentials", amount: 8450, percentage: 13.5, color: "#10B981" },
    { name: "Transport & Fuel", amount: 4600, percentage: 7.4, color: "#3B82F6" },
    { name: "Bills & Utilities", amount: 3850, percentage: 6.2, color: "#F59E0B" },
    { name: "Shopping", amount: 2700, percentage: 4.3, color: "#8B5CF6" },
  ];

  const topMerchants = [
    { name: "House Landlord (UPI)", amount: 28000, category: "Housing & Rent", txCount: 1 },
    { name: "Swiggy UPI", amount: 8420, category: "Food & Dining", txCount: 14 },
    { name: "Blinkit / Grofers", amount: 4890, category: "Groceries", txCount: 6 },
    { name: "Uber India", amount: 2450, category: "Transport", txCount: 8 },
    { name: "Amazon Pay", amount: 2150, category: "Shopping", txCount: 3 },
  ];

  const monthlyHistory = [
    { month: "Jun", income: 140000, expense: 58000 },
    { month: "Jul", income: 145000, expense: 64000 },
    { month: "Aug", income: 150000, expense: 59000 },
    { month: "Sep", income: 160000, expense: 71000 },
    { month: "Oct", income: 175000, expense: 66000 },
    { month: "Nov (Current)", income: 185000, expense: 62450 },
  ];

  const insights = [
    {
      id: "1",
      severity: "warning",
      title: "Food & Dining Spend Spike",
      description: "Dining expenses are 28% higher than usual this week, driven by frequent weekend Swiggy orders.",
      why: "Flagged because 7-day spend (₹8,420) exceeded 1.5x your 30-day category median.",
      action: "Adjust Food Budget",
    },
    {
      id: "2",
      severity: "info",
      title: "Recurring EMI Due in 4 Days",
      description: "HDFC Personal Loan EMI of ₹14,500 will be auto-debited on 2nd December.",
      why: "Detected periodic monthly auto-debit pattern with 100% confidence.",
      action: "View Recurring",
    },
    {
      id: "3",
      severity: "success",
      title: "Month-End Surplus Safe",
      description: "Projected month-end cash balance is ₹1,08,200. You have an emergency buffer of 4.2 months.",
      why: "Current balance (₹1.45 L) minus forecasted daily burn (₹2.08 K/day).",
      action: "Invest Surplus",
    },
  ];

  return (
    <div className="space-y-8 animate-in fade-in-50 duration-300">
      {/* Top Banner & Quick Actions */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-foreground">Financial Cockpit</h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Unified view of your personal UPI accounts, statement reconciliations, and cash reserves.
          </p>
        </div>

        <div className="flex items-center space-x-2.5">
          <Link href="/import">
            <Button variant="outline" size="sm" className="h-9">
              <UploadCloud className="w-4 h-4 mr-1.5" /> Import Statement
            </Button>
          </Link>
          <Link href="/transactions">
            <Button size="sm" className="h-9">
              <Plus className="w-4 h-4 mr-1.5" /> View All Transactions
            </Button>
          </Link>
        </div>
      </div>

      {/* KPI Summary Row */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        <KpiCard
          title="Total Income"
          amount={kpis.total_income}
          change={8.5}
          changePeriod="vs last month"
          type="income"
          icon={<ArrowUpRight className="h-4 w-4 text-emerald-500" />}
          sparklineData={[120, 140, 135, 160, 175, 185]}
        />
        <KpiCard
          title="Total Expenses"
          amount={kpis.total_expense}
          change={-3.2}
          changePeriod="vs last month"
          type="expense"
          icon={<ArrowDownRight className="h-4 w-4 text-rose-500" />}
          sparklineData={[75, 80, 72, 68, 65, 62]}
        />
        <KpiCard
          title="Net Savings"
          amount={kpis.net_savings}
          change={14.8}
          changePeriod="vs last month"
          type="neutral"
          icon={<Wallet className="h-4 w-4 text-indigo-500" />}
          sparklineData={[90, 100, 105, 110, 115, 122]}
          subtitle={`${kpis.savings_rate_pct}% savings rate`}
        />
        <KpiCard
          title="Savings Rate"
          amount={kpis.savings_rate_pct}
          change={4.2}
          changePeriod="target 50%"
          type="neutral"
          icon={<Sparkles className="h-4 w-4 text-emerald-500" />}
          subtitle="₹1.22 Lakh retained"
        />
        <KpiCard
          title="Month-End Forecast"
          amount={kpis.month_end_forecast}
          change={-1.5}
          changePeriod="healthy cushion"
          type="forecast"
          icon={<TrendingUp className="h-4 w-4 text-indigo-500" />}
          sparklineData={[140, 135, 130, 125, 118, 108]}
          subtitle="Safe from shortage"
        />
      </div>

      {/* Primary Section: "Where your money went" */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Category Donut & Ranking */}
        <Card className="lg:col-span-2 p-6 flex flex-col justify-between">
          <div className="flex items-center justify-between pb-4 border-b">
            <div>
              <h2 className="text-base font-bold text-foreground">Where did your money go?</h2>
              <p className="text-xs text-muted-foreground">Categorized breakdown of all outgoing debits this month</p>
            </div>
            <span className="text-xs font-mono font-semibold text-rose-600 dark:text-rose-400">
              Total: {formatINR(kpis.total_expense)}
            </span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6 pt-6 items-center">
            {/* Recharts Donut */}
            <div className="h-64 w-full flex items-center justify-center">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={categoryBreakdown}
                    cx="50%"
                    cy="50%"
                    innerRadius={65}
                    outerRadius={95}
                    paddingAngle={3}
                    dataKey="amount"
                  >
                    {categoryBreakdown.map((entry, index) => (
                      <Cell key={`cell-${index}`} fill={entry.color || CATEGORY_COLORS[index % CATEGORY_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip
                    formatter={(val: any) => [formatINR(val), "Spend"]}
                    contentStyle={{
                      backgroundColor: "hsl(var(--card))",
                      border: "1px solid hsl(var(--border))",
                      borderRadius: "8px",
                      fontSize: "12px",
                    }}
                  />
                </PieChart>
              </ResponsiveContainer>
            </div>

            {/* Ranked List */}
            <div className="space-y-3">
              {categoryBreakdown.slice(0, 5).map((cat) => (
                <div key={cat.name} className="space-y-1">
                  <div className="flex justify-between text-xs">
                    <span className="font-medium text-foreground flex items-center">
                      <span className="w-2.5 h-2.5 rounded-full mr-2" style={{ backgroundColor: cat.color }} />
                      {cat.name}
                    </span>
                    <span className="tabular-nums font-semibold text-foreground">
                      {formatINR(cat.amount)} ({cat.percentage}%)
                    </span>
                  </div>
                  <div className="h-1.5 w-full bg-secondary rounded-full overflow-hidden">
                    <div
                      className="h-full rounded-full transition-all duration-500"
                      style={{ width: `${cat.percentage}%`, backgroundColor: cat.color }}
                    />
                  </div>
                </div>
              ))}
            </div>
          </div>
        </Card>

        {/* Top Merchants Card */}
        <Card className="p-6 flex flex-col justify-between">
          <div className="flex items-center justify-between pb-4 border-b">
            <div>
              <h2 className="text-base font-bold text-foreground">Top Payees & Merchants</h2>
              <p className="text-xs text-muted-foreground">Highest volume UPI recipients</p>
            </div>
          </div>

          <div className="divide-y divide-border/60 my-2">
            {topMerchants.map((m) => (
              <div key={m.name} className="py-2.5 flex items-center justify-between">
                <div>
                  <p className="text-sm font-semibold text-foreground">{m.name}</p>
                  <p className="text-[10px] text-muted-foreground">{m.category} &bull; {m.txCount} txns</p>
                </div>
                <div className="text-right">
                  <p className="text-sm font-bold tabular-nums text-foreground">{formatINR(m.amount)}</p>
                </div>
              </div>
            ))}
          </div>

          <Link
            href="/transactions"
            className="text-xs text-primary font-medium inline-flex items-center hover:underline pt-2"
          >
            Review all merchant rules <ChevronRight className="w-3.5 h-3.5 ml-0.5" />
          </Link>
        </Card>
      </div>

      {/* Month-over-Month Inflows vs Outflows Chart */}
      <Card className="p-6">
        <div className="flex items-center justify-between pb-4 border-b">
          <div>
            <h2 className="text-base font-bold text-foreground">Cash Flow Comparison (6 Months)</h2>
            <p className="text-xs text-muted-foreground">Monthly earned income versus living expenditures</p>
          </div>
          <div className="flex items-center space-x-4 text-xs">
            <span className="flex items-center">
              <span className="w-3 h-3 rounded bg-emerald-500 mr-1.5" /> Income
            </span>
            <span className="flex items-center">
              <span className="w-3 h-3 rounded bg-rose-500 mr-1.5" /> Expense
            </span>
          </div>
        </div>

        <div className="h-72 w-full pt-6">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={monthlyHistory} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} opacity={0.2} />
              <XAxis dataKey="month" tick={{ fontSize: 12, fill: "hsl(var(--muted-foreground))" }} />
              <YAxis
                tickFormatter={(val) => `₹${(val / 1000).toFixed(0)}k`}
                tick={{ fontSize: 12, fill: "hsl(var(--muted-foreground))" }}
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
              <Bar dataKey="income" fill="#10B981" radius={[4, 4, 0, 0]} name="Income" />
              <Bar dataKey="expense" fill="#F43F5E" radius={[4, 4, 0, 0]} name="Expense" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Card>

      {/* AI & Rule-based Insights Section */}
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-bold text-foreground flex items-center">
            <Sparkles className="w-4 h-4 mr-2 text-indigo-500" />
            Intelligent Insights & Anomaly Flags
          </h2>
          <span className="text-xs text-muted-foreground">Explainable ML pipeline</span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {insights.map((item) => (
            <Card
              key={item.id}
              className={`p-5 space-y-3 border-l-4 ${
                item.severity === "warning"
                  ? "border-l-amber-500 bg-amber-500/[0.03]"
                  : item.severity === "success"
                  ? "border-l-emerald-500 bg-emerald-500/[0.03]"
                  : "border-l-indigo-500 bg-indigo-500/[0.03]"
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold uppercase tracking-wider text-foreground">
                  {item.title}
                </span>
                <Badge
                  variant={
                    item.severity === "warning"
                      ? "warning"
                      : item.severity === "success"
                      ? "income"
                      : "upi"
                  }
                >
                  {item.severity}
                </Badge>
              </div>

              <p className="text-xs text-foreground/90 leading-relaxed font-medium">
                {item.description}
              </p>

              <div className="p-2 rounded bg-muted/60 border border-border/80 text-[11px] text-muted-foreground font-mono">
                💡 <span className="font-semibold">Why:</span> {item.why}
              </div>

              <div className="pt-1">
                <button className="text-xs font-semibold text-primary hover:underline flex items-center">
                  {item.action} <ArrowRight className="w-3 h-3 ml-1" />
                </button>
              </div>
            </Card>
          ))}
        </div>
      </div>
    </div>
  );
}
