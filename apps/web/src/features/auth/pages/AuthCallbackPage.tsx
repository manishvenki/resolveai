import { useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { LoadingState } from "@/components/ui";
import { useAuth } from "@/features/auth/AuthContext";
import { AuthLayout } from "@/features/auth/components/AuthLayout";

export function AuthCallbackPage() {
  const { status } = useAuth();
  const navigate = useNavigate();

  useEffect(() => {
    if (status === "authenticated") {
      navigate("/", { replace: true });
    } else if (status === "unauthenticated") {
      navigate("/login", { replace: true });
    }
  }, [status, navigate]);

  return (
    <AuthLayout
      title="Completing authentication"
      subtitle="Finalizing your secure ResolveAI session."
    >
      <LoadingState
        title="Verifying identity"
        description="Validating session credentials..."
      />
    </AuthLayout>
  );
}
