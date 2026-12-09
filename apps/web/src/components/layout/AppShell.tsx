import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  AlertTriangle,
  BookOpen,
  Bot,
  CheckCircle2,
  FileSearch,
  Globe,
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
import { useState, type ReactNode } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { BrandMark } from "@/components/layout/BrandMark";
import { Badge, Button } from "@/components/ui";
import { useAuth } from "@/features/auth/AuthContext";
import { fetchHealthStatus } from "@/lib/api/system";
import { cn } from "@/lib/cn";
import { publicEnv } from "@/lib/env";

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
  { to: "/modules/calls", label: "Voice Calls", icon: <PhoneCall className="h-4 w-4" />, badge: "Stage 3" },
  { to: "/modules/translation", label: "Translation", icon: <Globe className="h-4 w-4" />, badge: "Stage 3" },
  { to: "/modules/agents", label: "AI Agents", icon: <Bot className="h-4 w-4" />, badge: "Stage 3" },
  { to: "/modules/tickets", label: "Tickets", icon: <Ticket className="h-4 w-4" />, badge: "Stage 3" },
  { to: "/modules/customers", label: "Customers", icon: <Users className="h-4 w-4" />, badge: "Stage 3" },
  { to: "/modules/resolution", label: "Issue Resolution", icon: <CheckCircle2 className="h-4 w-4" />, badge: "Stage 3" },
  { to: "/modules/knowledge", label: "Knowledge Base", icon: <BookOpen className="h-4 w-4" />, badge: "Stage 3" },
  { to: "/modules/analytics", label: "Analytics", icon: <Activity className="h-4 w-4" />, badge: "Stage 3" },
];

export function AppShell({ children }: { children: ReactNode }) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [isLoggingOut, setIsLoggingOut] = useState(false);
  const location = useLocation();
  const navigate = useNavigate();
  const { user, logout, hasPermission } = useAuth();

  const healthQuery = useQuery({
    queryKey: ["system-health"],
    queryFn: fetchHealthStatus,
    retry: 1,
    refetchInterval: 30000,
  });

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
                Stage 3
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
    </div>
  );
}
