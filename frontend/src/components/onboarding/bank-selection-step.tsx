"use client";

import * as React from "react";
import { ArrowLeft, ArrowRight, CheckCircle2, Landmark, Search } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { workspaceApi, type WorkspaceType } from "@/lib/api";
import { cn } from "@/lib/utils";

const FALLBACK_BANKS = [
  { id: "sbi", name: "State Bank of India", short_name: "SBI", ifsc_prefix: "SBIN", aa_fip_id: "SBI-FIP" },
  { id: "hdfc", name: "HDFC Bank", short_name: "HDFC", ifsc_prefix: "HDFC", aa_fip_id: "HDFC-FIP" },
  { id: "icici", name: "ICICI Bank", short_name: "ICICI", ifsc_prefix: "ICIC", aa_fip_id: "ICICI-FIP" },
  { id: "axis", name: "Axis Bank", short_name: "Axis", ifsc_prefix: "UTIB", aa_fip_id: "AXIS-FIP" },
  { id: "kotak", name: "Kotak Mahindra Bank", short_name: "Kotak", ifsc_prefix: "KKBK", aa_fip_id: "KOTAK-FIP" },
  { id: "indian_bank", name: "Indian Bank", short_name: "Indian Bank", ifsc_prefix: "IDIB", aa_fip_id: "IDIB-FIP" },
  { id: "canara", name: "Canara Bank", short_name: "Canara", ifsc_prefix: "CNRB", aa_fip_id: "CANARA-FIP" },
  { id: "pnb", name: "Punjab National Bank", short_name: "PNB", ifsc_prefix: "PUNB", aa_fip_id: "PNB-FIP" },
  { id: "other", name: "Other Bank", short_name: "Other", ifsc_prefix: "", aa_fip_id: "OTHER-FIP" },
];

const FALLBACK_TYPES: Record<string, Array<{ value: string; label: string; backend_enum: string }>> = {
  personal: [
    { value: "savings", label: "Savings Account", backend_enum: "savings" },
    { value: "salary", label: "Salary Account", backend_enum: "salary" },
    { value: "current", label: "Current Account", backend_enum: "current" },
    { value: "other", label: "Other Supported Account", backend_enum: "other" },
  ],
  parent: [
    { value: "savings", label: "Savings Account", backend_enum: "savings" },
    { value: "minor_savings", label: "Minor Savings Account", backend_enum: "minor_savings" },
    { value: "authorized_linked", label: "Authorized Linked Account", backend_enum: "authorized_linked" },
  ],
  minor: [
    { value: "minor_savings", label: "Minor Savings Account", backend_enum: "minor_savings" },
    { value: "savings", label: "Savings Account", backend_enum: "savings" },
    { value: "authorized_linked", label: "Authorized Linked Account", backend_enum: "authorized_linked" },
  ],
  business: [
    { value: "current", label: "Current Account", backend_enum: "current" },
    { value: "business_savings", label: "Business Savings Account", backend_enum: "business_savings" },
    { value: "other", label: "Other Supported Business Account", backend_enum: "other" },
  ],
};

