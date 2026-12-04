"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  ChevronLeft,
  ChevronRight,
  HelpCircle,
  Settings,
  ShieldCheck,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { useAuth } from "@/components/providers/auth-provider";
import { WORKSPACE_META, WORKSPACE_NAV_ITEMS } from "@/lib/navigation";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";

function getInitials(name?: string | null): string {
  if (!name) return "U";
  const parts = name.trim().split(/\s+/);
  return parts
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase() || "")
    .join("");
}

function SidebarInner({
  collapsed,
  onToggleCollapse,
  onNavigate,
}: {
  collapsed: boolean;
  onToggleCollapse?: () => void;
  onNavigate?: () => void;
}) {
  const pathname = usePathname();
  const { user, activeWorkspace } = useAuth();

  const wsType = activeWorkspace?.workspace_type || "personal";
  const wsMeta = WORKSPACE_META[wsType];
  const navItems = WORKSPACE_NAV_ITEMS[wsType];

  const commonItems = [
    { label: "Security", href: "/security", icon: ShieldCheck },
    { label: "Settings", href: "/settings", icon: Settings },
    { label: "Help & Support", href: "/help", icon: HelpCircle },
  ];

  return (
    <div className="h-full flex flex-col justify-between select-none">
      <div className="flex-1 overflow-y-auto no-scrollbar">
        <div className="h-16 border-b border-border px-4 flex items-center justify-between">
          {!collapsed ? (
            <Link
              href={wsMeta.defaultRoute}
              onClick={onNavigate}
              className="flex items-center space-x-2.5 min-w-0"
            >
              <div className="h-8 w-8 rounded-lg bg-primary flex items-center justify-center text-primary-foreground font-black text-sm shadow-fintech-glow shrink-0">
                ₹
              </div>
              <div className="truncate">
                <span className="font-bold text-base tracking-tight text-foreground block leading-tight">
                  UPI-Smart
                </span>
                <span className="block text-[10px] text-muted-foreground font-mono truncate">
                  {wsMeta.shortLabel.toUpperCase()} WORKSPACE
                </span>
              </div>
            </Link>
          ) : (
            <Link
              href={wsMeta.defaultRoute}
              onClick={onNavigate}
              className="mx-auto h-8 w-8 rounded-lg bg-primary flex items-center justify-center text-primary-foreground font-black text-sm shadow-fintech-glow"
            >
              ₹
            </Link>
          )}

          {onToggleCollapse && (
            <button
              type="button"
              onClick={onToggleCollapse}
              className="hidden lg:flex p-1.5 rounded-md text-muted-foreground hover:text-foreground hover:bg-muted/80 transition-colors"
              aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            >
              {collapsed ? <ChevronRight className="w-4 h-4" /> : <ChevronLeft className="w-4 h-4" />}
            </button>
          )}
        </div>

        <nav aria-label={`${wsMeta.label} Navigation`} className="p-3 space-y-1">
          {navItems.map((item) => {
            const Icon = item.icon;
            const isActive = pathname === item.href || pathname.startsWith(`${item.href}/`);
            return (
              <Link
                key={item.href + item.label}
                href={item.href}
                onClick={onNavigate}
                title={collapsed ? item.label : undefined}
                className={cn(
                  "flex items-center rounded-lg px-3 py-2 text-xs font-medium transition-colors",
                  isActive
                    ? "bg-primary text-primary-foreground shadow-sm font-semibold"
                    : "text-muted-foreground hover:text-foreground hover:bg-muted/60"
                )}
              >
                <Icon className={cn("h-4 w-4 shrink-0", collapsed ? "mx-auto" : "mr-2.5")} />
                {!collapsed && <span className="flex-1 truncate">{item.label}</span>}
                {!collapsed && item.status === "planned" && !isActive && (
                  <span className="ml-auto text-[9px] font-mono px-1.5 py-0.5 rounded bg-secondary text-muted-foreground border border-border">
                    {item.badge || "Soon"}
                  </span>
                )}
              </Link>
            );
          })}

          <div className="pt-3 mt-3 border-t border-border/80 space-y-1">
            {commonItems.map((item) => {
              const Icon = item.icon;
              const isActive = pathname === item.href;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  onClick={onNavigate}
                  title={collapsed ? item.label : undefined}
                  className={cn(
                    "flex items-center rounded-lg px-3 py-2 text-xs font-medium transition-colors",
                    isActive
                      ? "bg-primary text-primary-foreground shadow-sm font-semibold"
                      : "text-muted-foreground hover:text-foreground hover:bg-muted/60"
                  )}
                >
                  <Icon className={cn("h-4 w-4 shrink-0", collapsed ? "mx-auto" : "mr-2.5")} />
                  {!collapsed && <span className="truncate">{item.label}</span>}
                </Link>
              );
            })}
          </div>
        </nav>
      </div>

      <div className="p-3 border-t border-border">
        {!collapsed ? (
          <div className="p-2.5 rounded-xl bg-secondary/40 border border-border/60 flex items-center space-x-2.5">
            <div className="h-8 w-8 rounded-full bg-primary/20 text-primary flex items-center justify-center font-bold text-xs shrink-0">
              {getInitials(user?.full_name)}
            </div>
            <div className="truncate flex-1">
              <p className="text-xs font-semibold text-foreground truncate">
                {user?.full_name || "Authenticated User"}
              </p>
              <p className="text-[10px] text-muted-foreground font-mono truncate">
                {activeWorkspace ? `${activeWorkspace.name} (${activeWorkspace.role})` : "Verified Session"}
              </p>
            </div>
          </div>
        ) : (
          <div className="h-8 w-8 mx-auto rounded-full bg-primary/20 text-primary flex items-center justify-center font-bold text-xs">
            {getInitials(user?.full_name)}
          </div>
        )}
      </div>
    </div>
  );
}

export function Sidebar({
  mobileOpen = false,
  onMobileOpenChange,
}: {
  mobileOpen?: boolean;
  onMobileOpenChange?: (open: boolean) => void;
}) {
  const [collapsed, setCollapsed] = React.useState(false);

  return (
    <>
      <aside
        className={cn(
          "hidden lg:flex h-screen sticky top-0 border-r border-border bg-card/50 backdrop-blur-md flex-col justify-between transition-all duration-300 z-40 shrink-0",
          collapsed ? "w-16" : "w-64"
        )}
      >
        <SidebarInner
          collapsed={collapsed}
          onToggleCollapse={() => setCollapsed((prev) => !prev)}
        />
      </aside>

      <Sheet open={mobileOpen} onOpenChange={onMobileOpenChange}>
        <SheetContent side="left" className="p-0 w-72">
          <SheetHeader className="sr-only">
            <SheetTitle>Workspace Navigation</SheetTitle>
          </SheetHeader>
          <SidebarInner
            collapsed={false}
            onNavigate={() => onMobileOpenChange?.(false)}
          />
        </SheetContent>
      </Sheet>
    </>
  );
}
