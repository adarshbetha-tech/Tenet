"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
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
  ChevronLeft,
  ChevronRight,
  Sparkles,
  Wallet,
} from "lucide-react";
import { cn } from "@/lib/utils";

const NAV_ITEMS = [
  { label: "Dashboard", href: "/dashboard", icon: LayoutDashboard },
  { label: "Transactions", href: "/transactions", icon: Receipt },
  { label: "Import Center", href: "/import", icon: UploadCloud },
  { label: "Categories & Rules", href: "/categories", icon: Tags },
  { label: "Budgets & Goals", href: "/budgets", icon: PieChart },
  { label: "Insights & Forecast", href: "/insights", icon: TrendingUp },
  { label: "Family Module", href: "/family", icon: Users, badge: "Teen Care" },
  { label: "Business Module", href: "/business", icon: Building2, badge: "Kirana" },
  { label: "Security & Audit", href: "/security", icon: ShieldCheck },
  { label: "Settings", href: "/settings", icon: Settings },
];

export function Sidebar() {
  const pathname = usePathname();
  const [collapsed, setCollapsed] = React.useState(false);

  return (
    <aside
      className={cn(
        "h-screen sticky top-0 border-r border-border bg-card/50 backdrop-blur-md flex flex-col justify-between transition-all duration-300 z-40 select-none",
        collapsed ? "w-16" : "w-64"
      )}
    >
      {/* Brand Header */}
      <div>
        <div className="h-16 border-b border-border px-4 flex items-center justify-between">
          {!collapsed && (
            <Link href="/dashboard" className="flex items-center space-x-2.5">
              <div className="h-8 w-8 rounded-lg bg-primary flex items-center justify-center text-primary-foreground font-black text-sm shadow-fintech-glow">
                ₹
              </div>
              <div>
                <span className="font-bold text-base tracking-tight text-foreground">UPI-Smart</span>
                <span className="block text-[10px] text-muted-foreground font-mono leading-none">
                  FINTECH 2.0
                </span>
              </div>
            </Link>
          )}

          {collapsed && (
            <div className="mx-auto h-8 w-8 rounded-lg bg-primary flex items-center justify-center text-primary-foreground font-black text-sm shadow-fintech-glow">
              ₹
            </div>
          )}

          <button
            onClick={() => setCollapsed(!collapsed)}
            className="hidden lg:flex p-1.5 rounded-md text-muted-foreground hover:text-foreground hover:bg-muted/80 transition-colors"
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? <ChevronRight className="w-4 h-4" /> : <ChevronLeft className="w-4 h-4" />}
          </button>
        </div>

        {/* Navigation List */}
        <nav className="p-3 space-y-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const isActive = pathname === item.href || pathname.startsWith(`${item.href}/`);

            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "flex items-center rounded-lg px-3 py-2 text-sm font-medium transition-colors group relative",
                  isActive
                    ? "bg-primary text-primary-foreground shadow-sm font-semibold"
                    : "text-muted-foreground hover:text-foreground hover:bg-muted/60"
                )}
                title={collapsed ? item.label : undefined}
              >
                <Icon className={cn("h-4 w-4 shrink-0", collapsed ? "mx-auto" : "mr-3")} />
                {!collapsed && (
                  <span className="flex-1 truncate">{item.label}</span>
                )}
                {!collapsed && item.badge && !isActive && (
                  <span className="ml-auto text-[10px] font-mono font-medium px-1.5 py-0.5 rounded bg-secondary text-secondary-foreground border border-border">
                    {item.badge}
                  </span>
                )}
              </Link>
            );
          })}
        </nav>
      </div>

      {/* Footer Info / Persona */}
      <div className="p-3 border-t border-border">
        {!collapsed ? (
          <div className="p-3 rounded-xl bg-secondary/40 border border-border/60 flex items-center space-x-3">
            <div className="h-8 w-8 rounded-full bg-primary/20 text-primary flex items-center justify-center font-bold text-xs">
              AS
            </div>
            <div className="truncate flex-1">
              <p className="text-xs font-semibold text-foreground truncate">Aarav Sharma</p>
              <p className="text-[10px] text-muted-foreground truncate font-mono">Personal Account</p>
            </div>
          </div>
        ) : (
          <div className="h-8 w-8 mx-auto rounded-full bg-primary/20 text-primary flex items-center justify-center font-bold text-xs">
            AS
          </div>
        )}
      </div>
    </aside>
  );
}
