"use client";

import * as React from "react";
import { Tags, RefreshCw, Clock } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/components/providers/auth-provider";
import { apiRequest } from "@/lib/api";

export default function CategoriesPage() {
  const { activeWorkspace } = useAuth();
  const [categories, setCategories] = React.useState<Array<Record<string, unknown>>>([]);
  const [loading, setLoading] = React.useState(true);

  const load = React.useCallback(async () => {
    if (!activeWorkspace) return;
    setLoading(true);
    try {
      const list = await apiRequest<Array<Record<string, unknown>>>("/api/proxy/categories/", {
        workspaceId: activeWorkspace.id,
      });
      setCategories(Array.isArray(list) ? list : []);
    } catch {
      setCategories([]);
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace]);

  React.useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <Tags className="h-6 w-6 text-primary" />
            Categories & Classification Rules
          </h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Backend-persisted transaction categories for <strong>{activeWorkspace?.name}</strong>.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant="outline" className="gap-1 text-[11px]">
            <Clock className="h-3 w-3" /> Hybrid ML + Rule Workbench in T2.2
          </Badge>
          <Button variant="outline" size="sm" onClick={load} disabled={loading} className="gap-1.5">
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
          </Button>
        </div>
      </div>

      {loading ? (
        <div className="h-32 rounded-xl border border-border bg-card animate-pulse" />
      ) : categories.length === 0 ? (
        <Card className="p-8 text-center space-y-2">
          <p className="text-sm font-medium">No custom categories created yet</p>
          <p className="text-xs text-muted-foreground">
            Interactive rule-first categorization & TF-IDF/LinearSVC override controls will be enabled in T2.2.
          </p>
        </Card>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          {categories.map((cat) => (
            <Card key={String(cat.id || cat.name)} className="p-4 flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <span
                  className="h-3 w-3 rounded-full"
                  style={{ backgroundColor: String(cat.color || "#6366f1") }}
                />
                <span className="text-sm font-medium">{String(cat.name)}</span>
              </div>
              <Badge variant="outline" className="text-[10px]">
                {cat.is_system ? "System" : "Workspace"}
              </Badge>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
