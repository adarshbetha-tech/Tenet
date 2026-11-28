"use client";

import * as React from "react";
import {
  Building2,
  TrendingUp,
  Receipt,
  FileSpreadsheet,
  Download,
  Plus,
  Clock,
  AlertTriangle,
  CheckCircle2,
  ArrowUpRight,
  ArrowDownRight,
  Users,
  Search,
  Filter,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { formatINR, formatDate } from "@/lib/utils";

interface Invoice {
  id: string;
  invoice_number: string;
  party_name: string;
  party_type: "customer" | "supplier";
  invoice_type: "receivable" | "payable";
  amount: number;
  tax_amount: number;
  total_amount: number;
  due_date: string;
  status: "pending" | "paid" | "overdue";
  aging_days: number;
}

export default function BusinessModulePage() {
  const [activeTab, setActiveTab] = React.useState<"invoices" | "aging" | "cashflow">("invoices");

  const kpis = {
    monthly_sales: 284500,
    monthly_expenses: 192000,
    net_profit: 92500,
    pending_receivables: 68400, // Udhar from customers
    pending_payables: 45200, // Due to FMCG distributors
  };

  const invoices: Invoice[] = [
    {
      id: "inv_01",
      invoice_number: "INV-2026-110",
      party_name: "Metro Cash & Carry Wholesale",
      party_type: "supplier",
      invoice_type: "payable",
      amount: 25000,
      tax_amount: 4500,
      total_amount: 29500,
      due_date: "2026-12-05",
      status: "pending",
      aging_days: 7,
    },
    {
      id: "inv_02",
      invoice_number: "INV-2026-108",
      party_name: "Hotel Shanti Sagar (Daily Provisions)",
      party_type: "customer",
      invoice_type: "receivable",
      amount: 32000,
      tax_amount: 5760,
      total_amount: 37760,
      due_date: "2026-11-20",
      status: "overdue",
      aging_days: 38,
    },
    {
      id: "inv_03",
      invoice_number: "INV-2026-104",
      party_name: "Hindustan Unilever Distributor",
      party_type: "supplier",
      invoice_type: "payable",
      amount: 18000,
      tax_amount: 3240,
      total_amount: 21240,
      due_date: "2026-11-15",
      status: "paid",
      aging_days: 0,
    },
    {
      id: "inv_04",
      invoice_number: "INV-2026-099",
      party_name: "Ramesh Kumar (Monthly Udhar Ledger)",
      party_type: "customer",
      invoice_type: "receivable",
      amount: 4500,
      tax_amount: 0,
      total_amount: 4500,
      due_date: "2026-10-15",
      status: "overdue",
      aging_days: 74,
    },
  ];

  const cashflowProjections = [
    { horizon: "Next 30 Days", inflow: 284500, outflow: 192000, net: 92500, status: "Healthy Surplus" },
    { horizon: "Next 60 Days", inflow: 570000, outflow: 388000, net: 182000, status: "Healthy Surplus" },
    { horizon: "Next 90 Days", inflow: 860000, outflow: 590000, net: 270000, status: "Healthy Surplus" },
  ];

  // GST Export download simulation
  const handleDownloadGST = () => {
    const csvContent =
      "GSTIN,Receiver Name,Invoice Number,Date,Taxable Value,Rate (%),CGST,SGST,Total\n" +
      "29ABCDE1234F1Z5,Hotel Shanti Sagar,INV-2026-108,20/11/2026,32000.00,18%,2880.00,2880.00,37760.00\n" +
      "29AABCS1429B1Z1,Sharma Caterers,INV-2026-112,25/11/2026,12000.00,18%,1080.00,1080.00,14160.00\n";
    const blob = new Blob([csvContent], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.setAttribute("download", `gst_sales_export_nov2026.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  return (
    <div className="space-y-8 animate-in fade-in-50 duration-300">
      {/* Top Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center space-x-2">
            <h1 className="text-2xl font-bold tracking-tight text-foreground">
              Kirana & Small Business Cockpit
            </h1>
            <Badge variant="upi">GST Ready</Badge>
          </div>
          <p className="text-xs text-muted-foreground mt-0.5">
            Store ledger, customer Udhar tracking, supplier payables, and 30/60/90-day cash projections.
          </p>
        </div>

        <div className="flex items-center space-x-2.5">
          <Button variant="outline" size="sm" onClick={handleDownloadGST}>
            <Download className="w-3.5 h-3.5 mr-1.5" /> Export GST-Ready CSV
          </Button>
          <Button size="sm">
            <Plus className="w-3.5 h-3.5 mr-1.5" /> Create Invoice / Udhar
          </Button>
        </div>
      </div>

      {/* KPI Row */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        <Card className="p-5 flex flex-col justify-between">
          <span className="text-xs font-semibold text-muted-foreground uppercase">Monthly Sales</span>
          <div className="text-2xl font-bold tabular-nums text-foreground mt-2">
            {formatINR(kpis.monthly_sales)}
          </div>
          <span className="text-xs text-emerald-600 dark:text-emerald-400 font-medium mt-1">
            +12.4% vs last month
          </span>
        </Card>

        <Card className="p-5 flex flex-col justify-between">
          <span className="text-xs font-semibold text-muted-foreground uppercase">Inventory Costs</span>
          <div className="text-2xl font-bold tabular-nums text-foreground mt-2">
            {formatINR(kpis.monthly_expenses)}
          </div>
          <span className="text-xs text-muted-foreground mt-1">Wholesale FMCG restock</span>
        </Card>

        <Card className="p-5 flex flex-col justify-between">
          <span className="text-xs font-semibold text-muted-foreground uppercase">Net Shop Profit</span>
          <div className="text-2xl font-bold tabular-nums text-emerald-600 dark:text-emerald-400 mt-2">
            {formatINR(kpis.net_profit)}
          </div>
          <span className="text-xs text-muted-foreground mt-1">32.5% operating margin</span>
        </Card>

        <Card className="p-5 flex flex-col justify-between">
          <span className="text-xs font-semibold text-amber-600 dark:text-amber-400 uppercase">
            Pending Receivables (Udhar)
          </span>
          <div className="text-2xl font-bold tabular-nums text-amber-600 dark:text-amber-400 mt-2">
            {formatINR(kpis.pending_receivables)}
          </div>
          <span className="text-xs text-muted-foreground mt-1">Owed by 8 local customers</span>
        </Card>

        <Card className="p-5 flex flex-col justify-between">
          <span className="text-xs font-semibold text-rose-600 dark:text-rose-400 uppercase">
            Pending Payables (Vendors)
          </span>
          <div className="text-2xl font-bold tabular-nums text-rose-600 dark:text-rose-400 mt-2">
            {formatINR(kpis.pending_payables)}
          </div>
          <span className="text-xs text-muted-foreground mt-1">Due to 3 distributors</span>
        </Card>
      </div>

      {/* Navigation Tabs */}
      <div className="flex border-b border-border space-x-6 text-sm font-semibold">
        <button
          onClick={() => setActiveTab("invoices")}
          className={`pb-3 transition-colors border-b-2 ${
            activeTab === "invoices"
              ? "border-primary text-primary"
              : "border-transparent text-muted-foreground hover:text-foreground"
          }`}
        >
          Invoices & Customer Udhar Ledger
        </button>
        <button
          onClick={() => setActiveTab("aging")}
          className={`pb-3 transition-colors border-b-2 ${
            activeTab === "aging"
              ? "border-primary text-primary"
              : "border-transparent text-muted-foreground hover:text-foreground"
          }`}
        >
          Overdue Aging Report
        </button>
        <button
          onClick={() => setActiveTab("cashflow")}
          className={`pb-3 transition-colors border-b-2 ${
            activeTab === "cashflow"
              ? "border-primary text-primary"
              : "border-transparent text-muted-foreground hover:text-foreground"
          }`}
        >
          30 / 60 / 90-Day Cash Flow Projection
        </button>
      </div>

      {/* TAB 1: Invoices & Udhar Ledger */}
      {activeTab === "invoices" && (
        <Card className="overflow-hidden border shadow-sm">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm border-collapse">
              <thead>
                <tr className="border-b bg-muted/40 text-[11px] font-semibold text-muted-foreground uppercase tracking-wider">
                  <th className="py-3 px-4">Invoice #</th>
                  <th className="py-3 px-4">Party / Customer / Vendor</th>
                  <th className="py-3 px-4">Type</th>
                  <th className="py-3 px-4">Due Date</th>
                  <th className="py-3 px-4">Status & Aging</th>
                  <th className="py-3 px-4 text-right">Total Amount (₹)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/60">
                {invoices.map((inv) => (
                  <tr key={inv.id} className="hover:bg-muted/30 transition-colors">
                    <td className="py-3 px-4 font-mono text-xs font-bold text-foreground">
                      {inv.invoice_number}
                    </td>
                    <td className="py-3 px-4">
                      <div className="font-semibold text-foreground text-sm">{inv.party_name}</div>
                      <div className="text-[10px] text-muted-foreground capitalize">
                        {inv.party_type} account
                      </div>
                    </td>
                    <td className="py-3 px-4">
                      <Badge
                        variant={inv.invoice_type === "receivable" ? "income" : "expense"}
                        className="text-[10px] capitalize"
                      >
                        {inv.invoice_type === "receivable" ? "Receivable (Sales)" : "Payable (Vendor)"}
                      </Badge>
                    </td>
                    <td className="py-3 px-4 text-xs font-medium text-foreground whitespace-nowrap">
                      {inv.due_date}
                    </td>
                    <td className="py-3 px-4">
                      {inv.status === "paid" ? (
                        <Badge variant="income" className="text-[10px]">
                          <CheckCircle2 className="w-3 h-3 mr-1" /> Settled
                        </Badge>
                      ) : inv.status === "overdue" ? (
                        <div className="space-y-0.5">
                          <Badge variant="destructive" className="text-[10px]">
                            <AlertTriangle className="w-3 h-3 mr-1" /> {inv.aging_days}d Overdue
                          </Badge>
                        </div>
                      ) : (
                        <Badge variant="warning" className="text-[10px]">
                          <Clock className="w-3 h-3 mr-1" /> Due Soon
                        </Badge>
                      )}
                    </td>
                    <td className="py-3 px-4 text-right font-bold tabular-nums text-sm">
                      <span className={inv.invoice_type === "receivable" ? "text-emerald-600 dark:text-emerald-400" : "text-foreground"}>
                        {formatINR(inv.total_amount)}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {/* TAB 2: Overdue Aging Report */}
      {activeTab === "aging" && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <Card className="p-6 space-y-4">
            <h3 className="text-base font-bold text-foreground flex items-center text-amber-500">
              <Clock className="w-4 h-4 mr-2" /> Customer Receivables (Udhar) Aging
            </h3>
            <div className="space-y-3">
              <div className="p-4 rounded-xl bg-secondary/40 border flex justify-between items-center">
                <div>
                  <p className="text-xs font-semibold text-foreground">0 - 30 Days (Current)</p>
                  <p className="text-[10px] text-muted-foreground">Normal credit period &bull; 6 Invoices</p>
                </div>
                <p className="text-base font-bold tabular-nums text-foreground">{formatINR(48200)}</p>
              </div>

              <div className="p-4 rounded-xl bg-amber-500/10 border border-amber-500/20 flex justify-between items-center">
                <div>
                  <p className="text-xs font-semibold text-amber-600 dark:text-amber-400">31 - 60 Days (Follow-up Needed)</p>
                  <p className="text-[10px] text-muted-foreground">Send UPI payment reminder &bull; 2 Invoices</p>
                </div>
                <p className="text-base font-bold tabular-nums text-amber-600 dark:text-amber-400">{formatINR(14200)}</p>
              </div>

              <div className="p-4 rounded-xl bg-rose-500/10 border border-rose-500/20 flex justify-between items-center">
                <div>
                  <p className="text-xs font-semibold text-rose-600 dark:text-rose-400">60+ Days (Critical Udhar)</p>
                  <p className="text-[10px] text-muted-foreground">Escalate collection &bull; 1 Invoice</p>
                </div>
                <p className="text-base font-bold tabular-nums text-rose-600 dark:text-rose-400">{formatINR(6000)}</p>
              </div>
            </div>
          </Card>

          <Card className="p-6 space-y-4">
            <h3 className="text-base font-bold text-foreground flex items-center text-rose-500">
              <Clock className="w-4 h-4 mr-2" /> Vendor Payables Aging
            </h3>
            <div className="space-y-3">
              <div className="p-4 rounded-xl bg-secondary/40 border flex justify-between items-center">
                <div>
                  <p className="text-xs font-semibold text-foreground">0 - 30 Days (Within Terms)</p>
                  <p className="text-[10px] text-muted-foreground">Metro Cash & Carry &bull; 3 Invoices</p>
                </div>
                <p className="text-base font-bold tabular-nums text-foreground">{formatINR(29500)}</p>
              </div>

              <div className="p-4 rounded-xl bg-secondary/40 border flex justify-between items-center">
                <div>
                  <p className="text-xs font-semibold text-foreground">31 - 60 Days</p>
                  <p className="text-[10px] text-muted-foreground">Packaging Suppliers &bull; 1 Invoice</p>
                </div>
                <p className="text-base font-bold tabular-nums text-foreground">{formatINR(12500)}</p>
              </div>

              <div className="p-4 rounded-xl bg-secondary/40 border flex justify-between items-center">
                <div>
                  <p className="text-xs font-semibold text-foreground">60+ Days</p>
                  <p className="text-[10px] text-muted-foreground">Maintenance &bull; 1 Invoice</p>
                </div>
                <p className="text-base font-bold tabular-nums text-foreground">{formatINR(3200)}</p>
              </div>
            </div>
          </Card>
        </div>
      )}

      {/* TAB 3: 30 / 60 / 90-Day Cash Flow Projection */}
      {activeTab === "cashflow" && (
        <Card className="p-6 space-y-4">
          <div>
            <h3 className="text-base font-bold text-foreground">Multi-Horizon Small Business Cash Projection</h3>
            <p className="text-xs text-muted-foreground">
              Forward projection factoring in pending receivables recovery rate and vendor payment cycles.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 pt-2">
            {cashflowProjections.map((proj) => (
              <div key={proj.horizon} className="p-5 rounded-xl bg-secondary/30 border border-border space-y-3">
                <span className="text-xs font-mono font-bold text-primary uppercase">
                  {proj.horizon}
                </span>

                <div className="space-y-1.5 pt-1 text-xs">
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Projected Inflow:</span>
                    <span className="font-bold tabular-nums text-emerald-600 dark:text-emerald-400">
                      +{formatINR(proj.inflow)}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Projected Outflow:</span>
                    <span className="font-bold tabular-nums text-rose-600 dark:text-rose-400">
                      -{formatINR(proj.outflow)}
                    </span>
                  </div>
                </div>

                <div className="pt-2 border-t flex justify-between items-baseline">
                  <span className="text-xs font-semibold text-foreground">Net Cashflow:</span>
                  <span className="text-base font-bold tabular-nums text-emerald-600 dark:text-emerald-400">
                    +{formatINR(proj.net)}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}
