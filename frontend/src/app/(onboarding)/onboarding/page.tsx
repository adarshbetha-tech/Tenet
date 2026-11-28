"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  User,
  Users,
  Building2,
  UploadCloud,
  CheckCircle2,
  ArrowRight,
  ArrowLeft,
  Sparkles,
  PieChart,
  ShieldCheck,
  Zap,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { formatINR } from "@/lib/utils";

export default function OnboardingWizardPage() {
  const router = useRouter();
  const [currentStep, setCurrentStep] = React.useState<1 | 2 | 3>(1);

  // Step 1: Persona
  const [selectedPersona, setSelectedPersona] = React.useState<"personal" | "family" | "business">("personal");

  // Step 2: Data Source
  const [selectedSource, setSelectedSource] = React.useState<"sample_sbi" | "sample_hdfc" | "aa_sandbox">("sample_hdfc");

  // Step 3: First Budget
  const [diningBudget, setDiningBudget] = React.useState(15000);
  const [groceriesBudget, setGroceriesBudget] = React.useState(12000);
  const [shoppingBudget, setShoppingBudget] = React.useState(10000);

  const handleFinishOnboarding = () => {
    // Navigate straight to dashboard
    router.push("/dashboard");
  };

  return (
    <div className="min-h-screen bg-background text-foreground flex flex-col justify-between p-6">
      {/* Top Header */}
      <header className="max-w-4xl w-full mx-auto flex items-center justify-between pb-6 border-b border-border">
        <div className="flex items-center space-x-2.5">
          <div className="h-8 w-8 rounded-lg bg-primary flex items-center justify-center text-primary-foreground font-black text-sm shadow-fintech-glow">
            ₹
          </div>
          <span className="font-bold text-lg tracking-tight text-foreground">UPI-Smart Onboarding</span>
        </div>

        {/* Step Indicators */}
        <div className="flex items-center space-x-3 text-xs font-semibold">
          <span className={currentStep === 1 ? "text-primary font-bold" : "text-muted-foreground"}>
            1. Mode
          </span>
          <span className="text-muted-foreground">&rarr;</span>
          <span className={currentStep === 2 ? "text-primary font-bold" : "text-muted-foreground"}>
            2. Ingest
          </span>
          <span className="text-muted-foreground">&rarr;</span>
          <span className={currentStep === 3 ? "text-primary font-bold" : "text-muted-foreground"}>
            3. Budget
          </span>
        </div>
      </header>

      {/* Main Step Container */}
      <main className="max-w-2xl w-full mx-auto py-8">
        {/* STEP 1: Choose Persona */}
        {currentStep === 1 && (
          <div className="space-y-6 animate-in fade-in-50">
            <div className="text-center space-y-1">
              <span className="text-xs font-mono text-primary font-semibold uppercase">Step 1 of 3</span>
              <h2 className="text-2xl font-bold tracking-tight text-foreground">
                How do you plan to use UPI-Smart?
              </h2>
              <p className="text-xs text-muted-foreground">
                Select your primary financial mode. You can switch between roles at any time.
              </p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 pt-2">
              <button
                type="button"
                onClick={() => setSelectedPersona("personal")}
                className={`p-5 rounded-2xl border text-left space-y-3 transition-all ${
                  selectedPersona === "personal"
                    ? "border-primary bg-primary/5 ring-2 ring-primary/20 shadow-fintech-card"
                    : "border-border bg-card hover:bg-secondary/40"
                }`}
              >
                <div className="p-2.5 rounded-xl bg-indigo-500/10 text-indigo-500 w-fit">
                  <User className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="font-bold text-foreground text-sm">Personal</h3>
                  <p className="text-xs text-muted-foreground mt-0.5">
                    For young professionals & students tracking daily UPI payments & savings.
                  </p>
                </div>
              </button>

              <button
                type="button"
                onClick={() => setSelectedPersona("family")}
                className={`p-5 rounded-2xl border text-left space-y-3 transition-all ${
                  selectedPersona === "family"
                    ? "border-primary bg-primary/5 ring-2 ring-primary/20 shadow-fintech-card"
                    : "border-border bg-card hover:bg-secondary/40"
                }`}
              >
                <div className="p-2.5 rounded-xl bg-emerald-500/10 text-emerald-500 w-fit">
                  <Users className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="font-bold text-foreground text-sm">Family Care</h3>
                  <p className="text-xs text-muted-foreground mt-0.5">
                    For parents setting teen pocket money allowances & micro-purchase approvals.
                  </p>
                </div>
              </button>

              <button
                type="button"
                onClick={() => setSelectedPersona("business")}
                className={`p-5 rounded-2xl border text-left space-y-3 transition-all ${
                  selectedPersona === "business"
                    ? "border-primary bg-primary/5 ring-2 ring-primary/20 shadow-fintech-card"
                    : "border-border bg-card hover:bg-secondary/40"
                }`}
              >
                <div className="p-2.5 rounded-xl bg-amber-500/10 text-amber-500 w-fit">
                  <Building2 className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="font-bold text-foreground text-sm">Small Business</h3>
                  <p className="text-xs text-muted-foreground mt-0.5">
                    For Kirana stores & MSMEs tracking sales, Udhar ledgers, and GST invoices.
                  </p>
                </div>
              </button>
            </div>

            <div className="flex justify-end pt-4">
              <Button onClick={() => setCurrentStep(2)} size="sm">
                Next: Connect Data Source <ArrowRight className="w-3.5 h-3.5 ml-1.5" />
              </Button>
            </div>
          </div>
        )}

        {/* STEP 2: Add First Data Source */}
        {currentStep === 2 && (
          <div className="space-y-6 animate-in fade-in-50">
            <div className="text-center space-y-1">
              <span className="text-xs font-mono text-primary font-semibold uppercase">Step 2 of 3</span>
              <h2 className="text-2xl font-bold tracking-tight text-foreground">
                Connect your first data source
              </h2>
              <p className="text-xs text-muted-foreground">
                We never ask for UPI PINs or netbanking passwords. Choose a sample feed or upload a statement.
              </p>
            </div>

            <div className="space-y-3 pt-2">
              <label
                onClick={() => setSelectedSource("sample_hdfc")}
                className={`p-4 rounded-xl border flex items-center justify-between cursor-pointer transition-all ${
                  selectedSource === "sample_hdfc"
                    ? "border-primary bg-primary/5 ring-1 ring-primary"
                    : "border-border bg-card hover:bg-secondary/40"
                }`}
              >
                <div className="flex items-center space-x-3">
                  <div className="p-2 rounded-lg bg-indigo-500/10 text-indigo-500">
                    <UploadCloud className="w-4 h-4" />
                  </div>
                  <div>
                    <p className="text-sm font-bold text-foreground">Load Sample HDFC Statement</p>
                    <p className="text-xs text-muted-foreground">Pre-loaded with Swiggy, Zomato, Salary, and Netflix payments</p>
                  </div>
                </div>
                <Badge variant={selectedSource === "sample_hdfc" ? "income" : "secondary"}>Recommended</Badge>
              </label>

              <label
                onClick={() => setSelectedSource("sample_sbi")}
                className={`p-4 rounded-xl border flex items-center justify-between cursor-pointer transition-all ${
                  selectedSource === "sample_sbi"
                    ? "border-primary bg-primary/5 ring-1 ring-primary"
                    : "border-border bg-card hover:bg-secondary/40"
                }`}
              >
                <div className="flex items-center space-x-3">
                  <div className="p-2 rounded-lg bg-emerald-500/10 text-emerald-500">
                    <UploadCloud className="w-4 h-4" />
                  </div>
                  <div>
                    <p className="text-sm font-bold text-foreground">Load Sample SBI Statement</p>
                    <p className="text-xs text-muted-foreground">Pre-loaded with UPI P2P, rent, utilities, and Amazon purchases</p>
                  </div>
                </div>
                <Badge variant={selectedSource === "sample_sbi" ? "income" : "secondary"}>Sample</Badge>
              </label>

              <label
                onClick={() => setSelectedSource("aa_sandbox")}
                className={`p-4 rounded-xl border flex items-center justify-between cursor-pointer transition-all ${
                  selectedSource === "aa_sandbox"
                    ? "border-primary bg-primary/5 ring-1 ring-primary"
                    : "border-border bg-card hover:bg-secondary/40"
                }`}
              >
                <div className="flex items-center space-x-3">
                  <div className="p-2 rounded-lg bg-amber-500/10 text-amber-500">
                    <Zap className="w-4 h-4" />
                  </div>
                  <div>
                    <p className="text-sm font-bold text-foreground">Account Aggregator Sandbox</p>
                    <p className="text-xs text-muted-foreground">Test simulated open-banking NBFC consent handle</p>
                  </div>
                </div>
                <Badge variant="secondary">Sandbox</Badge>
              </label>
            </div>

            <div className="flex justify-between pt-4">
              <Button variant="outline" size="sm" onClick={() => setCurrentStep(1)}>
                <ArrowLeft className="w-3.5 h-3.5 mr-1.5" /> Back
              </Button>
              <Button size="sm" onClick={() => setCurrentStep(3)}>
                Next: Set Initial Budgets <ArrowRight className="w-3.5 h-3.5 ml-1.5" />
              </Button>
            </div>
          </div>
        )}

        {/* STEP 3: Set First Budget */}
        {currentStep === 3 && (
          <div className="space-y-6 animate-in fade-in-50">
            <div className="text-center space-y-1">
              <span className="text-xs font-mono text-primary font-semibold uppercase">Step 3 of 3</span>
              <h2 className="text-2xl font-bold tracking-tight text-foreground">
                Set your first monthly budgets
              </h2>
              <p className="text-xs text-muted-foreground">
                Pre-filled with healthy Indian city benchmarks. You can customize anytime.
              </p>
            </div>

            <Card className="p-6 space-y-4">
              <div className="space-y-3 text-xs">
                <div>
                  <div className="flex justify-between items-center mb-1">
                    <span className="font-semibold text-foreground">Food & Dining (Swiggy / Zomato / Cafes)</span>
                    <span className="font-mono font-bold text-foreground">{formatINR(diningBudget)}</span>
                  </div>
                  <Input
                    type="number"
                    value={diningBudget}
                    onChange={(e) => setDiningBudget(Number(e.target.value))}
                    className="font-mono text-xs"
                  />
                </div>

                <div>
                  <div className="flex justify-between items-center mb-1">
                    <span className="font-semibold text-foreground">Groceries & Essentials (Zepto / Blinkit)</span>
                    <span className="font-mono font-bold text-foreground">{formatINR(groceriesBudget)}</span>
                  </div>
                  <Input
                    type="number"
                    value={groceriesBudget}
                    onChange={(e) => setGroceriesBudget(Number(e.target.value))}
                    className="font-mono text-xs"
                  />
                </div>

                <div>
                  <div className="flex justify-between items-center mb-1">
                    <span className="font-semibold text-foreground">Shopping & E-Commerce (Amazon / Flipkart)</span>
                    <span className="font-mono font-bold text-foreground">{formatINR(shoppingBudget)}</span>
                  </div>
                  <Input
                    type="number"
                    value={shoppingBudget}
                    onChange={(e) => setShoppingBudget(Number(e.target.value))}
                    className="font-mono text-xs"
                  />
                </div>
              </div>
            </Card>

            <div className="flex justify-between pt-4">
              <Button variant="outline" size="sm" onClick={() => setCurrentStep(2)}>
                <ArrowLeft className="w-3.5 h-3.5 mr-1.5" /> Back
              </Button>
              <Button size="sm" onClick={handleFinishOnboarding}>
                Launch Financial Cockpit <ArrowRight className="w-3.5 h-3.5 ml-1.5" />
              </Button>
            </div>
          </div>
        )}
      </main>

      {/* Footer */}
      <footer className="text-center text-xs text-muted-foreground pt-6 border-t border-border">
        UPI-Smart &bull; DPDP Act 2023 Aligned &bull; Bank Grade Zero-Knowledge Architecture
      </footer>
    </div>
  );
}
