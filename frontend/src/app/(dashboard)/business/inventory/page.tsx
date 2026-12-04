"use client";

import * as React from "react";
import { AlertTriangle, Boxes, Package, Plus, RefreshCw, Search } from "lucide-react";
import { useAuth } from "@/components/providers/auth-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { WorkspaceRestrictedCard } from "@/components/workspace/workspace-guard";
import {
  ApiError,
  businessApi,
  type InventoryItemRecord,
  type InventoryMovementRecord,
} from "@/lib/api";
import { formatINR } from "@/lib/utils";

export default function BusinessInventoryPage() {
  const { activeWorkspace } = useAuth();
  const [items, setItems] = React.useState<InventoryItemRecord[]>([]);
  const [movements, setMovements] = React.useState<InventoryMovementRecord[]>([]);
  const [summary, setSummary] = React.useState<{
    total_skus: number;
    total_units: number;
    cost_valuation_minor: number;
    retail_valuation_minor: number;
    potential_margin_minor: number;
    low_stock_count: number;
    out_of_stock_count: number;
  } | null>(null);
  const [search, setSearch] = React.useState("");
  const [stockFilter, setStockFilter] = React.useState<string>("");
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [feedback, setFeedback] = React.useState<string | null>(null);

  // Add SKU form state
  const [sku, setSku] = React.useState("");
  const [name, setName] = React.useState("");
  const [unit, setUnit] = React.useState("pcs");
  const [costRupees, setCostRupees] = React.useState("");
  const [priceRupees, setPriceRupees] = React.useState("");
  const [gstPct, setGstPct] = React.useState("18");
  const [qty, setQty] = React.useState("10");
  const [reorder, setReorder] = React.useState("5");
  const [submitting, setSubmitting] = React.useState(false);

  // Inline stock adjustment state
  const [adjustItemId, setAdjustItemId] = React.useState<string | null>(null);
  const [adjustDelta, setAdjustDelta] = React.useState("10");
  const [adjustNotes, setAdjustNotes] = React.useState("");

  const load = React.useCallback(async () => {
    if (!activeWorkspace || activeWorkspace.workspace_type !== "business") {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const [invRes, mvRes] = await Promise.all([
        businessApi.getInventory(activeWorkspace.id, {
          search: search || undefined,
          stock_filter: stockFilter || undefined,
        }),
        businessApi.listInventoryMovements(activeWorkspace.id),
      ]);
      setItems(invRes.items);
      setSummary(invRes.summary);
      setMovements(mvRes.movements.slice(0, 20));
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load inventory.");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace, search, stockFilter]);

  React.useEffect(() => {
    void load();
  }, [load]);

  if (activeWorkspace && activeWorkspace.workspace_type !== "business") {
    return (
      <WorkspaceRestrictedCard
        title="Inventory Management"
        allowedWorkspaces={["business"]}
        activeWorkspace={activeWorkspace}
      />
    );
  }

  async function handleCreateSku(e: React.FormEvent) {
    e.preventDefault();
    if (!activeWorkspace) return;
    setSubmitting(true);
    setError(null);
    setFeedback(null);
    try {
      const res = await businessApi.createInventoryItem(activeWorkspace.id, {
        sku: sku.trim(),
        name: name.trim(),
        unit: unit.trim() || "pcs",
        unit_cost_minor: Math.round((Number(costRupees) || 0) * 100),
        selling_price_minor: Math.round((Number(priceRupees) || 0) * 100),
        gst_rate_bps: Math.round((Number(gstPct) || 0) * 100),
        quantity_on_hand: Math.max(0, Math.round(Number(qty) || 0)),
        reorder_level: Math.max(0, Math.round(Number(reorder) || 0)),
      });
      setFeedback(`Added SKU ${res.item.sku} (${res.item.name}) to inventory.`);
      setSku("");
      setName("");
      setCostRupees("");
      setPriceRupees("");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to add SKU.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleStockAdjust(itemId: string) {
    if (!activeWorkspace) return;
    const delta = Math.round(Number(adjustDelta) || 0);
    if (delta === 0) {
      setError("Quantity delta must be non-zero.");
      return;
    }
    setError(null);
    setFeedback(null);
    try {
      const res = await businessApi.adjustStock(activeWorkspace.id, itemId, {
        quantity_delta: delta,
        movement_type: delta > 0 ? "stock_in" : "adjustment",
        notes: adjustNotes || undefined,
      });
      setFeedback(`Updated stock for ${res.item.sku} to ${res.item.quantity_on_hand} ${res.item.unit}.`);
      setAdjustItemId(null);
      setAdjustNotes("");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Stock adjustment failed.");
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <Package className="h-6 w-6 text-primary" />
            Inventory Management
          </h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Track SKUs, integer-paise valuation, reorder thresholds, and atomic stock movements.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={() => void load()} disabled={loading}>
          <RefreshCw className={`h-3.5 w-3.5 mr-1.5 ${loading ? "animate-spin" : ""}`} /> Refresh
        </Button>
      </div>

      {error && (
        <Card className="p-3 border-destructive/40 bg-destructive/5 text-xs text-destructive">{error}</Card>
      )}
      {feedback && (
        <Card className="p-3 border-emerald-500/40 bg-emerald-500/5 text-xs text-emerald-700 dark:text-emerald-300">
          {feedback}
        </Card>
      )}

      {summary && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <Card className="p-4 space-y-1">
            <p className="text-xs text-muted-foreground">Active SKUs / Units</p>
            <p className="text-2xl font-bold">
              {summary.total_skus} <span className="text-sm font-normal text-muted-foreground">/ {summary.total_units} units</span>
            </p>
          </Card>
          <Card className="p-4 space-y-1">
            <p className="text-xs text-muted-foreground">Stock Cost Valuation</p>
            <p className="text-2xl font-bold">{formatINR(summary.cost_valuation_minor)}</p>
          </Card>
          <Card className="p-4 space-y-1">
            <p className="text-xs text-muted-foreground">Potential Retail Value</p>
            <p className="text-2xl font-bold text-emerald-600">{formatINR(summary.retail_valuation_minor)}</p>
          </Card>
          <Card className="p-4 space-y-1">
            <p className="text-xs text-muted-foreground">Reorder Attention</p>
            <div className="flex items-center gap-2 pt-1">
              <Badge variant={summary.out_of_stock_count > 0 ? "destructive" : "neutral"}>
                {summary.out_of_stock_count} out of stock
              </Badge>
              <Badge variant={summary.low_stock_count > 0 ? "warning" : "income"}>
                {summary.low_stock_count} low stock
              </Badge>
            </div>
          </Card>
        </div>
      )}

      <Card className="p-5 space-y-4">
        <h2 className="text-sm font-semibold flex items-center gap-1.5">
          <Plus className="h-4 w-4 text-primary" /> Add Product SKU
        </h2>
        <form onSubmit={handleCreateSku} className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <Input placeholder="SKU (e.g. COFFEE-500G)" value={sku} onChange={(e) => setSku(e.target.value)} required />
          <Input placeholder="Product Name" value={name} onChange={(e) => setName(e.target.value)} required />
          <Input type="number" step="0.01" min="0" placeholder="Unit Cost (INR)" value={costRupees} onChange={(e) => setCostRupees(e.target.value)} required />
          <Input type="number" step="0.01" min="0" placeholder="Selling Price (INR)" value={priceRupees} onChange={(e) => setPriceRupees(e.target.value)} required />
          <Input type="number" min="0" placeholder="Opening Stock Qty" value={qty} onChange={(e) => setQty(e.target.value)} required />
          <Input type="number" min="0" placeholder="Reorder Level" value={reorder} onChange={(e) => setReorder(e.target.value)} required />
          <Input type="number" step="0.01" min="0" max="50" placeholder="GST %" value={gstPct} onChange={(e) => setGstPct(e.target.value)} />
          <div className="flex gap-2">
            <Input placeholder="Unit (pcs/kg)" value={unit} onChange={(e) => setUnit(e.target.value)} />
            <Button type="submit" disabled={submitting} className="shrink-0">
              {submitting ? "Saving..." : "Add SKU"}
            </Button>
          </div>
        </form>
      </Card>

      <Card className="p-5 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="relative flex-1 max-w-sm">
            <Search className="h-3.5 w-3.5 absolute left-3 top-3 text-muted-foreground" />
            <Input
              className="pl-8"
              placeholder="Search SKU or product name..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          <div className="flex flex-wrap gap-1.5">
            {[
              { label: "All", val: "" },
              { label: "Healthy", val: "healthy" },
              { label: "Low Stock", val: "low_stock" },
              { label: "Out of Stock", val: "out_of_stock" },
            ].map((f) => (
              <Button
                key={f.label}
                size="sm"
                variant={stockFilter === f.val ? "default" : "outline"}
                onClick={() => setStockFilter(f.val)}
              >
                {f.label}
              </Button>
            ))}
          </div>
        </div>

        {loading && items.length === 0 ? (
          <Skeleton className="h-40 w-full" />
        ) : items.length === 0 ? (
          <div className="py-10 text-center text-xs text-muted-foreground space-y-1.5 border border-dashed rounded-lg">
            <Boxes className="h-6 w-6 mx-auto opacity-60" />
            <p>No inventory SKUs match the current filter. Add your first product above.</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b text-left text-muted-foreground">
                  <th className="py-2 pr-3">SKU</th>
                  <th className="py-2 pr-3">Product</th>
                  <th className="py-2 pr-3 text-right">Cost</th>
                  <th className="py-2 pr-3 text-right">Price</th>
                  <th className="py-2 pr-3 text-right">GST</th>
                  <th className="py-2 pr-3 text-right">On Hand</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {items.map((item) => (
                  <React.Fragment key={item.id}>
                    <tr>
                      <td className="py-2.5 pr-3 font-mono font-semibold">{item.sku}</td>
                      <td className="py-2.5 pr-3">{item.name}</td>
                      <td className="py-2.5 pr-3 text-right">{formatINR(item.unit_cost_minor)}</td>
                      <td className="py-2.5 pr-3 text-right">{formatINR(item.selling_price_minor)}</td>
                      <td className="py-2.5 pr-3 text-right">{item.gst_rate_pct}%</td>
                      <td className="py-2.5 pr-3 text-right font-semibold">
                        {item.quantity_on_hand} {item.unit}
                      </td>
                      <td className="py-2.5 pr-3">
                        <Badge
                          variant={
                            item.stock_status === "out_of_stock"
                              ? "destructive"
                              : item.stock_status === "low_stock"
                              ? "warning"
                              : "income"
                          }
                        >
                          {item.stock_status.replace("_", " ")}
                        </Badge>
                      </td>
                      <td className="py-2.5 text-right">
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => {
                            setAdjustItemId(adjustItemId === item.id ? null : item.id);
                            setAdjustDelta("10");
                          }}
                        >
                          Adjust Stock
                        </Button>
                      </td>
                    </tr>
                    {adjustItemId === item.id && (
                      <tr className="bg-muted/30">
                        <td colSpan={8} className="p-3">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="text-xs font-medium">Stock delta (+/-) for {item.sku}:</span>
                            <Input
                              type="number"
                              className="w-28 h-8"
                              value={adjustDelta}
                              onChange={(e) => setAdjustDelta(e.target.value)}
                            />
                            <Input
                              placeholder="Reason / supplier note"
                              className="w-56 h-8"
                              value={adjustNotes}
                              onChange={(e) => setAdjustNotes(e.target.value)}
                            />
                            <Button size="sm" onClick={() => void handleStockAdjust(item.id)}>
                              Apply Adjustment
                            </Button>
                            <Button size="sm" variant="ghost" onClick={() => setAdjustItemId(null)}>
                              Cancel
                            </Button>
                          </div>
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card className="p-5 space-y-3">
        <h2 className="text-sm font-semibold flex items-center gap-1.5">
          <AlertTriangle className="h-4 w-4 text-primary" /> Recent Stock Movements
        </h2>
        {movements.length === 0 ? (
          <p className="text-xs text-muted-foreground">No inventory movements recorded yet.</p>
        ) : (
          <div className="divide-y text-xs">
            {movements.map((mv) => (
              <div key={mv.id} className="py-2 flex items-center justify-between gap-2">
                <div>
                  <span className="font-mono font-semibold mr-2">{mv.sku || "SKU"}</span>
                  <span>{mv.item_name}</span>
                  {mv.notes && <span className="text-muted-foreground ml-2">· {mv.notes}</span>}
                </div>
                <div className="flex items-center gap-2">
                  <Badge variant={mv.quantity_delta >= 0 ? "income" : "warning"}>
                    {mv.quantity_delta > 0 ? `+${mv.quantity_delta}` : mv.quantity_delta} ({mv.movement_type})
                  </Badge>
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
