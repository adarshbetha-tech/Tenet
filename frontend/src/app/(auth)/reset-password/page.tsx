import Link from "next/link";
import { ArrowLeft, KeyRound } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";

export default function ResetPasswordPage() {
  return (
    <div className="min-h-screen bg-background text-foreground flex items-center justify-center p-6">
      <Card className="max-w-md w-full p-7 space-y-5">
        <div className="flex items-center justify-between">
          <Badge variant="warning">Planned (P1)</Badge>
          <KeyRound className="h-5 w-5 text-muted-foreground" />
        </div>
        <div className="space-y-2">
          <h1 className="text-xl font-bold">Token-Based Reset Scheduled</h1>
          <p className="text-xs text-muted-foreground leading-relaxed">
            Signed one-time email reset tokens will be implemented alongside email verification in P1. Signed-in users can update passwords safely via verified current-password check in Settings.
          </p>
        </div>
        <Link href="/login">
          <Button variant="outline" size="sm" className="w-full gap-1.5">
            <ArrowLeft className="h-4 w-4" />
            Return to Login
          </Button>
        </Link>
      </Card>
    </div>
  );
}
