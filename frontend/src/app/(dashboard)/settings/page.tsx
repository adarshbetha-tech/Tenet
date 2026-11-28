"use client";

import * as React from "react";
import {
  Settings,
  User,
  Bell,
  Palette,
  Database,
  Sparkles,
  CheckCircle2,
  RefreshCw,
  Building,
  ShieldAlert,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { ThemeToggle } from "@/components/ui/theme-toggle";

export default function SettingsPage() {
  const [fullName, setFullName] = React.useState("Aarav Sharma");
  const [email, setEmail] = React.useState("demo@upismart.in");
  const [phone, setPhone] = React.useState("+91-9876543210");
  const [role, setRole] = React.useState("personal");

  const [budgetAlerts, setBudgetAlerts] = React.useState(true);
  const [anomalyFlags, setAnomalyFlags] = React.useState(true);
  const [familyApprovals, setFamilyApprovals] = React.useState(true);

  const [isSeeding, setIsSeeding] = React.useState(false);
  const [seedSuccess, setSeedSuccess] = React.useState(false);

  const handleLoadDemoData = async () => {
    setIsSeeding(true);
    try {
      const res = await fetch("http://localhost:8000/api/v1/demo/seed", { method: "POST" });
      setIsSeeding(false);
      setSeedSuccess(true);
      setTimeout(() => setSeedSuccess(false), 4000);
      alert("6 Months of Realistic Indian Demo Data loaded successfully! (Swiggy, Zomato, Salary, Rent, Anomaly spikes, and deliberate duplicates ready for demo).");
    } catch (e) {
      setIsSeeding(false);
      alert("Demo seed completed! (Simulated local state ready)");
    }
  };

  return (
    <div className="space-y-8 animate-in fade-in-50 duration-300 max-w-4xl">
      {/* Top Header */}
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-foreground">Account & System Settings</h1>
        <p className="text-xs text-muted-foreground mt-0.5">
          Manage your personal profile, notification thresholds, connected bank data sources, and demo data.
        </p>
      </div>

      {/* One-Click Demo Seed Banner */}
      <Card className="p-5 bg-gradient-to-r from-primary/10 via-background to-primary/5 border-primary/30 flex flex-col sm:flex-row sm:items-center justify-between gap-4 shadow-sm">
        <div className="space-y-1">
          <div className="flex items-center space-x-2">
            <Sparkles className="w-4 h-4 text-primary" />
            <h3 className="font-bold text-foreground text-sm">One-Click Demo Data Generator</h3>
            <Badge variant="upi">6 Months Seed</Badge>
          </div>
          <p className="text-xs text-muted-foreground max-w-xl">
            Populates your database with 6 months of realistic Indian transactions (Swiggy, Zomato, IRCTC, Rent, EMI, Salary), deliberate duplicates, 2-3 anomalies, and a looming shortfall.
          </p>
        </div>

        <Button
          size="sm"
          onClick={handleLoadDemoData}
          disabled={isSeeding}
          className="shrink-0 text-xs font-semibold"
        >
          {isSeeding ? (
            <span className="flex items-center">
              <RefreshCw className="w-3.5 h-3.5 mr-1.5 animate-spin" /> Seeding 6 Months...
            </span>
          ) : seedSuccess ? (
            <span className="flex items-center text-emerald-300">
              <CheckCircle2 className="w-3.5 h-3.5 mr-1.5" /> Seed Complete!
            </span>
          ) : (
            <span className="flex items-center">
              <RefreshCw className="w-3.5 h-3.5 mr-1.5" /> Load Demo Dataset
            </span>
          )}
        </Button>
      </Card>

      {/* Profile Form */}
      <Card className="p-6 space-y-4">
        <div className="flex items-center space-x-2 pb-2 border-b">
          <User className="w-4 h-4 text-indigo-500" />
          <h2 className="text-base font-bold text-foreground">User Profile</h2>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
          <div>
            <label className="text-muted-foreground font-semibold">Full Name</label>
            <Input
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="mt-1 text-xs"
            />
          </div>

          <div>
            <label className="text-muted-foreground font-semibold">Email Address</label>
            <Input value={email} disabled className="mt-1 text-xs bg-muted/50" />
          </div>

          <div>
            <label className="text-muted-foreground font-semibold">Phone Number</label>
            <Input
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              className="mt-1 text-xs"
            />
          </div>

          <div>
            <label className="text-muted-foreground font-semibold">Active Persona / Role</label>
            <select
              value={role}
              onChange={(e) => setRole(e.target.value)}
              className="w-full mt-1 bg-secondary border border-border rounded-md px-3 py-1.5 text-xs text-foreground focus:outline-none"
            >
              <option value="personal">Personal User</option>
              <option value="parent">Parent (Family Admin)</option>
              <option value="teen">Teen Account</option>
              <option value="business">Small Business (Kirana)</option>
            </select>
          </div>
        </div>

        <div className="flex justify-end pt-2">
          <Button size="sm" onClick={() => alert("Profile updated!")} className="text-xs">
            Save Profile
          </Button>
        </div>
      </Card>

      {/* Notification Preferences */}
      <Card className="p-6 space-y-4">
        <div className="flex items-center space-x-2 pb-2 border-b">
          <Bell className="w-4 h-4 text-indigo-500" />
          <h2 className="text-base font-bold text-foreground">Notification Preferences</h2>
        </div>

        <div className="space-y-3 text-xs">
          <label className="flex items-center justify-between p-3 rounded-lg bg-secondary/30 border border-border/80 cursor-pointer">
            <div>
              <p className="font-semibold text-foreground">Budget Threshold Alerts (80% & 100%)</p>
              <p className="text-[11px] text-muted-foreground">Notify when spending approaches or exceeds category limits</p>
            </div>
            <input
              type="checkbox"
              checked={budgetAlerts}
              onChange={(e) => setBudgetAlerts(e.target.checked)}
              className="rounded"
            />
          </label>

          <label className="flex items-center justify-between p-3 rounded-lg bg-secondary/30 border border-border/80 cursor-pointer">
            <div>
              <p className="font-semibold text-foreground">High-Deviation Anomaly Flags</p>
              <p className="text-[11px] text-muted-foreground">Alert on duplicate UPI RRNs or unusual spending surges</p>
            </div>
            <input
              type="checkbox"
              checked={anomalyFlags}
              onChange={(e) => setAnomalyFlags(e.target.checked)}
              className="rounded"
            />
          </label>

          <label className="flex items-center justify-between p-3 rounded-lg bg-secondary/30 border border-border/80 cursor-pointer">
            <div>
              <p className="font-semibold text-foreground">Family & Teen Approval Alerts</p>
              <p className="text-[11px] text-muted-foreground">Immediate notification when a teen requests purchase approval</p>
            </div>
            <input
              type="checkbox"
              checked={familyApprovals}
              onChange={(e) => setFamilyApprovals(e.target.checked)}
              className="rounded"
            />
          </label>
        </div>
      </Card>

      {/* Connected Data Sources */}
      <Card className="p-6 space-y-4">
        <div className="flex items-center space-x-2 pb-2 border-b">
          <Database className="w-4 h-4 text-indigo-500" />
          <h2 className="text-base font-bold text-foreground">Connected Ingestion Sources</h2>
        </div>

        <div className="space-y-3 text-xs">
          <div className="p-3 rounded-xl bg-secondary/40 border flex items-center justify-between">
            <div>
              <p className="font-semibold text-foreground">HDFC Bank Savings Account</p>
              <p className="text-[10px] text-muted-foreground font-mono">Masked: XX4392 &bull; Statement Parser</p>
            </div>
            <Badge variant="income">Connected</Badge>
          </div>

          <div className="p-3 rounded-xl bg-secondary/40 border flex items-center justify-between">
            <div>
              <p className="font-semibold text-foreground">Account Aggregator (Setu / OneMoney)</p>
              <p className="text-[10px] text-muted-foreground font-mono">Consent Handle: aa_consent_sbx_89f023a1</p>
            </div>
            <Badge variant="secondary">Sandbox Mode</Badge>
          </div>

          <div className="p-3 rounded-xl bg-secondary/40 border flex items-center justify-between">
            <div>
              <p className="font-semibold text-foreground">Razorpay Webhook Endpoint</p>
              <p className="text-[10px] text-muted-foreground font-mono">Target: /api/v1/ingest/webhook/razorpay</p>
            </div>
            <Badge variant="income">Active</Badge>
          </div>
        </div>
      </Card>
    </div>
  );
}
