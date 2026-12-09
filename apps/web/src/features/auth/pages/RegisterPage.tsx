import { Mail, User, UserPlus } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { Button, ErrorState, Input, SuccessBanner } from "@/components/ui";
import { useAuth } from "@/features/auth/AuthContext";
import { AuthLayout } from "@/features/auth/components/AuthLayout";
import { GoogleSignInButton } from "@/features/auth/components/GoogleSignInButton";
import {
  evaluatePasswordStrength,
  PasswordInput,
} from "@/features/auth/components/PasswordInput";
import { resendVerificationEmail } from "@/lib/api/auth";
import { ApiClientError } from "@/lib/api/client";

export function RegisterPage() {
  const { register, loginWithGoogle } = useAuth();

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [fieldErrors, setFieldErrors] = useState<{
    fullName?: string;
    email?: string;
    password?: string;
    confirmPassword?: string;
  }>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [registeredEmail, setRegisteredEmail] = useState<string | null>(null);
  const [resendMessage, setResendMessage] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const validate = () => {
    const errors: typeof fieldErrors = {};
    if (fullName.trim().length < 2) {
      errors.fullName = "Full name must be at least 2 characters.";
    }
    if (!email.trim() || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
      errors.email = "Enter a valid email address.";
    }
    const strength = evaluatePasswordStrength(password);
    if (strength.score < 5) {
      errors.password =
        "Password must be 10+ chars with upper, lower, number, and special symbol.";
    }
    if (confirmPassword !== password) {
      errors.confirmPassword = "Passwords do not match.";
    }
    setFieldErrors(errors);
    return Object.keys(errors).length === 0;
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setFormError(null);
    setResendMessage(null);
    if (!validate()) return;

    setIsSubmitting(true);
    try {
      const res = await register({
        full_name: fullName.trim(),
        email: email.trim(),
        password,
        confirm_password: confirmPassword,
      });
      setRegisteredEmail(res.email);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setFormError(err.message);
      } else {
        setFormError("Unable to complete registration. Please try again.");
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleResend = async () => {
    if (!registeredEmail) return;
    setResendMessage(null);
    try {
      const res = await resendVerificationEmail(registeredEmail);
      setResendMessage(res.message);
    } catch (err) {
      setFormError(
        err instanceof ApiClientError
          ? err.message
          : "Unable to resend verification link.",
      );
    }
  };

  return (
    <AuthLayout
      title="Create your ResolveAI account"
      subtitle="Accounts start with standard Support Agent permissions after email verification."
      footer={
        <span>
          Already have an account?{" "}
          <Link to="/login" className="font-medium text-[#FF8049] hover:text-[#FF9A6C]">
            Sign in
          </Link>
        </span>
      }
    >
      {formError && <ErrorState title="Registration error" message={formError} />}

      {registeredEmail ? (
        <div className="space-y-4">
          <SuccessBanner
            title="Verify your email address"
            message={`We sent a single-use verification link to ${registeredEmail}. Open the link to activate your account before signing in.`}
          />
          {resendMessage && (
            <p className="text-xs text-[#6EE7B7] text-center">{resendMessage}</p>
          )}
          <div className="flex flex-col sm:flex-row gap-2.5">
            <Button
              variant="secondary"
              size="md"
              className="w-full"
              onClick={() => void handleResend()}
            >
              Resend Verification Link
            </Button>
            <Link to="/login" className="w-full">
              <Button variant="primary" size="md" className="w-full">
                Go to Sign In
              </Button>
            </Link>
          </div>
        </div>
      ) : (
        <>
          <form onSubmit={handleSubmit} className="space-y-4" noValidate>
            <Input
              label="Full name"
              type="text"
              autoComplete="name"
              placeholder="Alex Rivera"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              error={fieldErrors.fullName}
              leftIcon={<User className="h-4 w-4" />}
            />

            <Input
              label="Work email"
              type="email"
              autoComplete="email"
              placeholder="alex@company.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              error={fieldErrors.email}
              leftIcon={<Mail className="h-4 w-4" />}
            />

            <PasswordInput
              label="Password"
              autoComplete="new-password"
              placeholder="Create a strong password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              error={fieldErrors.password}
              showStrength
            />

            <PasswordInput
              label="Confirm password"
              autoComplete="new-password"
              placeholder="Re-enter your password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              error={fieldErrors.confirmPassword}
            />

            <Button
              type="submit"
              variant="primary"
              size="lg"
              className="w-full"
              isLoading={isSubmitting}
              leftIcon={<UserPlus className="h-4 w-4" />}
            >
              Create Account
            </Button>
          </form>

          <div className="relative flex items-center py-1">
            <div className="flex-grow border-t border-[#232730]" />
            <span className="mx-3 text-[11px] uppercase tracking-wider text-[#666F7E]">
              or sign up with
            </span>
            <div className="flex-grow border-t border-[#232730]" />
          </div>

          <GoogleSignInButton
            label="signup_with"
            disabled={isSubmitting}
            onCredential={async (idToken) => {
              setFormError(null);
              try {
                await loginWithGoogle(idToken);
              } catch (err) {
                setFormError(
                  err instanceof ApiClientError
                    ? err.message
                    : "Google sign-up failed.",
                );
              }
            }}
            onError={(msg) => setFormError(msg)}
          />
        </>
      )}
    </AuthLayout>
  );
}
