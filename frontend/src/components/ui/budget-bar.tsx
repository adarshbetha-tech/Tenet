import * as React from "react";
import { formatINR } from "@/lib/utils";
import { AlertTriangle, AlertCircle, CheckCircle2 } from "lucide-react";

interface BudgetBarProps {
  category: string;
  spent: number;
  allocated: number;
  showDetails?: boolean;
}

export function BudgetBar({
  category,
  spent,
  allocated,
  showDetails = true,
}: BudgetBarProps) {
  const percentage = allocated > 0 ? (spent / allocated) * 100 : 0;
  const isOverBudget = percentage >= 100;
  const isWarning = percentage >= 80 && percentage < 100;

  const barColor = isOverBudget
    ? "bg-rose-500"
    : isWarning
    ? "bg-amber-500"
    : "bg-emerald-500";

  return (
    <div className="space-y-1.5 w-full">
      <div className="flex items-center justify-between text-sm">
        <span className="font-medium text-foreground">{category}</span>
        <div className="flex items-center space-x-1 tabular-nums">
          <span className="font-semibold text-foreground">{formatINR(spent)}</span>
          <span className="text-muted-foreground">/ {formatINR(allocated)}</span>
          <span
            className={`text-xs ml-1 font-semibold ${
              isOverBudget
                ? "text-rose-600 dark:text-rose-400"
                : isWarning
                ? "text-amber-600 dark:text-amber-400"
                : "text-muted-foreground"
            }`}
          >
            ({percentage.toFixed(0)}%)
          </span>
        </div>
      </div>

      {/* Progress Track */}
      <div className="relative h-2.5 w-full overflow-hidden rounded-full bg-secondary">
        <div
          className={`h-full rounded-full transition-all duration-500 ${barColor}`}
          style={{ width: `${Math.min(percentage, 100)}%` }}
        />
        {/* 80% threshold marker */}
        <div
          className="absolute top-0 bottom-0 w-0.5 bg-background/80"
          style={{ left: "80%" }}
          title="80% Warning Threshold"
        />
      </div>

      {showDetails && (
        <div className="flex items-center justify-between text-xs text-muted-foreground pt-0.5">
          <span>
            {isOverBudget ? (
              <span className="inline-flex items-center text-rose-600 dark:text-rose-400 font-medium">
                <AlertCircle className="w-3.5 h-3.5 mr-1" />
                Exceeded by {formatINR(spent - allocated)}
              </span>
            ) : isWarning ? (
              <span className="inline-flex items-center text-amber-600 dark:text-amber-400 font-medium">
                <AlertTriangle className="w-3.5 h-3.5 mr-1" />
                Approaching budget limit (80%+)
              </span>
            ) : (
              <span className="inline-flex items-center text-emerald-600 dark:text-emerald-400">
                <CheckCircle2 className="w-3.5 h-3.5 mr-1" />
                {formatINR(allocated - spent)} remaining
              </span>
            )}
          </span>
          <span>Target: {formatINR(allocated)}</span>
        </div>
      )}
    </div>
  );
}
