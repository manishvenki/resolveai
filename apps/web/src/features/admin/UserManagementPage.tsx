import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { Shield } from "lucide-react";
import type { UserPublic, UserRole } from "@resolveai/shared";
import {
  Badge,
  ErrorState,
  LoadingState,
  Table,
  type TableColumn,
} from "@/components/ui";
import { adminAssignUserRole, adminFetchUsers } from "@/lib/api/auth";
import { ApiClientError } from "@/lib/api/client";

const ROLES: UserRole[] = ["SUPPORT_AGENT", "SUPERVISOR", "SUPER_ADMIN"];

export function UserManagementPage() {
  const queryClient = useQueryClient();

  const usersQuery = useQuery({
    queryKey: ["admin-users"],
    queryFn: adminFetchUsers,
    retry: 1,
  });

  const roleMutation = useMutation({
    mutationFn: ({ userId, role }: { userId: string; role: UserRole }) =>
      adminAssignUserRole(userId, role),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["admin-users"] });
    },
  });

  const columns: TableColumn<UserPublic>[] = [
    {
      key: "user",
      header: "User",
      render: (u) => (
        <div>
          <p className="font-medium text-white">{u.full_name}</p>
          <p className="font-mono text-xs text-[#8D96A6]">{u.email}</p>
        </div>
      ),
    },
    {
      key: "status",
      header: "Verification",
      render: (u) => (
        <Badge variant={u.is_email_verified ? "success" : "warning"} dot>
          {u.is_email_verified ? "Verified" : "Unverified"}
        </Badge>
      ),
    },
    {
      key: "role",
      header: "Role",
      render: (u) => (
        <select
          aria-label={`Assign role for ${u.email}`}
          value={u.role}
          disabled={roleMutation.isPending}
          onChange={(e) =>
            roleMutation.mutate({
              userId: u.id,
              role: e.target.value as UserRole,
            })
          }
          className="rounded-lg border border-[#2C313D] bg-[#0F1115] px-2.5 py-1.5 font-mono text-xs text-white focus:border-[#FF6B2C] focus:outline-none"
        >
          {ROLES.map((r) => (
            <option key={r} value={r}>
              {r}
            </option>
          ))}
        </select>
      ),
    },
  ];

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="space-y-6"
    >
      <div>
        <Badge variant="accent" className="gap-1">
          <Shield className="h-3 w-3" /> SUPER_ADMIN
        </Badge>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight text-white">
          User &amp; Role Administration
        </h1>
        <p className="mt-1 text-sm text-[#9AA2B1]">
          Backend-enforced role governance. Only verified SUPER_ADMIN sessions can
          modify user roles.
        </p>
      </div>

      {roleMutation.isError && (
        <ErrorState
          title="Role update rejected"
          message={
            roleMutation.error instanceof ApiClientError
              ? roleMutation.error.message
              : "Could not update user role."
          }
        />
      )}

      {usersQuery.isLoading ? (
        <LoadingState title="Loading workspace directory" />
      ) : usersQuery.isError ? (
        <ErrorState
          title="Unable to load users"
          message={
            usersQuery.error instanceof ApiClientError
              ? usersQuery.error.message
              : "Insufficient permissions or network error."
          }
          onRetry={() => void usersQuery.refetch()}
        />
      ) : (
        <Table
          columns={columns}
          data={usersQuery.data ?? []}
          rowKey={(row) => row.id}
        />
      )}
    </motion.div>
  );
}
