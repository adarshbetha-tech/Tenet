"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { toast } from "sonner";
import { CheckCircle2, ArrowRight } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/components/providers/auth-provider";
import { workspaceApi, type WorkspaceType, ApiError } from "@/lib/api";
import { WORKSPACE_META, getDefaultRouteForWorkspace } from "@/lib/navigation";

export default function OnboardingPage() {
  const router = useRouter();
  const { refreshSession, switchWorkspace } = useAuth();
  const [selectedType, setSelectedType] = React.useState<WorkspaceType>("personal");
  const [name, setName] = React.useState("My Financial Workspace");
  const [submitting, setSubmitting] = React.useState(false);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      const ws = await workspaceApi.create({ name: name.trim(), workspace_type: selectedType });
      await refreshSession();
      await switchWorkspace(ws.id);
      toast.success(`Created ${ws.name}`);
      router.replace(getDefaultRouteForWorkspace(ws.workspace_type));
    } catch (err) {
      toast.error(err instanceof ApiError ? err.detail : "Failed to create workspace");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-background text-foreground flex items-center justify-center p-6">
      <Card className="w-full max-w-2xl p-6 space-y-6">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-xl font-bold">Workspace Setup</h1>
            <p className="text-xs text-muted-foreground">
              Choose which of the four isolated financial workspaces you want to configure next.
            </p>
          </div>
          <Link href="/select-workspace">
            <Button variant="ghost" size="sm">Back to Selector</Button>
          </Link>
        </div>

        <form onSubmit={handleCreate} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {(Object.keys(WORKSPACE_META) as WorkspaceType[]).map((type) => {
              const meta = WORKSPACE_META[type];
              const active = selectedType === type;
              return (
                <button
                  key={type}
                  type="button"
                  onClick={() => setSelectedType(type)}
                  className={`text-left rounded-xl border p-4 transition-all ${
                    active ? "border-primary bg-primary/5 ring-1 ring-primary" : "border-border hover:bg-secondary/40"
                  }`}
                >
                  <div className="flex items-center justify-between mb-1">
                    <span className="text-sm font-semibold">{meta.label}</span>
                    {active && <CheckCircle2 className="h-4 w-4 text-primary" />}
                  </div>
                  <p className="text-xs text-muted-foreground leading-relaxed">{meta.description}</p>
                </button>
              );
            })}
          </div>

          <div className="space-y-1.5">
            <label className="text-xs font-medium">Workspace Name</label>
            <input
              type="text"
              required
              minLength={2}
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full rounded-lg border border-input bg-background px-3 py-2 text-xs outline-none focus:ring-2 focus:ring-ring"
            />
          </div>

          <Button type="submit" disabled={submitting} className="w-full gap-1.5">
            {submitting ? "Provisioning..." : "Create & Launch Workspace"}
            <ArrowRight className="h-4 w-4" />
          </Button>
        </form>
      </Card>
    </div>
  );
}
