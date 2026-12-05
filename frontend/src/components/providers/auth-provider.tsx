"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import {
  authApi,
  ApiError,
  type AuthUser,
  type WorkspaceAccount,
  type WorkspaceSummary,
} from "@/lib/api";
import { getDefaultRouteForWorkspace } from "@/lib/navigation";

interface AuthContextValue {
  status: "loading" | "authenticated" | "unauthenticated";
  user: AuthUser | null;
  workspaces: WorkspaceSummary[];
  accounts: WorkspaceAccount[];
  activeWorkspace: WorkspaceSummary | null;
  needsOnboarding: boolean;
  hasDemoAccounts: boolean;
  hasRealAccounts: boolean;
  error: string | null;
  refreshSession: () => Promise<void>;
  switchWorkspace: (workspaceId: string, navigateToDashboard?: boolean) => Promise<WorkspaceSummary>;
  logout: () => Promise<void>;
}

const AuthContext = React.createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const [status, setStatus] = React.useState<"loading" | "authenticated" | "unauthenticated">("loading");
  const [user, setUser] = React.useState<AuthUser | null>(null);
  const [workspaces, setWorkspaces] = React.useState<WorkspaceSummary[]>([]);
  const [accounts, setAccounts] = React.useState<WorkspaceAccount[]>([]);
  const [activeWorkspaceId, setActiveWorkspaceId] = React.useState<string | null>(null);
  const [needsOnboarding, setNeedsOnboarding] = React.useState(false);
  const [hasDemoAccounts, setHasDemoAccounts] = React.useState(false);
  const [hasRealAccounts, setHasRealAccounts] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const clearClientState = React.useCallback(() => {
    setUser(null);
    setWorkspaces([]);
    setAccounts([]);
    setActiveWorkspaceId(null);
    setNeedsOnboarding(false);
    setHasDemoAccounts(false);
    setHasRealAccounts(false);
    setStatus("unauthenticated");
  }, []);

  const refreshSession = React.useCallback(async () => {
    setError(null);
    try {
      const data = await authApi.getSession();
      if (!data.authenticated || !data.user) {
        clearClientState();
        return;
      }
      setUser(data.user);
      setWorkspaces(data.workspaces || []);
      setAccounts(data.accounts || []);
      setActiveWorkspaceId(data.activeWorkspaceId || data.workspaces?.[0]?.id || null);
      setNeedsOnboarding(Boolean(data.needsOnboarding));
      setHasDemoAccounts(Boolean(data.hasDemoAccounts));
      setHasRealAccounts(Boolean(data.hasRealAccounts));
      setStatus("authenticated");
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        clearClientState();
      } else {
        setError(err instanceof Error ? err.message : "Failed to verify session");
        clearClientState();
      }
    }
  }, [clearClientState]);

  React.useEffect(() => {
    void refreshSession();
  }, [refreshSession]);

  const switchWorkspace = React.useCallback(
    async (workspaceId: string, navigateToDashboard = true): Promise<WorkspaceSummary> => {
      const res = await authApi.setActiveWorkspace(workspaceId);
      setActiveWorkspaceId(res.activeWorkspaceId);
      setWorkspaces((prev) =>
        prev.some((w) => w.id === res.workspace.id) ? prev : [...prev, res.workspace]
      );
      if (navigateToDashboard) {
        router.push(getDefaultRouteForWorkspace(res.workspace.workspace_type));
      }
      return res.workspace;
    },
    [router]
  );

  const logout = React.useCallback(async () => {
    try {
      await authApi.logout();
    } catch {
      // Even if backend call fails, clear local client state and redirect to login
    } finally {
      clearClientState();
      router.replace("/login?reason=logged_out");
      router.refresh();
    }
  }, [clearClientState, router]);

  const activeWorkspace = React.useMemo(
    () => workspaces.find((w) => w.id === activeWorkspaceId) || workspaces[0] || null,
    [workspaces, activeWorkspaceId]
  );

  return (
    <AuthContext.Provider
      value={{
        status,
        user,
        workspaces,
        accounts,
        activeWorkspace,
        needsOnboarding,
        hasDemoAccounts,
        hasRealAccounts,
        error,
        refreshSession,
        switchWorkspace,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = React.useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within AuthProvider");
  }
  return ctx;
}
