"use client";

import * as React from "react";
import {
  Search,
  Filter,
  Download,
  CheckCircle2,
  AlertTriangle,
  Scissors,
  Edit2,
  Trash2,
  Check,
  ChevronDown,
  X,
  FileSpreadsheet,
  RefreshCw,
  Tag,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { formatINR, formatDate } from "@/lib/utils";

// Mock seeded transaction records with duplicates and anomalies for immediate live interaction
const INITIAL_TRANSACTIONS = [
  {
    id: "tx_001",
    date: "2026-11-28",
    merchant: "Swiggy UPI",
    vpa: "swiggy@icici",
    upi_ref: "432190882001",
    category: "Food & Dining",
    categoryId: "cat_food",
    amount: -480.0,
    type: "debit",
    status: "verified",
    confidence: "98% (Rule)",
    source: "rule",
    isFlagged: false,
    notes: "Late night team dinner",
  },
  {
    id: "tx_002",
    date: "2026-11-28",
    merchant: "Swiggy UPI",
    vpa: "swiggy@icici",
    upi_ref: "432190882001", // Duplicate UPI RRN for demo review
    category: "Food & Dining",
    categoryId: "cat_food",
    amount: -480.0,
    type: "debit",
    status: "flagged",
    confidence: "98% (Rule)",
    source: "rule",
    isFlagged: true,
    flagReason: "Duplicate UPI RRN 432190882001 detected within 2 mins",
    notes: "",
  },
  {
    id: "tx_003",
    date: "2026-11-27",
    merchant: "Apollo Pharmacy",
    vpa: "apollo@okhdfcbank",
    upi_ref: "432190882007",
    category: "Health & Medical",
    categoryId: "cat_health",
    amount: -890.0,
    type: "debit",
    status: "verified",
    confidence: "92% (Keyword)",
    source: "keyword",
    isFlagged: false,
    notes: "Monthly vitamin prescriptions",
  },
  {
    id: "tx_004",
    date: "2026-11-26",
    merchant: "House Landlord",
    vpa: "landlord@icici",
    upi_ref: "432190882006",
    category: "Housing & Rent",
    categoryId: "cat_rent",
    amount: -28000.0,
    type: "debit",
    status: "verified",
    confidence: "100% (Rule)",
    source: "rule",
    isFlagged: false,
    notes: "November Apartment Rent",
  },
  {
    id: "tx_005",
    date: "2026-11-25",
    merchant: "Tech Corp Private Ltd",
    vpa: "techcorp@hdfcbank",
    upi_ref: "SAL987211",
    category: "Salary & Income",
    categoryId: "cat_salary",
    amount: 145000.0,
    type: "credit",
    status: "verified",
    confidence: "100% (Rule)",
    source: "rule",
    isFlagged: false,
    notes: "Monthly net pay credit",
  },
  {
    id: "tx_006",
    date: "2026-11-24",
    merchant: "Reliance Jio",
    vpa: "jio@axisbank",
    upi_ref: "432190882005",
    category: "Bills & Utilities",
    categoryId: "cat_bills",
    amount: -666.0,
    type: "debit",
    status: "verified",
    confidence: "95% (Keyword)",
    source: "keyword",
    isFlagged: false,
    notes: "Fiber annual recharge",
  },
  {
    id: "tx_007",
    date: "2026-11-23",
    merchant: "Amazon India",
    vpa: "amazonpay@apl",
    upi_ref: "432190882004",
    category: "Shopping & E-Commerce",
    categoryId: "cat_shop",
    amount: -2499.0,
    type: "debit",
    status: "flagged",
    confidence: "74% (ML)",
    source: "ml",
    isFlagged: true,
    flagReason: "Unusual category spend: 3.4x higher than Shopping median",
    notes: "Ergonomic keyboard",
  },
];

const AVAILABLE_CATEGORIES = [
  "Food & Dining",
  "Groceries & Essentials",
  "Shopping & E-Commerce",
  "Transport & Travel",
  "Bills & Utilities",
  "Housing & Rent",
  "Health & Medical",
  "Entertainment & OTT",
  "Salary & Income",
];

export default function TransactionsPage() {
  const [transactions, setTransactions] = React.useState(INITIAL_TRANSACTIONS);
  const [searchTerm, setSearchTerm] = React.useState("");
  const [selectedCategory, setSelectedCategory] = React.useState<string>("All");
  const [selectedTxIds, setSelectedTxIds] = React.useState<string[]>([]);
  const [editingTxId, setEditingTxId] = React.useState<string | null>(null);
  const [editCategoryVal, setEditCategoryVal] = React.useState<string>("");
  const [rememberRule, setRememberRule] = React.useState(true);

  // Split Transaction Drawer state
  const [splitTx, setSplitTx] = React.useState<any | null>(null);
  const [splitAmounts, setSplitAmounts] = React.useState<{ category: string; amount: number }[]>([
    { category: "Food & Dining", amount: 200 },
    { category: "Groceries & Essentials", amount: 280 },
  ]);

  // Filter logic
  const filteredTransactions = transactions.filter((tx) => {
    const matchesSearch =
      tx.merchant.toLowerCase().includes(searchTerm.toLowerCase()) ||
      tx.vpa.toLowerCase().includes(searchTerm.toLowerCase()) ||
      tx.upi_ref.includes(searchTerm) ||
      tx.notes.toLowerCase().includes(searchTerm.toLowerCase());
    const matchesCategory = selectedCategory === "All" || tx.category === selectedCategory;
    return matchesSearch && matchesCategory;
  });

  // Bulk edit handler
  const handleBulkCategoryChange = (newCat: string) => {
    setTransactions((prev) =>
      prev.map((tx) =>
        selectedTxIds.includes(tx.id)
          ? { ...tx, category: newCat, source: "user", confidence: "100% (User)" }
          : tx
      )
    );
    setSelectedTxIds([]);
  };

  // Inline category update
  const saveInlineEdit = (txId: string) => {
    setTransactions((prev) =>
      prev.map((tx) =>
        tx.id === txId
          ? {
              ...tx,
              category: editCategoryVal,
              source: "user",
              confidence: rememberRule ? "100% (User Rule Saved)" : "100% (User)",
            }
          : tx
      )
    );
    setEditingTxId(null);
  };

  // Resolve flag
  const resolveFlag = (txId: string) => {
    setTransactions((prev) =>
      prev.map((tx) =>
        tx.id === txId
          ? { ...tx, isFlagged: false, status: "verified", flagReason: undefined }
          : tx
      )
    );
  };

  // Split transaction commit
  const commitSplit = () => {
    if (!splitTx) return;
    const total = splitAmounts.reduce((acc, curr) => acc + curr.amount, 0);
    if (Math.abs(total) !== Math.abs(splitTx.amount)) {
      alert(`Split totals (₹${total}) must equal original transaction (₹${Math.abs(splitTx.amount)})`);
      return;
    }

    const newChildren = splitAmounts.map((s, idx) => ({
      id: `${splitTx.id}_split_${idx + 1}`,
      date: splitTx.date,
      merchant: `${splitTx.merchant} (Split ${idx + 1})`,
      vpa: splitTx.vpa,
      upi_ref: splitTx.upi_ref,
      category: s.category,
      categoryId: `cat_${s.category.toLowerCase()}`,
      amount: -Math.abs(s.amount),
      type: "debit",
      status: "verified",
      confidence: "100% (User Split)",
      source: "user",
      isFlagged: false,
      notes: `Split from ${splitTx.id}`,
    }));

    setTransactions((prev) => [...prev.filter((t) => t.id !== splitTx.id), ...newChildren]);
    setSplitTx(null);
  };

  // Export CSV
  const handleExportCSV = () => {
    const headers = "Date,Merchant,VPA,UPI Ref,Category,Amount,Type,Status\n";
    const rows = filteredTransactions
      .map(
        (t) =>
          `"${t.date}","${t.merchant}","${t.vpa}","${t.upi_ref}","${t.category}","${t.amount}","${t.type}","${t.status}"`
      )
      .join("\n");
    const blob = new Blob([headers + rows], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.setAttribute("download", `upi_smart_transactions_${Date.now()}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  return (
    <div className="space-y-6">
      {/* Top Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-foreground">Transactions Ledger</h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Real-time feed with Indian UPI VPA resolution, deduplication, and anomaly review.
          </p>
        </div>

        <div className="flex items-center space-x-2.5">
          <Button variant="outline" size="sm" onClick={handleExportCSV}>
            <Download className="w-3.5 h-3.5 mr-1.5" /> Export CSV
          </Button>
          <Button
            size="sm"
            onClick={() => {
              setTransactions(INITIAL_TRANSACTIONS);
            }}
          >
            <RefreshCw className="w-3.5 h-3.5 mr-1.5" /> Reset View
          </Button>
        </div>
      </div>

      {/* Filter Toolbar */}
      <Card className="p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          {/* Search bar */}
          <div className="relative w-72 sm:w-80">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input
              placeholder="Search merchant, VPA, UPI RRN..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              className="pl-9 text-xs"
            />
          </div>

          {/* Category Filter Pills */}
          <div className="flex items-center space-x-1.5 overflow-x-auto pb-1 max-w-xl text-xs">
            <button
              onClick={() => setSelectedCategory("All")}
              className={`px-3 py-1.5 rounded-lg transition-colors font-medium whitespace-nowrap ${
                selectedCategory === "All"
                  ? "bg-primary text-primary-foreground shadow-sm"
                  : "bg-secondary text-secondary-foreground hover:bg-secondary/80"
              }`}
            >
              All Categories
            </button>
            {AVAILABLE_CATEGORIES.slice(0, 5).map((cat) => (
              <button
                key={cat}
                onClick={() => setSelectedCategory(cat)}
                className={`px-3 py-1.5 rounded-lg transition-colors font-medium whitespace-nowrap ${
                  selectedCategory === cat
                    ? "bg-primary text-primary-foreground shadow-sm"
                    : "bg-secondary text-secondary-foreground hover:bg-secondary/80"
                }`}
              >
                {cat}
              </button>
            ))}
          </div>
        </div>

        {/* Bulk Actions Bar if items selected */}
        {selectedTxIds.length > 0 && (
          <div className="p-2.5 rounded-lg bg-primary/10 border border-primary/20 flex items-center justify-between animate-in fade-in-50 text-xs">
            <span className="font-semibold text-primary">
              {selectedTxIds.length} transaction(s) selected
            </span>
            <div className="flex items-center space-x-2">
              <span className="text-muted-foreground">Change Category to:</span>
              <select
                onChange={(e) => handleBulkCategoryChange(e.target.value)}
                className="bg-background border border-border rounded px-2 py-1 text-xs text-foreground focus:outline-none"
              >
                <option value="">Select Category...</option>
                {AVAILABLE_CATEGORIES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setSelectedTxIds([])}
                className="h-7 text-xs"
              >
                Cancel
              </Button>
            </div>
          </div>
        )}
      </Card>

      {/* Main Transactions Table */}
      <Card className="overflow-hidden border shadow-sm">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm border-collapse">
            <thead>
              <tr className="border-b bg-muted/40 text-[11px] font-semibold text-muted-foreground uppercase tracking-wider">
                <th className="py-3 px-4 w-10 text-center">
                  <input
                    type="checkbox"
                    checked={
                      selectedTxIds.length > 0 &&
                      selectedTxIds.length === filteredTransactions.length
                    }
                    onChange={(e) => {
                      if (e.target.checked) {
                        setSelectedTxIds(filteredTransactions.map((t) => t.id));
                      } else {
                        setSelectedTxIds([]);
                      }
                    }}
                    className="rounded border-border text-primary focus:ring-primary"
                  />
                </th>
                <th className="py-3 px-4">Date</th>
                <th className="py-3 px-4">Payee / Merchant</th>
                <th className="py-3 px-4">Category & Source</th>
                <th className="py-3 px-4">Status & Flags</th>
                <th className="py-3 px-4 text-right">Amount (₹)</th>
                <th className="py-3 px-4 text-center">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border/60">
              {filteredTransactions.map((tx) => (
                <tr
                  key={tx.id}
                  className={`hover:bg-muted/30 transition-colors ${
                    tx.isFlagged ? "bg-amber-500/[0.04]" : ""
                  }`}
                >
                  {/* Select Checkbox */}
                  <td className="py-3 px-4 text-center">
                    <input
                      type="checkbox"
                      checked={selectedTxIds.includes(tx.id)}
                      onChange={(e) => {
                        if (e.target.checked) {
                          setSelectedTxIds([...selectedTxIds, tx.id]);
                        } else {
                          setSelectedTxIds(selectedTxIds.filter((id) => id !== tx.id));
                        }
                      }}
                      className="rounded border-border text-primary focus:ring-primary"
                    />
                  </td>

                  {/* Date */}
                  <td className="py-3 px-4 text-xs font-medium text-muted-foreground whitespace-nowrap">
                    {formatDate(tx.date)}
                  </td>

                  {/* Merchant & VPA */}
                  <td className="py-3 px-4">
                    <div className="font-semibold text-foreground text-sm">{tx.merchant}</div>
                    <div className="flex items-center space-x-2 font-mono text-[11px] text-muted-foreground mt-0.5">
                      <span>{tx.vpa}</span>
                      {tx.upi_ref && (
                        <span className="text-[10px] bg-secondary px-1.5 rounded">
                          RRN: {tx.upi_ref}
                        </span>
                      )}
                    </div>
                    {tx.notes && (
                      <p className="text-[11px] text-muted-foreground italic mt-0.5">
                        &quot;{tx.notes}&quot;
                      </p>
                    )}
                  </td>

                  {/* Category with Inline Edit */}
                  <td className="py-3 px-4">
                    {editingTxId === tx.id ? (
                      <div className="p-2 bg-popover rounded-lg border shadow-lg space-y-2 z-20 min-w-48">
                        <select
                          value={editCategoryVal}
                          onChange={(e) => setEditCategoryVal(e.target.value)}
                          className="w-full bg-background border rounded px-2 py-1 text-xs"
                        >
                          {AVAILABLE_CATEGORIES.map((c) => (
                            <option key={c} value={c}>
                              {c}
                            </option>
                          ))}
                        </select>
                        <label className="flex items-center space-x-2 text-[11px] text-muted-foreground">
                          <input
                            type="checkbox"
                            checked={rememberRule}
                            onChange={(e) => setRememberRule(e.target.checked)}
                            className="rounded"
                          />
                          <span>Remember for this payee</span>
                        </label>
                        <div className="flex items-center space-x-1 justify-end">
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => setEditingTxId(null)}
                            className="h-6 text-[10px] px-2"
                          >
                            Cancel
                          </Button>
                          <Button
                            size="sm"
                            onClick={() => saveInlineEdit(tx.id)}
                            className="h-6 text-[10px] px-2"
                          >
                            Save
                          </Button>
                        </div>
                      </div>
                    ) : (
                      <div className="group/cat flex items-center space-x-1.5">
                        <span className="font-medium text-xs text-foreground bg-secondary px-2 py-0.5 rounded border border-border">
                          {tx.category}
                        </span>
                        <button
                          onClick={() => {
                            setEditingTxId(tx.id);
                            setEditCategoryVal(tx.category);
                          }}
                          className="opacity-0 group-hover/cat:opacity-100 text-muted-foreground hover:text-foreground transition-opacity"
                          title="Edit category"
                        >
                          <Edit2 className="w-3 h-3" />
                        </button>
                      </div>
                    )}
                    <div className="text-[10px] text-muted-foreground font-mono mt-0.5">
                      {tx.confidence}
                    </div>
                  </td>

                  {/* Status & Flags */}
                  <td className="py-3 px-4">
                    {tx.isFlagged ? (
                      <div className="space-y-1">
                        <Badge variant="warning" className="text-[10px] px-1.5 py-0 cursor-pointer">
                          <AlertTriangle className="w-3 h-3 mr-1" /> Anomaly Flag
                        </Badge>
                        <p className="text-[10px] text-amber-600 dark:text-amber-400 max-w-xs font-medium">
                          {tx.flagReason}
                        </p>
                        <button
                          onClick={() => resolveFlag(tx.id)}
                          className="text-[10px] text-primary hover:underline font-semibold block"
                        >
                          Mark as Verified &rarr;
                        </button>
                      </div>
                    ) : (
                      <Badge variant="income" className="text-[10px] px-1.5 py-0">
                        <CheckCircle2 className="w-3 h-3 mr-1" /> Verified
                      </Badge>
                    )}
                  </td>

                  {/* Amount (₹) */}
                  <td className="py-3 px-4 text-right font-bold tabular-nums text-sm whitespace-nowrap">
                    <span
                      className={
                        tx.amount > 0
                          ? "text-emerald-600 dark:text-emerald-400"
                          : "text-foreground"
                      }
                    >
                      {formatINR(tx.amount, { showSign: true })}
                    </span>
                  </td>

                  {/* Actions (Split, Details) */}
                  <td className="py-3 px-4 text-center">
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => setSplitTx(tx)}
                      className="h-7 text-xs text-muted-foreground hover:text-foreground"
                      title="Split transaction"
                    >
                      <Scissors className="w-3.5 h-3.5 mr-1" /> Split
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      {/* Split Transaction Modal / Drawer */}
      {splitTx && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4">
          <Card className="w-full max-w-md p-6 space-y-4 bg-background shadow-fintech-elevated">
            <div className="flex items-center justify-between pb-2 border-b">
              <h3 className="text-base font-bold text-foreground">Split Transaction</h3>
              <button
                onClick={() => setSplitTx(null)}
                className="text-muted-foreground hover:text-foreground"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div>
              <p className="text-xs text-muted-foreground">Original Transaction:</p>
              <div className="flex justify-between items-baseline mt-1 font-semibold text-sm">
                <span>{splitTx.merchant}</span>
                <span className="tabular-nums">{formatINR(splitTx.amount)}</span>
              </div>
            </div>

            <div className="space-y-3 pt-2">
              <p className="text-xs font-semibold text-foreground uppercase tracking-wider">
                Split Line Items
              </p>
              {splitAmounts.map((item, idx) => (
                <div key={idx} className="flex items-center space-x-2">
                  <select
                    value={item.category}
                    onChange={(e) => {
                      const next = [...splitAmounts];
                      next[idx].category = e.target.value;
                      setSplitAmounts(next);
                    }}
                    className="flex-1 bg-secondary border border-border rounded px-2 py-1.5 text-xs text-foreground"
                  >
                    {AVAILABLE_CATEGORIES.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                  <div className="relative w-28">
                    <span className="absolute left-2.5 top-1.5 text-xs text-muted-foreground">₹</span>
                    <Input
                      type="number"
                      value={item.amount}
                      onChange={(e) => {
                        const next = [...splitAmounts];
                        next[idx].amount = Number(e.target.value);
                        setSplitAmounts(next);
                      }}
                      className="pl-6 h-8 text-xs font-mono text-right"
                    />
                  </div>
                </div>
              ))}
            </div>

            <div className="flex justify-between text-xs pt-2 border-t font-semibold">
              <span className="text-muted-foreground">Allocated Total:</span>
              <span
                className={
                  splitAmounts.reduce((a, b) => a + b.amount, 0) === Math.abs(splitTx.amount)
                    ? "text-emerald-500 tabular-nums"
                    : "text-rose-500 tabular-nums"
                }
              >
                {formatINR(splitAmounts.reduce((a, b) => a + b.amount, 0))} /{" "}
                {formatINR(Math.abs(splitTx.amount))}
              </span>
            </div>

            <div className="flex items-center space-x-2 justify-end pt-3">
              <Button variant="outline" size="sm" onClick={() => setSplitTx(null)}>
                Cancel
              </Button>
              <Button size="sm" onClick={commitSplit}>
                Apply Split
              </Button>
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}
