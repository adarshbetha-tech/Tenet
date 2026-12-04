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
          <h1 className="text-3xl font-bold tracking-tight">About UPI-Smart (Fintech 2.0)</h1>
          <p className="text-sm text-muted-foreground">
            An Intelligent Financial Management Ecosystem unifying Personal, Minor, Parent, and Small-Business workflows on deterministic INR ledgers.
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <Card className="p-5 space-y-2">
            <Layers className="h-5 w-5 text-primary" />
            <h2 className="font-semibold text-sm">Four Isolated Workspaces</h2>
            <p className="text-xs text-muted-foreground leading-relaxed">
              Personal, Minor, Parent, and Business workspaces enforce strict server-side membership boundaries and authorized parent–minor consent links.
            </p>
          </Card>
          <Card className="p-5 space-y-2">
            <Sparkles className="h-5 w-5 text-emerald-500" />
            <h2 className="font-semibold text-sm">Explainable Intelligence</h2>
            <p className="text-xs text-muted-foreground leading-relaxed">
              Every balance, GST calculation, Z-score outlier, and cash-flow forecast executes deterministically in Python minor units (paise).
            </p>
          </Card>
        </div>

        <Card className="p-5 flex items-center justify-between gap-4">
          <div className="flex items-center gap-2.5 text-xs text-muted-foreground">
            <ShieldCheck className="h-4 w-4 text-primary shrink-0" />
            <span>Synthetic demonstration prototype only — never connects live banking rails.</span>
          </div>
          <Link href="/register">
            <Button size="sm">Get Started</Button>
          </Link>
        </Card>
      </div>
    </div>
  );
}
