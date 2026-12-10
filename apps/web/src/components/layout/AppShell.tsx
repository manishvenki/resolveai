import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Bell,
  BookOpen,
  Bot,
  Check,
  CheckCircle2,
  FileSearch,
  Globe,
  Headphones,
  Layers,
  LogOut,
  Menu,
  MessageSquare,
  Mic,
  Palette,
  PhoneCall,
  Settings2,
  Shield,
  ShieldCheck,
  Ticket,
  UserCircle2,
  Users,
  X,
} from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { BrandMark } from "@/components/layout/BrandMark";
import { Badge, Button, EmptyState, LoadingState, Modal } from "@/components/ui";
import { useAuth } from "@/features/auth/AuthContext";
import { getApiAccessToken } from "@/lib/api/client";
import {
  fetchNotifications,
  markAllNotificationsRead,
  markNotificationRead,
} from "@/lib/api/operations";
import { fetchHealthStatus } from "@/lib/api/system";
import { cn } from "@/lib/cn";
import { publicEnv, resolveWsUrl } from "@/lib/env";

interface NavItem {
  to: string;
  label: string;
  icon: ReactNode;
  badge?: string;
}

const foundationLinks: NavItem[] = [
  { to: "/", label: "Architecture Overview", icon: <Layers className="h-4 w-4" /> },
  { to: "/profile", label: "Account & Sessions", icon: <UserCircle2 className="h-4 w-4" />, badge: "Active" },
  { to: "/design-system", label: "Design System", icon: <Palette className="h-4 w-4" /> },
  { to: "/environment", label: "Runtime & Diagnostics", icon: <Settings2 className="h-4 w-4" /> },
];

const domainBoundaryLinks: NavItem[] = [
  { to: "/modules/auth", label: "Authentication", icon: <ShieldCheck className="h-4 w-4" />, badge: "Active" },
  { to: "/modules/calls", label: "Voice Calls", icon: <PhoneCall className="h-4 w-4" />, badge: "Active" },
  { to: "/modules/translation", label: "Translation", icon: <Globe className="h-4 w-4" />, badge: "Active" },
  { to: "/modules/agents", label: "AI Agents", icon: <Bot className="h-4 w-4" />, badge: "Active" },
  { to: "/modules/tickets", label: "Tickets", icon: <Ticket className="h-4 w-4" />, badge: "Active" },
  { to: "/modules/customers", label: "Customers", icon: <Users className="h-4 w-4" />, badge: "Active" },
  { to: "/modules/resolution", label: "Issue Resolution", icon: <CheckCircle2 className="h-4 w-4" />, badge: "Active" },
  { to: "/modules/knowledge", label: "Knowledge Base", icon: <BookOpen className="h-4 w-4" />, badge: "Active" },
  { to: "/modules/analytics", label: "Analytics", icon: <Activity className="h-4 w-4" />, badge: "Active" },
];

