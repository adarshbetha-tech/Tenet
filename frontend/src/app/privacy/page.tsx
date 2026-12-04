import Link from "next/link";
import { ArrowLeft, Lock } from "lucide-react";
import { Card } from "@/components/ui/card";

export default function PrivacyPage() {
  return (
    <div className="min-h-screen bg-background text-foreground p-6 sm:p-12">
      <div className="max-w-3xl mx-auto space-y-6">
        <Link href="/" className="inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground">
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Home
        </Link>
        <div className="flex items-center gap-2.5">
          <Lock className="h-6 w-6 text-primary" />
          <h1 className="text-3xl font-bold tracking-tight">Privacy Policy</h1>
        </div>
        <Card className="p-6 space-y-4 text-xs text-muted-foreground leading-relaxed">
          <p>
            <strong className="text-foreground">1. Synthetic Demo Boundary:</strong> This hackathon prototype is designed strictly for synthetic Indian Rupee (INR) demonstration datasets and simulated approval workflows. Do not upload real bank passwords, UPI PINs, or card CVVs.
          </p>
          <p>
            <strong className="text-foreground">2. Session & Cookie Security:</strong> Authentication tokens are stored exclusively inside same-origin HttpOnly cookies paired with CSRF verification headers and server-side JWT revocation on logout. No JWTs are persisted in browser localStorage.
          </p>
          <p>
            <strong className="text-foreground">3. Workspace & Parent–Minor Privacy:</strong> Personal, Minor, Parent, and Business data are isolated by workspace membership. Parents can view linked Minor data only after explicit Minor consent.
          </p>
          <p>
            <strong className="text-foreground">4. Prototype Disclaimer:</strong> Alignment with DPDP concepts (portability export & erasure triggers) does not constitute production regulatory certification without formal security audit.
          </p>
        </Card>
      </div>
    </div>
  );
}
