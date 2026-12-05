"use client";

import * as React from "react";
import { ArrowLeft, ArrowRight, Loader2, ShieldCheck } from "lucide-react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { ApiError, workspaceApi, type AuthUser, type WorkspaceSummary, type WorkspaceType } from "@/lib/api";

const BUSINESS_CATEGORIES = [
  "Retail / Kirana Store",
  "Food & Beverage",
  "IT & Software Services",
  "Consulting & Freelance",
  "Wholesale & Distribution",
  "Healthcare & Pharmacy",
  "Manufacturing & Craft",
  "Other Business",
];

export function WorkspaceProfileStep({
  workspaceType,
  user,
  existingWorkspace,
  onBack,
  onSaved,
}: {
  workspaceType: WorkspaceType;
  user: AuthUser | null;
  existingWorkspace?: WorkspaceSummary | null;
  onBack: () => void;
  onSaved: (ws: WorkspaceSummary) => void;
}) {
  const defaultWsName =
    existingWorkspace?.name ||
    (workspaceType === "business"
      ? "My Business Finance"
      : workspaceType === "parent"
      ? "Family Oversight"
      : workspaceType === "minor"
      ? "My Minor Wallet"
      : "My Personal Finance");

  const [fullName, setFullName] = React.useState(
    user?.full_name && user.full_name !== "FinSight Member" && user.full_name !== "TENET Member"
      ? user.full_name
      : ""
  );
  const [email, setEmail] = React.useState(
    user?.email && !user.email.endsWith("@mobile.finsight.in") && !user.email.endsWith("@mobile.tenet.in")
      ? user.email
      : ""
  );
  const [workspaceName, setWorkspaceName] = React.useState(defaultWsName);
  const [businessCategory, setBusinessCategory] = React.useState(
    String(existingWorkspace?.profile_metadata?.business_category || BUSINESS_CATEGORIES[0])
  );
  const [gstin, setGstin] = React.useState(String(existingWorkspace?.profile_metadata?.gstin || ""));
  const [guardianNote, setGuardianNote] = React.useState(
    String(existingWorkspace?.profile_metadata?.parent_minor_note || "")
  );
  const [saving, setSaving] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (fullName.trim().length < 2) {
      setError("Please enter your full name (at least 2 characters).");
      return;
    }
    if (workspaceType === "business" && workspaceName.trim().length < 2) {
      setError("Please enter your business name.");
      return;
    }

    setSaving(true);
    try {
      const targetName =
        workspaceType === "business"
          ? workspaceName.trim()
          : workspaceName.trim() || `${fullName.trim()}'s ${workspaceType} Finance`;

      const res = await workspaceApi.onboardProfile({
        workspace_type: workspaceType,
        name: targetName,
        full_name: fullName.trim(),
        ...(workspaceType === "personal" && email.trim() ? { email: email.trim() } : {}),
        ...(workspaceType === "business"
          ? {
              business_category: businessCategory,
              ...(gstin.trim() ? { gstin: gstin.trim().toUpperCase() } : {}),
            }
          : {}),
        ...((workspaceType === "parent" || workspaceType === "minor") && guardianNote.trim()
          ? { guardian_or_minor_note: guardianNote.trim() }
          : {}),
        ...(existingWorkspace?.id ? { workspace_id: existingWorkspace.id } : {}),
        skip_default_account: true,
      });

      toast.success(`Profile saved for ${res.workspace.name}`);
      onSaved(res.workspace);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Could not save profile.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Card className="p-6 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-lg font-bold tracking-tight">
            {workspaceType === "business"
              ? "Business Workspace Profile"
              : workspaceType === "parent"
              ? "Parent / Guardian Profile"
              : workspaceType === "minor"
              ? "Child / Minor Profile"
              : "Personal Finance Profile"}
          </h2>
          <p className="text-xs text-muted-foreground">
            Verified mobile <strong className="text-foreground">{user?.phone_number || "verified"}</strong> is already linked—we only collect minimal workspace setup details.
          </p>
        </div>
        <Badge variant="outline" className="uppercase text-[10px]">
          Role: {workspaceType}
        </Badge>
      </div>

      {error && (
        <div role="alert" className="rounded-xl border border-destructive/40 bg-destructive/10 px-3.5 py-2.5 text-xs text-destructive">
          {error}
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div className="space-y-1.5">
            <label htmlFor="profile-fullname" className="text-xs font-semibold">
              {workspaceType === "business"
                ? "Owner Full Name"
                : workspaceType === "parent"
                ? "Parent / Guardian Name"
                : workspaceType === "minor"
                ? "Minor / Student Name"
                : "Full Name"}
            </label>
            <Input
              id="profile-fullname"
              required
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="Enter full name"
              className="h-10 rounded-xl"
            />
          </div>

          {workspaceType === "personal" && (
            <div className="space-y-1.5">
              <label htmlFor="profile-email" className="text-xs font-semibold">
                Email Address <span className="text-muted-foreground font-normal">(Optional)</span>
              </label>
              <Input
                id="profile-email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="name@example.com"
                className="h-10 rounded-xl"
              />
            </div>
          )}

          {workspaceType === "business" && (
            <div className="space-y-1.5">
              <label htmlFor="profile-bizname" className="text-xs font-semibold">
                Business Name
              </label>
              <Input
                id="profile-bizname"
                required
                value={workspaceName}
                onChange={(e) => setWorkspaceName(e.target.value)}
                placeholder="e.g. Sharma Kirana Store"
                className="h-10 rounded-xl"
              />
            </div>
          )}

          {(workspaceType === "parent" || workspaceType === "minor") && (
            <div className="space-y-1.5">
              <label htmlFor="profile-wsname" className="text-xs font-semibold">
                Workspace Label
              </label>
              <Input
                id="profile-wsname"
                required
                value={workspaceName}
                onChange={(e) => setWorkspaceName(e.target.value)}
                placeholder={workspaceType === "parent" ? "Verma Parent Oversight" : "Ananya Minor Wallet"}
                className="h-10 rounded-xl"
              />
            </div>
          )}
        </div>

        {workspaceType === "business" && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="space-y-1.5">
              <label htmlFor="profile-bizcat" className="text-xs font-semibold">
                Business Category
              </label>
              <select
                id="profile-bizcat"
                value={businessCategory}
                onChange={(e) => setBusinessCategory(e.target.value)}
                className="w-full h-10 rounded-xl border border-input bg-background px-3 text-xs"
              >
                {BUSINESS_CATEGORIES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-1.5">
              <label htmlFor="profile-gstin" className="text-xs font-semibold">
                GSTIN / Registration <span className="text-muted-foreground font-normal">(Optional)</span>
              </label>
              <Input
                id="profile-gstin"
                value={gstin}
                onChange={(e) => setGstin(e.target.value.toUpperCase())}
                placeholder="Optional GSTIN"
                className="h-10 rounded-xl font-mono text-xs"
              />
            </div>
          </div>
        )}

        {(workspaceType === "parent" || workspaceType === "minor") && (
          <div className="rounded-xl border border-border/80 bg-secondary/30 p-3.5 space-y-2 text-xs">
            <div className="flex items-center gap-1.5 font-semibold text-foreground">
              <ShieldCheck className="h-4 w-4 text-primary" />
              Authorized Family Linking
            </div>
            <p className="text-muted-foreground">
              After onboarding completes, you can invite or accept a Parent–Minor link under{" "}
              <strong>{workspaceType === "parent" ? "Linked Minors" : "Linked Parent"}</strong>. Neither party can view or spend from the other&apos;s private accounts without explicit consent.
            </p>
            <Input
              value={guardianNote}
              onChange={(e) => setGuardianNote(e.target.value)}
              placeholder="Optional family note (e.g. Monthly pocket money & school transport)"
              className="h-9 rounded-lg text-xs"
            />
          </div>
        )}

        <div className="flex items-center justify-between pt-2">
          <Button type="button" variant="outline" onClick={onBack} className="gap-1.5 rounded-xl">
            <ArrowLeft className="h-4 w-4" /> Back
          </Button>
          <Button type="submit" disabled={saving} className="gap-1.5 rounded-xl">
            {saving && <Loader2 className="h-4 w-4 animate-spin" />}
            Continue to Bank Selection
            <ArrowRight className="h-4 w-4" />
          </Button>
        </div>
      </form>
    </Card>
  );
}
