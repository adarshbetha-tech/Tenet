"use client";

import Link from "next/link";
import { ShieldAlert } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import type { WorkspaceSummary, WorkspaceType } from "@/lib/api";
import { WORKSPACE_META } from "@/lib/navigation";

export function WorkspaceRestrictedCard({
  title,
  allowedWorkspaces,
  activeWorkspace,
}: {
  title: string;
  allowedWorkspaces: WorkspaceType[];
  activeWorkspace: WorkspaceSummary;
}) {
  const activeLabel = WORKSPACE_META[activeWorkspace.workspace_type].label;
  const allowedLabels = allowedWorkspaces.map((w) => WORKSPACE_META[w].shortLabel).join(", ");
  return (
    <Card className="p-8 max-w-xl mx-auto text-center space-y-4 border-destructive/40 my-8">
      <div className="mx-auto h-12 w-12 rounded-xl bg-destructive/10 text-destructive flex items-center justify-center">
        <ShieldAlert className="h-6 w-6" />
      </div>
      <div className="space-y-1.5">
        <Badge variant="destructive">403 — Workspace Restricted</Badge>
        <h1 className="text-xl font-bold">{title} is restricted for {activeLabel}</h1>
        <p className="text-xs text-muted-foreground">
          Your active workspace (<strong>{activeWorkspace.name}</strong>) does not include {title}.
          Switch to an authorized workspace ({allowedLabels}) to continue.
        </p>
      </div>
      <div className="pt-2">
        <Link href="/select-workspace">
          <Button size="sm">Switch Workspace</Button>
        </Link>
      </div>
    </Card>
  );
}
