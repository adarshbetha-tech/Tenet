"use client";

import * as React from "react";
import { ArrowDownRight, ArrowUpRight, Minus } from "lucide-react";
import { Card } from "@/components/ui/card";
import { formatINR } from "@/lib/utils";

interface KpiCardProps {
  title: string;
  amount: number;
  change?: number; // e.g. +12.4% or -5.1%
  changePeriod?: string; // e.g. "vs last month"
  type?: "income" | "expense" | "neutral" | "forecast";
  sparklineData?: number[];
  icon?: React.ReactNode;
  subtitle?: string;
}

export function KpiCard({
  title,
  amount,
  change,
  changePeriod = "vs last month",
  type = "neutral",
  sparklineData = [35, 45, 40, 60, 55, 75, 80],
  icon,
  subtitle,
}: KpiCardProps) {
  const isPositive = change !== undefined && change > 0;
  const isNegative = change !== undefined && change < 0;

  // Render SVG Sparkline
  const min = Math.min(...sparklineData);
  const max = Math.max(...sparklineData);
  const range = max - min || 1;
  const width = 100;
  const height = 32;
  const points = sparklineData
    .map((val, idx) => {
      const x = (idx / (sparklineData.length - 1)) * width;
      const y = height - ((val - min) / range) * (height - 6) - 3;
      return `${x},${y}`;
    })
    .join(" ");

  const strokeColor =
    type === "income"
      ? "#10B981"
      : type === "expense"
      ? "#F43F5E"
      : "#6366F1";

  return (
    <Card className="p-5 flex flex-col justify-between hover:shadow-fintech-card transition-all duration-200">
      <div className="flex items-center justify-between">
        <span className="text-sm font-medium text-muted-foreground">{title}</span>
        {icon && (
          <div className="p-2 rounded-lg bg-secondary/80 text-foreground">
            {icon}
          </div>
        )}
      </div>

      <div className="mt-3 flex items-baseline justify-between">
        <div>
          <div className="text-2xl font-bold tracking-tight tabular-nums text-foreground">
            {formatINR(amount)}
          </div>
          {subtitle && (
            <p className="text-xs text-muted-foreground mt-0.5">{subtitle}</p>
          )}
        </div>

        {/* Mini Sparkline */}
        <div className="w-24 h-8">
          <svg className="w-full h-full overflow-visible" viewBox={`0 0 ${width} ${height}`}>
            <polyline
              fill="none"
              stroke={strokeColor}
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
              points={points}
            />
          </svg>
        </div>
      </div>

      {change !== undefined && (
        <div className="mt-3 flex items-center text-xs space-x-1.5">
          <span
            className={`inline-flex items-center font-medium ${
              type === "expense"
                ? isPositive
                  ? "text-rose-600 dark:text-rose-400"
                  : "text-emerald-600 dark:text-emerald-400"
                : isPositive
                ? "text-emerald-600 dark:text-emerald-400"
                : "text-rose-600 dark:text-rose-400"
            }`}
          >
            {isPositive ? (
              <ArrowUpRight className="w-3.5 h-3.5 mr-0.5" />
            ) : isNegative ? (
              <ArrowDownRight className="w-3.5 h-3.5 mr-0.5" />
            ) : (
              <Minus className="w-3.5 h-3.5 mr-0.5" />
            )}
            {Math.abs(change)}%
          </span>
          <span className="text-muted-foreground">{changePeriod}</span>
        </div>
      )}
    </Card>
  );
}
