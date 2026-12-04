"use client";

import Link from "next/link";
import { Users, ShieldCheck, Coins } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";

export default function FamilyOverviewPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
          <Users className="h-6 w-6 text-primary" />
          Family Financial Ecosystem Hub
        </h1>
        <p className="text-xs text-muted-foreground mt-0.5">
          Parent and Minor accounts are strictly isolated into separate workspaces connected via explicit authorized links.
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <Card className="p-5 space-y-3">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-5 w-5 text-sky-500" />
            <h2 className="text-sm font-semibold">Parent Finance Workspace</h2>
          </div>
          <p className="text-xs text-muted-foreground">
            Manage linked minor workspaces, configure allowances and ₹3,000 approval thresholds, and inspect authorized minor activity.
          </p>
          <Link href="/parent">
            <Button size="sm">Open Parent Dashboard</Button>
          </Link>
        </Card>

        <Card className="p-5 space-y-3">
          <div className="flex items-center gap-2">
            <Coins className="h-5 w-5 text-emerald-500" />
            <h2 className="text-sm font-semibold">Minor Finance Workspace</h2>
          </div>
          <p className="text-xs text-muted-foreground">
            Accept parent link invitations, track active allowance schedules, review spending limits, and build independent habits safely.
          </p>
          <Link href="/minor">
            <Button size="sm" variant="outline">Open Minor Dashboard</Button>
          </Link>
        </Card>
      </div>
    </div>
  );
}
