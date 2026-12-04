"use client";

import * as React from "react";
import Link from "next/link";
import {
  Calendar as CalendarIcon,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  CreditCard,
  Film,
  Home,
  Music,
  Plus,
  RefreshCw,
  Repeat,
  Wifi,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { formatInrFromRupees } from "./formatters";

export interface RecurringItem {
  payee_merchant: string;
  recurring_type: string;
  frequency: string;
  amount: number;
  last_seen_date: string;
  next_due_date: string;
  days_until_due: number;
  confidence?: number;
  confidence_label?: string;
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const WEEKDAYS = ["Su", "Mo", "Tu", "We", "Th", "Fr", "Sa"];

function getRecurringIcon(item: RecurringItem) {
  const type = (item.recurring_type || "").toLowerCase();
  const name = (item.payee_merchant || "").toLowerCase();
  if (type === "rent" || name.includes("landlord") || name.includes("rent")) return Home;
  if (type === "emi" || name.includes("loan") || name.includes("emi")) return CreditCard;
  if (name.includes("netflix") || name.includes("youtube") || name.includes("prime")) return Film;
  if (name.includes("spotify") || name.includes("music")) return Music;
  if (type === "utility" || name.includes("jio") || name.includes("airtel") || name.includes("fiber")) return Wifi;
  return Repeat;
}

function getDayFromDateStr(dateStr: string): number | null {
  const parts = dateStr.split("-");
  if (parts.length !== 3) return null;
  const d = Number(parts[2]);
  return Number.isFinite(d) ? d : null;
}

export function RecurringPaymentsWidget({
  items,
  loading,
}: {
  items: RecurringItem[];
  loading?: boolean;
}) {
  const now = React.useMemo(() => new Date(), []);
  const [selectedMonth, setSelectedMonth] = React.useState(now.getMonth());
  const [selectedYear, setSelectedYear] = React.useState(now.getFullYear());
  const [selectedDay, setSelectedDay] = React.useState<number | null>(now.getDate());
  const [paidOpen, setPaidOpen] = React.useState(false);
  const [upcomingOpen, setUpcomingOpen] = React.useState(true);

  const yearOptions = React.useMemo(
    () => [now.getFullYear() - 1, now.getFullYear(), now.getFullYear() + 1],
    [now]
  );

  // Calendar grid generation for selectedMonth / selectedYear
  const calendarCells = React.useMemo(() => {
    const firstDay = new Date(selectedYear, selectedMonth, 1).getDay();
    const daysInMonth = new Date(selectedYear, selectedMonth + 1, 0).getDate();
    const prevMonthDays = new Date(selectedYear, selectedMonth, 0).getDate();

    const cells: Array<{ day: number; inMonth: boolean }> = [];
    for (let i = firstDay - 1; i >= 0; i--) {
      cells.push({ day: prevMonthDays - i, inMonth: false });
    }
    for (let d = 1; d <= daysInMonth; d++) {
      cells.push({ day: d, inMonth: true });
    }
    while (cells.length % 7 !== 0) {
      cells.push({ day: cells.length - (firstDay + daysInMonth) + 1, inMonth: false });
    }
    return cells;
  }, [selectedMonth, selectedYear]);

  // Map recurring items onto day-of-month badges
  const itemsByDay = React.useMemo(() => {
    const map = new Map<number, RecurringItem[]>();
    for (const item of items) {
      const dueDay = getDayFromDateStr(item.next_due_date) ?? getDayFromDateStr(item.last_seen_date);
      if (dueDay) {
        const list = map.get(dueDay) || [];
        list.push(item);
        map.set(dueDay, list);
      }
    }
    return map;
  }, [items]);

  const paidItems = React.useMemo(
    () => items.filter((item) => item.days_until_due > 20 || item.days_until_due < 0),
    [items]
  );
  const upcomingItems = React.useMemo(
    () =>
      [...items].sort((a, b) => a.days_until_due - b.days_until_due),
    [items]
  );

  const paidTotal = paidItems.reduce((sum, i) => sum + Math.abs(i.amount || 0), 0);
  const upcomingTotal = upcomingItems.reduce((sum, i) => sum + Math.abs(i.amount || 0), 0);

  const stepMonth = (delta: number) => {
    const dt = new Date(selectedYear, selectedMonth + delta, 1);
    setSelectedMonth(dt.getMonth());
    setSelectedYear(dt.getFullYear());
  };

  const resetToToday = () => {
    setSelectedMonth(now.getMonth());
    setSelectedYear(now.getFullYear());
    setSelectedDay(now.getDate());
  };

  const isCurrentMonthYear =
    selectedMonth === now.getMonth() && selectedYear === now.getFullYear();

  return (
    <section
      aria-label="Recurring Payments"
      className="rounded-2xl border border-primary/20 overflow-hidden shadow-fintech-card flex flex-col bg-card"
    >
      {/* Top Smoked Jade-Teal Calendar Panel */}
      <div
        className="p-4 sm:p-5 space-y-4"
        style={{
          background:
            "linear-gradient(165deg, var(--bento-recurring-from) 0%, var(--bento-recurring-to) 100%)",
          color: "var(--bento-recurring-fg)",
        }}
      >
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <RefreshCw className="h-3.5 w-3.5 opacity-80" />
            <h2 className="text-[11px] font-bold tracking-[0.12em] uppercase">
              Recurring Payments
            </h2>
          </div>
          <Link
            href="/subscriptions"
            aria-label="Manage recurring subscriptions"
            title="Manage subscriptions & recurring detection"
            className="h-7 w-7 rounded-lg bg-white/10 hover:bg-white/20 flex items-center justify-center transition-colors"
          >
            <Plus className="h-3.5 w-3.5" />
          </Link>
        </div>

        {/* Month / Year & Step Controls */}
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            <select
              aria-label="Select month"
              value={selectedMonth}
              onChange={(e) => setSelectedMonth(Number(e.target.value))}
              className="h-7 rounded-md bg-white/10 border border-white/15 px-2 text-xs font-medium outline-none cursor-pointer"
            >
              {MONTHS.map((m, idx) => (
                <option key={m} value={idx} className="bg-slate-900 text-white">
                  {m}
                </option>
              ))}
            </select>
            <select
              aria-label="Select year"
              value={selectedYear}
              onChange={(e) => setSelectedYear(Number(e.target.value))}
              className="h-7 rounded-md bg-white/10 border border-white/15 px-2 text-xs font-medium outline-none cursor-pointer"
            >
              {yearOptions.map((yr) => (
                <option key={yr} value={yr} className="bg-slate-900 text-white">
                  {String(yr).slice(-2)}
                </option>
              ))}
            </select>
          </div>

          <div className="flex items-center rounded-md border border-white/15 bg-white/10 overflow-hidden">
            <button
              type="button"
              onClick={() => stepMonth(-1)}
              aria-label="Previous month"
              className="h-7 w-7 flex items-center justify-center hover:bg-white/15 transition-colors"
            >
              <ChevronLeft className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={resetToToday}
              aria-label="Jump to today"
              title="Jump to current month"
              className="h-7 w-7 flex items-center justify-center border-x border-white/15 hover:bg-white/15 transition-colors"
            >
              <CalendarIcon className="h-3 w-3" />
            </button>
            <button
              type="button"
              onClick={() => stepMonth(1)}
              aria-label="Next month"
              className="h-7 w-7 flex items-center justify-center hover:bg-white/15 transition-colors"
            >
              <ChevronRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>

        {/* 7-Column Calendar Grid */}
        <div className="space-y-1.5">
          <div className="grid grid-cols-7 text-center text-[10px] font-medium opacity-75">
            {WEEKDAYS.map((day) => (
              <span key={day} className="py-1">
                {day}
              </span>
            ))}
          </div>
          <div className="grid grid-cols-7 gap-y-1 text-center text-xs">
            {calendarCells.map((cell, idx) => {
              const dueItems = cell.inMonth ? itemsByDay.get(cell.day) || [] : [];
              const firstItem = dueItems[0];
              const ItemIcon = firstItem ? getRecurringIcon(firstItem) : null;
              const isToday = isCurrentMonthYear && cell.inMonth && cell.day === now.getDate();
              const isSelected = cell.inMonth && selectedDay === cell.day;

              return (
                <button
                  key={`${cell.day}-${idx}`}
                  type="button"
                  disabled={!cell.inMonth}
                  onClick={() => setSelectedDay(cell.day)}
                  title={
                    dueItems.length > 0
                      ? dueItems.map((i) => `${i.payee_merchant}: ${formatInrFromRupees(i.amount)}`).join(", ")
                      : undefined
                  }
                  className={cn(
                    "h-8 w-8 mx-auto rounded-full flex items-center justify-center relative transition-all text-[11px] tabular-nums",
                    !cell.inMonth && "opacity-25 cursor-default",
                    cell.inMonth && "hover:bg-white/15",
                    isToday && !firstItem && "bg-white text-slate-950 font-bold shadow-sm",
                    isSelected && !isToday && "ring-1 ring-white/50 bg-white/10"
                  )}
                >
                  {firstItem && ItemIcon ? (
                    <span className="h-7 w-7 rounded-full bg-white text-slate-900 flex items-center justify-center shadow-sm relative">
                      <ItemIcon className="h-3.5 w-3.5" />
                      <span className="absolute -top-1 -right-1 h-3.5 min-w-[14px] px-0.5 rounded-full bg-emerald-400 text-slate-950 text-[8px] font-bold flex items-center justify-center">
                        {cell.day}
                      </span>
                    </span>
                  ) : (
                    <span>{cell.day}</span>
                  )}
                </button>
              );
            })}
          </div>
        </div>
      </div>

      {/* Bottom Paid / Upcoming Sections */}
      <div className="p-4 space-y-3 bg-card flex-1">
        {/* Paid Summary Accordion */}
        <div>
          <button
            type="button"
            onClick={() => setPaidOpen((p) => !p)}
            className="w-full flex items-center justify-between py-1.5 text-xs font-medium text-muted-foreground hover:text-foreground transition-colors"
          >
            <span className="inline-flex items-center gap-1.5">
              <ChevronRight
                className={cn("h-3.5 w-3.5 transition-transform", paidOpen && "rotate-90")}
              />
              Paid
            </span>
            <span className="font-mono font-semibold text-foreground tabular-nums">
              {formatInrFromRupees(paidTotal)}
            </span>
          </button>

          {paidOpen && (
            <div className="mt-2 space-y-2">
              {paidItems.length === 0 ? (
                <p className="text-[11px] text-muted-foreground px-2">
                  No settled recurring bills in this window.
                </p>
              ) : (
                paidItems.map((item) => (
                  <div
                    key={`paid-${item.payee_merchant}`}
                    className="flex items-center justify-between px-3 py-2 rounded-xl bg-secondary/50 border border-border/70 text-xs"
                  >
                    <span className="truncate font-medium">{item.payee_merchant}</span>
                    <span className="font-mono tabular-nums text-muted-foreground">
                      {formatInrFromRupees(Math.abs(item.amount))}
                    </span>
                  </div>
                ))
              )}
            </div>
          )}
        </div>

        <div className="border-t border-border/70 pt-2">
          <button
            type="button"
            onClick={() => setUpcomingOpen((p) => !p)}
            className="w-full flex items-center justify-between py-1 text-xs font-semibold text-foreground"
          >
            <span className="inline-flex items-center gap-1.5">
              <ChevronDown
                className={cn("h-3.5 w-3.5 transition-transform", !upcomingOpen && "-rotate-90")}
              />
              Upcoming
            </span>
            <span className="font-mono font-semibold tabular-nums">
              {formatInrFromRupees(upcomingTotal)}
            </span>
          </button>

          {upcomingOpen && (
            <div className="mt-2.5 space-y-2.5">
              {loading ? (
                <div className="space-y-2">
                  <div className="h-20 rounded-xl bg-secondary/50 animate-pulse" />
                  <div className="h-20 rounded-xl bg-secondary/50 animate-pulse" />
                </div>
              ) : upcomingItems.length === 0 ? (
                <div className="p-3 rounded-xl border border-dashed border-border text-[11px] text-muted-foreground">
                  No recurring obligations detected yet.
                </div>
              ) : (
                upcomingItems.slice(0, 4).map((item) => {
                  const Icon = getRecurringIcon(item);
                  const dueDate = new Date(item.next_due_date);
                  const dayNum = Number.isNaN(dueDate.getTime()) ? "--" : dueDate.getDate();
                  const monthShort = Number.isNaN(dueDate.getTime())
                    ? ""
                    : MONTHS[dueDate.getMonth()]?.toUpperCase();
                  const isDaySelected = selectedDay !== null && dayNum === selectedDay;

                  return (
                    <div
                      key={item.payee_merchant}
                      className={cn(
                        "p-3 rounded-xl border transition-colors space-y-2.5",
                        isDaySelected
                          ? "bg-primary/10 border-primary/40"
                          : "bg-secondary/40 border-border/70 hover:border-primary/30"
                      )}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="flex items-center gap-2.5 min-w-0">
                          <span className="h-8 w-8 rounded-lg bg-background/80 border border-border flex items-center justify-center shrink-0 text-primary">
                            <Icon className="h-4 w-4" />
                          </span>
                          <span className="text-xs font-semibold truncate">{item.payee_merchant}</span>
                        </div>
                        <div className="px-2 py-1 rounded-lg bg-background/70 border border-border/80 text-center shrink-0 leading-none">
                          <span className="block text-xs font-bold tabular-nums">{dayNum}</span>
                          <span className="block text-[9px] font-mono text-muted-foreground mt-0.5">
                            {monthShort}
                          </span>
                        </div>
                      </div>

                      <div className="flex items-center justify-between gap-2 text-[11px]">
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-background/80 border border-border/80 text-foreground font-medium">
                          <CalendarIcon className="h-3 w-3 text-primary" />
                          Due in {Math.max(0, item.days_until_due)}d
                        </span>
                        <span className="font-mono text-muted-foreground tabular-nums">
                          <strong className="text-foreground">
                            {formatInrFromRupees(Math.abs(item.amount))}
                          </strong>{" "}
                          &bull; {item.frequency || "monthly"}
                        </span>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
