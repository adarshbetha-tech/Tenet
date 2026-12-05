"use client";

import * as React from "react";
import { Check } from "lucide-react";
import { cn } from "@/lib/utils";

export const ONBOARDING_STEPS = [
  { step: 1, title: "Verify Mobile" },
  { step: 2, title: "Select Workspace" },
  { step: 3, title: "Complete Profile" },
  { step: 4, title: "Bank & Account Type" },
  { step: 5, title: "Connect or Upload" },
  { step: 6, title: "Analyze & Goals" },
  { step: 7, title: "Open Dashboard" },
] as const;

export function OnboardingStepper({
  currentStep,
  onStepClick,
}: {
  currentStep: number;
  onStepClick?: (step: number) => void;
}) {
  return (
    <nav aria-label="Onboarding progress" className="w-full overflow-x-auto pb-2">
      <ol className="flex items-center justify-between min-w-[680px] gap-1">
        {ONBOARDING_STEPS.map((item, idx) => {
          const isCompleted = item.step < currentStep;
          const isCurrent = item.step === currentStep;
          const clickable = Boolean(onStepClick && item.step >= 2 && item.step < currentStep);
          return (
            <React.Fragment key={item.step}>
              <li className="flex items-center gap-2 shrink-0">
                <button
                  type="button"
                  disabled={!clickable}
                  onClick={() => clickable && onStepClick?.(item.step)}
                  className={cn(
                    "flex items-center gap-2 rounded-full px-2.5 py-1.5 text-[11px] font-medium transition-colors",
                    isCurrent && "bg-primary text-primary-foreground shadow-sm",
                    isCompleted && "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 hover:bg-emerald-500/25",
                    !isCurrent && !isCompleted && "bg-secondary/60 text-muted-foreground",
                    clickable ? "cursor-pointer" : "cursor-default"
                  )}
                >
                  <span
                    className={cn(
                      "h-5 w-5 rounded-full flex items-center justify-center text-[10px] font-bold shrink-0",
                      isCurrent
                        ? "bg-primary-foreground text-primary"
                        : isCompleted
                        ? "bg-emerald-500 text-white"
                        : "bg-background/80 text-muted-foreground"
                    )}
                  >
                    {isCompleted ? <Check className="h-3 w-3" /> : item.step}
                  </span>
                  <span className="whitespace-nowrap">{item.title}</span>
                </button>
              </li>
              {idx < ONBOARDING_STEPS.length - 1 && (
                <div
                  aria-hidden
                  className={cn(
                    "h-px flex-1 min-w-[12px]",
                    item.step < currentStep ? "bg-emerald-500/60" : "bg-border"
                  )}
                />
              )}
            </React.Fragment>
          );
        })}
      </ol>
    </nav>
  );
}
