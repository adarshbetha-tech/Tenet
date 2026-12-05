import * as React from "react";
import { UnifiedMobileAuth } from "@/components/auth/unified-mobile-auth";

export default function RegisterPage() {
  return (
    <React.Suspense
      fallback={
        <div className="min-h-screen bg-background flex items-center justify-center text-sm text-muted-foreground">
          Loading registration...
        </div>
      }
    >
      <UnifiedMobileAuth mode="register" />
    </React.Suspense>
  );
}
