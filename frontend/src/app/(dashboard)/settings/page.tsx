"use client";

import * as React from "react";
import Link from "next/link";
import {
  CheckCircle2,
  Eye,
  EyeOff,
  Globe,
  KeyRound,
  Monitor,
  Moon,
  Palette,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Sun,
  User,
} from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { useAuth } from "@/components/providers/auth-provider";
import { useThemePreference } from "@/components/providers/theme-provider";
import { apiRequest, ApiError, authApi, commonApi } from "@/lib/api";

export default function SettingsPage() {
  const { user, activeWorkspace, refreshSession, logout } = useAuth();
  const { theme, setTheme } = useThemePreference();

  const [fullName, setFullName] = React.useState("");
  const [phone, setPhone] = React.useState("");
  const [currencyPref, setCurrencyPref] = React.useState("INR");
  const [languagePref, setLanguagePref] = React.useState("en-IN");
  const [budgetAlerts, setBudgetAlerts] = React.useState(true);
  const [approvalAlerts, setApprovalAlerts] = React.useState(true);
  const [anomalyAlerts, setAnomalyAlerts] = React.useState(true);

  const [loading, setLoading] = React.useState(true);
  const [savingProfile, setSavingProfile] = React.useState(false);

  const [currentPassword, setCurrentPassword] = React.useState("");
  const [newPassword, setNewPassword] = React.useState("");
  const [confirmNewPassword, setConfirmNewPassword] = React.useState("");
  const [showCurrentPw, setShowCurrentPw] = React.useState(false);
  const [changingPw, setChangingPw] = React.useState(false);

  const [seeding, setSeeding] = React.useState(false);

  React.useEffect(() => {
    let cancelled = false;
    const load = async () => {
      setLoading(true);
      try {
        const res = await commonApi.getSettings(activeWorkspace?.id);
        if (cancelled) return;
        setFullName(String(res.profile.full_name || user?.full_name || ""));
        setPhone(String(res.profile.phone_number || user?.phone_number || ""));
        setBudgetAlerts(Boolean(res.notifications?.budget_alerts ?? true));
        setApprovalAlerts(Boolean(res.notifications?.approval_requests ?? true));
        setAnomalyAlerts(Boolean(res.notifications?.anomaly_flags ?? true));
      } catch {
        if (!cancelled && user) {
          setFullName(user.full_name);
          setPhone(user.phone_number || "");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    };
    void load();
    return () => {
      cancelled = true;
    };
  }, [activeWorkspace?.id, user]);

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    if (fullName.trim().length < 2) {
      toast.error("Full name must be at least 2 characters.");
      return;
    }
    setSavingProfile(true);
    try {
      await commonApi.updateProfile(
        { full_name: fullName.trim(), phone_number: phone.trim() },
        activeWorkspace?.id
      );
      await commonApi.updateNotifications(
        {
          budget_alerts: budgetAlerts,
          approval_requests: approvalAlerts,
          anomaly_flags: anomalyAlerts,
          weekly_digest: true,
          email_alerts: false,
        },
        activeWorkspace?.id
      );
      await refreshSession();
      toast.success("Profile and preferences saved to backend.");
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to save profile");
    } finally {
      setSavingProfile(false);
    }
  };

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!currentPassword || newPassword.length < 8) {
      toast.error("Provide current password and an 8+ character new password.");
      return;
    }
    if (newPassword !== confirmNewPassword) {
      toast.error("New password confirmation does not match.");
      return;
    }
    setChangingPw(true);
    try {
      const res = await authApi.changePassword({
        current_password: currentPassword,
        new_password: newPassword,
      });
      toast.success(res.message);
      setCurrentPassword("");
      setNewPassword("");
      setConfirmNewPassword("");
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Password change failed");
    } finally {
      setChangingPw(false);
    }
  };

  const handleSeedDemo = async () => {
    setSeeding(true);
    try {
      const res = await apiRequest<{ message: string }>("/api/proxy/demo/seed", {
        method: "POST",
        workspaceId: activeWorkspace?.id,
      });
      toast.success(res.message);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Demo seed failed");
    } finally {
      setSeeding(false);
    }
  };

  if (loading) {
    return (
      <div className="space-y-6 max-w-4xl">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-48 w-full rounded-xl" />
        <Skeleton className="h-48 w-full rounded-xl" />
      </div>
    );
  }

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Profile & Settings</h1>
        <p className="text-xs text-muted-foreground mt-0.5">
          Manage your profile, password, appearance, currency display, and notification preferences.
        </p>
      </div>

      {/* Profile Management */}
      <Card className="p-6 space-y-5">
        <div className="flex items-center justify-between border-b border-border pb-3">
          <div className="flex items-center gap-2">
            <User className="h-4 w-4 text-primary" />
            <h2 className="text-base font-bold">Profile & Notification Preferences</h2>
          </div>
          {activeWorkspace && (
            <Badge variant="outline" className="font-mono text-[10px]">
              {activeWorkspace.name} ({activeWorkspace.role})
            </Badge>
          )}
        </div>

        <form onSubmit={handleSaveProfile} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
            <div className="space-y-1.5">
              <label htmlFor="settings-fullname" className="font-semibold text-muted-foreground">
                Full Name
              </label>
              <Input
                id="settings-fullname"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                required
              />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="settings-email" className="font-semibold text-muted-foreground">
                Email Address (Read-only)
              </label>
              <Input id="settings-email" value={user?.email || ""} disabled className="bg-muted/50" />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="settings-phone" className="font-semibold text-muted-foreground">
                Phone Number
              </label>
              <Input
                id="settings-phone"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
              />
            </div>

            <div className="space-y-1.5">
              <label className="font-semibold text-muted-foreground">
                Workspace Role (Server-Managed)
              </label>
              <Input
                value={activeWorkspace ? `${activeWorkspace.workspace_type} / ${activeWorkspace.role}` : "personal"}
                disabled
                className="bg-muted/50 font-mono"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-2 text-xs">
            <label className="flex items-center gap-2 rounded-lg border p-3 cursor-pointer">
              <input
                type="checkbox"
                checked={budgetAlerts}
                onChange={(e) => setBudgetAlerts(e.target.checked)}
              />
              <span>Budget 80%/100% alerts</span>
            </label>
            <label className="flex items-center gap-2 rounded-lg border p-3 cursor-pointer">
              <input
                type="checkbox"
                checked={approvalAlerts}
                onChange={(e) => setApprovalAlerts(e.target.checked)}
              />
              <span>Approval notifications</span>
            </label>
            <label className="flex items-center gap-2 rounded-lg border p-3 cursor-pointer">
              <input
                type="checkbox"
                checked={anomalyAlerts}
                onChange={(e) => setAnomalyAlerts(e.target.checked)}
              />
              <span>Unusual spend flags</span>
            </label>
          </div>

          <Button type="submit" size="sm" disabled={savingProfile} className="gap-1.5">
            <CheckCircle2 className="h-4 w-4" />
            {savingProfile ? "Saving..." : "Save Profile & Preferences"}
          </Button>
        </form>
      </Card>

      {/* Change Password */}
      <Card className="p-6 space-y-4">
        <div className="flex items-center gap-2 border-b border-border pb-3">
          <KeyRound className="h-4 w-4 text-emerald-500" />
          <h2 className="text-base font-bold">Change Password</h2>
        </div>

        <form onSubmit={handleChangePassword} className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs">
          <div className="space-y-1.5">
            <label htmlFor="pw-current" className="font-semibold text-muted-foreground">
              Current Password
            </label>
            <div className="relative">
              <Input
                id="pw-current"
                type={showCurrentPw ? "text" : "password"}
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
                required
                className="pr-9"
              />
              <button
                type="button"
                aria-label="Toggle current password visibility"
                onClick={() => setShowCurrentPw((prev) => !prev)}
                className="absolute right-2.5 top-2.5 text-muted-foreground"
              >
                {showCurrentPw ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
            </div>
          </div>

          <div className="space-y-1.5">
            <label htmlFor="pw-new" className="font-semibold text-muted-foreground">
              New Password (8+ chars)
            </label>
            <Input
              id="pw-new"
              type="password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              required
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="pw-confirm" className="font-semibold text-muted-foreground">
              Confirm New Password
            </label>
            <Input
              id="pw-confirm"
              type="password"
              value={confirmNewPassword}
              onChange={(e) => setConfirmNewPassword(e.target.value)}
              required
            />
          </div>

          <div className="sm:col-span-3">
            <Button type="submit" size="sm" variant="secondary" disabled={changingPw}>
              {changingPw ? "Updating Password..." : "Update Password"}
            </Button>
          </div>
        </form>
      </Card>

      {/* Appearance, Currency & Language Preferences */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <Card className="p-6 space-y-4">
          <div className="flex items-center gap-2 border-b border-border pb-3">
            <Palette className="h-4 w-4 text-primary" />
            <h2 className="text-base font-bold">Appearance</h2>
          </div>
          <div className="grid grid-cols-3 gap-2">
            <Button
              type="button"
              variant={theme === "light" ? "default" : "outline"}
              size="sm"
              onClick={() => setTheme("light")}
              className="gap-1.5"
            >
              <Sun className="h-3.5 w-3.5" /> Light
            </Button>
            <Button
              type="button"
              variant={theme === "dark" ? "default" : "outline"}
              size="sm"
              onClick={() => setTheme("dark")}
              className="gap-1.5"
            >
              <Moon className="h-3.5 w-3.5" /> Dark
            </Button>
            <Button
              type="button"
              variant={theme === "system" ? "default" : "outline"}
              size="sm"
              onClick={() => setTheme("system")}
              className="gap-1.5"
            >
              <Monitor className="h-3.5 w-3.5" /> System
            </Button>
          </div>
          <p className="text-[11px] text-muted-foreground">
            Current theme preference: <strong className="text-foreground capitalize">{theme}</strong>
          </p>
        </Card>

        <Card className="p-6 space-y-4">
          <div className="flex items-center gap-2 border-b border-border pb-3">
            <Globe className="h-4 w-4 text-primary" />
            <h2 className="text-base font-bold">Currency & Locale</h2>
          </div>
          <div className="grid grid-cols-2 gap-3 text-xs">
            <div className="space-y-1">
              <span className="font-semibold text-muted-foreground">Display Currency</span>
              <select
                aria-label="Currency preference"
                value={currencyPref}
                onChange={(e) => {
                  setCurrencyPref(e.target.value);
                  toast.info(`Display currency kept as ${e.target.value} (INR ledger baseline).`);
                }}
                className="w-full h-9 rounded-lg border border-input bg-background px-2.5 text-xs"
              >
                <option value="INR">INR (₹ Lakhs / Crores)</option>
              </select>
            </div>
            <div className="space-y-1">
              <span className="font-semibold text-muted-foreground">Language</span>
              <select
                aria-label="Language preference"
                value={languagePref}
                onChange={(e) => {
                  setLanguagePref(e.target.value);
                  toast.info("Locale preference updated locally.");
                }}
                className="w-full h-9 rounded-lg border border-input bg-background px-2.5 text-xs"
              >
                <option value="en-IN">English (India)</option>
              </select>
            </div>
          </div>
        </Card>
      </div>

      {/* Security & Planned Identity Controls + Demo Seed */}
      <Card className="p-6 space-y-4">
        <div className="flex items-center justify-between border-b border-border pb-3">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-emerald-500" />
            <h2 className="text-base font-bold">Security & Planned Identity Integrations</h2>
          </div>
          <Link href="/security">
            <Button variant="outline" size="xs">
              Open Security Center
            </Button>
          </Link>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
          <div className="p-3 rounded-lg border flex items-center justify-between">
            <span>HttpOnly Session & Logout Revocation</span>
            <CheckCircle2 className="h-4 w-4 text-primary shrink-0" aria-label="Active" />
          </div>
          <div className="p-3 rounded-lg border flex items-center justify-between">
            <span>Password Recovery & Email Verification</span>
            <Badge variant="warning">Planned (P1)</Badge>
          </div>
          <div className="p-3 rounded-lg border flex items-center justify-between">
            <span>Google OAuth Sign-In</span>
            <Badge variant="warning">Planned (P1)</Badge>
          </div>
          <div className="p-3 rounded-lg border flex items-center justify-between">
            <span>2FA Login Challenge Flow</span>
            <Badge variant="warning">Planned (P1 / T6.4)</Badge>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-border">
          <div className="flex items-center gap-2 text-xs text-muted-foreground">
            <Sparkles className="h-4 w-4 text-primary" />
            <span>Seed synthetic 6-month transactions into your active workspace (non-production only).</span>
          </div>
          <div className="flex gap-2">
            <Button variant="outline" size="sm" onClick={() => void handleSeedDemo()} disabled={seeding} className="gap-1.5">
              <RefreshCw className={`h-3.5 w-3.5 ${seeding ? "animate-spin" : ""}`} />
              {seeding ? "Seeding..." : "Seed Synthetic Demo"}
            </Button>
            <Button variant="destructive" size="sm" onClick={() => void logout()}>
              Logout Session
            </Button>
          </div>
        </div>
      </Card>
    </div>
  );
}
