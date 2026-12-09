import type { Permission, UserRole } from "@resolveai/shared";
import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { LoadingState } from "@/components/ui";
import { useAuth } from "@/features/auth/AuthContext";

export function AuthSessionGate({ children }: { children: ReactNode }) {
  const { status } = useAuth();
  if (status === "loading") {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#0B0C0E] p-4">
        <div className="w-full max-w-md">
          <LoadingState
            title="Restoring ResolveAI session"
            description="Verifying authentication credentials securely..."
          />
        </div>
      </div>
    );
  }
  return <>{children}</>;
}

export function ProtectedRoute({
  children,
  allowedRoles,
  allowedPermissions,
}: {
  children: ReactNode;
  allowedRoles?: UserRole[];
  allowedPermissions?: Permission[];
}) {
  const { status, user, hasPermission } = useAuth();
  const location = useLocation();

  if (status === "loading") {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#0B0C0E] p-4">
        <div className="w-full max-w-md">
          <LoadingState
            title="Verifying session"
            description="Checking your ResolveAI credentials..."
          />
        </div>
      </div>
    );
  }

  if (status !== "authenticated" || !user) {
    return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  }

  if (allowedRoles && allowedRoles.length > 0 && !allowedRoles.includes(user.role)) {
    return <Navigate to="/unauthorized" state={{ requiredRoles: allowedRoles }} replace />;
  }

  if (
    allowedPermissions &&
    allowedPermissions.length > 0 &&
    !allowedPermissions.some((permission) => hasPermission(permission))
  ) {
    return (
      <Navigate
        to="/unauthorized"
        state={{ requiredPermissions: allowedPermissions }}
        replace
      />
    );
  }

  return <>{children}</>;
}

export function PublicOnlyRoute({ children }: { children: ReactNode }) {
  const { status } = useAuth();

  if (status === "loading") {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#0B0C0E] p-4">
        <div className="w-full max-w-md">
          <LoadingState
            title="Preparing ResolveAI"
            description="Checking existing session state..."
          />
        </div>
      </div>
    );
  }

  if (status === "authenticated") {
    return <Navigate to="/" replace />;
  }

  return <>{children}</>;
}
