"use client";

import * as React from "react";
import { Monitor, Moon, Sun } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  useThemePreference,
  type ThemePreference,
} from "@/components/providers/theme-provider";

const ORDER: ThemePreference[] = ["light", "dark", "system"];

export function ThemeToggle({ showLabel = false }: { showLabel?: boolean }) {
  const { theme, resolvedTheme, setTheme } = useThemePreference();

  const cycleTheme = () => {
    const idx = ORDER.indexOf(theme);
    const next = ORDER[(idx + 1) % ORDER.length];
    setTheme(next);
  };

  const icon =
    theme === "system" ? (
      <Monitor className="h-4 w-4 text-primary" />
    ) : resolvedTheme === "dark" ? (
      <Moon className="h-4 w-4 text-indigo-400" />
    ) : (
      <Sun className="h-4 w-4 text-amber-500" />
    );

  const label = theme === "system" ? "System" : theme === "dark" ? "Dark" : "Light";

  return (
    <Button
      type="button"
      variant="outline"
      size={showLabel ? "sm" : "icon"}
      onClick={cycleTheme}
      aria-label={`Theme: ${label}. Click to cycle Light, Dark, and System themes.`}
      title={`Theme: ${label} (click to switch Light / Dark / System)`}
      className={showLabel ? "gap-1.5 text-xs" : "h-8 w-8 rounded-lg"}
    >
      {icon}
      {showLabel && <span>{label}</span>}
    </Button>
  );
}
