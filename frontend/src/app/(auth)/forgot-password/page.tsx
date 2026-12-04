import Link from "next/link";
import { ArrowLeft, Info, MailQuestion } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";

export default function ForgotPasswordPage() {
  return (
    <div className="min-h-screen bg-background text-foreground flex items-center justify-center p-6">
      <Card className="max-w-md w-full p-7 space-y-5">
        <div className="flex items-center justify-between">
          <Badge variant="warning">Planned (P1)</Badge>
          <MailQuestion className="h-5 w-5 text-muted-foreground" />
        </div>
        <div className="space-y-2">
          <h1 className="text-xl font-bold">Password Recovery Not Yet Active</h1>
          <p className="text-xs text-muted-foreground leading-relaxed">
            Self-service email password reset tokens and SMTP verification are scheduled for Phase P1. Because this prototype does not connect external email delivery, password reset links are not simulated.
          </p>
        </div>
        <div className="rounded-lg border border-border bg-secondary/40 p-3 text-xs text-muted-foreground flex gap-2">
          <Info className="h-4 w-4 text-primary shrink-0 mt-0.5" />
          <span>
            If you are already signed in, you can change your password anytime under{" "}
            <strong>Settings &rarr; Security & Change Password</strong>.
          </span>
        </div>
        <div className="flex gap-2.5 pt-2">
          <Link href="/login" className="flex-1">
            <Button variant="outline" className="w-full gap-1.5" size="sm">
              <ArrowLeft className="h-4 w-4" />
              Back to Login
            </Button>
          </Link>
          <Link href="/register" className="flex-1">
            <Button className="w-full" size="sm">
              Create New Account
            </Button>
          </Link>
        </div>
      </Card>
    </div>
  );
}
