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
  Users,
  Wallet,
} from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/ui/empty-state";
import { ThemeToggle } from "@/components/ui/theme-toggle";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useAuth } from "@/components/providers/auth-provider";
import { ApiError, workspaceApi, type WorkspaceSummary, type WorkspaceType } from "@/lib/api";
import { WORKSPACE_META } from "@/lib/navigation";

const ICON_BY_TYPE: Record<WorkspaceType, React.ComponentType<{ className?: string }>> = {
  personal: Wallet,
  minor: Coins,
  parent: Users,
  business: Building2,
};

export default function SelectWorkspacePage() {
  const router = useRouter();
  const { status, user, activeWorkspace, switchWorkspace, refreshSession, logout } = useAuth();

  const [workspaces, setWorkspaces] = React.useState<WorkspaceSummary[]>([]);
  const [loadingList, setLoadingList] = React.useState(true);
  const [listError, setListError] = React.useState<string | null>(null);
  const [switchingId, setSwitchingId] = React.useState<string | null>(null);

  const [createOpen, setCreateOpen] = React.useState(false);
  const [newName, setNewName] = React.useState("");
  const [newType, setNewType] = React.useState<WorkspaceType>("personal");
  const [creating, setCreating] = React.useState(false);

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
      await switchWorkspace(ws.id, true);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to switch workspace");
    } finally {
      setSwitchingId(null);
    }
  };

  const handleCreateWorkspace = async (e: React.FormEvent) => {
    e.preventDefault();
    if (newName.trim().length < 2) {
      toast.error("Workspace name must be at least 2 characters.");
      return;
    }
    setCreating(true);
    try {
      const created = await workspaceApi.create({
        name: newName.trim(),
        workspace_type: newType,
      });
      toast.success(`Created ${WORKSPACE_META[created.workspace_type].label}: ${created.name}`);
      setCreateOpen(false);
      setNewName("");
      await refreshSession();
      await loadWorkspaces();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Unable to create workspace");
    } finally {
      setCreating(false);
    }
  };

  if (status === "loading") {
    return (
      <div className="min-h-screen bg-background p-6 sm:p-10 max-w-5xl mx-auto space-y-6">
        <Skeleton className="h-10 w-64" />
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <Skeleton className="h-44 rounded-xl" />
          <Skeleton className="h-44 rounded-xl" />
        </div>
      </div>
    );
  }

  if (status === "unauthenticated") {
    return null;
  }

  return (
    <div className="min-h-screen bg-background text-foreground flex flex-col justify-between">
      <header className="border-b border-border px-6 py-4 bg-card/40 backdrop-blur">
        <div className="max-w-5xl mx-auto flex items-center justify-between gap-4">
          <Link href="/" className="flex items-center gap-2.5">
            <div className="h-8 w-8 rounded-lg bg-primary flex items-center justify-center text-primary-foreground font-black text-sm">
              ₹
            </div>
            <span className="font-bold text-base">UPI-Smart</span>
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
            <h1 className="text-2xl sm:text-3xl font-bold tracking-tight">Select Financial Workspace</h1>
            <p className="text-xs sm:text-sm text-muted-foreground mt-1">
              Every workspace is verified server-side. Creating a workspace only grants ownership over that new workspace—parent–minor oversight requires explicit minor consent.
            </p>
          </div>

          <Dialog open={createOpen} onOpenChange={setCreateOpen}>
            <DialogTrigger
              render={
                <Button size="sm" className="gap-1.5 shrink-0">
                  <Plus className="h-4 w-4" />
                  Create Workspace
                </Button>
              }
            />
            <DialogContent>
              <DialogHeader>
                <DialogTitle>Create Authorized Workspace</DialogTitle>
                <DialogDescription>
                  Launch a dedicated Personal, Minor, Parent, or Business workspace.
                </DialogDescription>
              </DialogHeader>
              <form onSubmit={handleCreateWorkspace} className="space-y-4">
                <div className="space-y-1.5">
                  <label htmlFor="ws-name" className="text-xs font-semibold">
                    Workspace Name
                  </label>
                  <Input
                    id="ws-name"
                    value={newName}
                    onChange={(e) => setNewName(e.target.value)}
                    placeholder="e.g. Sharma Kirana Store"
                    required
                  />
                </div>
                <div className="space-y-1.5">
                  <label className="text-xs font-semibold">Workspace Type</label>
                  <Select
                    value={newType}
                    onValueChange={(v) => {
                      if (typeof v === "string") setNewType(v as WorkspaceType);
                    }}
                  >
                    <SelectTrigger className="w-full">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="personal">Personal Finance</SelectItem>
                      <SelectItem value="minor">Minor Finance</SelectItem>
                      <SelectItem value="parent">Parent Finance</SelectItem>
                      <SelectItem value="business">Business Finance</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
                <DialogFooter>
                  <DialogClose render={<Button type="button" variant="outline">Cancel</Button>} />
                  <Button type="submit" disabled={creating}>
                    {creating ? "Creating..." : "Create Workspace"}
                  </Button>
                </DialogFooter>
              </form>
            </DialogContent>
          </Dialog>
        </div>

        {listError && (
          <Card className="p-4 border-destructive/40 bg-destructive/10 text-destructive flex items-center justify-between gap-3 text-xs">
            <div className="flex items-center gap-2">
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{listError}</span>
            </div>
            <Button variant="outline" size="sm" onClick={() => void loadWorkspaces()} className="gap-1.5">
              <RefreshCw className="h-3.5 w-3.5" />
              Retry
            </Button>
          </Card>
        )}

        {loadingList ? (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            <Skeleton className="h-44 rounded-xl" />
            <Skeleton className="h-44 rounded-xl" />
          </div>
        ) : workspaces.length === 0 ? (
          <EmptyState
            icon={Wallet}
            title="No Authorized Workspaces Found"
            description="Create your first Personal, Minor, Parent, or Business workspace to begin."
            actionLabel="Create Workspace"
            onAction={() => setCreateOpen(true)}
          />
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            {workspaces.map((ws) => {
              const meta = WORKSPACE_META[ws.workspace_type];
              const Icon = ICON_BY_TYPE[ws.workspace_type] || Wallet;
              const isCurrent = activeWorkspace?.id === ws.id;
              return (
                <Card
                  key={ws.id}
                  className={`p-6 flex flex-col justify-between gap-5 transition-all ${
                    isCurrent ? "border-primary/60 shadow-fintech-card" : "hover:border-primary/40"
                  }`}
                >
                  <div className="space-y-3">
                    <div className="flex items-start justify-between gap-2">
                      <div className={`p-2.5 rounded-xl border w-fit ${meta.accentClass}`}>
                        <Icon className="h-5 w-5" />
                      </div>
                      <div className="flex items-center gap-1.5">
                        <Badge variant="outline" className="text-[10px] font-mono uppercase">
                          {meta.shortLabel}
                        </Badge>
                        <Badge variant="secondary" className="text-[10px] font-mono">
                          {ws.role}
                        </Badge>
                      </div>
                    </div>

                    <div>
                      <h2 className="text-lg font-bold text-foreground">{ws.name}</h2>
                      <p className="text-xs text-muted-foreground mt-1 leading-relaxed">
                        {meta.description}
                      </p>
                    </div>
                  </div>

                  <div className="flex items-center justify-between pt-3 border-t border-border">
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
                          {isCurrent ? "Continue Workspace" : "Open Workspace"}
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

        <Card className="p-4 bg-secondary/30 flex items-center gap-3 text-xs text-muted-foreground">
          <ShieldCheck className="h-4 w-4 text-primary shrink-0" />
          <span>
            Workspace permissions are enforced server-side (`deps.py`). Direct URL tampering or switching into an unowned workspace returns HTTP `403`.
          </span>
        </Card>
      </main>
    </div>
  );
}