export function BankSelectionStep({
  workspaceType,
  initialBank,
  initialAccountType,
  onBack,
  onContinue,
}: {
  workspaceType: WorkspaceType;
  initialBank?: string;
  initialAccountType?: string;
  onBack: () => void;
  onContinue: (selected: { bankName: string; accountType: string; ifscPrefix: string }) => void;
}) {
  const [banks, setBanks] = React.useState(FALLBACK_BANKS);
  const [typesMap, setTypesMap] = React.useState(FALLBACK_TYPES);
  const [query, setQuery] = React.useState("");
  const [selectedBankId, setSelectedBankId] = React.useState("hdfc");
  const [customBankName, setCustomBankName] = React.useState("");
  const accountOptions = typesMap[workspaceType] || FALLBACK_TYPES.personal;
  const [accountType, setAccountType] = React.useState(
    initialAccountType || accountOptions[0]?.value || "savings"
  );

  React.useEffect(() => {
    let active = true;
    workspaceApi
      .getBanksCatalog()
      .then((res) => {
        if (!active) return;
        if (res.banks?.length) setBanks(res.banks);
        if (res.account_types_by_workspace) setTypesMap(res.account_types_by_workspace);
      })
      .catch(() => {
        // Fallback catalog already hydrated cleanly
      });
    return () => {
      active = false;
    };
  }, []);

  React.useEffect(() => {
    if (initialBank) {
      const matched = banks.find(
        (b) => b.name.toLowerCase() === initialBank.toLowerCase() || b.id === initialBank.toLowerCase()
      );
      if (matched) {
        setSelectedBankId(matched.id);
      } else {
        setSelectedBankId("other");
        setCustomBankName(initialBank);
      }
    }
  }, [initialBank, banks]);

  const filteredBanks = banks.filter((b) => {
    const q = query.trim().toLowerCase();
    if (!q) return true;
    return (
      b.name.toLowerCase().includes(q) ||
      b.short_name.toLowerCase().includes(q) ||
      b.ifsc_prefix.toLowerCase().includes(q)
    );
  });

  const chosenBank = banks.find((b) => b.id === selectedBankId) || banks[0];
  const resolvedBankName =
    selectedBankId === "other" ? customBankName.trim() || "Other Indian Bank" : chosenBank.name;

  return (
    <Card className="p-6 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-lg font-bold tracking-tight">Select Your Bank &amp; Account Type</h2>
          <p className="text-xs text-muted-foreground">
            Choose your bank institution and workspace-compatible account category. You can link multiple accounts later.
          </p>
        </div>
        <Badge variant="outline">{workspaceType.toUpperCase()} ACCOUNT</Badge>
      </div>

      <div className="relative">
        <Search className="absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
        <Input
          aria-label="Search banks"
          placeholder="Search bank name (e.g. SBI, HDFC, ICICI, Axis, Kotak, Canara, PNB)..."
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          className="pl-9 h-10 rounded-xl text-xs"
        />
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
        {filteredBanks.map((bank) => {
          const active = selectedBankId === bank.id;
          return (
            <button
              key={bank.id}
              type="button"
              onClick={() => setSelectedBankId(bank.id)}
              className={cn(
                "text-left rounded-xl border p-3 transition-all flex items-center justify-between gap-2",
                active
                  ? "border-primary bg-primary/5 ring-2 ring-primary/30"
                  : "border-border hover:border-primary/40 hover:bg-secondary/30"
              )}
            >
              <div className="flex items-center gap-2.5 min-w-0">
                <div className="h-8 w-8 rounded-lg bg-secondary flex items-center justify-center shrink-0">
                  <Landmark className="h-4 w-4 text-primary" />
                </div>
                <div className="min-w-0">
                  <p className="text-xs font-semibold truncate">{bank.name}</p>
                  <p className="text-[10px] text-muted-foreground font-mono">
                    {bank.ifsc_prefix ? `IFSC: ${bank.ifsc_prefix}*` : "Custom Bank"}
                  </p>
                </div>
              </div>
              {active && <CheckCircle2 className="h-4 w-4 text-primary shrink-0" />}
            </button>
          );
        })}
      </div>

      {selectedBankId === "other" && (
        <div className="space-y-1.5">
          <label htmlFor="custom-bank-name" className="text-xs font-semibold">
            Enter Bank Name
          </label>
          <Input
            id="custom-bank-name"
            value={customBankName}
            onChange={(e) => setCustomBankName(e.target.value)}
            placeholder="e.g. Federal Bank, Yes Bank, Union Bank of India"
            className="h-10 rounded-xl text-xs"
          />
        </div>
      )}

      <div className="space-y-2">
        <label className="text-xs font-semibold">Select Account Type</label>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5">
          {accountOptions.map((opt) => {
            const active = accountType === opt.value;
            return (
              <button
                key={opt.value}
                type="button"
                onClick={() => setAccountType(opt.value)}
                className={cn(
                  "rounded-xl border px-3.5 py-3 text-left text-xs transition-all",
                  active
                    ? "border-primary bg-primary/10 font-semibold ring-1 ring-primary"
                    : "border-border hover:bg-secondary/40"
                )}
              >
                <div className="flex items-center justify-between gap-2">
                  <span>{opt.label}</span>
                  {active && <CheckCircle2 className="h-3.5 w-3.5 text-primary shrink-0" />}
                </div>
              </button>
            );
          })}
        </div>
      </div>

      <div className="flex items-center justify-between pt-2">
        <Button type="button" variant="outline" onClick={onBack} className="gap-1.5 rounded-xl">
          <ArrowLeft className="h-4 w-4" /> Back
        </Button>
        <Button
          type="button"
          onClick={() =>
            onContinue({
              bankName: resolvedBankName,
              accountType,
              ifscPrefix: chosenBank.ifsc_prefix,
            })
          }
          className="gap-1.5 rounded-xl"
        >
          Continue to Account Connection
          <ArrowRight className="h-4 w-4" />
        </Button>
      </div>
    </Card>
  );
}
