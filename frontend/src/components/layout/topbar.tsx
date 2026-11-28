"use client";

import * as React from "react";
import { Search, Bell, Calendar, User, Check, Command } from "lucide-react";
import { ThemeToggle } from "@/components/ui/theme-toggle";
import { Button } from "@/components/ui/button";

export function TopBar() {
  const [activePersona, setActivePersona] = React.useState<"Personal" | "Parent" | "Teen" | "Business">("Personal");
  const [showPersonaMenu, setShowPersonaMenu] = React.useState(false);

  return (
    <header className="h-16 border-b border-border bg-background/80 backdrop-blur-md sticky top-0 z-30 px-6 flex items-center justify-between">
      {/* Global Command Search */}
      <div className="flex items-center space-x-3 w-72 sm:w-96">
        <div className="relative w-full">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
          <input
            type="text"
            placeholder="Search payments, VPAs, tags... (Cmd + K)"
            className="w-full bg-secondary/50 border border-input rounded-lg pl-9 pr-12 py-1.5 text-xs text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-1 focus:ring-ring transition-all"
          />
          <kbd className="absolute right-2.5 top-2 pointer-events-none hidden h-5 select-none items-center gap-1 rounded border bg-muted px-1.5 font-mono text-[10px] font-medium text-muted-foreground sm:flex">
            <span className="text-xs">⌘</span>K
          </kbd>
        </div>
      </div>

      {/* Right Controls */}
      <div className="flex items-center space-x-3">
        {/* Quick Persona Switcher */}
        <div className="relative">
          <button
            onClick={() => setShowPersonaMenu(!showPersonaMenu)}
            className="flex items-center space-x-1.5 px-2.5 py-1 rounded-lg border border-border bg-card hover:bg-secondary text-xs font-medium transition-colors"
          >
            <span className="h-2 w-2 rounded-full bg-emerald-500 animate-pulse" />
            <span className="text-muted-foreground">Mode:</span>
            <span className="font-semibold text-foreground">{activePersona}</span>
          </button>

          {showPersonaMenu && (
            <div className="absolute right-0 mt-2 w-48 rounded-xl border border-border bg-popover p-1.5 shadow-fintech-card z-50 text-xs">
              <p className="px-2 py-1 text-[10px] font-mono text-muted-foreground uppercase font-semibold">
                Switch Active Persona
              </p>
              {(["Personal", "Parent", "Teen", "Business"] as const).map((mode) => (
                <button
                  key={mode}
                  onClick={() => {
                    setActivePersona(mode);
                    setShowPersonaMenu(false);
                  }}
                  className="w-full flex items-center justify-between px-2.5 py-1.5 rounded-lg hover:bg-secondary transition-colors text-left"
                >
                  <span className={activePersona === mode ? "font-semibold text-primary" : "text-foreground"}>
                    {mode} Account
                  </span>
                  {activePersona === mode && <Check className="w-3.5 h-3.5 text-primary" />}
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Date Filter Indicator */}
        <div className="hidden md:flex items-center space-x-1 text-xs px-2.5 py-1.5 rounded-lg border border-border bg-card text-muted-foreground">
          <Calendar className="w-3.5 h-3.5 mr-1" />
          <span>Last 30 Days</span>
        </div>

        {/* Notifications */}
        <Button variant="outline" size="icon" className="h-8 w-8 relative">
          <Bell className="h-4 w-4 text-foreground" />
          <span className="absolute top-1.5 right-1.5 h-2 w-2 rounded-full bg-rose-500" />
        </Button>

        {/* Theme Toggle */}
        <ThemeToggle />
      </div>
    </header>
  );
}
