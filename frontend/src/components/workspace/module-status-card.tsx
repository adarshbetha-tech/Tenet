"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowRight, Clock, ShieldAlert } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/components/providers/auth-provider";
import type { WorkspaceType } from "@/lib/api";
import { WORKSPACE_META } from "@/lib/navigation";

export function WorkspaceModulePage({
  title,
  description,
  allowedWorkspaces,
  scheduledTask,
  plannedCapabilities,
}: {
  title: string;
  description: string;
  allowedWorkspaces: WorkspaceType[];
  scheduledTask: string;
  plannedCapabilities: string[];
}) {
  const { activeWorkspace } = useAuth();

  if (activeWorkspace && !allowedWorkspaces.includes(activeWorkspace.workspace_type)) {
    const activeLabel = WORKSPACE_META[activeWorkspace.workspace_type].label;
    return (
      <Card className="p-8 max-w-xl mx-auto text-center space-y-4 border-destructive/40">
        <div className="mx-auto h-12 w-12 rounded-xl bg-destructive/10 text-destructive flex items-center justify-center">
          <ShieldAlert className="h-6 w-6" />
        </div>
        <div className="space-y-1.5">
          <Badge variant="destructive">403 — Workspace Restricted</Badge>
          <h1 className="text-xl font-bold">{title} is restricted for {activeLabel}</h1>
          <p className="text-xs text-muted-foreground">
            Your active workspace (<strong>{activeWorkspace.name}</strong>) does not have permission for this module. Switch to an authorized workspace to continue.
          </p>
        </div>
        <div className="flex items-center justify-center gap-2 pt-2">
          <Link href="/select-workspace">
            <Button size="sm">Switch Workspace</Button>
          </Link>
        </div>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <Badge variant="warning" className="gap-1">
              <Clock className="h-3 w-3" />
              Scheduled in {scheduledTask}
            </Badge>
            {activeWorkspace && (
              <Badge variant="outline" className="font-mono text-[10px]">
                {activeWorkspace.name}
              </Badge>
            )}
          </div>
          <h1 className="text-2xl font-bold tracking-tight">{title}</h1>
          <p className="text-xs text-muted-foreground mt-0.5">{description}</p>
        </div>
        <Link href="/select-workspace">
          <Button variant="outline" size="sm" className="gap-1.5">
            Workspace Hub <ArrowRight className="h-3.5 w-3.5" />
          </Button>
        </Link>
      </div>

      <Card className="p-6 space-y-4">
        <h2 className="text-sm font-semibold">Implementation Status — Transparent Roadmap</h2>
        <p className="text-xs text-muted-foreground leading-relaxed">
          Navigation, authentication, and workspace authorization are active. To avoid displaying fabricated figures, live financial records for this module will populate once <strong>{scheduledTask}</strong> connects the corresponding persistence & calculation services.
        </p>
        <div className="space-y-2 pt-1">
          <p className="text-[11px] font-mono uppercase text-muted-foreground">
            Planned Capabilities for This View
          </p>
          <ul className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs text-muted-foreground">
            {plannedCapabilities.map((cap) => (
              <li key={cap} className="rounded-lg border border-border bg-secondary/30 px-3 py-2">
                {cap}
              </li>
            ))}
          </ul>
        </div>
      </Card>
    </div>
  );
}