export function AppShell({ children }: { children: ReactNode }) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notificationsOpen, setNotificationsOpen] = useState(false);
  const [isLoggingOut, setIsLoggingOut] = useState(false);
  const location = useLocation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { user, logout, hasPermission } = useAuth();

  const healthQuery = useQuery({
    queryKey: ["system-health"],
    queryFn: fetchHealthStatus,
    retry: 1,
    refetchInterval: 30000,
  });

  const canReadNotifications = Boolean(user && hasPermission("notifications:read"));
  const notificationsQuery = useQuery({
    queryKey: ["ops", "notifications"],
    queryFn: () => fetchNotifications(false, 1),
    enabled: canReadNotifications,
    refetchInterval: 45000,
  });

  const markReadMutation = useMutation({
    mutationFn: (id: string) => markNotificationRead(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["ops", "notifications"] });
    },
  });

  const markAllReadMutation = useMutation({
    mutationFn: () => markAllNotificationsRead(),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["ops", "notifications"] });
    },
  });

  useEffect(() => {
    const token = getApiAccessToken();
    if (!user || !token || typeof WebSocket === "undefined") return;
    if (!hasPermission("tickets:read") && !hasPermission("notifications:read")) return;

    let socket: WebSocket | null = null;
    try {
      socket = new WebSocket(`${resolveWsUrl("/ws/operations")}?token=${encodeURIComponent(token)}`);
      socket.onmessage = (event) => {
        try {
          const parsed = JSON.parse(String(event.data)) as { event?: string };
          const eventName = parsed.event ?? "";
          if (eventName.startsWith("notification.")) {
            void queryClient.invalidateQueries({ queryKey: ["ops", "notifications"] });
          }
          if (
            eventName.startsWith("ticket.") ||
            eventName.startsWith("escalation.") ||
            eventName.startsWith("agent.") ||
            eventName.startsWith("conversation.")
          ) {
            void queryClient.invalidateQueries({ queryKey: ["tickets"] });
            void queryClient.invalidateQueries({ queryKey: ["ops"] });
            void queryClient.invalidateQueries({ queryKey: ["escalations"] });
            void queryClient.invalidateQueries({ queryKey: ["conversations"] });
          }
        } catch {
          // Ignore malformed WS payloads cleanly
        }
      };
    } catch {
      socket = null;
    }

    return () => {
      socket?.close();
    };
  }, [user, hasPermission, queryClient]);

  const apiOnline = healthQuery.isSuccess && healthQuery.data.status !== "unhealthy";
  const apiStatusLabel = healthQuery.isLoading
    ? "Checking API..."
    : apiOnline
      ? `API ${healthQuery.data.status}`
      : "API offline";

  const handleLogout = async () => {
    setIsLoggingOut(true);
    try {
      await logout();
      navigate("/login", { replace: true });
    } finally {
      setIsLoggingOut(false);
    }
  };

  const renderNavSection = (title: string, items: NavItem[]) => (
    <div className="space-y-1">
      <p className="px-3 pb-1 text-[10px] font-semibold uppercase tracking-[0.14em] text-[#666F7E]">
        {title}
      </p>
      {items.map((item) => (
        <NavLink
          key={item.to}
          to={item.to}
          end={item.to === "/"}
          onClick={() => setMobileOpen(false)}
          className={({ isActive }) =>
            cn(
              "flex items-center justify-between gap-2 rounded-lg px-3 py-2 text-[13px] font-medium transition-colors",
              isActive
                ? "bg-[#FF6B2C]/14 text-white border border-[#FF6B2C]/30"
                : "text-[#9AA2B1] border border-transparent hover:bg-[#171A21] hover:text-[#F5F7FA]",
            )
          }
        >
          <span className="flex items-center gap-2.5 truncate">
            <span className="text-[#FF7A42]/90 shrink-0">{item.icon}</span>
            <span className="truncate">{item.label}</span>
          </span>
          {item.badge && (
            <span
              className={cn(
                "rounded px-1.5 py-0.5 text-[10px] font-medium",
                item.badge === "Active"
                  ? "bg-[#10B981]/15 text-[#6EE7B7]"
                  : "bg-[#1B1F27] text-[#7D8594]",
              )}
            >
              {item.badge}
            </span>
          )}
        </NavLink>
      ))}
    </div>
  );

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between">
      <div className="space-y-6">
        <div className="flex items-center gap-3 px-2 pt-1">
          <BrandMark className="h-9 w-9 shrink-0" />
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <span className="text-sm font-semibold tracking-tight text-white">
                {publicEnv.appName}
              </span>
              <Badge variant="accent" className="px-1.5 py-0 text-[10px]">
                v1.0
              </Badge>
            </div>
            <p className="truncate text-[11px] text-[#7D8594]">
              Enterprise Voice Platform
            </p>
          </div>
        </div>

        <nav aria-label="Primary navigation" className="space-y-6">
          {renderNavSection("Workspace", foundationLinks)}
          {(hasPermission("conversations:read") || hasPermission("knowledge:read")) &&
            renderNavSection(
              "Voice & AI Support",
              [
                ...(hasPermission("conversations:read")
                  ? [
                      {
                        to: "/voice",
                        label: "Voice Support",
                        icon: <Mic className="h-4 w-4" />,
                        badge: "Active",
                      },
                      {
                        to: "/conversations",
                        label: "Conversations",
                        icon: <MessageSquare className="h-4 w-4" />,
                        badge: "Active",
                      },
                      {
                        to: "/escalations",
                        label: "Issues & Escalations",
                        icon: <AlertTriangle className="h-4 w-4" />,
                        badge: "Active",
                      },
                    ]
                  : []),
                ...(hasPermission("knowledge:read")
                  ? [
                      {
                        to: "/knowledge",
                        label: "Knowledge Base",
                        icon: <BookOpen className="h-4 w-4" />,
                        badge: hasPermission("knowledge:write") ? "Manage" : "Read",
                      },
                    ]
                  : []),
              ],
            )}
          {(hasPermission("tickets:read") ||
            hasPermission("escalations:assign") ||
            hasPermission("analytics:read")) &&
            renderNavSection(
              "Support Operations",
              [
                ...(hasPermission("tickets:read")
                  ? [
                      {
                        to: "/agent",
                        label: "Agent Workspace",
                        icon: <Headphones className="h-4 w-4" />,
                        badge: "Queue",
                      },
                    ]
                  : []),
                ...(hasPermission("escalations:assign")
                  ? [
                      {
                        to: "/supervisor",
                        label: "Supervisor Ops",
                        icon: <Activity className="h-4 w-4" />,
                        badge: "SLA",
                      },
                    ]
                  : []),
                ...(hasPermission("analytics:read")
                  ? [
                      {
                        to: "/analytics",
                        label: "Support Analytics",
                        icon: <BarChart3 className="h-4 w-4" />,
                        badge: "Live",
                      },
                    ]
                  : []),
              ],
            )}
          {(hasPermission("users:read") || hasPermission("audit:read")) &&
            renderNavSection(
              "Administration",
              [
                ...(hasPermission("users:read")
                  ? [
                      {
                        to: "/admin/users",
                        label: "User & Role Access",
                        icon: <Shield className="h-4 w-4" />,
                        badge: "RBAC",
                      },
                    ]
                  : []),
                ...(hasPermission("audit:read")
                  ? [
                      {
                        to: "/admin/audit-logs",
                        label: "Security Audit Logs",
                        icon: <FileSearch className="h-4 w-4" />,
                        badge: "Audit",
                      },
                    ]
                  : []),
              ],
            )}
          {renderNavSection("Domain Boundaries", domainBoundaryLinks)}
        </nav>
      </div>

      {user && (
        <div className="mt-6 rounded-xl border border-[#222630] bg-[#121419] p-3.5 space-y-3">
          <Link
            to="/profile"
            onClick={() => setMobileOpen(false)}
            className="block space-y-1 group"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="truncate text-xs font-semibold text-white group-hover:text-[#FF9A6C]">
                {user.full_name}
              </span>
              <Badge variant={user.is_email_verified ? "success" : "warning"} dot>
                {user.is_active ? "Active" : "Disabled"}
              </Badge>
            </div>
            <p className="truncate font-mono text-[11px] text-[#7D8594]">
              {user.email}
            </p>
            <div className="pt-1">
              <Badge variant="neutral" className="font-mono text-[10px]">
                {user.role}
              </Badge>
            </div>
          </Link>

          <Button
            variant="secondary"
            size="sm"
            className="w-full"
            isLoading={isLoggingOut}
            leftIcon={<LogOut className="h-3.5 w-3.5" />}
            onClick={() => void handleLogout()}
          >
            Sign Out
          </Button>
        </div>
      )}
    </div>
  );

  return (
    <div className="min-h-screen flex bg-[#0B0C0E] text-[#F5F7FA]">
      <aside className="hidden lg:flex lg:w-68 lg:shrink-0 lg:flex-col border-r border-[#1D212A] bg-[#0E1014]/90 px-3.5 py-5">
        {sidebarContent}
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/75 backdrop-blur-xs"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-10 w-72 max-w-[85vw] border-r border-[#232730] bg-[#0E1014] px-4 py-5 overflow-y-auto">
            <div className="mb-4 flex justify-end">
              <button
                type="button"
                onClick={() => setMobileOpen(false)}
                aria-label="Close navigation menu"
                className="rounded-lg p-1.5 text-[#9AA2B1] hover:bg-[#1A1D24] hover:text-white"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            {sidebarContent}
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-15 items-center justify-between gap-4 border-b border-[#1D212A] bg-[#0B0C0E]/85 px-4 sm:px-6 lg:px-8 backdrop-blur-md">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation menu"
              className="rounded-lg p-2 text-[#A1A9B8] hover:bg-[#171A21] hover:text-white lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="min-w-0">
              <p className="truncate text-xs font-medium text-[#8D96A6]">
                Intelligent Voice Support &amp; Autonomous Issue Resolution
              </p>
              <p className="truncate font-mono text-[11px] text-[#5F6775]">
                {location.pathname}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2.5 shrink-0">
            {canReadNotifications && (
              <button
                type="button"
                aria-label="Open notifications"
                onClick={() => setNotificationsOpen(true)}
                className="relative rounded-lg border border-[#232730] bg-[#14171E] p-2 text-[#D1D7E2] transition-colors hover:border-[#FF6B2C]/50 hover:text-white cursor-pointer"
              >
                <Bell className="h-4 w-4" />
                {(notificationsQuery.data?.unread_count ?? 0) > 0 && (
                  <span
                    data-testid="unread-notifications-badge"
                    className="absolute -right-1.5 -top-1.5 flex h-4.5 min-w-4.5 items-center justify-center rounded-full bg-[#FF6B2C] px-1 text-[10px] font-bold text-white"
                  >
                    {notificationsQuery.data?.unread_count}
                  </span>
                )}
              </button>
            )}
            <Badge
              variant={
                healthQuery.isLoading ? "neutral" : apiOnline ? "success" : "warning"
              }
              dot
            >
              {apiStatusLabel}
            </Badge>
            {user && (
              <Link to="/profile" className="hidden sm:inline-flex">
                <Badge variant="accent" className="font-mono">
                  {user.role}
                </Badge>
              </Link>
            )}
            <Badge variant="neutral" className="hidden md:inline-flex font-mono">
              {publicEnv.appEnv}
            </Badge>
          </div>
        </header>

        <main className="flex-1 px-4 py-6 sm:px-6 lg:px-8">
          <div className="mx-auto w-full max-w-6xl">{children}</div>
        </main>
      </div>

      <Modal
        open={notificationsOpen}
        onClose={() => setNotificationsOpen(false)}
        title="Operations Notifications"
        description="Real-time alerts for ticket assignments, escalations, replies, and SLA events."
        footer={
          (notificationsQuery.data?.unread_count ?? 0) > 0 ? (
            <Button
              size="sm"
              variant="secondary"
              disabled={markAllReadMutation.isPending}
              leftIcon={<Check className="h-3.5 w-3.5" />}
              onClick={() => markAllReadMutation.mutate()}
            >
              Mark all read
            </Button>
          ) : undefined
        }
      >
        {notificationsQuery.isLoading ? (
          <LoadingState title="Loading notifications" />
        ) : !notificationsQuery.data || notificationsQuery.data.items.length === 0 ? (
          <EmptyState
            title="No notifications yet"
            description="Notifications for ticket updates, assignments, and escalations appear here."
          />
        ) : (
          <div className="max-h-96 space-y-2.5 overflow-y-auto pr-1">
            {notificationsQuery.data.items.map((item) => (
              <div
                key={item.id}
                className={cn(
                  "rounded-xl border p-3 transition-colors",
                  item.is_read
                    ? "border-[#222630] bg-[#0F1115]/70"
                    : "border-[#FF6B2C]/35 bg-[#FF6B2C]/8",
                )}
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="text-xs font-semibold text-white">{item.title}</p>
                    <p className="mt-1 text-xs text-[#C7CEDB]">{item.message}</p>
                    <p className="mt-1 font-mono text-[10px] text-[#7D8594]">
                      {new Date(item.created_at).toLocaleString()}
                    </p>
                  </div>
                  {!item.is_read && (
                    <Button
                      size="sm"
                      variant="ghost"
                      disabled={markReadMutation.isPending}
                      onClick={() => markReadMutation.mutate(item.id)}
                    >
                      Mark read
                    </Button>
                  )}
                </div>
                {item.link_path && (
                  <div className="mt-2">
                    <Link
                      to={item.link_path}
                      onClick={() => {
                        if (!item.is_read) markReadMutation.mutate(item.id);
                        setNotificationsOpen(false);
                      }}
                      className="text-xs font-medium text-[#FF9A6C] hover:underline"
                    >
                      Open destination &rarr;
                    </Link>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </Modal>
    </div>
  );
}
