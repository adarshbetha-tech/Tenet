import type { LucideIcon } from "lucide-react";
import {
  LayoutDashboard,
  Wallet,
  Receipt,
  Tags,
  BarChart3,
  PieChart,
  Target,
  Sparkles,
  Lightbulb,
  AlertTriangle,
  Repeat,
  TrendingUp,
  Bot,
  Coins,
  ShieldAlert,
  ClipboardCheck,
  GraduationCap,
  Link2,
  Users,
  SlidersHorizontal,
  ShoppingBag,
  Package,
  FileText,
  UserCheck,
  Calculator,
  Activity,
  FileSpreadsheet,
} from "lucide-react";
import type { WorkspaceType } from "@/lib/api";

export interface WorkspaceNavItem {
  label: string;
  href: string;
  icon: LucideIcon;
  status: "connected" | "planned";
  badge?: string;
}

export interface WorkspaceMetadata {
  type: WorkspaceType;
  label: string;
  shortLabel: string;
  description: string;
  defaultRoute: string;
  accentClass: string;
}

export const WORKSPACE_META: Record<WorkspaceType, WorkspaceMetadata> = {
  personal: {
    type: "personal",
    label: "Personal Finance",
    shortLabel: "Personal",
    description: "Private accounts, UPI statements, expense analysis, budgets, savings goals & health scoring.",
    defaultRoute: "/dashboard",
    accentClass: "text-indigo-500 bg-indigo-500/10 border-indigo-500/30",
  },
  minor: {
    type: "minor",
    label: "Minor Finance",
    shortLabel: "Minor",
    description: "Linked allowance tracking, spending caps, savings goals, approval requests & financial education.",
    defaultRoute: "/minor",
    accentClass: "text-emerald-500 bg-emerald-500/10 border-emerald-500/30",
  },
  parent: {
    type: "parent",
    label: "Parent Finance",
    shortLabel: "Parent",
    description: "Multi-minor oversight, configurable ₹3,000 approval threshold, allowances & live unusual spend alerts.",
    defaultRoute: "/parent",
    accentClass: "text-sky-500 bg-sky-500/10 border-sky-500/30",
  },
  business: {
    type: "business",
    label: "Business Finance",
    shortLabel: "Business",
    description: "Small business accounts, sales, inventory, invoicing, customers, P&L & 30/60/90-day cash flow.",
    defaultRoute: "/business",
    accentClass: "text-amber-500 bg-amber-500/10 border-amber-500/30",
  },
};

