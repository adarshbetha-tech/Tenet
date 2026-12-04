"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Bell,
  Check,
  ChevronDown,
  HelpCircle,
  Layers,
  LogOut,
  Menu,
  Search,
  Settings,
  ShieldCheck,
  User as UserIcon,
} from "lucide-react";
import { toast } from "sonner";
import { ThemeToggle } from "@/components/ui/theme-toggle";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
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
import { commonApi, type NotificationRecord } from "@/lib/api";
import { WORKSPACE_META, WORKSPACE_NAV_ITEMS } from "@/lib/navigation";

function getInitials(name?: string | null): string {
  if (!name) return "U";
  return name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase() || "")
    .join("");
}

export function TopBar({ onOpenMobileMenu }: { onOpenMobileMenu?: () => void }) {
  const router = useRouter();
  const { user, workspaces, activeWorkspace, switchWorkspace, logout } = useAuth();

  const [paletteOpen, setPaletteOpen] = React.useState(false);
  const [wsMenuOpen, setWsMenuOpen] = React.useState(false);
  const [profileMenuOpen, setProfileMenuOpen] = React.useState(false);
  const [notifOpen, setNotifOpen] = React.useState(false);
  const [notifications, setNotifications] = React.useState<NotificationRecord[]>([]);
  const [notifLoading, setNotifLoading] = React.useState(false);

  const wsType = activeWorkspace?.workspace_type || "personal";
  const wsMeta = WORKSPACE_META[wsType];
  const navItems = WORKSPACE_NAV_ITEMS[wsType];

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

  return (
    <>
      <header className="h-16 border-b border-border bg-background/85 backdrop-blur-md sticky top-0 z-30 px-3 sm:px-6 flex items-center justify-between gap-2 sm:gap-3">
        {/* Left: Mobile Drawer Button + Search */}
        <div className="flex items-center gap-2 flex-1 min-w-0 max-w-md">
          <Button
            type="button"
            variant="outline"
            size="icon"
            className="lg:hidden h-8 w-8 shrink-0"
            aria-label="Open navigation menu"
            onClick={onOpenMobileMenu}
          >
            <Menu className="h-4 w-4" />
          </Button>

          <button
            type="button"
            onClick={() => setPaletteOpen(true)}
            className="relative w-full min-w-0 text-left bg-secondary/50 border border-input rounded-lg pl-8 sm:pl-9 pr-3 sm:pr-12 py-1.5 text-xs text-muted-foreground hover:border-primary/60 transition-colors"
          >
            <Search className="absolute left-2.5 sm:left-3 top-2 h-4 w-4 text-muted-foreground" />
            <span className="truncate block sm:hidden">Search...</span>
            <span className="truncate hidden sm:block">Search {wsMeta.shortLabel} navigation...</span>
            <kbd className="absolute right-2.5 top-1.5 hidden sm:inline-flex h-5 items-center rounded border bg-muted px-1.5 font-mono text-[10px]">
              ⌘K
            </kbd>
          </button>
        </div>

        {/* Right: Workspace Switcher, Notifications, Theme, Profile */}
        <div className="flex items-center gap-1.5 sm:gap-2.5 shrink-0">
          {/* Authorized Workspace Switcher */}
          <div className="relative">
            <button
              type="button"
              aria-label="Switch workspace"
              onClick={() => {
                setProfileMenuOpen(false);
                setWsMenuOpen((prev) => !prev);
              }}
              className="flex items-center gap-1 sm:gap-1.5 px-2 sm:px-2.5 py-1.5 rounded-lg border border-border bg-card hover:bg-secondary text-xs font-medium transition-colors"
            >
              <span className="h-2 w-2 rounded-full bg-emerald-500 shrink-0" />
              <span className="hidden sm:inline text-muted-foreground">Workspace:</span>
              <span className="font-semibold text-foreground max-w-[68px] sm:max-w-[120px] truncate">
                {activeWorkspace?.name || wsMeta.label}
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
                    className={`w-full flex items-center justify-between px-2.5 py-2 rounded-lg text-left transition-colors ${
                      activeWorkspace?.id === ws.id
                        ? "bg-primary/10 text-primary font-semibold"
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

          {/* Notification Center Drawer (Backed by DB /notifications/) */}
          <Sheet open={notifOpen} onOpenChange={setNotifOpen}>
            <SheetTrigger
              render={
                <Button
                  type="button"
                  variant="outline"
                  size="icon"
                  className="relative h-8 w-8 rounded-lg"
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
                      className={`p-3 rounded-lg border text-xs space-y-1.5 ${
                        n.is_read ? "bg-card/50 border-border opacity-75" : "bg-card border-primary/40"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-foreground">{n.title}</span>
                        {!n.is_read && <Badge variant="upi">Unread</Badge>}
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

          <ThemeToggle />

          {/* Profile Dropdown */}
          <div className="relative">
            <button
              type="button"
              aria-label="Open profile menu"
              onClick={() => {
                setWsMenuOpen(false);
                setProfileMenuOpen((prev) => !prev);
              }}
              className="flex items-center gap-2 pl-1.5 pr-2 py-1 rounded-lg border border-border bg-card hover:bg-secondary transition-colors"
            >
              <div className="h-6 w-6 rounded-full bg-primary/20 text-primary flex items-center justify-center font-bold text-[11px]">
                {getInitials(user?.full_name)}
              </div>
              <span className="hidden md:inline text-xs font-medium max-w-[100px] truncate">
                {user?.full_name || "Profile"}
              </span>
              <ChevronDown className="h-3.5 w-3.5 text-muted-foreground" />
            </button>

            {profileMenuOpen && (
              <div className="absolute right-0 mt-2 w-56 rounded-xl border border-border bg-popover p-1.5 shadow-fintech-elevated z-50 text-xs">
                <div className="px-2.5 py-2 border-b border-border mb-1">
                  <p className="font-semibold text-foreground truncate">{user?.full_name}</p>
                  <p className="text-[11px] text-muted-foreground truncate">{user?.email}</p>
                </div>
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
