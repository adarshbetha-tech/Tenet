"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  AlertCircle,
  ArrowLeft,
  Loader2,
  MessageSquareCode,
  ShieldCheck,
  Smartphone,
  User,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { ThemeToggle } from "@/components/ui/theme-toggle";
import { BrandLogo } from "@/components/ui/brand-logo";
import { SafeCubesBackground } from "@/components/ui/safe-cubes-bg";
import { OtpInputBoxes } from "@/components/auth/otp-input";
import { useAuth } from "@/components/providers/auth-provider";
import { ApiError, authApi } from "@/lib/api";

function RegisterFormContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { refreshSession, status } = useAuth();

  const initialPhone = (searchParams.get("phone") || "").replace(/\D/g, "").slice(0, 10);

  const [fullName, setFullName] = React.useState("");
  const [phoneDigits, setPhoneDigits] = React.useState(initialPhone);
  const [acceptedTerms, setAcceptedTerms] = React.useState(false);

  const [step, setStep] = React.useState<"details" | "otp">("details");
  const [challengeId, setChallengeId] = React.useState("");
  const [maskedPhone, setMaskedPhone] = React.useState("");
  const [otpCode, setOtpCode] = React.useState("");
  const [resendSeconds, setResendSeconds] = React.useState(0);

  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const skipAutoRedirectRef = React.useRef(false);

  React.useEffect(() => {
    if (status === "authenticated" && !skipAutoRedirectRef.current) {
      router.replace("/dashboard");
    }
  }, [status, router]);

  React.useEffect(() => {
    if (resendSeconds <= 0) return;
    const timer = window.setTimeout(() => setResendSeconds((s) => s - 1), 1000);
    return () => window.clearTimeout(timer);
  }, [resendSeconds]);

  const sendOtp = async () => {
    setError(null);
    if (fullName.trim().length < 2) {
      setError("Please enter your full name (at least 2 characters).");
      return;
    }
    const cleaned = phoneDigits.replace(/\D/g, "");
    if (!/^[6-9]\d{9}$/.test(cleaned)) {
      setError("Enter a valid 10-digit Indian mobile number.");
      return;
    }
    if (!acceptedTerms) {
      setError("Please accept the Terms of Use and Privacy Policy to continue.");
      return;
    }

    setLoading(true);
    try {
      const res = await authApi.requestOtp({
        phone_number: cleaned,
        purpose: "register",
      });
      const cid = res.challenge_id || res.challenge_token;
      setChallengeId(cid);
      setMaskedPhone(res.masked_phone);
      setOtpCode("");
      setResendSeconds(res.resend_available_in_seconds ?? 60);
      setStep("otp");
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Could not send OTP. Please try again.");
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
        purpose: "register",
      });
      setResendSeconds(res.resend_available_in_seconds ?? 60);
    } catch (err) {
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
      setError("Please enter the 6-digit OTP.");
      return;
    }

    setLoading(true);
    try {
      skipAutoRedirectRef.current = true;
      await authApi.verifyOtpRegister({
        full_name: fullName.trim(),
        phone_number: phoneDigits.replace(/\D/g, ""),
        challenge_id: challengeId,
        challenge_token: challengeId,
        otp_code: otpCode,
      });
      await refreshSession();
      router.push("/onboarding");
      router.refresh();
    } catch (err) {
      skipAutoRedirectRef.current = false;
      setError(err instanceof ApiError ? err.detail : "Unable to verify OTP. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="relative min-h-screen bg-background text-foreground flex flex-col justify-between p-4 sm:p-8 overflow-hidden">
      <SafeCubesBackground fixed />
      <div className="relative z-10 max-w-md w-full mx-auto flex items-center justify-between">
        <Link
          href="/"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Home
        </Link>
        <ThemeToggle />
      </div>

      <Card className="relative z-10 max-w-md w-full mx-auto p-6 sm:p-8 space-y-5 my-6 shadow-2xl rounded-2xl border-border/90 bg-card/95 backdrop-blur-md animate-auth-enter">
        <div className="space-y-1.5 text-center">
          <div className="mx-auto flex justify-center">
            <BrandLogo size="lg" />
          </div>
          <h1 className="text-2xl font-bold tracking-tight">
            {step === "details" ? (
              <>
                Join <span className="font-brand">FinSight</span>
              </>
            ) : (
              "Verify Mobile Number"
            )}
          </h1>
          <p className="text-xs text-muted-foreground">
            {step === "details"
              ? "Sign up quickly using your mobile number and a 6-digit OTP."
              : `Enter the 6-digit verification code sent to ${maskedPhone || `+91 ${phoneDigits}`}`}
          </p>
        </div>

        {error && (
          <div
            role="alert"
            className="rounded-xl border border-destructive/40 bg-destructive/10 px-3.5 py-2.5 text-xs text-destructive flex items-start gap-2"
          >
            <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
        )}

        {step === "details" ? (
          <form key="details" onSubmit={handleRequestSubmit} className="space-y-4 animate-step-in" noValidate>
            <div className="space-y-1.5">
              <label htmlFor="reg-name" className="text-xs font-semibold text-foreground">
                Full Name
              </label>
              <div className="relative">
                <User className="absolute left-3 top-3 h-4 w-4 text-muted-foreground" />
                <Input
                  id="reg-name"
                  name="full_name"
                  type="text"
                  autoComplete="name"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Enter your full name"
                  className="pl-9 h-11 rounded-xl"
                />
              </div>
            </div>

            <div className="space-y-1.5">
              <label htmlFor="reg-phone" className="text-xs font-semibold text-foreground">
                Mobile Number
              </label>
              <div className="flex items-center gap-2">
                <div className="h-11 px-3 rounded-xl border border-border bg-secondary/60 flex items-center gap-1.5 text-xs font-mono font-semibold text-foreground shrink-0">
                  <Smartphone className="h-3.5 w-3.5 text-primary" />
                  <span>+91</span>
                </div>
                <Input
                  id="reg-phone"
                  name="phone_number"
                  type="tel"
                  inputMode="numeric"
                  autoComplete="tel-national"
                  maxLength={10}
                  required
                  value={phoneDigits}
                  onChange={(e) => setPhoneDigits(e.target.value.replace(/\D/g, "").slice(0, 10))}
                  placeholder="Enter your mobile number"
                  className="h-11 rounded-xl font-mono text-sm tracking-wide placeholder:font-sans placeholder:tracking-normal"
                />
              </div>
              <p className="text-[11px] text-muted-foreground">
                We will send a 6-digit SMS verification OTP to your Indian mobile number.
              </p>
            </div>

            <label className="flex items-start gap-2.5 text-xs text-muted-foreground cursor-pointer pt-1">
              <input
                type="checkbox"
                checked={acceptedTerms}
                onChange={(e) => setAcceptedTerms(e.target.checked)}
                className="mt-0.5 rounded border-input"
              />
              <span>
                I agree to the{" "}
                <Link href="/terms" className="text-primary hover:underline">
                  Terms of Use
                </Link>{" "}
                and{" "}
                <Link href="/privacy" className="text-primary hover:underline">
                  Privacy Policy
                </Link>
                .
              </span>
            </label>

            <Button type="submit" className="w-full h-11 rounded-xl font-semibold" disabled={loading}>
              {loading ? (
                <span className="inline-flex items-center gap-2">
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Sending OTP...
                </span>
              ) : (
                "Send OTP"
              )}
            </Button>
          </form>
        ) : (
          <form key="otp" onSubmit={handleVerifySubmit} className="space-y-5 animate-step-in" noValidate>
            <div className="rounded-xl border border-primary/25 bg-primary/5 px-3.5 py-2.5 flex items-center gap-2 text-xs text-muted-foreground">
              <MessageSquareCode className="h-4 w-4 text-primary shrink-0" />
              <span>
                Enter the 6-digit SMS code sent to{" "}
                <strong className="text-foreground">{maskedPhone || `+91 ${phoneDigits}`}</strong>.
              </span>
            </div>

            <OtpInputBoxes value={otpCode} onChange={setOtpCode} disabled={loading} />

            <div className="flex items-center justify-between text-xs">
              <button
                type="button"
                onClick={() => {
                  setStep("details");
                  setOtpCode("");
                  setError(null);
                }}
                className="text-muted-foreground hover:text-foreground underline"
              >
                Edit details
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

            <Button type="submit" className="w-full h-11 rounded-xl font-semibold" disabled={loading}>
              {loading ? (
                <span className="inline-flex items-center gap-2">
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Creating Account...
                </span>
              ) : (
                "Verify & Create Account"
              )}
            </Button>
          </form>
        )}

        <div className="pt-3 border-t border-border/80 flex items-center justify-between text-xs text-muted-foreground">
          <span className="inline-flex items-center gap-1.5">
            <ShieldCheck className="h-3.5 w-3.5 text-primary" />
            OTP Secured
          </span>
          <span>
            Already registered?{" "}
            <Link href="/login" className="text-primary font-semibold hover:underline">
              Sign in
            </Link>
          </span>
        </div>
      </Card>

      <div />
    </div>
  );
}

export default function RegisterPage() {
  return (
    <React.Suspense
      fallback={
        <div className="w-full max-w-md mx-auto flex items-center justify-center py-20 text-muted-foreground text-sm gap-2">
          <Loader2 className="h-4 w-4 animate-spin" />
          Loading registration...
        </div>
      }
    >
      <RegisterFormContent />
    </React.Suspense>
  );
}
