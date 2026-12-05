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

function LoginFormContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { refreshSession, status } = useAuth();

  const [phoneDigits, setPhoneDigits] = React.useState("");
  const [step, setStep] = React.useState<"phone" | "otp">("phone");
  const [challengeId, setChallengeId] = React.useState("");
  const [maskedPhone, setMaskedPhone] = React.useState("");
  const [otpCode, setOtpCode] = React.useState("");
  const [requiresTotp, setRequiresTotp] = React.useState(false);
  const [totpCode, setTotpCode] = React.useState("");
  const [resendSeconds, setResendSeconds] = React.useState(0);
  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [unregisteredPhone, setUnregisteredPhone] = React.useState<string | null>(null);
  const skipAutoRedirectRef = React.useRef(false);

  const reason = searchParams.get("reason");
  const nextPath = searchParams.get("next");

  const safeNext =
    nextPath && nextPath.startsWith("/") && !nextPath.startsWith("//")
      ? nextPath
      : "/dashboard";

  React.useEffect(() => {
    if (status === "authenticated" && !skipAutoRedirectRef.current) {
      router.replace(safeNext);
    }
  }, [status, router, safeNext]);

  React.useEffect(() => {
    if (resendSeconds <= 0) return;
    const timer = window.setTimeout(() => setResendSeconds((s) => s - 1), 1000);
    return () => window.clearTimeout(timer);
  }, [resendSeconds]);

  const reasonBanner =
    reason === "session_expired"
      ? "Your session has expired. Please sign in with your mobile number."
      : reason === "logged_out"
      ? "You have been securely signed out."
      : reason === "auth_required"
      ? "Please sign in with your mobile number to view your dashboard."
      : null;

  const sendOtp = async () => {
    setError(null);
    setUnregisteredPhone(null);
    const cleaned = phoneDigits.replace(/\D/g, "");
    if (!/^[6-9]\d{9}$/.test(cleaned)) {
      setError("Enter a valid 10-digit Indian mobile number.");
      return;
    }

    setLoading(true);
    try {
      const res = await authApi.requestOtp({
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
      if (err instanceof ApiError && err.status === 404) {
        setUnregisteredPhone(cleaned);
      }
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
        purpose: "login",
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
    if (requiresTotp && totpCode.trim().length < 6) {
      setError("Please enter the 6-digit Authenticator (MFA) code.");
      return;
    }

    setLoading(true);
    try {
      skipAutoRedirectRef.current = true;
      const res = await authApi.verifyOtpLogin({
        phone_number: phoneDigits.replace(/\D/g, ""),
        challenge_id: challengeId,
        challenge_token: challengeId,
        otp_code: otpCode,
        ...(requiresTotp ? { totp_code: totpCode.trim() } : {}),
      });
      await refreshSession();
      const target = res.needsOnboarding ? "/onboarding" : safeNext;
      router.push(target);
      router.refresh();
    } catch (err) {
      skipAutoRedirectRef.current = false;
      if (err instanceof ApiError && err.status === 403 && /totp|mfa/i.test(err.detail)) {
        setRequiresTotp(true);
      }
      setError(err instanceof ApiError ? err.detail : "Invalid OTP. Please try again.");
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

      <Card className="relative z-10 max-w-md w-full mx-auto p-6 sm:p-8 space-y-6 my-8 shadow-2xl rounded-2xl border-border/90 bg-card/95 backdrop-blur-md animate-auth-enter">
        <div className="space-y-2 text-center">
          <div className="mx-auto flex justify-center">
            <BrandLogo size="lg" />
          </div>
          <h1 className="text-2xl font-bold tracking-tight">
            {step === "phone" ? (
              <>
                Sign In to <span className="font-brand">FinSight</span>
              </>
            ) : (
              "Verify OTP"
            )}
          </h1>
          <p className="text-xs text-muted-foreground">
            {step === "phone"
              ? "Enter your mobile number to receive a 6-digit verification code."
              : `Enter the 6-digit code sent to ${maskedPhone || `+91 ${phoneDigits}`}`}
          </p>
        </div>

        {reasonBanner && (
          <div
            role="status"
            className="rounded-xl border border-amber-500/30 bg-amber-500/10 px-3.5 py-2.5 text-xs text-amber-400"
          >
            {reasonBanner}
          </div>
        )}

        {error && (
          <div
            role="alert"
            className="rounded-xl border border-destructive/40 bg-destructive/10 px-3.5 py-2.5 text-xs text-destructive space-y-1.5"
          >
            <div className="flex items-start gap-2">
              <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
            {unregisteredPhone && (
              <Link
                href={`/register?phone=${encodeURIComponent(unregisteredPhone)}`}
                className="inline-block pl-6 font-semibold text-primary hover:underline"
              >
                Create account with +91 {unregisteredPhone} &rarr;
              </Link>
            )}
          </div>
        )}

        {step === "phone" ? (
          <form key="phone" onSubmit={handleRequestSubmit} className="space-y-5 animate-step-in" noValidate>
            <div className="space-y-1.5">
              <label htmlFor="login-phone" className="text-xs font-semibold text-foreground">
                Mobile Number
              </label>
              <div className="flex items-center gap-2">
                <div className="h-11 px-3 rounded-xl border border-border bg-secondary/60 flex items-center gap-1.5 text-xs font-mono font-semibold text-foreground shrink-0">
                  <Smartphone className="h-3.5 w-3.5 text-primary" />
                  <span>+91</span>
                </div>
                <Input
                  id="login-phone"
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
                Sign in with your registered 10-digit Indian mobile number to receive a 6-digit SMS verification OTP.
              </p>
            </div>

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
            <div className="rounded-xl border border-primary/25 bg-primary/5 px-3.5 py-2.5 flex items-start gap-2 text-xs text-muted-foreground">
              <MessageSquareCode className="h-4 w-4 text-primary shrink-0 mt-0.5" />
              <div className="space-y-1">
                <p>
                  If an eligible verified account exists for{" "}
                  <strong className="text-foreground">{maskedPhone || `+91 ${phoneDigits}`}</strong>, a 6-digit SMS
                  code has been sent.
                </p>
                <p className="text-[11px]">
                  First time here?{" "}
                  <Link
                    href={`/register?phone=${encodeURIComponent(phoneDigits.replace(/\D/g, ""))}`}
                    className="font-semibold text-primary hover:underline"
                  >
                    Create account with +91 {phoneDigits.replace(/\D/g, "")} &rarr;
                  </Link>
                </p>
              </div>
            </div>

            <OtpInputBoxes value={otpCode} onChange={setOtpCode} disabled={loading} />

            {requiresTotp && (
              <div className="space-y-1.5">
                <label htmlFor="login-totp" className="text-xs font-semibold text-foreground">
                  Authenticator MFA Code
                </label>
                <Input
                  id="login-totp"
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
                Change number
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
                  Verifying...
                </span>
              ) : (
                "Verify & Login"
              )}
            </Button>
          </form>
        )}

        <div className="pt-4 border-t border-border/80 flex items-center justify-between text-xs text-muted-foreground">
          <span className="inline-flex items-center gap-1.5">
            <ShieldCheck className="h-3.5 w-3.5 text-primary" />
            OTP Secured
          </span>
          <span>
            New to <span className="font-brand font-semibold text-foreground">FinSight</span>?{" "}
            <Link href="/register" className="text-primary font-semibold hover:underline">
              Sign up
            </Link>
          </span>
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

export default function LoginPage() {
  return (
    <React.Suspense
      fallback={
        <div className="w-full max-w-md mx-auto flex items-center justify-center py-20 text-muted-foreground text-sm gap-2">
          <Loader2 className="h-4 w-4 animate-spin" />
          Loading sign-in...
        </div>
      }
    >
      <LoginFormContent />
    </React.Suspense>
  );
}
