import { KeyRound } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Button, ErrorState, SuccessBanner } from "@/components/ui";
import { AuthLayout } from "@/features/auth/components/AuthLayout";
import {
  evaluatePasswordStrength,
  PasswordInput,
} from "@/features/auth/components/PasswordInput";
import { confirmPasswordReset } from "@/lib/api/auth";
import { ApiClientError } from "@/lib/api/client";

export function ResetPasswordPage() {
  const [searchParams] = useSearchParams();
  const token = searchParams.get("token")?.trim() ?? "";

  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [fieldErrors, setFieldErrors] = useState<{
    newPassword?: string;
    confirmPassword?: string;
  }>({});
  const [serverError, setServerError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const validate = () => {
    const errors: typeof fieldErrors = {};
    if (evaluatePasswordStrength(newPassword).score < 5) {
      errors.newPassword =
        "Password must be 10+ chars with upper, lower, number, and special symbol.";
    }
    if (confirmPassword !== newPassword) {
      errors.confirmPassword = "Passwords do not match.";
    }
    setFieldErrors(errors);
    return Object.keys(errors).length === 0;
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setServerError(null);
    if (!token) {
      setServerError("Reset token is missing from the link.");
      return;
    }
    if (!validate()) return;

    setIsSubmitting(true);
    try {
      const res = await confirmPasswordReset({
        token,
        new_password: newPassword,
        confirm_password: confirmPassword,
      });
      setSuccessMessage(res.message);
    } catch (err) {
      setServerError(
        err instanceof ApiClientError
          ? err.message
          : "Unable to reset password. The link may have expired.",
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <AuthLayout
      title="Set a new password"
      subtitle="All existing sessions will be signed out once your password is updated."
      footer={
        <Link to="/login" className="font-medium text-[#FF8049] hover:text-[#FF9A6C]">
          Return to Sign In
        </Link>
      }
    >
      {!token && (
        <ErrorState
          title="Invalid reset link"
          message="No password reset token was found in the URL. Request a new reset link."
        />
      )}

      {serverError && <ErrorState title="Reset failed" message={serverError} />}

      {successMessage ? (
        <div className="space-y-4">
          <SuccessBanner title="Password updated" message={successMessage} />
          <Link to="/login" className="block">
            <Button variant="primary" size="lg" className="w-full">
              Sign In with New Password
            </Button>
          </Link>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-4" noValidate>
          <PasswordInput
            label="New password"
            autoComplete="new-password"
            placeholder="Enter your new password"
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            error={fieldErrors.newPassword}
            showStrength
          />

          <PasswordInput
            label="Confirm new password"
            autoComplete="new-password"
            placeholder="Re-enter your new password"
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
            error={fieldErrors.confirmPassword}
          />

          <Button
            type="submit"
            variant="primary"
            size="lg"
            className="w-full"
            disabled={!token}
            isLoading={isSubmitting}
            leftIcon={<KeyRound className="h-4 w-4" />}
          >
            Update Password
          </Button>
        </form>
      )}
    </AuthLayout>
  );
}
