import Link from "next/link";
import { ArrowLeft, HelpCircle } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";

export default function HelpPage() {
  return (
    <div className="min-h-screen bg-background text-foreground p-6 sm:p-12">
      <div className="max-w-3xl mx-auto space-y-6">
        <Link href="/" className="inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground">
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Home
        </Link>
        <div className="flex items-center gap-2.5">
          <HelpCircle className="h-6 w-6 text-primary" />
          <h1 className="text-3xl font-bold tracking-tight">Help & Support</h1>
        </div>
        <div className="space-y-4">
          <Card className="p-5 space-y-2">
            <h2 className="font-semibold text-sm">Switching Between Four Workspaces</h2>
            <p className="text-xs text-muted-foreground">
              Sign in and open <Link href="/select-workspace" className="text-primary underline">/select-workspace</Link> or use the Workspace Switcher in the top bar. Only workspaces you belong to on the backend are accessible.
            </p>
          </Card>
          <Card className="p-5 space-y-2">
            <h2 className="font-semibold text-sm">Linking Parent & Minor Accounts</h2>
            <p className="text-xs text-muted-foreground">
              A Parent workspace initiates a link request targeting a Minor workspace ID. Financial visibility remains blocked until the Minor workspace explicitly accepts the link.
            </p>
          </Card>
          <Card className="p-5 flex items-center justify-between">
            <span className="text-xs text-muted-foreground">Need to sign in or manage your account?</span>
            <Link href="/login">
              <Button size="sm">Go to Login</Button>
            </Link>
          </Card>
        </div>
      </div>
    </div>
  );
}
