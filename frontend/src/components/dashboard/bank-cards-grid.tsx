"use client";

import * as React from "react";
import Link from "next/link";
import { Check, Copy, Download, Plus } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import type { WorkspaceAccount } from "@/lib/api";
import { cn } from "@/lib/utils";
import { formatAccountTypeLabel, getOwnershipMeta } from "@/lib/account-types";
import { formatInrCompactFromMinor, getBankAccent } from "./formatters";

export function BankCardsGrid({
  accounts,
  holderName,
  workspaceId,
}: {
  accounts: WorkspaceAccount[];
  holderName: string;
  workspaceId?: string | null;
}) {
  const [copiedKey, setCopiedKey] = React.useState<string | null>(null);
  const [downloadingId, setDownloadingId] = React.useState<string | null>(null);

  const handleCopy = async (key: string, label: string, value: string) => {
    try {
      await navigator.clipboard.writeText(value);
      setCopiedKey(key);
      toast.success(`${label} copied`);
      window.setTimeout(() => setCopiedKey(null), 1600);
    } catch {
      toast.error("Clipboard copy unavailable");
    }
  };

  const handleDownloadStatement = async (acc: WorkspaceAccount) => {
    setDownloadingId(acc.id);
    try {
      const headers = new Headers();
      if (workspaceId) {
        headers.set("X-Workspace-Id", workspaceId);
      }
      const res = await fetch(
        `/api/proxy/transactions/export?account_id=${encodeURIComponent(acc.id)}`,
        {
          method: "GET",
          headers,
          credentials: "same-origin",
          cache: "no-store",
        }
      );
      if (!res.ok) {
        throw new Error("Export failed");
      }
      const csvText = await res.text();
      const blob = new Blob([csvText], { type: "text/csv;charset=utf-8;" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      const safeName = (acc.bank_name || "account").toLowerCase().replace(/[^a-z0-9]+/g, "_");
      a.href = url;
      a.download = `finsight_${safeName}_statement.csv`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      toast.success(`Downloaded CSV statement for ${acc.bank_name || acc.account_name}`);
    } catch {
      toast.error("Could not download statement CSV");
    } finally {
      setDownloadingId(null);
    }
  };

  if (accounts.length === 0) {
    return (
      <div className="rounded-2xl border border-dashed border-border bg-card/60 p-6 flex flex-col sm:flex-row items-center justify-between gap-4">
        <div className="space-y-1 text-center sm:text-left">
          <h3 className="text-sm font-semibold">No Bank Accounts Added</h3>
          <p className="text-xs text-muted-foreground">
            Link a bank account to track balances, classify ownership, and export statements.
          </p>
        </div>
        <Link href="/accounts">
          <Button size="sm" className="gap-1.5">
            <Plus className="h-3.5 w-3.5" /> Add Account
          </Button>
        </Link>
      </div>
    );
  }

  return (
    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
      {accounts.map((acc) => {
        const accent = getBankAccent(acc.bank_name || acc.account_name);
        const ownMeta = getOwnershipMeta(acc.ownership_type);
        const rows = [
          {
            label: "ACCOUNT NUMBER",
            value: acc.account_number_mask || "XX1001",
            copyable: true,
          },
          {
            label: "ACCOUNT TYPE",
            value: formatAccountTypeLabel(acc.account_type).toUpperCase(),
            copyable: false,
          },
          {
            label: "OWNERSHIP",
            value: ownMeta.label.toUpperCase(),
            copyable: false,
          },
          {
            label: "POSTED BALANCE",
            value: formatInrCompactFromMinor(acc.posted_balance_minor || 0),
            copyable: false,
          },
          {
            label: "HOLDER'S NAME",
            value: (holderName || "ACCOUNT HOLDER").toUpperCase(),
            copyable: true,
          },
        ];

        return (
          <article
            key={acc.id}
            className="rounded-2xl border border-border/90 bg-card p-5 shadow-fintech-card flex flex-col justify-between space-y-5"
          >
            <div className="space-y-4">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2.5 min-w-0">
                  <span
                    className={cn(
                      "h-6 w-6 rounded-full border text-[10px] font-bold flex items-center justify-center shrink-0",
                      accent.bgClass,
                      accent.textClass
                    )}
                  >
                    {accent.short}
                  </span>
                  <h3 className="text-[11px] font-bold tracking-[0.1em] uppercase text-muted-foreground truncate">
                    {acc.bank_name || acc.account_name}
                  </h3>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  <span className={cn("text-[10px] font-mono px-2 py-0.5 rounded-full border", ownMeta.badgeClass)}>
                    {ownMeta.label}
                  </span>
                </div>
              </div>

              <p className="text-2xl sm:text-3xl font-extrabold font-mono tabular-nums tracking-tight text-foreground">
                {formatInrCompactFromMinor(acc.available_balance_minor || 0)}
              </p>

              <div className="space-y-2 pt-1">
                {rows.map((row) => {
                  const key = `${acc.id}-${row.label}`;
                  const isCopied = copiedKey === key;
                  return (
                    <div
                      key={row.label}
                      className="flex items-center justify-between gap-3 text-[11px]"
                    >
                      <span className="text-muted-foreground tracking-wider font-medium shrink-0">
                        {row.label}
                      </span>
                      <div className="flex items-center gap-1.5 min-w-0">
                        <span className="font-mono font-medium text-foreground truncate">
                          {row.value}
                        </span>
                        {row.copyable && (
                          <button
                            type="button"
                            onClick={() => void handleCopy(key, row.label, row.value)}
                            aria-label={`Copy ${row.label}`}
                            className="text-muted-foreground hover:text-primary transition-colors shrink-0"
                          >
                            {isCopied ? (
                              <Check className="h-3 w-3 text-primary" />
                            ) : (
                              <Copy className="h-3 w-3" />
                            )}
                          </button>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            <button
              type="button"
              onClick={() => void handleDownloadStatement(acc)}
              disabled={downloadingId === acc.id}
              className="w-full h-10 rounded-xl bg-[var(--bento-pill-active)] text-[var(--bento-pill-active-fg)] hover:opacity-90 transition-opacity text-xs font-semibold flex items-center justify-center gap-2 disabled:opacity-60"
            >
              <Download className="h-3.5 w-3.5" />
              {downloadingId === acc.id ? "Preparing CSV..." : "Download statement"}
            </button>
          </article>
        );
      })}
    </div>
  );
}