export const WORKSPACE_NAV_ITEMS: Record<WorkspaceType, WorkspaceNavItem[]> = {
  personal: [
    { label: "Dashboard", href: "/dashboard", icon: LayoutDashboard, status: "connected" },
    { label: "Accounts", href: "/accounts", icon: Wallet, status: "connected" },
    { label: "Family & Joint", href: "/family", icon: Users, status: "connected" },
    { label: "Transactions", href: "/transactions", icon: Receipt, status: "connected" },
    { label: "Import Statements", href: "/import", icon: FileSpreadsheet, status: "connected" },
    { label: "Categories", href: "/categories", icon: Tags, status: "connected" },
    { label: "Expense Analysis", href: "/expense-analysis", icon: BarChart3, status: "connected" },
    { label: "Budgets", href: "/budgets", icon: PieChart, status: "connected" },
    { label: "Financial Goals", href: "/goals", icon: Target, status: "connected" },
    { label: "AI Insights", href: "/insights", icon: Sparkles, status: "connected" },
    { label: "Recommendations", href: "/recommendations", icon: Lightbulb, status: "connected" },
    { label: "Unusual Spending", href: "/unusual-spending", icon: AlertTriangle, status: "connected" },
    { label: "Subscriptions", href: "/subscriptions", icon: Repeat, status: "connected" },
    { label: "Forecasts", href: "/forecasts", icon: TrendingUp, status: "connected" },
    { label: "AI Assistant", href: "/assistant", icon: Bot, status: "connected" },
  ],
  minor: [
    { label: "Dashboard", href: "/minor", icon: LayoutDashboard, status: "connected" },
    { label: "My Account", href: "/accounts", icon: Wallet, status: "connected" },
    { label: "My Allowance", href: "/minor/allowance", icon: Coins, status: "connected" },
    { label: "Transactions", href: "/transactions", icon: Receipt, status: "connected" },
    { label: "Spending Limits", href: "/minor/limits", icon: ShieldAlert, status: "connected" },
    { label: "Savings Goals", href: "/goals", icon: Target, status: "connected" },
    { label: "Approval Requests", href: "/minor/approvals", icon: ClipboardCheck, status: "connected" },
    { label: "AI Insights", href: "/insights", icon: Sparkles, status: "connected" },
    { label: "Recommendations", href: "/recommendations", icon: Lightbulb, status: "connected" },
    { label: "Financial Learning", href: "/minor/learning", icon: GraduationCap, status: "connected" },
    { label: "Linked Parent", href: "/minor/parent-link", icon: Link2, status: "connected" },
    { label: "AI Assistant", href: "/assistant", icon: Bot, status: "connected" },
  ],
  parent: [
    { label: "Dashboard", href: "/parent", icon: LayoutDashboard, status: "connected" },
    { label: "Accounts", href: "/accounts", icon: Wallet, status: "connected" },
    { label: "Family & Joint", href: "/family", icon: Users, status: "connected" },
    { label: "Linked Minors", href: "/parent/minors", icon: Users, status: "connected" },
    { label: "Manage Allowances", href: "/parent/allowances", icon: Coins, status: "connected" },
    { label: "Minor Transactions", href: "/parent/minor-transactions", icon: Receipt, status: "connected" },
    { label: "Spending Controls", href: "/parent/controls", icon: SlidersHorizontal, status: "connected" },
    { label: "Unusual Spending", href: "/unusual-spending", icon: AlertTriangle, status: "connected" },
    { label: "Pending Approvals", href: "/parent/approvals", icon: ClipboardCheck, status: "connected" },
    { label: "Spending Analytics", href: "/parent/analytics", icon: BarChart3, status: "connected" },
    { label: "Financial Goals", href: "/goals", icon: Target, status: "connected" },
    { label: "AI Insights", href: "/insights", icon: Sparkles, status: "connected" },
    { label: "Recommendations", href: "/recommendations", icon: Lightbulb, status: "connected" },
    { label: "AI Assistant", href: "/assistant", icon: Bot, status: "connected" },
  ],
  business: [
    { label: "Dashboard", href: "/business", icon: LayoutDashboard, status: "connected" },
    { label: "Business Accounts", href: "/accounts", icon: Wallet, status: "connected" },
    { label: "Transactions", href: "/transactions", icon: Receipt, status: "connected" },
    { label: "Sales", href: "/business/sales", icon: ShoppingBag, status: "connected" },
    { label: "Inventory", href: "/business/inventory", icon: Package, status: "connected" },
    { label: "Invoices", href: "/business/invoices", icon: FileText, status: "connected" },
    { label: "Customers", href: "/business/customers", icon: UserCheck, status: "connected" },
    { label: "Profit and Loss", href: "/business/profit-loss", icon: Calculator, status: "connected" },
    { label: "Cash Flow", href: "/business/cash-flow", icon: Activity, status: "connected" },
    { label: "Business Goals", href: "/goals", icon: Target, status: "connected" },
    { label: "Unusual Expenses", href: "/unusual-spending", icon: AlertTriangle, status: "connected" },
    { label: "AI Insights", href: "/insights", icon: Sparkles, status: "connected" },
    { label: "Recommendations", href: "/recommendations", icon: Lightbulb, status: "connected" },
    { label: "AI Assistant", href: "/assistant", icon: Bot, status: "connected" },
  ],
};

export function getDefaultRouteForWorkspace(type?: WorkspaceType | null): string {
  if (!type || !(type in WORKSPACE_META)) return "/dashboard";
  return WORKSPACE_META[type].defaultRoute;
}

export function getPrimaryHeaderNavItems(wsType: WorkspaceType): Array<{ label: string; href: string }> {
  switch (wsType) {
    case "minor":
      return [
        { label: "Home", href: "/minor" },
        { label: "Transactions", href: "/transactions" },
        { label: "Allowance", href: "/minor/allowance" },
        { label: "Accounts", href: "/accounts" },
      ];
    case "parent":
      return [
        { label: "Home", href: "/parent" },
        { label: "Minors", href: "/parent/minors" },
        { label: "Approvals", href: "/parent/approvals" },
        { label: "Family", href: "/family" },
        { label: "Accounts", href: "/accounts" },
      ];
    case "business":
      return [
        { label: "Home", href: "/business" },
        { label: "Transactions", href: "/transactions" },
        { label: "Cash Flow", href: "/business/cash-flow" },
        { label: "Accounts", href: "/accounts" },
      ];
    default:
      return [
        { label: "Home", href: "/dashboard" },
        { label: "Transactions", href: "/transactions" },
        { label: "Family", href: "/family" },
        { label: "Forecasts", href: "/forecasts" },
        { label: "Accounts", href: "/accounts" },
      ];
  }
}
