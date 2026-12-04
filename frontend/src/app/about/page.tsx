import Link from "next/link";
import { ArrowLeft, Layers, ShieldCheck, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";

export default function AboutPage() {
  return (
    <div className="min-h-screen bg-background text-foreground p-6 sm:p-12">
      <div className="max-w-3xl mx-auto space-y-6">
        <Link href="/" className="inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground">
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Home
        </Link>

        <div className="space-y-2">
          <h1 className="text-3xl font-bold tracking-tight">
            About <span className="font-brand">FinSight</span>
          </h1>
          <p className="text-sm text-muted-foreground">
            Unified INR financial management for Personal, Family, and Business accounts.
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <Card className="p-5 space-y-2">
            <Layers className="h-5 w-5 text-primary" />
            <h2 className="font-semibold text-sm">Dedicated Workspaces</h2>
            <p className="text-xs text-muted-foreground leading-relaxed">
              Separate Personal, Minor, Parent, and Business spaces with role-based access controls.
            </p>
          </Card>
          <Card className="p-5 space-y-2">
            <Sparkles className="h-5 w-5 text-emerald-500" />
            <h2 className="font-semibold text-sm">Actionable Clarity</h2>
            <p className="text-xs text-muted-foreground leading-relaxed">
              Track balances, recurring bills, spending trends, and cash-flow projections in real time.
            </p>
          </Card>
        </div>

        <Card className="p-5 flex items-center justify-between gap-4">
          <div className="flex items-center gap-2.5 text-xs text-muted-foreground">
            <ShieldCheck className="h-4 w-4 text-primary shrink-0" />
            <span>Protected with OTP verification and workspace isolation.</span>
          </div>
          <Link href="/register">
            <Button size="sm">Get Started</Button>
          </Link>
        </Card>
      </div>
    </div>
  );
}
