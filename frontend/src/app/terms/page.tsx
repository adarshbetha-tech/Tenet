import Link from "next/link";
import { ArrowLeft, FileText } from "lucide-react";
import { Card } from "@/components/ui/card";

export default function TermsPage() {
  return (
    <div className="min-h-screen bg-background text-foreground p-6 sm:p-12">
      <div className="max-w-3xl mx-auto space-y-6">
        <Link href="/" className="inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground">
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Home
        </Link>
        <div className="flex items-center gap-2.5">
          <FileText className="h-6 w-6 text-primary" />
          <h1 className="text-3xl font-bold tracking-tight">Terms of Use</h1>
        </div>
        <Card className="p-6 space-y-4 text-xs text-muted-foreground leading-relaxed">
          <p>
            <strong className="text-foreground">1. Demonstration Scope:</strong> <span className="font-brand font-semibold">FinSight</span> is an evaluation and hackathon prototype. Financial metrics, simulated approvals (including the default ₹3,000 Minor threshold), and cash-flow projections are illustrative and not investment, tax, or legal advice.
          </p>
          <p>
            <strong className="text-foreground">2. Role Integrity:</strong> Users may not attempt to bypass workspace isolation or self-approve restricted Minor transactions. Server-side authorization supersedes any client UI state.
          </p>
          <p>
            <strong className="text-foreground">3. Data Handling:</strong> Users should seed or upload only synthetic CSV/XLSX statements when demonstrating ingestion or AI categorization features.
          </p>
        </Card>
      </div>
    </div>
  );
}
