import * as React from "react";
import { UnifiedMobileAuth } from "@/components/auth/unified-mobile-auth";

export default function LoginPage() {
  return (
    <React.Suspense
      fallback={
        <div className="min-h-screen bg-background flex items-center justify-center text-sm text-muted-foreground">
          Loading sign-in...
        </div>
      }
    >
      <UnifiedMobileAuth mode="login" />
    </React.Suspense>
  );
}
