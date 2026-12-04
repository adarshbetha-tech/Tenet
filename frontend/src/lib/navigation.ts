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
    { label: "Transactions", href: "/transactions", icon: Receipt, status: "connected" },
    { label: "Categories", href: "/categories", icon: Tags, status: "connected" },
    { label: "Expense Analysis", href: "/expense-analysis", icon: BarChart3, status: "planned", badge: "T3.2" },
    { label: "Budgets", href: "/budgets", icon: PieChart, status: "planned", badge: "T3.2" },
    { label: "Financial Goals", href: "/goals", icon: Target, status: "planned", badge: "T3.2" },
    { label: "AI Insights", href: "/insights", icon: Sparkles, status: "planned", badge: "T6.1" },
    { label: "Recommendations", href: "/recommendations", icon: Lightbulb, status: "planned", badge: "T6.1" },
    { label: "Unusual Spending", href: "/unusual-spending", icon: AlertTriangle, status: "planned", badge: "T2.2" },
    { label: "Subscriptions", href: "/subscriptions", icon: Repeat, status: "planned", badge: "T3.1" },
    { label: "Forecasts", href: "/forecasts", icon: TrendingUp, status: "planned", badge: "T6.1" },
    { label: "AI Assistant", href: "/assistant", icon: Bot, status: "planned", badge: "T6.3" },
  ],
  minor: [
    { label: "Dashboard", href: "/minor", icon: LayoutDashboard, status: "connected" },
    { label: "My Account", href: "/accounts", icon: Wallet, status: "connected" },
    { label: "My Allowance", href: "/minor/allowance", icon: Coins, status: "connected" },
    { label: "Transactions", href: "/transactions", icon: Receipt, status: "connected" },
    { label: "Spending Limits", href: "/minor/limits", icon: ShieldAlert, status: "connected" },
    { label: "Savings Goals", href: "/goals", icon: Target, status: "planned", badge: "T3.2" },
    { label: "Approval Requests", href: "/minor/approvals", icon: ClipboardCheck, status: "planned", badge: "T4.2" },
    { label: "AI Insights", href: "/insights", icon: Sparkles, status: "planned", badge: "T6.1" },
    { label: "Recommendations", href: "/recommendations", icon: Lightbulb, status: "planned", badge: "T6.1" },
    { label: "Financial Learning", href: "/minor/learning", icon: GraduationCap, status: "planned", badge: "T6.4" },
    { label: "Linked Parent", href: "/minor/parent-link", icon: Link2, status: "connected" },
    { label: "AI Assistant", href: "/assistant", icon: Bot, status: "planned", badge: "T6.3" },
  ],
  parent: [
    { label: "Dashboard", href: "/parent", icon: LayoutDashboard, status: "connected" },
    { label: "Accounts", href: "/accounts", icon: Wallet, status: "connected" },
    { label: "Linked Minors", href: "/parent/minors", icon: Users, status: "connected" },
    { label: "Manage Allowances", href: "/parent/allowances", icon: Coins, status: "connected" },
    { label: "Minor Transactions", href: "/parent/minor-transactions", icon: Receipt, status: "connected" },
    { label: "Spending Controls", href: "/parent/controls", icon: SlidersHorizontal, status: "connected" },
    { label: "Unusual Spending", href: "/unusual-spending", icon: AlertTriangle, status: "planned", badge: "T4.1" },
    { label: "Pending Approvals", href: "/parent/approvals", icon: ClipboardCheck, status: "planned", badge: "T4.2" },
    { label: "Spending Analytics", href: "/parent/analytics", icon: BarChart3, status: "planned", badge: "T4.2" },
    { label: "Financial Goals", href: "/goals", icon: Target, status: "planned", badge: "T3.2" },
    { label: "AI Insights", href: "/insights", icon: Sparkles, status: "planned", badge: "T6.1" },
    { label: "Recommendations", href: "/recommendations", icon: Lightbulb, status: "planned", badge: "T6.1" },
    { label: "AI Assistant", href: "/assistant", icon: Bot, status: "planned", badge: "T6.3" },
  ],
  business: [
    { label: "Dashboard", href: "/business", icon: LayoutDashboard, status: "connected" },
    { label: "Business Accounts", href: "/accounts", icon: Wallet, status: "connected" },
    { label: "Transactions", href: "/transactions", icon: Receipt, status: "connected" },
    { label: "Sales", href: "/business/sales", icon: ShoppingBag, status: "planned", badge: "T5.2" },
    { label: "Inventory", href: "/business/inventory", icon: Package, status: "planned", badge: "T5.2" },
    { label: "Invoices", href: "/business/invoices", icon: FileText, status: "planned", badge: "T5.2" },
    { label: "Customers", href: "/business/customers", icon: UserCheck, status: "planned", badge: "T5.2" },
    { label: "Profit and Loss", href: "/business/profit-loss", icon: Calculator, status: "planned", badge: "T5.2" },
    { label: "Cash Flow", href: "/business/cash-flow", icon: Activity, status: "planned", badge: "T5.2" },
    { label: "Business Goals", href: "/goals", icon: Target, status: "planned", badge: "T5.2" },
    { label: "Unusual Expenses", href: "/unusual-spending", icon: AlertTriangle, status: "planned", badge: "T5.1" },
    { label: "AI Insights", href: "/insights", icon: Sparkles, status: "planned", badge: "T6.1" },
    { label: "Recommendations", href: "/recommendations", icon: Lightbulb, status: "planned", badge: "T6.1" },
    { label: "AI Assistant", href: "/assistant", icon: Bot, status: "planned", badge: "T6.3" },
  ],
};

export function getDefaultRouteForWorkspace(type?: WorkspaceType | null): string {
  if (!type || !(type in WORKSPACE_META)) return "/dashboard";
  return WORKSPACE_META[type].defaultRoute;
}
