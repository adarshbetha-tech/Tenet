"use client";

import * as React from "react";
import {
  Tags,
  Plus,
  Play,
  Sparkles,
  ArrowRight,
  ShieldCheck,
  CheckCircle2,
  Trash2,
  SlidersHorizontal,
  Layers,
  Search,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";

interface CategoryItem {
  id: string;
  name: string;
  color: string;
  subcategories?: string[];
}

interface MerchantRuleItem {
  id: string;
  pattern: string;
  type: "vpa" | "contains" | "exact";
  category: string;
  priority: number;
}

export default function CategoriesAndRulesPage() {
  const [categories, setCategories] = React.useState<CategoryItem[]>([
    { id: "1", name: "Food & Dining", color: "#F43F5E", subcategories: ["Swiggy / Zomato", "Restaurants", "Tea & Coffee"] },
    { id: "2", name: "Groceries & Essentials", color: "#10B981", subcategories: ["Zepto", "Blinkit", "BigBasket", "Supermarkets"] },
    { id: "3", name: "Shopping & E-Commerce", color: "#8B5CF6", subcategories: ["Amazon", "Flipkart", "Clothing", "Electronics"] },
    { id: "4", name: "Transport & Travel", color: "#3B82F6", subcategories: ["Uber / Ola", "Fuel / Petrol", "IRCTC Trains"] },
    { id: "5", name: "Bills & Utilities", color: "#F59E0B", subcategories: ["Electricity / BESCOM", "Mobile Recharge", "WiFi"] },
    { id: "6", name: "Housing & Rent", color: "#6366F1", subcategories: ["House Rent", "Society Maintenance"] },
    { id: "7", name: "Health & Medical", color: "#14B8A6", subcategories: ["Apollo Pharmacy", "Doctor Consultations"] },
    { id: "8", name: "Entertainment & OTT", color: "#EC4899", subcategories: ["Netflix", "Spotify", "BookMyShow"] },
  ]);

  const [rules, setRules] = React.useState<MerchantRuleItem[]>([
    { id: "r1", pattern: "swiggy@icici", type: "vpa", category: "Food & Dining", priority: 1 },
    { id: "r2", pattern: "techcorp@hdfcbank", type: "vpa", category: "Salary & Income", priority: 1 },
    { id: "r3", pattern: "amazonpay", type: "contains", category: "Shopping & E-Commerce", priority: 2 },
    { id: "r4", pattern: "bescom", type: "contains", category: "Bills & Utilities", priority: 2 },
    { id: "r5", pattern: "hpcl", type: "contains", category: "Transport & Travel", priority: 3 },
  ]);

  // Test bench state
  const [testPayee, setTestPayee] = React.useState("Swiggy");
  const [testVpa, setTestVpa] = React.useState("swiggy@icici");
  const [testDescription, setTestDescription] = React.useState("UPI/432190881290/PAYTO/swiggy@icici");
  const [testResult, setTestResult] = React.useState<any | null>({
    category: "Food & Dining",
    confidence: "100%",
    layer: "Layer 1: User Rule (VPA Match)",
    matched_pattern: "swiggy@icici",
    explanation: "Matched User Priority Rule #1 for exact VPA pattern 'swiggy@icici'.",
  });

  // Run test bench simulation
  const runTestBench = () => {
    const combined = `${testPayee} ${testVpa} ${testDescription}`.toLowerCase();
    // Check user rules
    const matchedRule = rules.find((r) => combined.includes(r.pattern.toLowerCase()));
    if (matchedRule) {
      setTestResult({
        category: matchedRule.category,
        confidence: "100%",
        layer: `Layer 1: User Priority Rule (${matchedRule.type.toUpperCase()})`,
        matched_pattern: matchedRule.pattern,
        explanation: `Direct match against your custom rule pattern '${matchedRule.pattern}' with highest precedence.`,
      });
      return;
    }

    // Check Indian keywords
    if (combined.includes("zomato") || combined.includes("burger")) {
      setTestResult({
        category: "Food & Dining",
        confidence: "95%",
        layer: "Layer 2: Built-in Indian Keyword Rule",
        matched_pattern: "keyword_food",
        explanation: "Matched high-confidence Indian merchant dictionary for dining & takeout.",
      });
      return;
    }

    // Fallback to ML
    setTestResult({
      category: "Shopping & E-Commerce",
      confidence: "82%",
      layer: "Layer 3: Scikit-learn TF-IDF + Classifier",
      matched_pattern: "tfidf_ngram_similarity",
      explanation: "Predicted using character n-gram TF-IDF vectorizer trained on Indian transaction corpus.",
    });
  };

  return (
    <div className="space-y-8 animate-in fade-in-50 duration-300">
      {/* Top Header */}
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-foreground">Categories & Merchant Rules</h1>
        <p className="text-xs text-muted-foreground mt-0.5">
          Configure hierarchical categories, custom VPA rules with priority, and test categorization logic.
        </p>
      </div>

      {/* Test-A-Rule Interactive Sandbox Bench */}
      <Card className="p-6 bg-gradient-to-r from-card via-secondary/20 to-card border shadow-fintech-card space-y-4">
        <div className="flex items-center justify-between pb-3 border-b">
          <div className="flex items-center space-x-2">
            <Sparkles className="w-5 h-5 text-indigo-500" />
            <div>
              <h2 className="text-base font-bold text-foreground">Test-a-Rule Tool Bench</h2>
              <p className="text-xs text-muted-foreground">Live simulation of the 4-layer categorization pipeline</p>
            </div>
          </div>
          <Badge variant="upi">Layer 1 &rarr; Layer 2 &rarr; Layer 3 ML</Badge>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <div>
            <label className="text-[11px] font-semibold text-muted-foreground uppercase">Payee / Merchant</label>
            <Input
              value={testPayee}
              onChange={(e) => setTestPayee(e.target.value)}
              placeholder="e.g. Swiggy"
              className="text-xs mt-1"
            />
          </div>
          <div>
            <label className="text-[11px] font-semibold text-muted-foreground uppercase">VPA Address</label>
            <Input
              value={testVpa}
              onChange={(e) => setTestVpa(e.target.value)}
              placeholder="e.g. swiggy@icici"
              className="text-xs mt-1"
            />
          </div>
          <div>
            <label className="text-[11px] font-semibold text-muted-foreground uppercase">Narration / Description</label>
            <Input
              value={testDescription}
              onChange={(e) => setTestDescription(e.target.value)}
              placeholder="e.g. UPI/432190881290/PAYTO/..."
              className="text-xs mt-1"
            />
          </div>
        </div>

        <div className="flex justify-end pt-1">
          <Button size="sm" onClick={runTestBench} className="text-xs">
            <Play className="w-3.5 h-3.5 mr-1.5 fill-current" /> Run Test Pipeline
          </Button>
        </div>

        {/* Live Result Output */}
        {testResult && (
          <div className="p-4 rounded-xl bg-background border space-y-2 mt-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center space-x-2">
                <span className="text-xs text-muted-foreground">Resolved Category:</span>
                <span className="text-sm font-bold text-foreground bg-secondary px-2.5 py-1 rounded-md border border-border">
                  {testResult.category}
                </span>
              </div>
              <div className="flex items-center space-x-2 text-xs">
                <span className="text-muted-foreground">Confidence:</span>
                <span className="font-bold text-emerald-500 font-mono">{testResult.confidence}</span>
                <span className="text-muted-foreground">&bull;</span>
                <span className="font-mono text-primary font-medium">{testResult.layer}</span>
              </div>
            </div>
            <p className="text-xs text-muted-foreground pt-1 border-t">
              💡 {testResult.explanation}
            </p>
          </div>
        )}
      </Card>

      {/* Grid: Categories Hierarchy vs Merchant Rules */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Category Hierarchy */}
        <Card className="p-6 space-y-4">
          <div className="flex items-center justify-between pb-3 border-b">
            <div>
              <h2 className="text-base font-bold text-foreground">Category Hierarchy</h2>
              <p className="text-xs text-muted-foreground">Parent categories and subcategory grouping</p>
            </div>
          </div>

          <div className="space-y-3">
            {categories.map((cat) => (
              <div key={cat.id} className="p-3 rounded-xl bg-secondary/30 border border-border/80 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-sm text-foreground flex items-center">
                    <span className="w-2.5 h-2.5 rounded-full mr-2" style={{ backgroundColor: cat.color }} />
                    {cat.name}
                  </span>
                  <span className="text-[10px] text-muted-foreground font-mono">
                    {cat.subcategories?.length || 0} subcategories
                  </span>
                </div>
                {cat.subcategories && (
                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {cat.subcategories.map((sub) => (
                      <span
                        key={sub}
                        className="text-[11px] px-2 py-0.5 rounded bg-background border border-border text-muted-foreground"
                      >
                        {sub}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        </Card>

        {/* User Priority Rules */}
        <Card className="p-6 space-y-4">
          <div className="flex items-center justify-between pb-3 border-b">
            <div>
              <h2 className="text-base font-bold text-foreground">Priority Merchant Rules</h2>
              <p className="text-xs text-muted-foreground">Auto-override rules saved from transaction corrections</p>
            </div>
            <Badge variant="secondary">{rules.length} Rules Active</Badge>
          </div>

          <div className="divide-y divide-border/60">
            {rules.map((rule) => (
              <div key={rule.id} className="py-3 flex items-center justify-between">
                <div>
                  <div className="flex items-center space-x-2">
                    <span className="font-mono text-xs font-semibold text-foreground">
                      {rule.pattern}
                    </span>
                    <Badge variant="outline" className="text-[10px] uppercase">
                      {rule.type}
                    </Badge>
                  </div>
                  <p className="text-xs text-muted-foreground mt-0.5">
                    Maps to <span className="font-semibold text-foreground">{rule.category}</span>
                  </p>
                </div>
                <div className="flex items-center space-x-2">
                  <span className="text-[10px] font-mono text-muted-foreground">
                    Priority {rule.priority}
                  </span>
                  <Button
                    variant="ghost"
                    size="icon"
                    onClick={() => setRules(rules.filter((r) => r.id !== rule.id))}
                    className="h-7 w-7 text-muted-foreground hover:text-rose-500"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </Button>
                </div>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
