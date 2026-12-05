"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  Loader2,
  MessageSquareCode,
  ShieldCheck,
  Smartphone,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { ThemeToggle } from "@/components/ui/theme-toggle";
import { BrandLogo } from "@/components/ui/brand-logo";
import { OtpInputBoxes } from "@/components/auth/otp-input";
import { useAuth } from "@/components/providers/auth-provider";
import { ApiError, authApi } from "@/lib/api";

export function UnifiedMobileAuth({ mode = "login" }: { mode?: "login" | "register" }) {
  const isRegister = mode === "register";
  const router = useRouter();
  const searchParams = useSearchParams();
  const { refreshSession, status, user, workspaces } = useAuth();

  const initialPhone = (searchParams.get("phone") || "").replace(/\D/g, "").slice(0, 10);
  const [fullName, setFullName] = React.useState("");
  const [phoneDigits, setPhoneDigits] = React.useState(initialPhone);
  const [step, setStep] = React.useState<"phone" | "otp">("phone");
  const [challengeId, setChallengeId] = React.useState("");
  const [maskedPhone, setMaskedPhone] = React.useState("");
  const [otpCode, setOtpCode] = React.useState("");
  const [requiresTotp, setRequiresTotp] = React.useState(false);
  const [totpCode, setTotpCode] = React.useState("");
  const [resendSeconds, setResendSeconds] = React.useState(0);
  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const skipAutoRedirectRef = React.useRef(false);

  const reason = searchParams.get("reason");
  const nextPath = searchParams.get("next");
  const safeNext =
    nextPath && nextPath.startsWith("/") && !nextPath.startsWith("//")
      ? nextPath
      : null;

  React.useEffect(() => {
    if (status === "authenticated" && !skipAutoRedirectRef.current) {
      if (user?.onboarding_status === "in_progress" || workspaces.length === 0) {
        router.replace("/onboarding");
      } else {
        router.replace(safeNext || "/select-workspace");
      }
    }
  }, [status, router, safeNext, user, workspaces.length]);

  React.useEffect(() => {
    if (resendSeconds <= 0) return;
    const timer = window.setTimeout(() => setResendSeconds((s) => s - 1), 1000);
    return () => window.clearTimeout(timer);
  }, [resendSeconds]);

  const reasonBanner =
    reason === "session_expired"
      ? "Your session has expired. Verify your mobile number to continue."
      : reason === "logged_out"
      ? "You have been securely signed out."
      : reason === "auth_required"
      ? "Verify your mobile number to access your FinSight financial workspace."
      : null;

  const sendOtp = async () => {
    setError(null);
    const trimmedName = fullName.trim();
    if (isRegister && trimmedName.length < 2) {
      setError("Please enter your full name (at least 2 characters).");
      return;
    }
    const cleaned = phoneDigits.replace(/\D/g, "");
    if (!/^[6-9]\d{9}$/.test(cleaned)) {
      setError("Enter a valid 10-digit Indian mobile number starting with 6–9.");
      return;
    }

    setLoading(true);
    try {
      const res = isRegister
        ? await authApi.requestUnifiedOtp({
            phone_number: cleaned,
            full_name: trimmedName,
          })
        : await authApi.requestOtp({
            phone_number: cleaned,
            purpose: "login",
          });
      const cid = res.challenge_id || res.challenge_token;
      setChallengeId(cid);
      setMaskedPhone(res.masked_phone);
      setOtpCode("");
      setTotpCode("");
      setRequiresTotp(false);
      setResendSeconds(res.resend_available_in_seconds ?? 60);
      setStep("otp");
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Unable to send OTP. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  const handleResendOtp = async () => {
    setError(null);
    const cleaned = phoneDigits.replace(/\D/g, "");
    if (!challengeId || !/^[6-9]\d{9}$/.test(cleaned)) {
      await sendOtp();
      return;
    }

    setLoading(true);
    try {
      const res = await authApi.resendOtp({
        challenge_id: challengeId,
        challenge_token: challengeId,
        phone_number: cleaned,
        purpose: isRegister ? "unified" : "login",
      });
      setResendSeconds(res.resend_available_in_seconds ?? 60);
    } catch (err) {
      if (err instanceof ApiError && (err.status === 400 || err.status === 404 || err.status === 409)) {
        setLoading(false);
        await sendOtp();
        return;
      }
      setError(err instanceof ApiError ? err.detail : "Unable to resend OTP. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  const handleRequestSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    await sendOtp();
  };

  const handleVerifySubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (otpCode.length !== 6) {
      setError("Please enter the 6-digit verification OTP.");
      return;
    }
    if (requiresTotp && totpCode.trim().length < 6) {
      setError("Please enter your 6-digit Authenticator MFA code.");
      return;
    }

    setLoading(true);
    try {
      skipAutoRedirectRef.current = true;
      const cleaned = phoneDigits.replace(/\D/g, "");
      const res = isRegister
        ? await authApi.verifyUnifiedOtp({
            phone_number: cleaned,
            challenge_id: challengeId,
            challenge_token: challengeId,
            otp_code: otpCode,
            full_name: fullName.trim(),
            ...(requiresTotp ? { totp_code: totpCode.trim() } : {}),
          })
        : await authApi.verifyOtpLogin({
            phone_number: cleaned,
            challenge_id: challengeId,
            challenge_token: challengeId,
            otp_code: otpCode,
            ...(requiresTotp ? { totp_code: totpCode.trim() } : {}),
          });
      await refreshSession();

      const needsOnboarding =
        Boolean(res.is_new_user) ||
        res.user?.onboarding_status === "in_progress" ||
        res.workspaces.length === 0;

      if (needsOnboarding) {
        router.push("/onboarding");
      } else {
        router.push(safeNext || "/select-workspace");
      }
      router.refresh();
    } catch (err) {
      skipAutoRedirectRef.current = false;
      if (err instanceof ApiError && err.status === 403 && /totp|mfa/i.test(err.detail)) {
        setRequiresTotp(true);
      }
      setError(err instanceof ApiError ? err.detail : "Invalid or expired OTP. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-background text-foreground flex flex-col justify-between p-4 sm:p-8">
      <div className="max-w-md w-full mx-auto flex items-center justify-between">
        <Link
          href="/"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Home
        </Link>
        <ThemeToggle />
      </div>

      <Card className="max-w-md w-full mx-auto p-6 sm:p-8 space-y-6 my-8 shadow-2xl rounded-2xl border-border/90 bg-card/95">
        <div className="space-y-2 text-center">
          <div className="mx-auto flex justify-center">
            <BrandLogo size="lg" />
          </div>
          <p className="text-[10px] font-semibold tracking-[0.2em] uppercase text-primary">
            Mobile OTP Verification
          </p>
          <h1 className="text-2xl font-bold tracking-tight">
            {step === "phone"
              ? isRegister
                ? "Create Your Account"
                : "Welcome Back"
              : "Verify 6-Digit OTP"}
          </h1>
          <p className="text-xs text-muted-foreground">
            {step === "phone"
              ? isRegister
                ? "Enter your full name and 10-digit Indian mobile number to get started with FinSight."
                : "Enter your registered 10-digit Indian mobile number to sign in to FinSight."
              : `Enter the 6-digit verification code sent to ${maskedPhone || `+91 ${phoneDigits}`}`}
          </p>
        </div>

        {reasonBanner && (
          <div
            role="status"
            className="rounded-xl border border-amber-500/30 bg-amber-500/10 px-3.5 py-2.5 text-xs text-amber-500"
          >
            {reasonBanner}
          </div>
        )}

        {error && (
          <div
            role="alert"
            className="rounded-xl border border-destructive/40 bg-destructive/10 px-3.5 py-2.5 text-xs text-destructive flex items-start gap-2"
          >
            <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
        )}

        {step === "phone" ? (
          <form onSubmit={handleRequestSubmit} className="space-y-4" noValidate>
            {isRegister && (
              <div className="space-y-1.5">
                <label htmlFor="full-name" className="text-xs font-semibold text-foreground">
                  Full Name
                </label>
                <Input
                  id="full-name"
                  name="full_name"
                  type="text"
                  autoComplete="name"
                  maxLength={150}
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Enter your full name"
                  className="h-11 rounded-xl text-sm"
                />
              </div>
            )}

            <div className="space-y-1.5">
              <label htmlFor="mobile-phone" className="text-xs font-semibold text-foreground">
                Mobile Number
              </label>
              <div className="flex items-center gap-2">
                <div className="h-11 px-3 rounded-xl border border-border bg-secondary/60 flex items-center gap-1.5 text-xs font-mono font-semibold text-foreground shrink-0">
                  <Smartphone className="h-3.5 w-3.5 text-primary" />
                  <span>+91</span>
                </div>
                <Input
                  id="mobile-phone"
                  name="phone_number"
                  type="tel"
                  inputMode="numeric"
                  autoComplete="tel-national"
                  maxLength={16}
                  required
                  value={phoneDigits}
                  onChange={(e) => {
                    let digits = e.target.value.replace(/\D/g, "");
                    if (digits.length === 12 && digits.startsWith("91")) {
                      digits = digits.slice(2);
                    } else if (digits.length === 11 && digits.startsWith("0")) {
                      digits = digits.slice(1);
                    }
                    setPhoneDigits(digits.slice(0, 10));
                  }}
                  placeholder="Enter 10-digit mobile number"
                  className="h-11 rounded-xl font-mono text-sm tracking-wide placeholder:font-sans placeholder:tracking-normal"
                />
              </div>
              <p className="text-[11px] text-muted-foreground">
                {isRegister
                  ? "Your FinSight account is created only after verifying the 6-digit SMS OTP."
                  : "Enter your verified mobile number to receive a 6-digit SMS login OTP."}
              </p>
            </div>

            <Button type="submit" className="w-full h-11 rounded-xl font-semibold gap-2" disabled={loading}>
              {loading ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Sending Verification OTP...
                </>
              ) : (
                <>
                  Continue
                  <ArrowRight className="h-4 w-4" />
                </>
              )}
            </Button>
          </form>
        ) : (
          <form onSubmit={handleVerifySubmit} className="space-y-5" noValidate>
            <div className="rounded-xl border border-primary/25 bg-primary/5 px-3.5 py-2.5 flex items-start gap-2 text-xs text-muted-foreground">
              <MessageSquareCode className="h-4 w-4 text-primary shrink-0 mt-0.5" />
              <p>
                A 6-digit OTP was sent to <strong className="text-foreground">{maskedPhone || `+91 ${phoneDigits}`}</strong>.
                It expires in 10 minutes.
              </p>
            </div>

            <OtpInputBoxes value={otpCode} onChange={setOtpCode} disabled={loading} />

            {requiresTotp && (
              <div className="space-y-1.5">
                <label htmlFor="unified-totp" className="text-xs font-semibold text-foreground">
                  Authenticator MFA Code
                </label>
                <Input
                  id="unified-totp"
                  name="totp_code"
                  type="text"
                  inputMode="numeric"
                  maxLength={6}
                  value={totpCode}
                  onChange={(e) => setTotpCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
                  placeholder="Enter 6-digit authenticator code"
                  className="h-11 rounded-xl font-mono text-sm tracking-widest"
                />
              </div>
            )}

            <div className="flex items-center justify-between text-xs">
              <button
                type="button"
                onClick={() => {
                  setStep("phone");
                  setOtpCode("");
                  setTotpCode("");
                  setRequiresTotp(false);
                  setError(null);
                }}
                className="text-muted-foreground hover:text-foreground underline"
              >
                Change mobile number
              </button>

              {resendSeconds > 0 ? (
                <span className="text-muted-foreground font-mono">
                  Resend in {resendSeconds}s
                </span>
              ) : (
                <button
                  type="button"
                  onClick={() => void handleResendOtp()}
                  disabled={loading}
                  className="text-primary font-semibold hover:underline"
                >
                  Resend OTP
                </button>
              )}
            </div>

            <Button type="submit" className="w-full h-11 rounded-xl font-semibold gap-2" disabled={loading}>
              {loading ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Verifying...
                </>
              ) : (
                <>
                  Verify &amp; Continue
                  <ArrowRight className="h-4 w-4" />
                </>
              )}
            </Button>
          </form>
        )}

        <div className="pt-4 border-t border-border/80 flex items-center justify-between text-xs text-muted-foreground">
          <span className="inline-flex items-center gap-1.5">
            <ShieldCheck className="h-3.5 w-3.5 text-primary" />
            OTP + Session Protected
          </span>
          <span className="font-brand font-semibold text-foreground">FinSight</span>
        </div>
      </Card>

      <p className="text-center text-[11px] text-muted-foreground">
        <span className="font-brand font-semibold text-foreground">FinSight</span> &bull;{" "}
        <Link href="/privacy" className="hover:underline">Privacy</Link> &bull;{" "}
        <Link href="/terms" className="hover:underline">Terms</Link>
      </p>
    </div>
  );
}
