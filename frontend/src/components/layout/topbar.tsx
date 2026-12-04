"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import {
  Search,
  Bell,
  Calendar,
  Check,
  Command,
  LayoutDashboard,
  Receipt,
  UploadCloud,
  Tags,
  PieChart,
  TrendingUp,
  Users,
  Building2,
  ShieldCheck,
  Settings,
  X,
  Sparkles,
} from "lucide-react";
import { ThemeToggle } from "@/components/ui/theme-toggle";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";

const COMMAND_LINKS = [
  { label: "Dashboard", href: "/dashboard", icon: LayoutDashboard, category: "Navigation" },
  { label: "Transactions Ledger", href: "/transactions", icon: Receipt, category: "Navigation" },
  { label: "Import Statement (SBI/HDFC/ICICI)", href: "/import", icon: UploadCloud, category: "Ingest" },
  { label: "Account Aggregator Sandbox", href: "/import", icon: Sparkles, category: "Ingest" },
  { label: "Categories & VPA Rules", href: "/categories", icon: Tags, category: "Settings" },
  { label: "Budgets & Savings Goals", href: "/budgets", icon: PieChart, category: "Finance" },
  { label: "Cash-Flow Forecast & What-If", href: "/insights", icon: TrendingUp, category: "Intelligence" },
  { label: "Family & Teen Module", href: "/family", icon: Users, category: "Family" },
  { label: "Kirana Small Business Module", href: "/business", icon: Building2, category: "Business" },
  { label: "Security & Audit Log", href: "/security", icon: ShieldCheck, category: "Security" },
  { label: "Settings & Demo Seed", href: "/settings", icon: Settings, category: "Settings" },
];

export function TopBar() {
  const router = useRouter();
  const [activePersona, setActivePersona] = React.useState<"Personal" | "Parent" | "Teen" | "Business">("Personal");
  const [showPersonaMenu, setShowPersonaMenu] = React.useState(false);
  const [showPalette, setShowPalette] = React.useState(false);
  const [paletteSearch, setPaletteSearch] = React.useState("");

  // Cmd+K listener
  React.useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === "k") {
        e.preventDefault();
        setShowPalette((prev) => !prev);
      }
      if (e.key === "Escape") {
        setShowPalette(false);
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, []);

  const filteredCommands = COMMAND_LINKS.filter((item) =>
    item.label.toLowerCase().includes(paletteSearch.toLowerCase()) ||
    item.category.toLowerCase().includes(paletteSearch.toLowerCase())
  );

  const navigateTo = (href: string) => {
    setShowPalette(false);
    router.push(href);
  };

  return (
    <>
      <header className="h-16 border-b border-border bg-background/80 backdrop-blur-md sticky top-0 z-30 px-6 flex items-center justify-between">
        {/* Global Command Search Clickable Input */}
        <div className="flex items-center space-x-3 w-72 sm:w-96">
          <div
            onClick={() => setShowPalette(true)}
            className="relative w-full cursor-pointer group"
          >
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-muted-foreground group-hover:text-primary transition-colors" />
            <input
              type="text"
              readOnly
              placeholder="Search or jump to... (Cmd + K)"
              className="w-full bg-secondary/50 border border-input rounded-lg pl-9 pr-12 py-1.5 text-xs text-foreground placeholder:text-muted-foreground cursor-pointer focus:outline-none group-hover:border-primary transition-all"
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
                      if (mode === "Parent" || mode === "Teen") {
                        router.push("/family");
                      } else if (mode === "Business") {
                        router.push("/business");
                      } else {
                        router.push("/dashboard");
                      }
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
            <span>Nov 2026</span>
          </div>

          {/* Notifications */}
          <Button
            variant="outline"
            size="icon"
            onClick={() => router.push("/security")}
            className="h-8 w-8 relative"
            title="View Notifications & Audit Log"
          >
            <Bell className="h-4 w-4 text-foreground" />
            <span className="absolute top-1.5 right-1.5 h-2 w-2 rounded-full bg-rose-500" />
          </Button>

          {/* Theme Toggle */}
          <ThemeToggle />
        </div>
      </header>

      {/* Global Command Palette Modal (Cmd + K) */}
      {showPalette && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-start justify-center pt-20 p-4">
          <Card className="w-full max-w-lg p-0 overflow-hidden bg-background shadow-fintech-elevated border border-border animate-in fade-in-50 zoom-in-95">
            {/* Search Input Bar */}
            <div className="flex items-center border-b px-4 py-3 bg-card">
              <Search className="w-4 h-4 text-muted-foreground mr-2 shrink-0" />
              <input
                autoFocus
                type="text"
                value={paletteSearch}
                onChange={(e) => setPaletteSearch(e.target.value)}
                placeholder="Type a page, command or merchant..."
                className="w-full bg-transparent text-sm text-foreground placeholder:text-muted-foreground focus:outline-none"
              />
              <button
                onClick={() => setShowPalette(false)}
                className="text-muted-foreground hover:text-foreground text-xs p-1"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {/* Command List */}
            <div className="max-h-72 overflow-y-auto p-2 space-y-1">
              {filteredCommands.length === 0 ? (
                <div className="p-4 text-center text-xs text-muted-foreground">
                  No commands or pages found.
                </div>
              ) : (
                filteredCommands.map((item) => {
                  const Icon = item.icon;
                  return (
                    <button
                      key={item.href + item.label}
                      onClick={() => navigateTo(item.href)}
                      className="w-full flex items-center justify-between p-2.5 rounded-lg hover:bg-secondary/70 text-left transition-colors text-xs group"
                    >
                      <div className="flex items-center space-x-2.5">
                        <Icon className="w-4 h-4 text-muted-foreground group-hover:text-primary transition-colors" />
                        <span className="font-semibold text-foreground">{item.label}</span>
                      </div>
                      <span className="text-[10px] font-mono text-muted-foreground bg-secondary px-1.5 py-0.5 rounded">
                        {item.category}
                      </span>
                    </button>
                  );
                })
              )}
            </div>

            {/* Footer */}
            <div className="border-t px-4 py-2 bg-muted/40 flex justify-between text-[11px] text-muted-foreground">
              <span>Use &uarr; &darr; to navigate</span>
              <span>ESC to close</span>
            </div>
          </Card>
        </div>
      )}
    </>
  );
}
