"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  Bell,
  Building2,
  Check,
  ChevronDown,
  HelpCircle,
  Home,
  Landmark,
  Layers,
  LogOut,
  Monitor,
  Moon,
  PanelLeft,
  Receipt,
  Search,
  Settings,
  ShieldCheck,
  Sun,
  User as UserIcon,
} from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { BrandLogo } from "@/components/ui/brand-logo";
import { EmptyState } from "@/components/ui/empty-state";
import {
  Command,
  CommandDialog,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
  CommandSeparator,
} from "@/components/ui/command";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";
import { useAuth } from "@/components/providers/auth-provider";
import {
  useThemePreference,
  type ThemePreference,
} from "@/components/providers/theme-provider";
import { commonApi, type NotificationRecord, type WorkspaceType } from "@/lib/api";
import { WORKSPACE_META, WORKSPACE_NAV_ITEMS } from "@/lib/navigation";
import { cn } from "@/lib/utils";

function getInitials(name?: string | null): string {
  if (!name) return "U";
  return name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase() || "")
    .join("");
}

function getTopNavPills(wsType: WorkspaceType) {
  switch (wsType) {
    case "minor":
      return [
        { label: "HOME", href: "/minor", icon: Home },
        { label: "TRANSACTIONS", href: "/transactions", icon: Receipt },
        { label: "ALLOWANCE", href: "/minor/allowance", icon: Activity },
        { label: "BANKS", href: "/accounts", icon: Landmark },
      ];
    case "parent":
      return [
        { label: "HOME", href: "/parent", icon: Home },
        { label: "MINORS", href: "/parent/minors", icon: Layers },
        { label: "APPROVALS", href: "/parent/approvals", icon: ShieldCheck },
        { label: "BANKS", href: "/accounts", icon: Landmark },
      ];
    case "business":
      return [
        { label: "HOME", href: "/business", icon: Home },
        { label: "TRANSACTIONS", href: "/transactions", icon: Receipt },
        { label: "CASH FLOW", href: "/business/cash-flow", icon: Activity },
        { label: "BANKS", href: "/accounts", icon: Building2 },
      ];
    default:
      return [
        { label: "HOME", href: "/dashboard", icon: Home },
        { label: "TRANSACTIONS", href: "/transactions", icon: Receipt },
        { label: "CASH FLOW", href: "/forecasts", icon: Activity },
        { label: "BANKS", href: "/accounts", icon: Landmark },
      ];
  }
}

