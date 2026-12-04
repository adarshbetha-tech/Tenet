"use client";

import * as React from "react";
import {
  Users,
  ShieldCheck,
  CheckCircle2,
  XCircle,
  AlertTriangle,
  Clock,
  Send,
  Plus,
  SlidersHorizontal,
  Ban,
  HeartHandshake,
  Check,
  X,
  CreditCard,
  Sparkles,
  ArrowRight,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { formatINR } from "@/lib/utils";

interface ApprovalItem {
  id: string;
  teenName: string;
  merchant: string;
  amount: number;
  category: string;
  note: string;
  status: "pending" | "approved" | "rejected";
  timeAgo: string;
}

export default function FamilyModulePage() {
  const [activeRole, setActiveRole] = React.useState<"parent" | "teen">("parent");

  // Approval inbox state
  const [approvals, setApprovals] = React.useState<ApprovalItem[]>([
    {
      id: "appr_1",
      teenName: "Ananya",
      merchant: "Converse Sneakers Store",
      amount: 2499,
      category: "Shopping",
      note: "Winter shoes for school athletic track event",
      status: "pending",
      timeAgo: "2 hours ago",
    },
    {
      id: "appr_2",
      teenName: "Ananya",
      merchant: "Spotify Student Annual Pass",
      amount: 799,
      category: "Entertainment",
      note: "Discounted annual study music subscription",
      status: "pending",
      timeAgo: "Yesterday",
    },
  ]);

  // Teen form state
  const [requestMerchant, setRequestMerchant] = React.useState("");
  const [requestAmount, setRequestAmount] = React.useState("");
  const [requestNote, setRequestNote] = React.useState("");

  // Blocklist
  const [blocklist, setBlocklist] = React.useState(["Dream11", "PUBG Mobile", "PokerBaazi", "Crypto"]);
  const [newBlockItem, setNewBlockItem] = React.useState("");

  // Parent Allowance Settings
  const [allowanceAmount, setAllowanceAmount] = React.useState(3000);
  const [approvalThreshold, setApprovalThreshold] = React.useState(800);
  const teenSpent = 1850;
  const teenRemaining = Math.max(0, allowanceAmount - teenSpent);

  // Parent actions
  const handleApprovalAction = (id: string, action: "approved" | "rejected") => {
    setApprovals((prev) =>
      prev.map((item) => (item.id === id ? { ...item, status: action } : item))
    );
  };

  // Teen submit
  const handleTeenSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!requestMerchant || !requestAmount) return;

    // Check blocklist
    if (blocklist.some((b) => b.toLowerCase() === requestMerchant.toLowerCase())) {
      alert(`Purchase from '${requestMerchant}' is blocked by Parent controls.`);
      return;
    }

    const newItem: ApprovalItem = {
      id: `appr_${Date.now()}`,
      teenName: "Ananya",
      merchant: requestMerchant,
      amount: Number(requestAmount),
      category: "Shopping",
      note: requestNote || "Personal request",
      status: "pending",
      timeAgo: "Just now",
    };
    setApprovals((prev) => [newItem, ...prev]);
    setRequestMerchant("");
    setRequestAmount("");
    setRequestNote("");
    alert("Request sent to Parent Approval Inbox!");
  };

  const addBlockItem = () => {
    if (newBlockItem && !blocklist.includes(newBlockItem)) {
      setBlocklist([...blocklist, newBlockItem]);
      setNewBlockItem("");
    }
  };

  return (
    <div className="space-y-8 animate-in fade-in-50 duration-300">
      {/* Top Header with Role Switcher */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-foreground">Family Finance & Teen Care</h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Parental guidance, digital pocket money allowances, merchant blocklists, and approval workflows.
          </p>
        </div>

        {/* View Switcher Pill */}
        <div className="flex items-center p-1 rounded-xl bg-secondary/80 border border-border text-xs font-semibold">
          <button
            onClick={() => setActiveRole("parent")}
            className={`px-3 py-1.5 rounded-lg transition-all ${
              activeRole === "parent"
                ? "bg-background text-foreground shadow-sm font-bold"
                : "text-muted-foreground hover:text-foreground"
            }`}
          >
            Parent View (Admin)
          </button>
          <button
            onClick={() => setActiveRole("teen")}
            className={`px-3 py-1.5 rounded-lg transition-all ${
              activeRole === "teen"
                ? "bg-background text-primary shadow-sm font-bold"
                : "text-muted-foreground hover:text-foreground"
            }`}
          >
            Teen View (Ananya)
          </button>
        </div>
      </div>

      {/* =========================================================================
          PARENT VIEW
         ========================================================================= */}
      {activeRole === "parent" && (
        <div className="space-y-8">
          {/* Teen Overview Card */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <Card className="p-5 flex flex-col justify-between">
              <div className="flex items-center space-x-3">
                <div className="h-10 w-10 rounded-full bg-primary/20 text-primary flex items-center justify-center font-bold text-sm">
                  AS
                </div>
                <div>
                  <h3 className="font-bold text-foreground text-sm">Ananya Sharma</h3>
                  <p className="text-[11px] text-muted-foreground font-mono">Teen Account &bull; Age 16</p>
                </div>
              </div>

              <div className="mt-4 pt-3 border-t space-y-1">
                <div className="flex justify-between text-xs">
                  <span className="text-muted-foreground">Monthly Allowance:</span>
                  <span className="font-bold tabular-nums text-foreground">{formatINR(allowanceAmount)}</span>
                </div>
                <div className="flex justify-between text-xs">
                  <span className="text-muted-foreground">Remaining:</span>
                  <span className="font-bold tabular-nums text-emerald-600 dark:text-emerald-400">
                    {formatINR(teenRemaining)}
                  </span>
                </div>
              </div>
            </Card>

            <Card className="p-5 flex flex-col justify-between">
              <span className="text-xs font-semibold text-muted-foreground uppercase">Approval Threshold</span>
              <div className="text-2xl font-bold tabular-nums text-foreground mt-2">
                {formatINR(approvalThreshold)}
              </div>
              <p className="text-[11px] text-muted-foreground mt-1">
                Any purchase above {formatINR(approvalThreshold)} requires parental authorization
              </p>
            </Card>

            <Card className="p-5 flex flex-col justify-between">
              <span className="text-xs font-semibold text-muted-foreground uppercase">Merchant Blocklist</span>
              <div className="text-2xl font-bold tabular-nums text-rose-500 mt-2">
                {blocklist.length} Blocked
              </div>
              <p className="text-[11px] text-muted-foreground mt-1">Gaming, betting and restricted VPAs</p>
            </Card>
          </div>

          {/* Parent Approval Inbox */}
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-base font-bold text-foreground flex items-center">
                  <ShieldCheck className="w-4 h-4 mr-2 text-indigo-500" />
                  Parent Approval Inbox
                </h2>
                <p className="text-xs text-muted-foreground">Review and authorize out-of-allowance requests</p>
              </div>
              <Badge variant="warning">
                {approvals.filter((a) => a.status === "pending").length} Pending
              </Badge>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {approvals.map((item) => (
                <Card key={item.id} className="p-5 space-y-3 border shadow-sm">
                  <div className="flex items-start justify-between">
                    <div>
                      <div className="flex items-center space-x-2">
                        <span className="font-bold text-foreground text-sm">{item.merchant}</span>
                        <Badge variant="outline" className="text-[10px]">
                          {item.category}
                        </Badge>
                      </div>
                      <p className="text-xs text-muted-foreground mt-0.5">
                        Requested by <span className="font-semibold text-foreground">{item.teenName}</span> &bull; {item.timeAgo}
                      </p>
                    </div>

                    <div className="text-right">
                      <span className="text-base font-bold tabular-nums text-foreground">
                        {formatINR(item.amount)}
                      </span>
                    </div>
                  </div>

                  <div className="p-2.5 rounded-lg bg-secondary/50 border border-border/80 text-xs text-foreground font-medium">
                    &quot;{item.note}&quot;
                  </div>

                  <div className="flex items-center justify-between pt-2 border-t text-xs">
                    <span className="text-[11px] text-muted-foreground">
                      Status:{" "}
                      <span className="font-semibold uppercase text-foreground">
                        {item.status}
                      </span>
                    </span>

                    {item.status === "pending" ? (
                      <div className="flex items-center space-x-2">
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => handleApprovalAction(item.id, "rejected")}
                          className="h-7 text-xs text-rose-600 hover:text-rose-700 hover:bg-rose-50"
                        >
                          <X className="w-3.5 h-3.5 mr-1" /> Reject
                        </Button>
                        <Button
                          size="sm"
                          onClick={() => handleApprovalAction(item.id, "approved")}
                          className="h-7 text-xs bg-emerald-600 hover:bg-emerald-700 text-white"
                        >
                          <Check className="w-3.5 h-3.5 mr-1" /> Approve
                        </Button>
                      </div>
                    ) : (
                      <Badge variant={item.status === "approved" ? "income" : "destructive"}>
                        {item.status === "approved" ? "Authorized" : "Declined"}
                      </Badge>
                    )}
                  </div>
                </Card>
              ))}
            </div>
          </div>

          {/* Parental Control Configuration */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            {/* Allowance & Threshold Form */}
            <Card className="p-6 space-y-4">
              <h3 className="text-sm font-bold text-foreground">Adjust Allowance & Limits</h3>
              <div className="space-y-3 text-xs">
                <div>
                  <label className="text-muted-foreground">Monthly Pocket Money Allowance (₹)</label>
                  <Input
                    type="number"
                    value={allowanceAmount}
                    onChange={(e) => setAllowanceAmount(Number(e.target.value))}
                    className="mt-1 font-mono text-sm"
                  />
                </div>
                <div>
                  <label className="text-muted-foreground">Single Transaction Approval Threshold (₹)</label>
                  <Input
                    type="number"
                    value={approvalThreshold}
                    onChange={(e) => setApprovalThreshold(Number(e.target.value))}
                    className="mt-1 font-mono text-sm"
                  />
                </div>
                <Button size="sm" onClick={() => alert("Allowance rules saved!")} className="text-xs">
                  Save Allowance Rules
                </Button>
              </div>
            </Card>

            {/* Merchant Blocklist Manager */}
            <Card className="p-6 space-y-4">
              <h3 className="text-sm font-bold text-foreground flex items-center">
                <Ban className="w-4 h-4 mr-1.5 text-rose-500" /> Merchant & VPA Blocklist
              </h3>
              <div className="flex space-x-2">
                <Input
                  value={newBlockItem}
                  onChange={(e) => setNewBlockItem(e.target.value)}
                  placeholder="Block merchant (e.g. Dream11, PUBG)"
                  className="text-xs"
                />
                <Button size="sm" onClick={addBlockItem} className="text-xs shrink-0">
                  + Block
                </Button>
              </div>

              <div className="flex flex-wrap gap-2 pt-2">
                {blocklist.map((item) => (
                  <span
                    key={item}
                    className="inline-flex items-center text-xs px-2.5 py-1 rounded-lg bg-rose-500/10 text-rose-600 dark:text-rose-400 border border-rose-500/20 font-medium"
                  >
                    {item}
                    <button
                      onClick={() => setBlocklist(blocklist.filter((b) => b !== item))}
                      className="ml-1.5 hover:text-rose-800"
                    >
                      <X className="w-3 h-3" />
                    </button>
                  </span>
                ))}
              </div>
            </Card>
          </div>
        </div>
      )}

      {/* =========================================================================
          TEEN VIEW
         ========================================================================= */}
      {activeRole === "teen" && (
        <div className="space-y-8 max-w-2xl mx-auto">
          {/* Friendly Teen Balance Card */}
          <Card className="p-6 rounded-2xl bg-gradient-to-br from-indigo-950 via-slate-900 to-indigo-950 text-white border border-indigo-800 shadow-fintech-card space-y-4">
            <div className="flex justify-between items-start">
              <div>
                <span className="text-xs font-mono text-indigo-400 uppercase font-semibold">
                  Pocket Money Balance
                </span>
                <div className="text-3xl font-extrabold tracking-tight tabular-nums mt-1">
                  {formatINR(teenRemaining)}
                </div>
              </div>
              <Badge variant="upi">Teen Smart Card</Badge>
            </div>

            <div className="h-2 w-full bg-slate-800 rounded-full overflow-hidden">
              <div
                className="h-full bg-emerald-400 rounded-full transition-all duration-500"
                style={{ width: `${(teenRemaining / allowanceAmount) * 100}%` }}
              />
            </div>

            <div className="flex justify-between text-xs text-slate-300">
              <span>Spent: {formatINR(teenSpent)}</span>
              <span>Total Allowance: {formatINR(allowanceAmount)}</span>
            </div>
          </Card>

          {/* Request Approval Form */}
          <Card className="p-6 space-y-4">
            <div>
              <h2 className="text-base font-bold text-foreground flex items-center">
                <Send className="w-4 h-4 mr-2 text-primary" />
                Request Purchase Approval
              </h2>
              <p className="text-xs text-muted-foreground mt-0.5">
                Need to buy something above {formatINR(approvalThreshold)}? Send a quick request to Dad/Mom.
              </p>
            </div>

            <form onSubmit={handleTeenSubmit} className="space-y-3 text-xs">
              <div>
                <label className="text-muted-foreground font-semibold">Store / Website Name</label>
                <Input
                  value={requestMerchant}
                  onChange={(e) => setRequestMerchant(e.target.value)}
                  placeholder="e.g. Amazon, Converse, Decathlon"
                  className="mt-1 text-xs"
                  required
                />
              </div>

              <div>
                <label className="text-muted-foreground font-semibold">Amount (₹)</label>
                <Input
                  type="number"
                  value={requestAmount}
                  onChange={(e) => setRequestAmount(e.target.value)}
                  placeholder="e.g. 1500"
                  className="mt-1 text-xs font-mono"
                  required
                />
              </div>

              <div>
                <label className="text-muted-foreground font-semibold">Why do you need this?</label>
                <Input
                  value={requestNote}
                  onChange={(e) => setRequestNote(e.target.value)}
                  placeholder="e.g. Required for school project / football match"
                  className="mt-1 text-xs"
                  required
                />
              </div>

              <div className="pt-2">
                <Button type="submit" className="w-full text-xs font-semibold">
                  Send to Parent Inbox <ArrowRight className="w-3.5 h-3.5 ml-1.5" />
                </Button>
              </div>
            </form>
          </Card>
        </div>
      )}
    </div>
  );
}
