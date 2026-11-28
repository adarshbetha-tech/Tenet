"use client";

import * as React from "react";
import {
  PieChart,
  Plus,
  AlertTriangle,
  AlertCircle,
  CheckCircle2,
  Sparkles,
  Target,
  TrendingUp,
  Calendar,
  ArrowRight,
  ShieldCheck,
  Edit2,
  DollarSign,
  Wallet,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { BudgetBar } from "@/components/ui/budget-bar";
import { formatINR } from "@/lib/utils";

interface BudgetCategory {
  id: string;
  name: string;
  spent: number;
  limit: number;
  color: string;
  status: "normal" | "warning" | "over";
}

interface SavingsGoal {
  id: string;
  name: string;
  target: number;
  current: number;
  deadline: string;
  color: string;
}

export default function BudgetsAndGoalsPage() {
  const [budgetCategories, setBudgetCategories] = React.useState<BudgetCategory[]>([
    { id: "1", name: "Groceries & Essentials", spent: 8450, limit: 12000, color: "#10B981", status: "normal" },
    { id: "2", name: "Food & Dining", spent: 12800, limit: 15000, color: "#F59E0B", status: "warning" }, // >80%
    { id: "3", name: "Shopping & E-Commerce", spent: 11400, limit: 10000, color: "#F43F5E", status: "over" }, // >100%
    { id: "4", name: "Transport & Fuel", spent: 4200, limit: 6000, color: "#3B82F6", status: "normal" },
    { id: "5", name: "Bills & Utilities", spent: 3850, limit: 5000, color: "#6366F1", status: "normal" },
  ]);

  const [goals, setGoals] = React.useState<SavingsGoal[]>([
    { id: "g1", name: "Emergency Buffer (6 Mo)", target: 300000, current: 215000, deadline: "2027-04-30", color: "#10B981" },
    { id: "g2", name: "New MacBook Pro M4", target: 180000, current: 125000, deadline: "2027-02-15", color: "#6366F1" },
    { id: "g3", name: "Goa Annual Vacation", target: 45000, current: 32000, deadline: "2026-12-25", color: "#F59E0B" },
  ]);

  const [showAdaptiveModal, setShowAdaptiveModal] = React.useState(false);
  const [selectedGoal, setSelectedGoal] = React.useState<SavingsGoal | null>(null);
  const [contributionAmt, setContributionAmt] = React.useState<number>(5000);

  // Overall totals
  const totalBudget = budgetCategories.reduce((acc, c) => acc + c.limit, 0);
  const totalSpent = budgetCategories.reduce((acc, c) => acc + c.spent, 0);
  const totalRemaining = Math.max(0, totalBudget - totalSpent);
  const overallPercentage = (totalSpent / totalBudget) * 100;

  // Handle goal contribution
  const handleContribute = () => {
    if (!selectedGoal || contributionAmt <= 0) return;
    setGoals((prev) =>
      prev.map((g) =>
        g.id === selectedGoal.id
          ? { ...g, current: Math.min(g.target, g.current + contributionAmt) }
          : g
      )
    );
    setSelectedGoal(null);
  };

  // Apply Adaptive Recommendations
  const applyAdaptiveBudget = () => {
    setBudgetCategories([
      { id: "1", name: "Groceries & Essentials", spent: 8450, limit: 10500, color: "#10B981", status: "normal" },
      { id: "2", name: "Food & Dining", spent: 12800, limit: 16000, color: "#10B981", status: "warning" },
      { id: "3", name: "Shopping & E-Commerce", spent: 11400, limit: 13000, color: "#10B981", status: "warning" },
      { id: "4", name: "Transport & Fuel", spent: 4200, limit: 5500, color: "#3B82F6", status: "normal" },
      { id: "5", name: "Bills & Utilities", spent: 3850, limit: 4500, color: "#6366F1", status: "normal" },
    ]);
    setShowAdaptiveModal(false);
    alert("Adaptive budget applied! Limits updated based on your 90-day spending median + 10% safety cushion.");
  };

  return (
    <div className="space-y-8 animate-in fade-in-50 duration-300">
      {/* Top Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-foreground">Budgets & Savings Goals</h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Real-time threshold alerts at 80% & 100%, adaptive machine learning suggestions, and goal pacing.
          </p>
        </div>

        <div className="flex items-center space-x-2.5">
          <Button
            variant="outline"
            size="sm"
            onClick={() => setShowAdaptiveModal(true)}
            className="h-9"
          >
            <Sparkles className="w-4 h-4 mr-1.5 text-indigo-500" /> Adaptive Suggestions
          </Button>
        </div>
      </div>

      {/* Overview KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <Card className="p-5 flex flex-col justify-between">
          <span className="text-xs font-semibold text-muted-foreground uppercase">Total Monthly Budget</span>
          <div className="text-2xl font-bold tabular-nums text-foreground mt-2">
            {formatINR(totalBudget)}
          </div>
          <p className="text-[11px] text-muted-foreground mt-1">Allocated across 5 active categories</p>
        </Card>

        <Card className="p-5 flex flex-col justify-between">
          <span className="text-xs font-semibold text-muted-foreground uppercase">Total Spent So Far</span>
          <div className="text-2xl font-bold tabular-nums text-foreground mt-2">
            {formatINR(totalSpent)}
          </div>
          <div className="flex items-center text-xs space-x-2 mt-1">
            <span
              className={
                overallPercentage >= 100
                  ? "text-rose-500 font-bold"
                  : overallPercentage >= 80
                  ? "text-amber-500 font-bold"
                  : "text-emerald-500 font-bold"
              }
            >
              {overallPercentage.toFixed(1)}% utilized
            </span>
            <span className="text-muted-foreground">&bull; 2 days left</span>
          </div>
        </Card>

        <Card className="p-5 flex flex-col justify-between">
          <span className="text-xs font-semibold text-muted-foreground uppercase">Remaining Cushion</span>
          <div className="text-2xl font-bold tabular-nums text-emerald-600 dark:text-emerald-400 mt-2">
            {formatINR(totalRemaining)}
          </div>
          <p className="text-[11px] text-muted-foreground mt-1">Available to save or roll over</p>
        </Card>
      </div>

      {/* Category Budgets List */}
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-base font-bold text-foreground">Category Budget Controls</h2>
            <p className="text-xs text-muted-foreground">Alerts trigger at 80% (Warning) and 100% (Breach)</p>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {budgetCategories.map((cat) => (
            <Card key={cat.id} className="p-5 space-y-3 hover:shadow-fintech-card transition-shadow">
              <BudgetBar category={cat.name} spent={cat.spent} allocated={cat.limit} />
            </Card>
          ))}
        </div>
      </div>

      {/* Savings Goals Section */}
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-base font-bold text-foreground flex items-center">
              <Target className="w-4 h-4 mr-2 text-emerald-500" />
              Targeted Savings Goals
            </h2>
            <p className="text-xs text-muted-foreground">
              Automated monthly contribution calculation to reach your financial milestones on time.
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          {goals.map((g) => {
            const pct = Math.min(100, Math.round((g.current / g.target) * 100));
            const remaining = Math.max(0, g.target - g.current);
            // Monthly needed calculation
            const deadlineDate = new Date(g.deadline);
            const monthsLeft = Math.max(1, (deadlineDate.getTime() - Date.now()) / (1000 * 60 * 60 * 24 * 30));
            const monthlyNeeded = Math.round(remaining / monthsLeft);

            return (
              <Card key={g.id} className="p-6 flex flex-col justify-between space-y-4 relative overflow-hidden">
                <div className="flex items-start justify-between">
                  <div>
                    <h3 className="font-bold text-foreground text-base">{g.name}</h3>
                    <p className="text-xs text-muted-foreground mt-0.5 flex items-center">
                      <Calendar className="w-3.5 h-3.5 mr-1" /> Target: {g.deadline}
                    </p>
                  </div>
                  <Badge variant={pct >= 100 ? "income" : "secondary"}>
                    {pct}% Funded
                  </Badge>
                </div>

                {/* Circular / Ring Progress Bar */}
                <div className="space-y-2">
                  <div className="flex justify-between text-xs font-semibold">
                    <span className="tabular-nums text-foreground">{formatINR(g.current)}</span>
                    <span className="text-muted-foreground">Target: {formatINR(g.target)}</span>
                  </div>
                  <div className="h-2.5 w-full bg-secondary rounded-full overflow-hidden">
                    <div
                      className="h-full rounded-full transition-all duration-700"
                      style={{ width: `${pct}%`, backgroundColor: g.color }}
                    />
                  </div>
                </div>

                <div className="p-3 bg-secondary/50 rounded-xl border border-border/80 flex items-center justify-between text-xs">
                  <div>
                    <p className="text-[10px] text-muted-foreground uppercase font-medium">Monthly Needed</p>
                    <p className="font-bold tabular-nums text-foreground">{formatINR(monthlyNeeded)} / mo</p>
                  </div>
                  <Button
                    size="sm"
                    variant="outline"
                    className="h-7 text-xs"
                    onClick={() => setSelectedGoal(g)}
                  >
                    + Add Funds
                  </Button>
                </div>
              </Card>
            );
          })}
        </div>
      </div>

      {/* Adaptive Suggestions Modal */}
      {showAdaptiveModal && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4">
          <Card className="w-full max-w-lg p-6 space-y-4 bg-background shadow-fintech-elevated">
            <div className="flex items-center justify-between pb-2 border-b">
              <div className="flex items-center space-x-2">
                <Sparkles className="w-4 h-4 text-indigo-500" />
                <h3 className="text-base font-bold text-foreground">Adaptive Budget Recommendations</h3>
              </div>
              <Badge variant="upi">ML Assisted</Badge>
            </div>

            <p className="text-xs text-muted-foreground leading-relaxed">
              Based on your transaction records over the last 90 days, we detected that you consistently spend ₹14,800/mo on Dining and ₹11,200 on Shopping. We recommend adjusting limits with a 10% safety cushion:
            </p>

            <div className="space-y-2 text-xs">
              <div className="p-3 bg-secondary/40 rounded-lg flex justify-between items-center">
                <span>Food & Dining</span>
                <div className="text-right">
                  <span className="text-muted-foreground line-through mr-2">₹15,000</span>
                  <span className="font-bold text-emerald-500">&rarr; ₹16,000 (+10% buffer)</span>
                </div>
              </div>
              <div className="p-3 bg-secondary/40 rounded-lg flex justify-between items-center">
                <span>Shopping & E-Commerce</span>
                <div className="text-right">
                  <span className="text-muted-foreground line-through mr-2">₹10,000</span>
                  <span className="font-bold text-emerald-500">&rarr; ₹13,000 (Prevents breach)</span>
                </div>
              </div>
            </div>

            <div className="flex justify-end space-x-2 pt-3 border-t">
              <Button variant="outline" size="sm" onClick={() => setShowAdaptiveModal(false)}>
                Cancel
              </Button>
              <Button size="sm" onClick={applyAdaptiveBudget}>
                Apply Suggestions
              </Button>
            </div>
          </Card>
        </div>
      )}

      {/* Goal Contribution Modal */}
      {selectedGoal && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4">
          <Card className="w-full max-w-md p-6 space-y-4 bg-background shadow-fintech-elevated">
            <div className="flex items-center justify-between pb-2 border-b">
              <h3 className="text-base font-bold text-foreground">Add Funds to Goal</h3>
              <Badge variant="income">{selectedGoal.name}</Badge>
            </div>

            <div className="space-y-2">
              <label className="text-xs text-muted-foreground">Contribution Amount (₹)</label>
              <div className="relative">
                <span className="absolute left-3 top-2 text-xs text-muted-foreground">₹</span>
                <Input
                  type="number"
                  value={contributionAmt}
                  onChange={(e) => setContributionAmt(Number(e.target.value))}
                  className="pl-7 font-mono"
                />
              </div>
            </div>

            <div className="flex justify-end space-x-2 pt-3">
              <Button variant="outline" size="sm" onClick={() => setSelectedGoal(null)}>
                Cancel
              </Button>
              <Button size="sm" onClick={handleContribute}>
                Confirm Contribution
              </Button>
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}
