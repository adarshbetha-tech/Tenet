"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { toast } from "sonner";
import {
  ArrowRight,
  Building2,
  CheckCircle2,
  FileSpreadsheet,
  Landmark,
  Loader2,
  Plus,
  RefreshCw,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { BrandLogo } from "@/components/ui/brand-logo";
import { ThemeToggle } from "@/components/ui/theme-toggle";
import { useAuth } from "@/components/providers/auth-provider";
import {
  ApiError,
  bankingApi,
  type AccountOwnershipType,
  type BankingInstitution,
} from "@/lib/api";
import {
  ACCOUNT_TYPE_OPTIONS,
  OWNERSHIP_OPTIONS,
  formatAccountTypeLabel,
  getOwnershipMeta,
} from "@/lib/account-types";
import { formatINR } from "@/lib/utils";

interface DraftAccount {
  localId: string;
  account_name: string;
  bank_name: string;
  account_number_mask: string;
  account_type: string;
  ownership_type: AccountOwnershipType;
  initial_balance_minor: number;
  integration_provider: string;
  external_account_ref?: string;
}

export default function OnboardingPage() {
  const router = useRouter();
  const { status, user, activeWorkspace, workspaces, refreshSession } = useAuth();

  const [institutions, setInstitutions] = React.useState<BankingInstitution[]>([]);
  const [selectedCode, setSelectedCode] = React.useState("HDFC");
  const [customBankName, setCustomBankName] = React.useState("");
  const [accountHint, setAccountHint] = React.useState("");
  const [accountLabel, setAccountLabel] = React.useState("");
  const [accountType, setAccountType] = React.useState("savings");
  const [ownershipType, setOwnershipType] = React.useState<AccountOwnershipType>("personal");
  const [openingBalanceInr, setOpeningBalanceInr] = React.useState("");
  const [stagedAccounts, setStagedAccounts] = React.useState<DraftAccount[]>([]);

  const [discovering, setDiscovering] = React.useState(false);
  const [connecting, setConnecting] = React.useState(false);

  const targetWorkspace =
    activeWorkspace ||
    workspaces.find((w) => w.workspace_type === "personal") ||
    workspaces[0] ||
    null;

  React.useEffect(() => {
    if (status === "unauthenticated") {
      router.replace("/login?next=/onboarding&reason=auth_required");
      return;
    }
    if (status === "authenticated") {
      void bankingApi
        .getInstitutions()
        .then((res) => {
          setInstitutions(res.institutions || []);
        })
        .catch(() => {
          setInstitutions([]);
        });
    }
  }, [status, router]);

  const selectedInstitution = React.useMemo(
    () => institutions.find((i) => i.code === selectedCode) || null,
    [institutions, selectedCode]
  );

  const resolvedBankName =
    selectedCode === "OTHER"
      ? customBankName.trim() || "Partner Bank"
      : selectedInstitution?.name || "HDFC Bank";

  const parseRupeesToPaise = (raw: string): number => {
    const val = Number.parseFloat(raw || "0");
    if (!Number.isFinite(val) || val < 0) return 0;
    return Math.round(val * 100);
  };

  const handleFetchFromIntegration = async () => {
    if (selectedCode === "OTHER") {
      toast.info("Enter your bank details below and click Add Account to Queue.");
      return;
    }
    const hintDigits = accountHint.replace(/\D/g, "");
    if (hintDigits.length < 4) {
      toast.error("Enter at least the last 4 digits of your account number to fetch metadata.");
      return;
    }
    setDiscovering(true);
    try {
      const res = await bankingApi.discover({
        institution_code: selectedCode,
        account_number_hint: hintDigits,
        account_type: accountType,
        opening_balance_minor: parseRupeesToPaise(openingBalanceInr),
      });
      const first = res.accounts[0];
      if (!first) {
        toast.error("No account metadata returned by adapter.");
        return;
      }
      setAccountLabel(first.account_name);
      setAccountType(first.suggested_account_type);
      setStagedAccounts((prev) => [
        ...prev,
        {
          localId: `${Date.now()}-${prev.length}`,
          account_name: accountLabel.trim() || first.account_name,
          bank_name: first.bank_name,
          account_number_mask: first.account_number_mask,
          account_type: first.suggested_account_type,
          ownership_type: ownershipType,
          initial_balance_minor: first.posted_balance_minor,
          integration_provider: first.integration_provider,
          external_account_ref: first.external_account_ref,
        },
      ]);
      setAccountHint("");
      setAccountLabel("");
      setOpeningBalanceInr("");
      toast.success(`Retrieved ${first.bank_name} (${first.account_number_mask}). Classify or add another account.`);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Banking integration adapter could not fetch account.");
    } finally {
      setDiscovering(false);
    }
  };

  const handleStageManualAccount = (e: React.FormEvent) => {
    e.preventDefault();
    const digits = accountHint.replace(/\D/g, "");
    const mask =
      digits.length >= 4
        ? `XX${digits.slice(-4)}`
        : accountHint.trim() || "XX0001";
    if (mask.length < 4) {
      toast.error("Provide at least 4 characters/digits for the masked account identifier.");
      return;
    }
    const label =
      accountLabel.trim() || `${resolvedBankName} ${formatAccountTypeLabel(accountType)}`;
    setStagedAccounts((prev) => [
      ...prev,
      {
        localId: `${Date.now()}-${prev.length}`,
        account_name: label,
        bank_name: resolvedBankName,
        account_number_mask: mask,
        account_type: accountType,
        ownership_type: ownershipType,
        initial_balance_minor: parseRupeesToPaise(openingBalanceInr),
        integration_provider:
          selectedInstitution?.integration_mode || "manual",
      },
    ]);
    setAccountHint("");
    setAccountLabel("");
    setOpeningBalanceInr("");
    toast.success(`Added ${label} to connection queue.`);
  };

  const updateStagedField = <K extends keyof DraftAccount>(
    localId: string,
    key: K,
    value: DraftAccount[K]
  ) => {
    setStagedAccounts((prev) =>
      prev.map((item) => (item.localId === localId ? { ...item, [key]: value } : item))
    );
  };

  const removeStaged = (localId: string) => {
    setStagedAccounts((prev) => prev.filter((item) => item.localId !== localId));
  };

  const handleCompleteAndConnect = async () => {
    if (!targetWorkspace) {
      toast.error("Workspace not initialized yet. Please refresh.");
      return;
    }
    if (stagedAccounts.length === 0) {
      toast.error("Add at least one bank account to continue, or skip to dashboard.");
      return;
    }
    setConnecting(true);
    try {
      await bankingApi.connectAccounts(targetWorkspace.id, {
        accounts: stagedAccounts.map((a) => ({
          account_name: a.account_name,
          bank_name: a.bank_name,
          account_number_mask: a.account_number_mask,
          account_type: a.account_type,
          ownership_type: a.ownership_type,
          initial_balance_minor: a.initial_balance_minor,
          integration_provider: a.integration_provider,
          external_account_ref: a.external_account_ref,
        })),
        mark_onboarding_complete: true,
      });
      await refreshSession();
      toast.success(`Connected ${stagedAccounts.length} bank account(s).`);
      router.replace("/dashboard");
      router.refresh();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to connect bank accounts.");
    } finally {
      setConnecting(false);
    }
  };

  return (
    <div className="min-h-screen bg-background text-foreground flex flex-col">
      <header className="border-b border-border/80 bg-card/40 backdrop-blur px-4 sm:px-8 py-4">
        <div className="max-w-5xl mx-auto flex items-center justify-between gap-4">
          <div className="flex items-center gap-2.5">
            <BrandLogo size="md" />
            <div>
              <span className="font-brand font-bold text-lg tracking-tight block leading-none">
                FinSight
              </span>
              <span className="text-[11px] text-muted-foreground">Bank Account Onboarding</span>
            </div>
          </div>
          <div className="flex items-center gap-3">
            {user && (
              <span className="hidden sm:inline text-xs text-muted-foreground">
                Welcome, <strong className="text-foreground">{user.full_name}</strong>
              </span>
            )}
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main className="max-w-5xl w-full mx-auto px-4 sm:px-8 py-8 space-y-6 flex-1">
        <div className="space-y-2">
          <Badge variant="outline" className="text-[11px] font-mono">
            STEP 1 OF 1 &bull; ACCOUNT LINKING & OWNERSHIP
          </Badge>
          <h1 className="text-2xl sm:text-3xl font-bold tracking-tight">
            Connect your bank accounts
          </h1>
          <p className="text-xs sm:text-sm text-muted-foreground max-w-2xl">
            Add one or more accounts, choose each account&apos;s exact banking type, and classify ownership individually as{" "}
            <strong className="text-foreground">Personal</strong>,{" "}
            <strong className="text-foreground">Family</strong>, or{" "}
            <strong className="text-foreground">Joint</strong>. FinSight never guesses account ownership from your phone number.
          </p>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Left: Connect Bank Account Form */}
          <Card className="lg:col-span-7 p-6 space-y-5">
            <div className="flex items-center justify-between gap-3">
              <div className="flex items-center gap-2.5">
                <div className="h-9 w-9 rounded-xl bg-primary/10 text-primary flex items-center justify-center">
                  <Landmark className="h-4 w-4" />
                </div>
                <div>
                  <h2 className="text-base font-semibold">Connect an Existing Bank Account</h2>
                  <p className="text-xs text-muted-foreground">
                    Supports Account Aggregator sandbox discovery, statement import, or manual balance setup.
                  </p>
                </div>
              </div>
            </div>

            <form onSubmit={handleStageManualAccount} className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="space-y-1.5 text-xs">
                  <label htmlFor="bank-select" className="font-semibold">
                    Bank / Institution
                  </label>
                  <select
                    id="bank-select"
                    value={selectedCode}
                    onChange={(e) => setSelectedCode(e.target.value)}
                    className="w-full h-9 rounded-lg border border-input bg-background px-3 text-xs outline-none focus:ring-2 focus:ring-ring"
                  >
                    {institutions.map((inst) => (
                      <option key={inst.code} value={inst.code}>
                        {inst.name} ({inst.supports_account_discovery ? "AA Discovery" : "Statement Ready"})
                      </option>
                    ))}
                    <option value="OTHER">Other Indian Bank</option>
                  </select>
                </div>

                {selectedCode === "OTHER" ? (
                  <div className="space-y-1.5 text-xs">
                    <label htmlFor="custom-bank" className="font-semibold">
                      Bank Name
                    </label>
                    <Input
                      id="custom-bank"
                      value={customBankName}
                      onChange={(e) => setCustomBankName(e.target.value)}
                      placeholder="Enter bank name"
                      required
                    />
                  </div>
                ) : (
                  <div className="space-y-1.5 text-xs">
                    <label htmlFor="acc-hint" className="font-semibold">
                      Last 4 Digits / Masked Number
                    </label>
                    <Input
                      id="acc-hint"
                      value={accountHint}
                      onChange={(e) => setAccountHint(e.target.value)}
                      placeholder="Enter bank account number or last 4 digits"
                      required
                    />
                  </div>
                )}
              </div>

              {selectedCode === "OTHER" && (
                <div className="space-y-1.5 text-xs">
                  <label htmlFor="acc-hint-other" className="font-semibold">
                    Last 4 Digits / Masked Number
                  </label>
                  <Input
                    id="acc-hint-other"
                    value={accountHint}
                    onChange={(e) => setAccountHint(e.target.value)}
                    placeholder="Enter bank account number"
                    required
                  />
                </div>
              )}

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="space-y-1.5 text-xs">
                  <label htmlFor="acc-label" className="font-semibold">
                    Account Label (Optional)
                  </label>
                  <Input
                    id="acc-label"
                    value={accountLabel}
                    onChange={(e) => setAccountLabel(e.target.value)}
                    placeholder="Enter bank account label"
                  />
                </div>
                <div className="space-y-1.5 text-xs">
                  <label htmlFor="acc-balance" className="font-semibold">
                    Current Balance (INR)
                  </label>
                  <Input
                    id="acc-balance"
                    type="number"
                    min="0"
                    step="0.01"
                    value={openingBalanceInr}
                    onChange={(e) => setOpeningBalanceInr(e.target.value)}
                    placeholder="Enter opening balance (INR)"
                  />
                </div>
              </div>

              {/* 6 Account Types */}
              <div className="space-y-2">
                <span className="text-xs font-semibold block">Account Type</span>
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                  {ACCOUNT_TYPE_OPTIONS.map((opt) => {
                    const active = accountType === opt.value;
                    return (
                      <button
                        key={opt.value}
                        type="button"
                        onClick={() => setAccountType(opt.value)}
                        className={`text-left rounded-xl border p-2.5 transition-all ${
                          active
                            ? "border-primary bg-primary/10 ring-1 ring-primary"
                            : "border-border hover:bg-secondary/50"
                        }`}
                      >
                        <div className="flex items-center justify-between gap-1">
                          <span className="text-xs font-semibold">{opt.label}</span>
                          {active && <CheckCircle2 className="h-3.5 w-3.5 text-primary shrink-0" />}
                        </div>
                        <p className="text-[10px] text-muted-foreground mt-0.5 leading-snug">
                          {opt.description}
                        </p>
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Per-Account Ownership Classification */}
              <div className="space-y-2">
                <span className="text-xs font-semibold block">
                  Ownership Classification (for this account)
                </span>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                  {OWNERSHIP_OPTIONS.map((opt) => {
                    const active = ownershipType === opt.value;
                    return (
                      <button
                        key={opt.value}
                        type="button"
                        onClick={() => setOwnershipType(opt.value)}
                        className={`text-left rounded-xl border p-3 transition-all ${
                          active
                            ? "border-primary bg-primary/10 ring-1 ring-primary"
                            : "border-border hover:bg-secondary/50"
                        }`}
                      >
                        <div className="flex items-center justify-between">
                          <span className="text-xs font-semibold">{opt.label}</span>
                          {active && <CheckCircle2 className="h-3.5 w-3.5 text-primary" />}
                        </div>
                        <p className="text-[10px] text-muted-foreground mt-1 leading-snug">
                          {opt.description}
                        </p>
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2 pt-1">
                {selectedInstitution?.supports_account_discovery && (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => void handleFetchFromIntegration()}
                    disabled={discovering}
                    className="gap-1.5"
                  >
                    {discovering ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <RefreshCw className="h-3.5 w-3.5" />
                    )}
                    Fetch via Bank Adapter &amp; Queue
                  </Button>
                )}
                <Button type="submit" variant="secondary" size="sm" className="gap-1.5">
                  <Plus className="h-3.5 w-3.5" /> Add Account to Queue
                </Button>
              </div>
            </form>
          </Card>

          {/* Right: Queued Accounts + Demo Exploration Option */}
          <div className="lg:col-span-5 space-y-5">
            <Card className="p-6 space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-base font-semibold">Accounts Ready to Link ({stagedAccounts.length})</h2>
                  <p className="text-xs text-muted-foreground">
                    Connect multiple accounts at once; reclassify any account anytime.
                  </p>
                </div>
                <Building2 className="h-4 w-4 text-muted-foreground" />
              </div>

              {stagedAccounts.length === 0 ? (
                <div className="rounded-xl border border-dashed border-border p-5 text-center text-xs text-muted-foreground">
                  No accounts queued yet. Add your first bank account on the left.
                </div>
              ) : (
                <div className="space-y-2.5 max-h-80 overflow-y-auto pr-1">
                  {stagedAccounts.map((acc) => {
                    const ownMeta = getOwnershipMeta(acc.ownership_type);
                    return (
                      <div
                        key={acc.localId}
                        className="rounded-xl border border-border bg-secondary/20 p-3 space-y-2"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="min-w-0">
                            <p className="text-xs font-semibold truncate">{acc.account_name}</p>
                            <p className="text-[11px] text-muted-foreground font-mono">
                              {acc.bank_name} &bull; {acc.account_number_mask} &bull;{" "}
                              {formatINR(acc.initial_balance_minor / 100)}
                            </p>
                          </div>
                          <button
                            type="button"
                            onClick={() => removeStaged(acc.localId)}
                            aria-label="Remove staged account"
                            className="text-muted-foreground hover:text-destructive p-1"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>

                        <div className="grid grid-cols-2 gap-2">
                          <select
                            aria-label={`Account type for ${acc.account_name}`}
                            value={acc.account_type}
                            onChange={(e) => updateStagedField(acc.localId, "account_type", e.target.value)}
                            className="h-8 rounded-lg border border-input bg-background px-2 text-[11px]"
                          >
                            {ACCOUNT_TYPE_OPTIONS.map((t) => (
                              <option key={t.value} value={t.value}>
                                {t.label}
                              </option>
                            ))}
                          </select>

                          <select
                            aria-label={`Ownership for ${acc.account_name}`}
                            value={acc.ownership_type}
                            onChange={(e) =>
                              updateStagedField(
                                acc.localId,
                                "ownership_type",
                                e.target.value as AccountOwnershipType
                              )
                            }
                            className="h-8 rounded-lg border border-input bg-background px-2 text-[11px]"
                          >
                            {OWNERSHIP_OPTIONS.map((o) => (
                              <option key={o.value} value={o.value}>
                                {o.label} Ownership
                              </option>
                            ))}
                          </select>
                        </div>

                        <div className="flex items-center gap-1.5">
                          <Badge variant="outline" className={`text-[10px] ${ownMeta.badgeClass}`}>
                            {ownMeta.label}
                          </Badge>
                          <Badge variant="secondary" className="text-[10px]">
                            {formatAccountTypeLabel(acc.account_type)}
                          </Badge>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}

              <Button
                type="button"
                className="w-full gap-1.5"
                disabled={stagedAccounts.length === 0 || connecting}
                onClick={() => void handleCompleteAndConnect()}
              >
                {connecting ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Connecting Accounts...
                  </>
                ) : (
                  <>
                    Connect {stagedAccounts.length || ""} Account{stagedAccounts.length === 1 ? "" : "s"} &amp; Open Dashboard
                    <ArrowRight className="h-4 w-4" />
                  </>
                )}
              </Button>
            </Card>

            {/* Statement Import & Quick Access Card */}
            <Card className="p-6 space-y-3 border-border/90 bg-card/80">
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2">
                  <FileSpreadsheet className="h-4 w-4 text-primary shrink-0" />
                  <h2 className="text-sm font-semibold">Already have bank statements?</h2>
                </div>
                <Badge variant="outline" className="text-[10px]">
                  CSV / XLSX
                </Badge>
              </div>
              <p className="text-xs text-muted-foreground leading-relaxed">
                Upload exported monthly statements anytime to categorize spending, detect recurring payments, and build cash-flow forecasts immediately.
              </p>
              <div className="flex flex-col sm:flex-row gap-2">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => router.push("/import")}
                  className="flex-1 gap-1.5"
                >
                  <FileSpreadsheet className="h-3.5 w-3.5 text-primary" />
                  Import Statements
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => router.push("/dashboard")}
                  className="gap-1.5"
                >
                  Skip for Now
                </Button>
              </div>
            </Card>

            <Card className="p-4 bg-secondary/30 flex items-center gap-2.5 text-[11px] text-muted-foreground">
              <ShieldCheck className="h-4 w-4 text-primary shrink-0" />
              <span>
                You can import CSV/XLSX statements, connect additional bank accounts, or reclassify ownership anytime from your dashboard.
              </span>
            </Card>
          </div>
        </div>
      </main>
    </div>
  );
}
