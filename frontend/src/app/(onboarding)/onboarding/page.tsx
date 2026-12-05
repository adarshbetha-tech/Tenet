"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { ArrowRight, LogOut } from "lucide-react";
import { toast } from "sonner";
import { BrandLogo } from "@/components/ui/brand-logo";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { ThemeToggle } from "@/components/ui/theme-toggle";
import { OnboardingStepper } from "@/components/onboarding/onboarding-stepper";
import {
  resolveBackendWorkspaceType,
  WorkspaceSelectionCards,
  type ParentalRoleChoice,
  type PrimaryWorkspaceTrack,
} from "@/components/onboarding/workspace-selection-cards";
import { WorkspaceProfileStep } from "@/components/onboarding/workspace-profile-step";
import { BankSelectionStep } from "@/components/onboarding/bank-selection-step";
import { BankLinkOrUploadStep } from "@/components/onboarding/bank-link-or-upload-step";
import { AnalyzeSummaryStep } from "@/components/onboarding/analyze-summary-step";
import { useAuth } from "@/components/providers/auth-provider";
import { authApi, type WorkspaceSummary, type WorkspaceType } from "@/lib/api";

function OnboardingWizardContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { status, user, workspaces, refreshSession, switchWorkspace, logout } = useAuth();

  const paramTrack = searchParams.get("track") as PrimaryWorkspaceTrack | null;
  const paramRole = searchParams.get("role") as ParentalRoleChoice | null;
  const paramMode = searchParams.get("mode");
  const paramWsId = searchParams.get("wsId");

  const [step, setStep] = React.useState<number>(2);
  const [selectedTrack, setSelectedTrack] = React.useState<PrimaryWorkspaceTrack>(
    paramTrack && ["personal", "parental", "business"].includes(paramTrack) ? paramTrack : "personal"
  );
  const [parentalRole, setParentalRole] = React.useState<ParentalRoleChoice>(
    paramRole === "minor" ? "minor" : "parent"
  );
  const [currentWorkspace, setCurrentWorkspace] = React.useState<WorkspaceSummary | null>(null);
  const [selectedBank, setSelectedBank] = React.useState<{
    bankName: string;
    accountType: string;
    ifscPrefix?: string;
  }>({ bankName: "HDFC Bank", accountType: "savings", ifscPrefix: "HDFC" });
  const [hydrated, setHydrated] = React.useState(false);

  React.useEffect(() => {
    if (status === "unauthenticated") {
      router.replace("/login?next=/onboarding&reason=auth_required");
    }
  }, [status, router]);

  React.useEffect(() => {
    if (status !== "authenticated" || hydrated) return;

    let active = true;
    authApi
      .getOnboarding()
      .then((res) => {
        if (!active) return;
        const meta = (res.onboarding_metadata || {}) as Record<string, unknown>;
        const targetWs =
          (paramWsId && res.workspaces.find((w) => w.id === paramWsId)) ||
          (typeof meta.active_onboarding_workspace_id === "string"
            ? res.workspaces.find((w) => w.id === meta.active_onboarding_workspace_id)
            : null) ||
          null;

        if (paramMode === "new") {
          setStep(2);
          setHydrated(true);
          return;
        }

        if (targetWs) {
          setCurrentWorkspace(targetWs);
          if (targetWs.workspace_type === "parent" || targetWs.workspace_type === "minor") {
            setSelectedTrack("parental");
            setParentalRole(targetWs.workspace_type);
          } else {
            setSelectedTrack(targetWs.workspace_type);
          }
        }

        if (typeof meta.selected_bank === "string" && typeof meta.selected_account_type === "string") {
          setSelectedBank({
            bankName: meta.selected_bank,
            accountType: meta.selected_account_type,
          });
        }

        const savedStep = Number(res.onboarding_step || 2);
        if (savedStep >= 2 && savedStep <= 6 && res.onboarding_status === "in_progress") {
          // If resuming past step 3 without a workspace, bring back cleanly to step 2/3
          if (savedStep >= 4 && !targetWs) {
            setStep(2);
          } else {
            setStep(savedStep);
          }
        } else if (res.workspaces.length === 0) {
          setStep(2);
        }
        setHydrated(true);
      })
      .catch(() => {
        if (active) setHydrated(true);
      });

    return () => {
      active = false;
    };
  }, [status, hydrated, paramMode, paramWsId]);

  const effectiveWorkspaceType: WorkspaceType =
    currentWorkspace?.workspace_type || resolveBackendWorkspaceType(selectedTrack, parentalRole);

  const persistStep = async (nextStep: number, extraMeta: Record<string, unknown> = {}) => {
    setStep(nextStep);
    try {
      await authApi.updateOnboarding({
        onboarding_status: nextStep >= 7 ? "completed" : "in_progress",
        onboarding_step: nextStep,
        onboarding_metadata: extraMeta,
      });
    } catch {
      // Do not block UI flow if transient patch fails
    }
  };

  if (status === "loading" || !hydrated) {
    return (
      <div className="min-h-screen bg-background p-6 max-w-4xl mx-auto space-y-6">
        <Skeleton className="h-10 w-64" />
        <Skeleton className="h-64 w-full rounded-2xl" />
      </div>
    );
  }

  if (status === "unauthenticated") return null;

  return (
    <div className="min-h-screen bg-background text-foreground flex flex-col justify-between">
      <header className="border-b border-border px-4 sm:px-6 py-4 bg-card/50 backdrop-blur">
        <div className="max-w-5xl mx-auto flex items-center justify-between gap-4">
          <Link href="/select-workspace" className="flex items-center gap-2.5">
            <BrandLogo size="md" />
            <span className="font-brand font-bold text-lg tracking-tight">FinSight</span>
          </Link>
          <div className="flex items-center gap-2">
            {workspaces.length > 0 && (
              <Link href="/select-workspace">
                <Button variant="ghost" size="sm">Workspace Hub</Button>
              </Link>
            )}
            <ThemeToggle />
            <Button variant="outline" size="sm" onClick={() => void logout()} className="gap-1.5">
              <LogOut className="h-3.5 w-3.5" /> Logout
            </Button>
          </div>
        </div>
      </header>

      <main className="max-w-5xl w-full mx-auto px-4 sm:px-6 py-8 space-y-6 flex-1">
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h1 className="text-2xl font-bold tracking-tight">FinSight Guided Workspace Setup</h1>
              <p className="text-xs text-muted-foreground">
                Your progress is saved automatically—you can resume anytime without duplicating accounts.
              </p>
            </div>
            <span className="text-xs font-mono text-muted-foreground">Step {step} of 7</span>
          </div>
          <OnboardingStepper
            currentStep={step}
            onStepClick={(s) => {
              if (s >= 2 && s < step) setStep(s);
            }}
          />
        </div>

        {step === 2 && (
          <Card className="p-6 space-y-6">
            <div>
              <h2 className="text-lg font-bold tracking-tight">Choose Your Financial Workspace</h2>
              <p className="text-xs text-muted-foreground mt-0.5">
                Select Personal, Parental, or Business Finance. Each workspace isolates its own accounts, analytics, and AI tools.
              </p>
            </div>

            <WorkspaceSelectionCards
              selectedTrack={selectedTrack}
              parentalRole={parentalRole}
              onSelectTrack={setSelectedTrack}
              onSelectParentalRole={setParentalRole}
            />

            <div className="flex justify-end">
              <Button
                type="button"
                onClick={() =>
                  void persistStep(3, {
                    selected_track: selectedTrack,
                    selected_workspace_type: resolveBackendWorkspaceType(selectedTrack, parentalRole),
                  })
                }
                className="gap-1.5 rounded-xl"
              >
                Continue to Profile Setup
                <ArrowRight className="h-4 w-4" />
              </Button>
            </div>
          </Card>
        )}

        {step === 3 && (
          <WorkspaceProfileStep
            workspaceType={effectiveWorkspaceType}
            user={user}
            existingWorkspace={currentWorkspace}
            onBack={() => void persistStep(2)}
            onSaved={async (ws) => {
              setCurrentWorkspace(ws);
              await refreshSession();
              await switchWorkspace(ws.id, false);
              await persistStep(4, { active_onboarding_workspace_id: ws.id });
            }}
          />
        )}

        {step === 4 && (
          <BankSelectionStep
            workspaceType={effectiveWorkspaceType}
            initialBank={selectedBank.bankName}
            initialAccountType={selectedBank.accountType}
            onBack={() => void persistStep(3)}
            onContinue={(sel) => {
              setSelectedBank(sel);
              void persistStep(5, {
                selected_bank: sel.bankName,
                selected_account_type: sel.accountType,
              });
            }}
          />
        )}

        {step === 5 && currentWorkspace && (
          <BankLinkOrUploadStep
            workspace={currentWorkspace}
            bankName={selectedBank.bankName}
            accountType={selectedBank.accountType}
            ifscPrefix={selectedBank.ifscPrefix}
            defaultHolderName={
              user?.full_name && user.full_name !== "FinSight Member" && user.full_name !== "TENET Member"
                ? user.full_name
                : ""
            }
            onBack={() => void persistStep(4)}
            onCompleted={() => void persistStep(6)}
          />
        )}

        {step === 6 && currentWorkspace && (
          <AnalyzeSummaryStep
            workspace={currentWorkspace}
            onBack={() => void persistStep(5)}
            onFinish={async () => {
              await authApi.updateOnboarding({
                onboarding_status: "completed",
                onboarding_step: 7,
              });
              await refreshSession();
              toast.success(`Welcome to ${currentWorkspace.name}!`);
              await switchWorkspace(currentWorkspace.id, true);
            }}
          />
        )}
      </main>
    </div>
  );
}

export default function OnboardingPage() {
  return (
    <React.Suspense
      fallback={
        <div className="min-h-screen bg-background flex items-center justify-center text-sm text-muted-foreground">
          Loading onboarding wizard...
        </div>
      }
    >
      <OnboardingWizardContent />
    </React.Suspense>
  );
}
