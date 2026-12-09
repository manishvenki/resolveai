import { Mail, Send } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { Button, ErrorState, Input, SuccessBanner } from "@/components/ui";
import { AuthLayout } from "@/features/auth/components/AuthLayout";
import { requestPasswordReset } from "@/lib/api/auth";
import { ApiClientError } from "@/lib/api/client";

export function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [fieldError, setFieldError] = useState<string | undefined>();
  const [serverError, setServerError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setServerError(null);
    setSuccessMessage(null);

    const trimmed = email.trim();
    if (!trimmed || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmed)) {
      setFieldError("Enter a valid email address.");
      return;
    }
    setFieldError(undefined);

    setIsSubmitting(true);
    try {
      const res = await requestPasswordReset(trimmed);
      setSuccessMessage(res.message);
    } catch (err) {
      setServerError(
        err instanceof ApiClientError
          ? err.message
          : "Unable to process password reset request.",
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <AuthLayout
      title="Reset your password"
      subtitle="Enter your account email and we will send a single-use password reset link."
      footer={
        <Link to="/login" className="font-medium text-[#FF8049] hover:text-[#FF9A6C]">
          Back to Sign In
        </Link>
      }
    >
      {serverError && <ErrorState title="Request failed" message={serverError} />}
      {successMessage && (
        <SuccessBanner title="Check your inbox" message={successMessage} />
      )}

      <form onSubmit={handleSubmit} className="space-y-4" noValidate>
        <Input
          label="Email address"
          type="email"
          autoComplete="email"
          placeholder="you@company.com"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          error={fieldError}
          leftIcon={<Mail className="h-4 w-4" />}
        />
        <Button
          type="submit"
          variant="primary"
          size="lg"
          className="w-full"
          isLoading={isSubmitting}
          leftIcon={<Send className="h-4 w-4" />}
        >
          Send Reset Link
        </Button>
      </form>
    </AuthLayout>
  );
}
