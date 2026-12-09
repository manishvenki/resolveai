import { useMutation, useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { KeyRound, LogOut, ShieldCheck, UserCheck } from "lucide-react";
import { useState, type FormEvent } from "react";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  ErrorState,
  Input,
  LoadingState,
  SuccessBanner,
  Table,
  type TableColumn,
} from "@/components/ui";
import type { SessionSummary } from "@resolveai/shared";
import { useAuth } from "@/features/auth/AuthContext";
import { fetchActiveSessions, updateCurrentProfile } from "@/lib/api/auth";
import { ApiClientError } from "@/lib/api/client";

export function ProfilePage() {
  const { user, refreshUser, logoutAll } = useAuth();
  const [fullName, setFullName] = useState(user?.full_name ?? "");
  const [profileMessage, setProfileMessage] = useState<string | null>(null);
  const [profileError, setProfileError] = useState<string | null>(null);
  const [isRevokingAll, setIsRevokingAll] = useState(false);

  const sessionsQuery = useQuery({
    queryKey: ["auth-sessions"],
    queryFn: fetchActiveSessions,
    retry: 1,
  });

  const updateMutation = useMutation({
    mutationFn: (name: string) => updateCurrentProfile(name),
    onSuccess: async () => {
      await refreshUser();
      setProfileError(null);
      setProfileMessage("Profile details updated.");
    },
    onError: (err) => {
      setProfileMessage(null);
      setProfileError(
        err instanceof ApiClientError ? err.message : "Failed to update profile.",
      );
    },
  });

  const handleSaveProfile = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setProfileMessage(null);
    setProfileError(null);
    if (fullName.trim().length < 2) {
      setProfileError("Full name must contain at least 2 characters.");
      return;
    }
    updateMutation.mutate(fullName.trim());
  };

  const handleLogoutAll = async () => {
    setIsRevokingAll(true);
    try {
      await logoutAll();
    } finally {
      setIsRevokingAll(false);
    }
  };

  const sessionColumns: TableColumn<SessionSummary>[] = [
    {
      key: "device",
      header: "Client / User Agent",
      render: (s) => (
        <span className="text-xs text-[#E5E9F0] break-all">
          {s.user_agent || "Browser session"}
        </span>
      ),
    },
    {
      key: "ip",
      header: "IP Address",
      render: (s) => (
        <span className="font-mono text-xs text-[#9AA2B1]">{s.ip_address || "-"}</span>
      ),
    },
    {
      key: "last_used",
      header: "Last Active",
      render: (s) => (
        <span className="font-mono text-xs text-[#9AA2B1]">
          {new Date(s.last_used_at).toLocaleString()}
        </span>
      ),
    },
  ];

  if (!user) return null;

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="space-y-6"
    >
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <Badge variant="accent" dot>
            Authenticated Account
          </Badge>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight text-white">
            Profile &amp; Session Security
          </h1>
          <p className="mt-1 text-sm text-[#9AA2B1]">
            Manage your account identity, RBAC permissions, and active refresh sessions.
          </p>
        </div>

        <Button
          variant="danger"
          size="md"
          isLoading={isRevokingAll}
          leftIcon={<LogOut className="h-4 w-4" />}
          onClick={() => void handleLogoutAll()}
        >
          Sign Out All Devices
        </Button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <UserCheck className="h-4 w-4 text-[#FF6B2C]" />
              Account Identity
            </CardTitle>
            <CardDescription>
              Email verification and role assignments are managed strictly by the backend.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {profileMessage && (
              <SuccessBanner title="Saved" message={profileMessage} />
            )}
            {profileError && (
              <ErrorState title="Update failed" message={profileError} />
            )}

            <form onSubmit={handleSaveProfile} className="space-y-4">
              <Input
                label="Full name"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
              />
              <Input
                label="Email address"
                value={user.email}
                disabled
                hint="Primary identifier cannot be modified from self-service profile."
              />
              <Button
                type="submit"
                variant="primary"
                size="md"
                isLoading={updateMutation.isPending}
              >
                Save Changes
              </Button>
            </form>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-[#FF6B2C]" />
              Access Control &amp; Status
            </CardTitle>
            <CardDescription>
              Backend-enforced role and permission matrix.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4 text-xs">
            <div className="flex items-center justify-between border-b border-[#1E222B] pb-2.5">
              <span className="text-[#8D96A6]">Assigned Role</span>
              <Badge variant="accent" className="font-mono">
                {user.role}
              </Badge>
            </div>
            <div className="flex items-center justify-between border-b border-[#1E222B] pb-2.5">
              <span className="text-[#8D96A6]">Email Verification</span>
              <Badge variant={user.is_email_verified ? "success" : "warning"} dot>
                {user.is_email_verified ? "Verified" : "Pending"}
              </Badge>
            </div>
            <div className="flex items-center justify-between border-b border-[#1E222B] pb-2.5">
              <span className="text-[#8D96A6]">Account Status</span>
              <Badge variant={user.is_active ? "success" : "danger"} dot>
                {user.is_active ? "Active" : "Disabled"}
              </Badge>
            </div>
            <div className="flex items-center justify-between border-b border-[#1E222B] pb-2.5">
              <span className="text-[#8D96A6]">Google OAuth Link</span>
              <Badge variant={user.has_google_linked ? "info" : "neutral"}>
                {user.has_google_linked ? "Linked" : "Not linked"}
              </Badge>
            </div>
            <div className="space-y-2">
              <span className="text-[#8D96A6] block">Effective Permissions</span>
              <div className="flex flex-wrap gap-1.5">
                {user.permissions.map((perm) => (
                  <Badge key={perm} variant="neutral" className="font-mono text-[10px]">
                    {perm}
                  </Badge>
                ))}
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      <section className="space-y-3">
        <div className="flex items-center gap-2">
          <KeyRound className="h-4 w-4 text-[#FF6B2C]" />
          <h2 className="text-base font-semibold text-white">Active Refresh Sessions</h2>
        </div>

        {sessionsQuery.isLoading ? (
          <LoadingState title="Loading active sessions" />
        ) : sessionsQuery.isError ? (
          <ErrorState
            title="Could not load sessions"
            message={
              sessionsQuery.error instanceof Error
                ? sessionsQuery.error.message
                : "Failed to retrieve session history."
            }
            onRetry={() => void sessionsQuery.refetch()}
          />
        ) : (
          <Table
            columns={sessionColumns}
            data={sessionsQuery.data ?? []}
            rowKey={(row) => row.id}
            emptyMessage="No active refresh sessions found."
          />
        )}
      </section>
    </motion.div>
  );
}
