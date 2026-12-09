import { ArrowRight, Mail } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Button, ErrorState, Input, SuccessBanner } from "@/components/ui";
import { useAuth } from "@/features/auth/AuthContext";
import { AuthLayout } from "@/features/auth/components/AuthLayout";
import { GoogleSignInButton } from "@/features/auth/components/GoogleSignInButton";
import { PasswordInput } from "@/features/auth/components/PasswordInput";
import { resendVerificationEmail } from "@/lib/api/auth";
import { ApiClientError } from "@/lib/api/client";

export function LoginPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const { login, loginWithGoogle, sessionExpiredNotice, clearSessionExpiredNotice } =
    useAuth();

  const fromPath =
    typeof (location.state as { from?: string } | null)?.from === "string"
      ? (location.state as { from: string }).from
      : "/";

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fieldErrors, setFieldErrors] = useState<{ email?: string; password?: string }>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [needsVerification, setNeedsVerification] = useState(false);
  const [resendMessage, setResendMessage] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isGoogleLoading, setIsGoogleLoading] = useState(false);

  const validate = () => {
    const errors: { email?: string; password?: string } = {};
    const trimmedEmail = email.trim();
    if (!trimmedEmail || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmedEmail)) {
      errors.email = "Enter a valid work email address.";
    }
    if (!password) {
      errors.password = "Enter your password.";
    }
    setFieldErrors(errors);
    return Object.keys(errors).length === 0;
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setFormError(null);
    setResendMessage(null);
    setNeedsVerification(false);
    clearSessionExpiredNotice();

    if (!validate()) return;

    setIsSubmitting(true);
    try {
      await login({ email: email.trim(), password });
      navigate(fromPath, { replace: true });
    } catch (err) {
      if (err instanceof ApiClientError) {
        setFormError(err.message);
        if (err.code === "EMAIL_NOT_VERIFIED") {
          setNeedsVerification(true);
        }
      } else {
        setFormError("Unable to sign in right now. Please try again.");
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleResendVerification = async () => {
    if (!email.trim()) return;
    setResendMessage(null);
    try {
      const res = await resendVerificationEmail(email.trim());
      setResendMessage(res.message);
    } catch (err) {
      setFormError(
        err instanceof ApiClientError
          ? err.message
          : "Unable to resend verification email.",
      );
    }
  };

  const handleGoogleCredential = async (idToken: string) => {
    setFormError(null);
    clearSessionExpiredNotice();
    setIsGoogleLoading(true);
    try {
      await loginWithGoogle(idToken);
      navigate(fromPath, { replace: true });
    } catch (err) {
      setFormError(
        err instanceof ApiClientError
          ? err.message
          : "Google sign-in failed. Please try again.",
      );
    } finally {
      setIsGoogleLoading(false);
    }
  };

  return (
    <AuthLayout
      title="Sign in to ResolveAI"
      subtitle="Access your support operations workspace securely."
      footer={
        <span>
          New to ResolveAI?{" "}
          <Link
            to="/register"
            className="font-medium text-[#FF8049] hover:text-[#FF9A6C]"
          >
            Create an account
          </Link>
        </span>
      }
    >
      {sessionExpiredNotice && (
        <ErrorState title="Session expired" message={sessionExpiredNotice} />
      )}

      {formError && <ErrorState title="Sign-in failed" message={formError} />}

      {resendMessage && (
        <SuccessBanner title="Verification link sent" message={resendMessage} />
      )}

      {needsVerification && (
        <div className="rounded-lg border border-[#F59E0B]/30 bg-[#1B160C] px-4 py-3 flex items-center justify-between gap-3">
          <span className="text-xs text-[#FCD34D]">
            Need a fresh verification link?
          </span>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => void handleResendVerification()}
          >
            Resend link
          </Button>
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-4" noValidate>
        <Input
          label="Email address"
          type="email"
          autoComplete="email"
          placeholder="agent@company.com"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          error={fieldErrors.email}
          leftIcon={<Mail className="h-4 w-4" />}
        />

        <div className="space-y-1.5">
          <PasswordInput
            label="Password"
            autoComplete="current-password"
            placeholder="Enter your password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            error={fieldErrors.password}
          />
          <div className="flex justify-end">
            <Link
              to="/forgot-password"
              className="text-xs font-medium text-[#9AA2B1] hover:text-[#FF8049]"
            >
              Forgot password?
            </Link>
          </div>
        </div>

        <Button
          type="submit"
          variant="primary"
          size="lg"
          className="w-full"
          isLoading={isSubmitting}
          disabled={isGoogleLoading}
          rightIcon={<ArrowRight className="h-4 w-4" />}
        >
          Sign In
        </Button>
      </form>

      <div className="relative flex items-center py-1">
        <div className="flex-grow border-t border-[#232730]" />
        <span className="mx-3 text-[11px] uppercase tracking-wider text-[#666F7E]">
          or continue with
        </span>
        <div className="flex-grow border-t border-[#232730]" />
      </div>

      <GoogleSignInButton
        label="signin_with"
        disabled={isSubmitting || isGoogleLoading}
        onCredential={handleGoogleCredential}
        onError={(msg) => setFormError(msg)}
      />
    </AuthLayout>
  );
}