export function TopBar({
  onToggleSidebar,
  sidebarOpen,
}: {
  onToggleSidebar?: () => void;
  sidebarOpen?: boolean;
}) {
  const router = useRouter();
  const pathname = usePathname();
  const { user, workspaces, activeWorkspace, switchWorkspace, logout } = useAuth();
  const { theme, resolvedTheme, setTheme } = useThemePreference();

  const [paletteOpen, setPaletteOpen] = React.useState(false);
  const [wsMenuOpen, setWsMenuOpen] = React.useState(false);
  const [profileMenuOpen, setProfileMenuOpen] = React.useState(false);
  const [notifOpen, setNotifOpen] = React.useState(false);
  const [notifications, setNotifications] = React.useState<NotificationRecord[]>([]);
  const [notifLoading, setNotifLoading] = React.useState(false);

  const wsType = activeWorkspace?.workspace_type || "personal";
  const wsMeta = WORKSPACE_META[wsType];
  const navItems = WORKSPACE_NAV_ITEMS[wsType];
  const topNavPills = getTopNavPills(wsType);

  const notificationsRef = React.useRef<NotificationRecord[]>([]);
  notificationsRef.current = notifications;

  const loadNotifications = React.useCallback(async () => {
    if (!activeWorkspace) return;
    setNotifLoading(true);
    try {
      const list = await commonApi.listNotifications(activeWorkspace.id);
      setNotifications(Array.isArray(list) ? list : []);
    } catch {
      setNotifications([]);
    } finally {
      setNotifLoading(false);
    }
  }, [activeWorkspace]);

  React.useEffect(() => {
    void loadNotifications();
  }, [loadNotifications]);

  // Authenticated real-time WebSocket stream with short-lived single-use ticket & missed-event recovery
  React.useEffect(() => {
    if (!activeWorkspace || typeof window === "undefined") return;
    let closed = false;
    let ws: WebSocket | null = null;
    let retryTimer: number | null = null;
    let pingTimer: number | null = null;
    let backoffMs = 3000;

    const connectWs = async () => {
      if (closed) return;
      try {
        const ticketRes = await commonApi.issueWsTicket(activeWorkspace.id);
        if (closed) return;

        const configuredOrigin = process.env.NEXT_PUBLIC_WS_URL;
        const defaultOrigin = `${window.location.protocol === "https:" ? "wss" : "ws"}://${window.location.hostname}:8000`;
        const wsOrigin = (configuredOrigin || defaultOrigin).replace(/\/$/, "");
        const lastId = notificationsRef.current[0]?.id;
        const sinceQs = lastId ? `&since_id=${encodeURIComponent(lastId)}` : "";
        const wsUrl = `${wsOrigin}${ticketRes.ws_path}?ticket=${encodeURIComponent(ticketRes.ticket)}${sinceQs}`;

        ws = new WebSocket(wsUrl);
        ws.onopen = () => {
          backoffMs = 3000;
          pingTimer = window.setInterval(() => {
            if (ws && ws.readyState === WebSocket.OPEN) {
              ws.send("ping");
            }
          }, 25000);
        };
        ws.onmessage = (evt) => {
          try {
            const payload = JSON.parse(String(evt.data || "{}"));
            if (payload?.event === "notification") {
              const incoming = (payload.data || payload.notification) as NotificationRecord | undefined;
              if (!incoming?.id) return;
              let isNew = false;
              setNotifications((prev) => {
                if (prev.some((item) => item.id === incoming.id)) return prev;
                isNew = true;
                return [incoming, ...prev].slice(0, 50);
              });
              if (isNew) {
                if (incoming.severity === "warning" || incoming.severity === "critical") {
                  toast.warning(incoming.title, { description: incoming.message });
                } else {
                  toast(incoming.title, { description: incoming.message });
                }
                window.dispatchEvent(new CustomEvent("finsight:notification", { detail: incoming }));
              }
            }
          } catch {
            // Ignore non-JSON heartbeat frames
          }
        };
        ws.onclose = () => {
          if (pingTimer) {
            window.clearInterval(pingTimer);
            pingTimer = null;
          }
          if (!closed) {
            retryTimer = window.setTimeout(() => {
              backoffMs = Math.min(30000, backoffMs * 2);
              void connectWs();
            }, backoffMs);
          }
        };
      } catch {
        if (!closed) {
          retryTimer = window.setTimeout(() => {
            backoffMs = Math.min(30000, backoffMs * 2);
            void connectWs();
          }, backoffMs);
        }
      }
    };

    void connectWs();

    return () => {
      closed = true;
      if (retryTimer) window.clearTimeout(retryTimer);
      if (pingTimer) window.clearInterval(pingTimer);
      if (ws) {
        ws.onclose = null;
        ws.close();
      }
    };
  }, [activeWorkspace]);

  React.useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((prev) => !prev);
      }
      if (e.key === "Escape") {
        setWsMenuOpen(false);
        setProfileMenuOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const unreadCount = notifications.filter((n) => !n.is_read).length;

  const handleMarkRead = async (id: string) => {
    try {
      await commonApi.markNotificationRead(id, activeWorkspace?.id);
      setNotifications((prev) =>
        prev.map((n) => (n.id === id ? { ...n, is_read: true } : n))
      );
    } catch {
      toast.error("Could not mark notification as read");
    }
  };

  const handleMarkAllRead = async () => {
    try {
      await commonApi.markAllNotificationsRead(activeWorkspace?.id);
      setNotifications((prev) => prev.map((n) => ({ ...n, is_read: true })));
    } catch {
      toast.error("Could not clear unread notifications");
    }
  };

  const handleSwitchWorkspace = async (wsId: string) => {
    setWsMenuOpen(false);
    try {
      const ws = await switchWorkspace(wsId, true);
      toast.success(`Switched to ${ws.name}`);
    } catch {
      toast.error("Unauthorized or failed to switch workspace");
    }
  };

  const cycleTheme = () => {
    const order: ThemePreference[] = ["light", "dark", "system"];
    const idx = order.indexOf(theme);
    setTheme(order[(idx + 1) % order.length]);
  };

  return (
    <>
      <header className="h-16 border-b border-border/80 bg-background/85 backdrop-blur-xl sticky top-0 z-30 px-3 sm:px-6">
        <div className="max-w-[1440px] mx-auto h-full flex items-center justify-between gap-2 sm:gap-4">
          {/* Left: Brand Logo + Sidebar Toggle + Pill Theme Switch + Search */}
          <div className="flex items-center gap-2 sm:gap-2.5 flex-1 min-w-0 max-w-xl">
            <Link
              href={wsMeta.defaultRoute}
              aria-label="FinSight Home"
              className="flex items-center gap-2 shrink-0 hover:opacity-90 transition-opacity"
            >
              <BrandLogo size="md" />
              <span className="font-brand font-bold text-lg tracking-tight text-foreground hidden sm:inline">
                FinSight
              </span>
            </Link>

            <button
              type="button"
              onClick={onToggleSidebar}
              aria-label={sidebarOpen ? "Collapse workspace menu" : "Open workspace menu"}
              title="Toggle workspace navigation sidebar"
              className={cn(
                "h-8 w-8 rounded-lg border flex items-center justify-center shrink-0 transition-colors",
                sidebarOpen
                  ? "border-primary/50 bg-primary/15 text-primary"
                  : "border-border/80 bg-card/80 text-muted-foreground hover:text-foreground hover:bg-secondary/70"
              )}
            >
              <PanelLeft className="h-4 w-4" />
            </button>

            {/* Sleek Pill Theme Switcher (matches reference header aesthetic) */}
            <button
              type="button"
              onClick={cycleTheme}
              aria-label={`Theme: ${theme}. Click to switch Light, Dark, or System.`}
              title={`Theme: ${theme} (click to cycle Light / Dark / System)`}
              className="hidden sm:inline-flex items-center gap-1.5 h-8 px-2 rounded-full border border-border/80 bg-card/80 hover:border-primary/40 transition-colors shrink-0"
            >
              <Moon
                className={cn(
                  "h-3.5 w-3.5 transition-colors",
                  resolvedTheme === "dark" ? "text-primary" : "text-muted-foreground/60"
                )}
              />
              <span className="w-7 h-4 rounded-full bg-secondary relative flex items-center px-0.5">
                <span
                  className={cn(
                    "h-3 w-3 rounded-full bg-foreground transition-transform duration-200",
                    resolvedTheme === "dark" ? "translate-x-0" : "translate-x-3"
                  )}
                />
              </span>
              {theme === "system" ? (
                <Monitor className="h-3.5 w-3.5 text-primary" />
              ) : (
                <Sun
                  className={cn(
                    "h-3.5 w-3.5 transition-colors",
                    resolvedTheme === "light" ? "text-amber-500" : "text-muted-foreground/60"
                  )}
                />
              )}
            </button>

            {/* Search Input Trigger -> Cmd+K */}
            <button
              type="button"
              onClick={() => setPaletteOpen(true)}
              className="relative flex-1 min-w-0 max-w-xs text-left bg-card/70 border border-border/80 rounded-xl pl-8 sm:pl-9 pr-3 sm:pr-16 h-9 text-xs text-muted-foreground hover:border-primary/50 transition-colors flex items-center"
            >
              <Search className="absolute left-2.5 sm:left-3 h-3.5 w-3.5 text-muted-foreground" />
              <span className="truncate block sm:hidden">Search...</span>
              <span className="truncate hidden sm:block">Search anything</span>
              <span className="absolute right-2 hidden sm:inline-flex items-center gap-1">
                <kbd className="inline-flex h-5 items-center rounded border border-border bg-secondary/80 px-1.5 font-mono text-[10px] text-muted-foreground">
                  cmd
                </kbd>
                <kbd className="inline-flex h-5 items-center rounded border border-border bg-secondary/80 px-1.5 font-mono text-[10px] text-muted-foreground">
                  k
                </kbd>
              </span>
            </button>
          </div>

          {/* Center/Right: Pill Navigation Tabs */}
          <nav
            aria-label="Primary Workspace Views"
            className="hidden xl:flex items-center gap-1 rounded-xl border border-border/80 bg-card/70 p-1"
          >
            {topNavPills.map((item) => {
              const Icon = item.icon;
              const isActive =
                pathname === item.href ||
                (item.href !== wsMeta.defaultRoute && pathname.startsWith(`${item.href}/`));
              return (
                <Link
                  key={item.href + item.label}
                  href={item.href}
                  className={cn(
                    "inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-[11px] font-semibold tracking-wider transition-all",
                    isActive
                      ? "bg-[var(--bento-pill-active)] text-[var(--bento-pill-active-fg)] shadow-sm"
                      : "text-muted-foreground hover:text-foreground hover:bg-secondary/60"
                  )}
                >
                  <Icon className="h-3.5 w-3.5" />
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </nav>

          {/* Far Right: Workspace Switcher, Notifications, Profile */}
          <div className="flex items-center gap-1.5 sm:gap-2 shrink-0">
            {/* Authorized Workspace Switcher */}
            <div className="relative">
              <button
                type="button"
                aria-label="Switch workspace"
                onClick={() => {
                  setProfileMenuOpen(false);
                  setWsMenuOpen((prev) => !prev);
                }}
                className="flex items-center gap-1.5 px-2.5 h-9 rounded-xl border border-border/80 bg-card/80 hover:bg-secondary/70 text-xs font-medium transition-colors"
              >
                <span className="h-2 w-2 rounded-full bg-primary shrink-0" />
                <span className="font-semibold text-foreground max-w-[72px] sm:max-w-[120px] truncate">
                  {activeWorkspace?.name || wsMeta.shortLabel}
                </span>
                <ChevronDown className="h-3.5 w-3.5 text-muted-foreground shrink-0" />
              </button>

              {wsMenuOpen && (
                <div className="absolute right-0 mt-2 w-64 rounded-xl border border-border bg-popover p-1.5 shadow-fintech-elevated z-50 text-xs">
                  <p className="px-2 py-1 text-[10px] font-mono text-muted-foreground uppercase font-semibold">
                    Authorized Workspaces
                  </p>
                  {workspaces.map((ws) => (
                    <button
                      key={ws.id}
                      type="button"
                      onClick={() => void handleSwitchWorkspace(ws.id)}
                      className={`w-full flex items-center justify-between px-2.5 py-2 rounded-lg text-left transition-colors ${activeWorkspace?.id === ws.id
                        ? "bg-primary/15 text-primary font-semibold"
                        : "hover:bg-muted text-foreground"
                        }`}
                    >
                      <div className="truncate pr-2">
                        <div className="truncate">{ws.name}</div>
                        <div className="text-[10px] text-muted-foreground font-mono">
                          {WORKSPACE_META[ws.workspace_type].label} &bull; {ws.role}
                        </div>
                      </div>
                      {activeWorkspace?.id === ws.id && <Check className="h-3.5 w-3.5 shrink-0" />}
                    </button>
                  ))}
                  <div className="border-t border-border mt-1 pt-1">
                    <Link
                      href="/select-workspace"
                      onClick={() => setWsMenuOpen(false)}
                      className="flex items-center gap-2 px-2.5 py-1.5 rounded-lg text-primary hover:bg-muted font-medium"
                    >
                      <Layers className="h-3.5 w-3.5" />
                      Manage / Create Workspaces
                    </Link>
                  </div>
                </div>
              )}
            </div>

            {/* Notification Center Drawer */}
            <Sheet open={notifOpen} onOpenChange={setNotifOpen}>
              <SheetTrigger
                render={
                  <Button
                    type="button"
                    variant="outline"
                    size="icon"
                    className="relative h-9 w-9 rounded-xl border-border/80 bg-card/80"
                    aria-label="Open notifications"
                    onClick={() => void loadNotifications()}
                  />
                }
              >
                <Bell className="h-4 w-4" />
                {unreadCount > 0 && (
                  <span className="absolute -top-1 -right-1 h-4 min-w-[16px] px-1 rounded-full bg-rose-500 text-white text-[10px] font-bold flex items-center justify-center">
                    {unreadCount}
                  </span>
                )}
              </SheetTrigger>
              <SheetContent side="right">
                <SheetHeader>
                  <div className="flex items-center justify-between pr-6">
                    <SheetTitle>Notification Center</SheetTitle>
                    {unreadCount > 0 && (
                      <Button variant="ghost" size="xs" onClick={() => void handleMarkAllRead()}>
                        Mark all read
                      </Button>
                    )}
                  </div>
                  <SheetDescription>
                    Persisted alerts for {activeWorkspace?.name || "active workspace"}
                  </SheetDescription>
                </SheetHeader>
                <div className="px-4 pb-6 space-y-3 overflow-y-auto flex-1">
                  {notifLoading ? (
                    <p className="text-xs text-muted-foreground">Loading notifications...</p>
                  ) : notifications.length === 0 ? (
                    <EmptyState
                      icon={Bell}
                      title="No notifications yet"
                      description="Real-time alerts (budget thresholds, parent approvals, anomalies) will appear here when persisted."
                    />
                  ) : (
                    notifications.map((n) => (
                      <div
                        key={n.id}
                        className={`p-3 rounded-lg border text-xs space-y-1.5 ${n.is_read ? "bg-card/50 border-border opacity-75" : "bg-card border-primary/40"
                          }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-foreground">{n.title}</span>
                          {!n.is_read && <span className="h-2 w-2 rounded-full bg-primary shrink-0" aria-label="Unread" />}
                        </div>
                        <p className="text-muted-foreground">{n.message}</p>
                        {!n.is_read && (
                          <Button
                            variant="ghost"
                            size="xs"
                            onClick={() => void handleMarkRead(n.id)}
                            className="h-6 px-2 text-[11px]"
                          >
                            Mark read
                          </Button>
                        )}
                      </div>
                    ))
                  )}
                </div>
              </SheetContent>
            </Sheet>

            {/* Circular Profile Button */}
            <div className="relative">
              <button
                type="button"
                aria-label="Open profile menu"
                onClick={() => {
                  setWsMenuOpen(false);
                  setProfileMenuOpen((prev) => !prev);
                }}
                className="h-9 w-9 rounded-full border border-border/80 bg-card/80 hover:border-primary/50 flex items-center justify-center transition-colors"
              >
                <span className="h-7 w-7 rounded-full bg-primary/15 text-primary flex items-center justify-center font-bold text-[11px]">
                  {getInitials(user?.full_name)}
                </span>
              </button>

              {profileMenuOpen && (
                <div className="absolute right-0 mt-2 w-56 rounded-xl border border-border bg-popover p-1.5 shadow-fintech-elevated z-50 text-xs">
                  <div className="px-2.5 py-2 border-b border-border mb-1">
                    <p className="font-semibold text-foreground truncate">{user?.full_name}</p>
                    <p className="text-[11px] text-muted-foreground truncate">{user?.email}</p>
                  </div>
                  <button
                    type="button"
                    onClick={cycleTheme}
                    className="w-full flex items-center justify-between px-2.5 py-2 rounded-lg hover:bg-muted text-foreground sm:hidden"
                  >
                    <span className="flex items-center gap-2">
                      {resolvedTheme === "dark" ? <Moon className="h-3.5 w-3.5" /> : <Sun className="h-3.5 w-3.5" />}
                      Theme
                    </span>
                    <span className="text-[10px] font-mono uppercase text-muted-foreground">{theme}</span>
                  </button>
                  <Link
                    href="/settings"
                    onClick={() => setProfileMenuOpen(false)}
                    className="flex items-center gap-2 px-2.5 py-2 rounded-lg hover:bg-muted text-foreground"
                  >
                    <UserIcon className="h-3.5 w-3.5" />
                    Profile & Preferences
                  </Link>
                  <Link
                    href="/settings"
                    onClick={() => setProfileMenuOpen(false)}
                    className="flex items-center gap-2 px-2.5 py-2 rounded-lg hover:bg-muted text-foreground"
                  >
                    <Settings className="h-3.5 w-3.5" />
                    Settings & Password
                  </Link>
                  <Link
                    href="/security"
                    onClick={() => setProfileMenuOpen(false)}
                    className="flex items-center gap-2 px-2.5 py-2 rounded-lg hover:bg-muted text-foreground"
                  >
                    <ShieldCheck className="h-3.5 w-3.5" />
                    Security & Audit Logs
                  </Link>
                  <Link
                    href="/help"
                    onClick={() => setProfileMenuOpen(false)}
                    className="flex items-center gap-2 px-2.5 py-2 rounded-lg hover:bg-muted text-foreground"
                  >
                    <HelpCircle className="h-3.5 w-3.5" />
                    Help & Support
                  </Link>
                  <div className="border-t border-border mt-1 pt-1">
                    <button
                      type="button"
                      onClick={() => {
                        setProfileMenuOpen(false);
                        void logout();
                      }}
                      className="w-full flex items-center gap-2 px-2.5 py-2 rounded-lg text-rose-500 hover:bg-rose-500/10 font-medium text-left"
                    >
                      <LogOut className="h-3.5 w-3.5" />
                      Logout
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      </header>

      {/* Cmd+K Search Command Dialog */}
      <CommandDialog open={paletteOpen} onOpenChange={setPaletteOpen}>
        <Command>
          <CommandInput placeholder={`Jump within ${wsMeta.label}...`} />
          <CommandList>
            <CommandEmpty>No matching page in {wsMeta.label}.</CommandEmpty>
            <CommandGroup heading={`${wsMeta.label} Navigation`}>
              {navItems.map((item) => {
                const Icon = item.icon;
                return (
                  <CommandItem
                    key={item.href + item.label}
                    onSelect={() => {
                      setPaletteOpen(false);
                      router.push(item.href);
                    }}
                  >
                    <Icon className="h-4 w-4" />
                    <span>{item.label}</span>
                  </CommandItem>
                );
              })}
            </CommandGroup>
            <CommandSeparator />
            <CommandGroup heading="Account & System">
              <CommandItem
                onSelect={() => {
                  setPaletteOpen(false);
                  router.push("/select-workspace");
                }}
              >
                <Layers className="h-4 w-4" />
                <span>Switch Workspace</span>
              </CommandItem>
              <CommandItem
                onSelect={() => {
                  setPaletteOpen(false);
                  router.push("/settings");
                }}
              >
                <Settings className="h-4 w-4" />
                <span>Profile & Settings</span>
              </CommandItem>
              <CommandItem
                onSelect={() => {
                  setPaletteOpen(false);
                  router.push("/security");
                }}
              >
                <ShieldCheck className="h-4 w-4" />
                <span>Security & Audit</span>
              </CommandItem>
            </CommandGroup>
          </CommandList>
        </Command>
      </CommandDialog>
    </>
  );
}
