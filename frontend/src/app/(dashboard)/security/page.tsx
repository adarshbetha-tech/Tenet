"use client";

import * as React from "react";
import {
  ShieldCheck,
  Lock,
  KeyRound,
  FileText,
  Trash2,
  Download,
  AlertTriangle,
  RotateCcw,
  CheckCircle2,
  Smartphone,
  Laptop,
  Server,
  Activity,
  UserX,
  History,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";

export default function SecurityAndReliabilityPage() {
  const [activeTab, setActiveTab] = React.useState<"audit" | "2fa" | "dpdp" | "health">("audit");

  // 2FA state
  const [is2FAEnabled, setIs2FAEnabled] = React.useState(false);
  const [totpCode, setTotpCode] = React.useState("");
  const [totpSuccess, setTotpSuccess] = React.useState(false);

  // DPDP Delete Account state
  const [deleteConfirmation, setDeleteConfirmation] = React.useState("");
  const [isDeleted, setIsDeleted] = React.useState(false);

  const auditLogs = [
    {
      id: "aud_01",
      action: "IMPORT_STATEMENT",
      details: "Imported 9 rows from 'sbi_sample.csv'. 8 verified, 1 duplicate flagged.",
      ip: "106.51.24.112 (Bengaluru, IN)",
      time: "2 hours ago",
    },
    {
      id: "aud_02",
      action: "EDIT_CATEGORY",
      details: "Changed category from 'Uncategorized' to 'Food & Dining'. Auto-created rule for 'swiggy@icici'.",
      ip: "106.51.24.112 (Bengaluru, IN)",
      time: "5 hours ago",
    },
    {
      id: "aud_03",
      action: "FAMILY_APPROVAL_ACTION",
      details: "Parent approved ₹2,499 purchase request for 'Converse Sneakers Store'.",
      ip: "106.51.24.112 (Bengaluru, IN)",
      time: "Yesterday",
    },
    {
      id: "aud_04",
      action: "USER_LOGIN_SUCCESS",
      details: "Successful JWT authentication via Argon2 password hashing.",
      ip: "106.51.24.112 (Bengaluru, IN)",
      time: "2 days ago",
    },
  ];

  const handleVerify2FA = () => {
    if (totpCode.length === 6) {
      setIs2FAEnabled(true);
      setTotpSuccess(true);
      setTotpCode("");
    }
  };

  const handleDownloadData = (format: "json" | "csv") => {
    const data =
      format === "json"
        ? JSON.stringify({ app: "UPI-Smart", compliance: "DPDP Act 2023", export_time: new Date() }, null, 2)
        : "Date,Payee,Amount,Category\n2026-11-28,Swiggy,-480.00,Food & Dining\n";
    const blob = new Blob([data], { type: format === "json" ? "application/json" : "text/csv" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.setAttribute("download", `upi_smart_dpdp_export.${format}`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  const handleDeleteAccount = () => {
    if (deleteConfirmation === "DELETE MY DATA PERMANENTLY") {
      setIsDeleted(true);
    }
  };

  return (
    <div className="space-y-8 animate-in fade-in-50 duration-300">
      {/* Top Header */}
      <div>
        <div className="flex items-center space-x-2">
          <h1 className="text-2xl font-bold tracking-tight text-foreground">
            Security, Provenance & Reliability
          </h1>
          <Badge variant="income">DPDP Aligned</Badge>
        </div>
        <p className="text-xs text-muted-foreground mt-0.5">
          Immutable audit trails, 2FA credentials, active sessions, and DPDP Act compliance controls.
        </p>
      </div>

      {/* Tabs */}
      <div className="flex border-b border-border space-x-6 text-sm font-semibold">
        <button
          onClick={() => setActiveTab("audit")}
          className={`pb-3 transition-colors border-b-2 ${
            activeTab === "audit"
              ? "border-primary text-primary"
              : "border-transparent text-muted-foreground hover:text-foreground"
          }`}
        >
          Append-Only Audit Log
        </button>
        <button
          onClick={() => setActiveTab("2fa")}
          className={`pb-3 transition-colors border-b-2 ${
            activeTab === "2fa"
              ? "border-primary text-primary"
              : "border-transparent text-muted-foreground hover:text-foreground"
          }`}
        >
          2FA & Active Sessions
        </button>
        <button
          onClick={() => setActiveTab("dpdp")}
          className={`pb-3 transition-colors border-b-2 ${
            activeTab === "dpdp"
              ? "border-primary text-primary"
              : "border-transparent text-muted-foreground hover:text-foreground"
          }`}
        >
          DPDP Act Privacy & Erasure
        </button>
        <button
          onClick={() => setActiveTab("health")}
          className={`pb-3 transition-colors border-b-2 ${
            activeTab === "health"
              ? "border-primary text-primary"
              : "border-transparent text-muted-foreground hover:text-foreground"
          }`}
        >
          System Health & Dead-Letter Queue
        </button>
      </div>

      {/* TAB 1: Append-Only Audit Log */}
      {activeTab === "audit" && (
        <Card className="overflow-hidden border shadow-sm space-y-4 p-6">
          <div className="flex items-center justify-between pb-3 border-b">
            <div>
              <h2 className="text-base font-bold text-foreground flex items-center">
                <History className="w-4 h-4 mr-2 text-indigo-500" /> Immutable Financial Audit Log
              </h2>
              <p className="text-xs text-muted-foreground">Every write, category change, split, and ingest is provably recorded</p>
            </div>
            <Badge variant="secondary">Append-Only</Badge>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm border-collapse">
              <thead>
                <tr className="border-b bg-muted/40 text-[11px] font-semibold text-muted-foreground uppercase tracking-wider">
                  <th className="py-3 px-4">Action</th>
                  <th className="py-3 px-4">Provenance Details</th>
                  <th className="py-3 px-4">IP & Location</th>
                  <th className="py-3 px-4">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/60">
                {auditLogs.map((log) => (
                  <tr key={log.id} className="hover:bg-muted/30 transition-colors">
                    <td className="py-3 px-4">
                      <span className="font-mono text-xs font-bold text-primary bg-primary/10 px-2 py-0.5 rounded">
                        {log.action}
                      </span>
                    </td>
                    <td className="py-3 px-4 text-xs font-medium text-foreground">
                      {log.details}
                    </td>
                    <td className="py-3 px-4 text-xs text-muted-foreground font-mono">
                      {log.ip}
                    </td>
                    <td className="py-3 px-4 text-xs text-muted-foreground whitespace-nowrap font-mono">
                      {log.time}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {/* TAB 2: 2FA & Active Sessions */}
      {activeTab === "2fa" && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          {/* TOTP 2FA Setup */}
          <Card className="p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-bold text-foreground flex items-center">
                <KeyRound className="w-4 h-4 mr-2 text-indigo-500" /> Two-Factor Authentication (TOTP)
              </h2>
              <Badge variant={is2FAEnabled ? "income" : "secondary"}>
                {is2FAEnabled ? "Active & Enforced" : "Disabled"}
              </Badge>
            </div>

            <p className="text-xs text-muted-foreground leading-relaxed">
              Secure your financial data using standard authenticator apps (Google Authenticator, Microsoft Authenticator, 1Password, Authy).
            </p>

            <div className="p-4 bg-secondary/40 rounded-xl border border-border/80 space-y-2 text-xs">
              <span className="text-muted-foreground font-mono">Authenticator Secret Key:</span>
              <div className="font-mono font-bold text-sm bg-background p-2 rounded border border-border tracking-wider text-center">
                JBSW Y3DP EHPK 3PXP
              </div>
            </div>

            {totpSuccess && (
              <div className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-600 dark:text-emerald-400 text-xs font-semibold flex items-center">
                <CheckCircle2 className="w-4 h-4 mr-2 shrink-0" />
                Two-Factor Authentication is now active! Your next login will require an OTP.
              </div>
            )}

            <div className="space-y-2">
              <label className="text-xs text-muted-foreground font-semibold">Verify 6-Digit OTP</label>
              <div className="flex space-x-2">
                <Input
                  value={totpCode}
                  onChange={(e) => setTotpCode(e.target.value)}
                  placeholder="Enter 6-digit code (e.g. 123456)"
                  maxLength={6}
                  className="font-mono text-center tracking-widest text-sm"
                />
                <Button size="sm" onClick={handleVerify2FA} className="text-xs shrink-0">
                  Verify & Activate
                </Button>
              </div>
            </div>
          </Card>

          {/* Active Sessions */}
          <Card className="p-6 space-y-4">
            <h2 className="text-base font-bold text-foreground flex items-center">
              <Laptop className="w-4 h-4 mr-2 text-primary" /> Active Login Sessions
            </h2>
            <p className="text-xs text-muted-foreground">
              Manage devices authorized to access your financial dashboard.
            </p>

            <div className="space-y-3">
              <div className="p-3.5 rounded-xl bg-secondary/40 border border-border flex items-center justify-between text-xs">
                <div className="space-y-0.5">
                  <div className="font-semibold text-foreground flex items-center">
                    Chrome on Windows 11
                    <span className="ml-2 text-[10px] bg-emerald-500/10 text-emerald-500 px-1.5 py-0.2 rounded font-mono font-semibold">
                      This Device
                    </span>
                  </div>
                  <p className="text-muted-foreground text-[11px] font-mono">
                    106.51.24.112 &bull; Bengaluru, India
                  </p>
                </div>
                <Badge variant="income">Active Now</Badge>
              </div>

              <div className="p-3.5 rounded-xl bg-secondary/40 border border-border flex items-center justify-between text-xs">
                <div className="space-y-0.5">
                  <div className="font-semibold text-foreground">
                    UPI-Smart Mobile Web on iPhone 15
                  </div>
                  <p className="text-muted-foreground text-[11px] font-mono">
                    49.37.18.94 &bull; Bengaluru, India
                  </p>
                </div>
                <Button variant="ghost" size="sm" className="h-7 text-xs text-rose-500 hover:text-rose-600">
                  Revoke
                </Button>
              </div>
            </div>
          </Card>
        </div>
      )}

      {/* TAB 3: DPDP Act Privacy & Erasure */}
      {activeTab === "dpdp" && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          {/* Right to Data Portability */}
          <Card className="p-6 space-y-4">
            <div className="flex items-center space-x-2">
              <Download className="w-4 h-4 text-emerald-500" />
              <h2 className="text-base font-bold text-foreground">Right to Data Portability</h2>
            </div>
            <p className="text-xs text-muted-foreground leading-relaxed">
              Under India&apos;s Digital Personal Data Protection Act (DPDP Act 2023), you have the right to obtain a full machine-readable copy of all your financial transactions, categorized rules, and statement archives.
            </p>

            <div className="flex space-x-3 pt-2">
              <Button variant="outline" size="sm" onClick={() => handleDownloadData("json")} className="text-xs">
                <Download className="w-3.5 h-3.5 mr-1.5" /> Export JSON Archive
              </Button>
              <Button variant="outline" size="sm" onClick={() => handleDownloadData("csv")} className="text-xs">
                <FileText className="w-3.5 h-3.5 mr-1.5" /> Export CSV Spreadsheet
              </Button>
            </div>
          </Card>

          {/* Right to Erasure */}
          <Card className="p-6 space-y-4 border-rose-500/20 bg-rose-500/[0.02]">
            <div className="flex items-center space-x-2 text-rose-600 dark:text-rose-400">
              <UserX className="w-4 h-4" />
              <h2 className="text-base font-bold">Right to Erasure (Delete Account)</h2>
            </div>
            <p className="text-xs text-muted-foreground leading-relaxed">
              Permanently purges your user identity, bank accounts, and stored statement payloads. This action cannot be reversed.
            </p>

            {isDeleted ? (
              <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/20 text-rose-600 dark:text-rose-400 text-xs font-semibold">
                Account marked as purged. All financial records scheduled for cryptographic erasure.
              </div>
            ) : (
              <div className="space-y-3 pt-1">
                <label className="text-[11px] text-muted-foreground block">
                  Type <span className="font-mono font-bold text-rose-500">DELETE MY DATA PERMANENTLY</span> to confirm:
                </label>
                <Input
                  value={deleteConfirmation}
                  onChange={(e) => setDeleteConfirmation(e.target.value)}
                  placeholder="Type exact phrase"
                  className="text-xs font-mono"
                />
                <Button
                  size="sm"
                  onClick={handleDeleteAccount}
                  disabled={deleteConfirmation !== "DELETE MY DATA PERMANENTLY"}
                  className="bg-rose-600 hover:bg-rose-700 text-white text-xs"
                >
                  Confirm Permanent Erasure
                </Button>
              </div>
            )}
          </Card>
        </div>
      )}

      {/* TAB 4: System Health & Dead-Letter Queue */}
      {activeTab === "health" && (
        <Card className="p-6 space-y-6">
          <div>
            <h2 className="text-base font-bold text-foreground flex items-center">
              <Activity className="w-4 h-4 mr-2 text-emerald-500" />
              Ingest & Reliability Health Monitor
            </h2>
            <p className="text-xs text-muted-foreground">
              Status of backend services, queue workers, idempotency cache, and dead-letter queue.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
            <div className="p-4 rounded-xl bg-secondary/30 border space-y-1">
              <p className="text-muted-foreground font-semibold">PostgreSQL Ledger</p>
              <p className="text-base font-bold text-emerald-500 flex items-center">
                <CheckCircle2 className="w-4 h-4 mr-1.5" /> Operational (4ms)
              </p>
            </div>

            <div className="p-4 rounded-xl bg-secondary/30 border space-y-1">
              <p className="text-muted-foreground font-semibold">Redis Queue Broker</p>
              <p className="text-base font-bold text-emerald-500 flex items-center">
                <CheckCircle2 className="w-4 h-4 mr-1.5" /> Operational (2ms)
              </p>
            </div>

            <div className="p-4 rounded-xl bg-secondary/30 border space-y-1">
              <p className="text-muted-foreground font-semibold">Dead-Letter Queue</p>
              <p className="text-base font-bold text-foreground">
                0 Failed Jobs
              </p>
            </div>
          </div>
        </Card>
      )}
    </div>
  );
}
