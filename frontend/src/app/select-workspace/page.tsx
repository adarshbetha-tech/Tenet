"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  ArrowRight,
  Building2,
  Coins,
  Loader2,
  LogOut,
  Plus,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Users,
  Wallet,
} from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { ThemeToggle } from "@/components/ui/theme-toggle";
import { BrandLogo } from "@/components/ui/brand-logo";
import {
  WorkspaceSelectionCards,
  resolveBackendWorkspaceType,
  type ParentalRoleChoice,
  type PrimaryWorkspaceTrack,
} from "@/components/onboarding/workspace-selection-cards";
import { useAuth } from "@/components/providers/auth-provider";
import { ApiError, workspaceApi, type WorkspaceSummary } from "@/lib/api";
import { WORKSPACE_META } from "@/lib/navigation";

function belongsToTrack(ws: WorkspaceSummary, track: PrimaryWorkspaceTrack): boolean {
  if (track === "parental") return ws.workspace_type === "parent" || ws.workspace_type === "minor";
  return ws.workspace_type === track;
}

export default function SelectWorkspacePage() {
  const router = useRouter();
  const { status, user, activeWorkspace, switchWorkspace, logout } = useAuth();

  const [workspaces, setWorkspaces] = React.useState<WorkspaceSummary[]>([]);
  const [loadingList, setLoadingList] = React.useState(true);
  const [listError, setListError] = React.useState<string | null>(null);
  const [switchingId, setSwitchingId] = React.useState<string | null>(null);

  const [selectedTrack, setSelectedTrack] = React.useState<PrimaryWorkspaceTrack>("personal");
  const [parentalRole, setParentalRole] = React.useState<ParentalRoleChoice>("parent");

  const loadWorkspaces = React.useCallback(async () => {
    setLoadingList(true);
    setListError(null);
    try {
      const items = await workspaceApi.list();
      setWorkspaces(items);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/login?reason=session_expired");
        return;
      }
      setListError(err instanceof Error ? err.message : "Failed to load authorized workspaces");
    } finally {
      setLoadingList(false);
    }
  }, [router]);

  React.useEffect(() => {
    if (status === "unauthenticated") {
      router.replace("/login?next=/select-workspace&reason=auth_required");
      return;
    }
    if (status === "authenticated") {
      void loadWorkspaces();
    }
  }, [status, router, loadWorkspaces]);

  const handleSelectWorkspace = async (ws: WorkspaceSummary) => {
    setSwitchingId(ws.id);
    try {
      if (ws.onboarding_completed === false) {
        await switchWorkspace(ws.id, false);
        router.push(`/onboarding?wsId=${encodeURIComponent(ws.id)}`);
        return;
      }
      await switchWorkspace(ws.id, true);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to switch workspace");
    } finally {
      setSwitchingId(null);
    }
  };

  const trackWorkspaces = workspaces.filter((w) => {
    if (selectedTrack === "parental") {
      return w.workspace_type === parentalRole;
    }
    return belongsToTrack(w, selectedTrack);
  });

  if (status === "loading") {
    return (
      <div className="min-h-screen bg-background p-6 sm:p-10 max-w-5xl mx-auto space-y-6">
        <Skeleton className="h-10 w-64" />
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <Skeleton className="h-52 rounded-xl" />
          <Skeleton className="h-52 rounded-xl" />
          <Skeleton className="h-52 rounded-xl" />
        </div>
      </div>
    );
  }

  if (status === "unauthenticated") return null;

  return (
    <div className="min-h-screen bg-background text-foreground flex flex-col justify-between">
      <header className="border-b border-border px-6 py-4 bg-card/40 backdrop-blur">
        <div className="max-w-5xl mx-auto flex items-center justify-between gap-4">
          <Link href="/" className="flex items-center gap-2.5">
            <BrandLogo size="md" />
            <span className="font-brand font-bold text-lg tracking-tight">FinSight</span>
          </Link>

          <div className="flex items-center gap-2.5">
            <span className="hidden sm:inline text-xs text-muted-foreground">
              Signed in as <strong className="text-foreground">{user?.full_name}</strong>
            </span>
            <ThemeToggle />
            <Button variant="outline" size="sm" onClick={() => void logout()} className="gap-1.5">
              <LogOut className="h-3.5 w-3.5" />
              Logout
            </Button>
          </div>
        </div>
      </header>

      <main className="max-w-5xl w-full mx-auto px-6 py-10 space-y-8 flex-1">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-primary">
              Financial Workspace Hub
            </p>
            <h1 className="text-2xl sm:text-3xl font-bold tracking-tight mt-0.5">
              Choose Your Workspace Experience
            </h1>
            <p className="text-xs sm:text-sm text-muted-foreground mt-1">
              Switch between authorized Personal, Parental (Parent / Minor), and Business workspaces without signing out, or onboard a new bank account.
            </p>
          </div>

          <Button
            size="sm"
            onClick={() =>
              router.push(
                `/onboarding?mode=new&track=${selectedTrack}&role=${resolveBackendWorkspaceType(selectedTrack, parentalRole)}`
              )
            }
            className="gap-1.5 shrink-0"
          >
            <Plus className="h-4 w-4" />
            New {selectedTrack === "parental" ? parentalRole.toUpperCase() : selectedTrack.toUpperCase()} Setup
          </Button>
        </div>

        {user?.onboarding_status === "in_progress" && (
          <Card className="p-4 border-primary/40 bg-primary/5 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5 text-xs">
              <Sparkles className="h-4 w-4 text-primary shrink-0" />
              <span>
                Your guided onboarding is currently at <strong>Step {user.onboarding_step ?? 2} of 7</strong>.
              </span>
            </div>
            <Button size="sm" onClick={() => router.push("/onboarding")} className="gap-1.5">
              Resume Onboarding <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          </Card>
        )}

        <WorkspaceSelectionCards
          selectedTrack={selectedTrack}
          parentalRole={parentalRole}
          onSelectTrack={setSelectedTrack}
          onSelectParentalRole={setParentalRole}
        />

        {listError && (
          <Card className="p-4 border-destructive/40 bg-destructive/10 text-destructive flex items-center justify-between gap-3 text-xs">
            <div className="flex items-center gap-2">
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{listError}</span>
            </div>
            <Button variant="outline" size="sm" onClick={() => void loadWorkspaces()} className="gap-1.5">
              <RefreshCw className="h-3.5 w-3.5" /> Retry
            </Button>
          </Card>
        )}

        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold">
              Authorized{" "}
              {selectedTrack === "parental"
                ? parentalRole === "parent"
                  ? "Parent / Guardian"
                  : "Child / Minor"
                : selectedTrack.charAt(0).toUpperCase() + selectedTrack.slice(1)}{" "}
              Workspaces ({trackWorkspaces.length})
            </h2>
            <span className="text-xs text-muted-foreground">
              Total active across your account: {workspaces.length}
            </span>
          </div>

          {loadingList ? (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <Skeleton className="h-36 rounded-xl" />
              <Skeleton className="h-36 rounded-xl" />
            </div>
          ) : trackWorkspaces.length === 0 ? (
            <Card className="p-6 flex flex-wrap items-center justify-between gap-4 border-dashed">
              <div className="space-y-1">
                <p className="text-sm font-semibold">No workspace created under this option yet</p>
                <p className="text-xs text-muted-foreground">
                  Launch guided onboarding to configure your profile, select your Indian bank, and connect accounts or import statements.
                </p>
              </div>
              <Button
                size="sm"
                onClick={() =>
                  router.push(
                    `/onboarding?mode=new&track=${selectedTrack}&role=${resolveBackendWorkspaceType(selectedTrack, parentalRole)}`
                  )
                }
                className="gap-1.5"
              >
                <Plus className="h-4 w-4" />
                Create{" "}
                {selectedTrack === "parental"
                  ? parentalRole === "parent"
                    ? "Parent"
                    : "Minor"
                  : selectedTrack}{" "}
                Workspace
              </Button>
            </Card>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {trackWorkspaces.map((ws) => {
                const meta = WORKSPACE_META[ws.workspace_type];
                const Icon =
                  ws.workspace_type === "business"
                    ? Building2
                    : ws.workspace_type === "parent"
                    ? Users
                    : ws.workspace_type === "minor"
                    ? Coins
                    : Wallet;
                const isCurrent = activeWorkspace?.id === ws.id;
                const needsResume = ws.onboarding_completed === false;
                return (
                  <Card
                    key={ws.id}
                    className={`p-5 flex flex-col justify-between gap-4 transition-all ${
                      isCurrent ? "border-primary/60 shadow-fintech-card" : "hover:border-primary/40"
                    }`}
                  >
                    <div className="space-y-2.5">
                      <div className="flex items-start justify-between gap-2">
                        <div className={`p-2 rounded-xl border w-fit ${meta.accentClass}`}>
                          <Icon className="h-4 w-4" />
                        </div>
                        <div className="flex items-center gap-1.5">
                          {needsResume && <Badge variant="warning" className="text-[10px]">Setup In Progress</Badge>}
                          <Badge variant="outline" className="text-[10px] font-mono uppercase">
                            {meta.shortLabel}
                          </Badge>
                          <Badge variant="secondary" className="text-[10px] font-mono">
                            {ws.role}
                          </Badge>
                        </div>
                      </div>
                      <div>
                        <h3 className="text-base font-bold">{ws.name}</h3>
                        <p className="text-xs text-muted-foreground mt-0.5">{meta.description}</p>
                      </div>
                    </div>

                    <div className="flex items-center justify-between pt-2 border-t border-border">
                      <span className="text-[11px] font-mono text-muted-foreground">
                        Currency: {ws.currency}
                      </span>
                      <Button
                        size="sm"
                        onClick={() => void handleSelectWorkspace(ws)}
                        disabled={switchingId === ws.id}
                        className="gap-1.5"
                      >
                        {switchingId === ws.id ? (
                          <>
                            <Loader2 className="h-3.5 w-3.5 animate-spin" />
                            Opening...
                          </>
                        ) : (
                          <>
                            {needsResume ? "Resume Setup" : isCurrent ? "Continue Dashboard" : "Open Dashboard"}
                            <ArrowRight className="h-3.5 w-3.5" />
                          </>
                        )}
                      </Button>
                    </div>
                  </Card>
                );
              })}
            </div>
          )}
        </div>

        <Card className="p-4 bg-secondary/30 flex items-center gap-3 text-xs text-muted-foreground">
          <ShieldCheck className="h-4 w-4 text-primary shrink-0" />
          <span>
            Workspace permissions and Parent–Minor consent links are verified server-side on every request. Selecting a Parent role never grants access to another user&apos;s accounts without consent.
          </span>
        </Card>
      </main>
    </div>
  );
}
