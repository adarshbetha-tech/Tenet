"use client";

import * as React from "react";
import { ShieldCheck, Lock, Download, RefreshCw } from "lucide-react";
import { toast } from "sonner";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/components/providers/auth-provider";
import { commonApi } from "@/lib/api";

export default function SecurityPage() {
  const { activeWorkspace } = useAuth();
  const [logs, setLogs] = React.useState<Array<Record<string, unknown>>>([]);
  const [loading, setLoading] = React.useState(true);
  const [exporting, setExporting] = React.useState(false);

  const loadLogs = React.useCallback(async () => {
    setLoading(true);
    try {
      const items = await commonApi.listAuditLogs(activeWorkspace?.id);
      setLogs(Array.isArray(items) ? items : []);
    } catch {
      setLogs([]);
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace]);

  React.useEffect(() => {
    loadLogs();
  }, [loadLogs]);

  const handleExport = async () => {
    setExporting(true);
    try {
      const res = await fetch("/api/proxy/security/export-data?format=json", {
        credentials: "same-origin",
        cache: "no-store",
      });
      if (!res.ok) throw new Error("Export failed");
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "upismart-dpdp-export.json";
      a.click();
      URL.revokeObjectURL(url);
      toast.success("Downloaded personal data archive");
    } catch {
      toast.error("Failed to download archive");
    } finally {
      setExporting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <ShieldCheck className="h-6 w-6 text-emerald-500" />
            Security & Audit Logs
          </h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Live database audit events and DPDP personal archive export for your account.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={handleExport} disabled={exporting} className="gap-1.5">
            <Download className="h-3.5 w-3.5" /> {exporting ? "Exporting..." : "Export JSON"}
          </Button>
          <Button variant="outline" size="sm" onClick={loadLogs} disabled={loading} className="gap-1.5">
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
          </Button>
        </div>
      </div>

      <Card className="p-5 flex items-start justify-between gap-4">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <Lock className="h-4 w-4 text-primary" />
            <h2 className="text-sm font-semibold">Two-Factor Authentication (TOTP)</h2>
          </div>
          <p className="text-xs text-muted-foreground">
            Interactive TOTP QR enrollment and login challenge enforcement are scheduled in Planned P1. Password changes and HttpOnly session revocation are active today.
          </p>
        </div>
        <Badge variant="outline">Planned P1</Badge>
      </Card>

      <Card className="p-5 space-y-3">
        <h2 className="text-sm font-semibold">Recent Security Audit Trail ({logs.length})</h2>
        {loading ? (
          <div className="h-24 rounded-lg bg-secondary animate-pulse" />
        ) : logs.length === 0 ? (
          <p className="text-xs text-muted-foreground py-4">No audit events recorded yet.</p>
        ) : (
          <div className="divide-y divide-border">
            {logs.slice(0, 20).map((log) => (
              <div key={String(log.id)} className="py-2.5 flex items-center justify-between gap-3 text-xs">
                <div>
                  <p className="font-mono font-medium">{String(log.action)}</p>
                  <p className="text-[11px] text-muted-foreground">
                    {String(log.entity_type || "session")}
                  </p>
                </div>
                <span className="text-[11px] font-mono text-muted-foreground">
                  {String(log.created_at || "").slice(0, 19).replace("T", " ")}
                </span>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
