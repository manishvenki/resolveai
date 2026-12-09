import { Mail } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  Button,
  ErrorState,
  Input,
  LoadingState,
  SuccessBanner,
} from "@/components/ui";
import { AuthLayout } from "@/features/auth/components/AuthLayout";
import { resendVerificationEmail, verifyEmailToken } from "@/lib/api/auth";
import { ApiClientError } from "@/lib/api/client";

export function VerifyEmailPage() {
  const [searchParams] = useSearchParams();
  const token = searchParams.get("token")?.trim() ?? "";

  const [state, setState] = useState<"idle" | "verifying" | "verified" | "error">(
    token ? "verifying" : "idle",
  );
  const [message, setMessage] = useState<string>("");
  const [resendEmail, setResendEmail] = useState("");
  const [resendMessage, setResendMessage] = useState<string | null>(null);
  const [isResending, setIsResending] = useState(false);
  const attemptedTokenRef = useRef<string | null>(null);

  useEffect(() => {
    if (!token || attemptedTokenRef.current === token) {
      return;
    }
    attemptedTokenRef.current = token;
    setState("verifying");

    verifyEmailToken(token)
      .then((res) => {
        setState("verified");
        setMessage(res.message);
      })
      .catch((err) => {
        setState("error");
        setMessage(
          err instanceof ApiClientError
            ? err.message
            : "Verification link is invalid or expired.",
        );
      });
  }, [token]);

  const handleResend = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!resendEmail.trim()) return;
    setIsResending(true);
    setResendMessage(null);
    try {
      const res = await resendVerificationEmail(resendEmail.trim());
      setResendMessage(res.message);
    } catch (err) {
      setMessage(
        err instanceof ApiClientError
          ? err.message
          : "Unable to resend verification link.",
      );
    } finally {
      setIsResending(false);
    }
  };

  return (
    <AuthLayout
      title="Email verification"
      subtitle="Single-use link validation for your ResolveAI account."
      footer={
        <Link to="/login" className="font-medium text-[#FF8049] hover:text-[#FF9A6C]">
          Return to Sign In
        </Link>
      }
    >
      {state === "verifying" && (
        <LoadingState
          title="Verifying your email"
          description="Validating single-use verification token..."
        />
      )}

      {state === "verified" && (
        <div className="space-y-4">
          <SuccessBanner title="Email verified" message={message} />
          <Link to="/login" className="block">
            <Button variant="primary" size="lg" className="w-full">
              Continue to Sign In
            </Button>
          </Link>
        </div>
      )}

      {(state === "error" || state === "idle") && (
        <div className="space-y-4">
          {state === "error" ? (
            <ErrorState title="Verification failed" message={message} />
          ) : (
            <ErrorState
              title="Missing verification token"
              message="Open the verification link from your email, or request a new link below."
            />
          )}

          {resendMessage && (
            <SuccessBanner title="Verification email requested" message={resendMessage} />
          )}

          <form onSubmit={handleResend} className="space-y-3 pt-2 border-t border-[#1E222B]">
            <Input
              label="Request a new verification link"
              type="email"
              placeholder="you@company.com"
              value={resendEmail}
              onChange={(e) => setResendEmail(e.target.value)}
              leftIcon={<Mail className="h-4 w-4" />}
            />
            <Button
              type="submit"
              variant="secondary"
              size="md"
              className="w-full"
              isLoading={isResending}
            >
              Resend Verification Link
            </Button>
          </form>
        </div>
      )}
    </AuthLayout>
  );
}
