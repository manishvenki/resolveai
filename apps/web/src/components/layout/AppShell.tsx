import { useQuery } from "@tanstack/react-query";
import {
  Languages,
  LogOut,
  Menu,
  MessageSquareText,
  Mic,
  Settings2,
  Volume2,
  X,
} from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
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
}

const PRIMARY_MODULES: NavItem[] = [
  { to: "/tts", label: "Text-to-Speech", icon: <Volume2 className="h-4 w-4" /> },
  { to: "/stt", label: "Speech-to-Text", icon: <Mic className="h-4 w-4" /> },
  { to: "/translate", label: "Language Translation", icon: <Languages className="h-4 w-4" /> },
  { to: "/qa", label: "English Q&A", icon: <MessageSquareText className="h-4 w-4" /> },
  { to: "/settings", label: "Settings", icon: <Settings2 className="h-4 w-4" /> },
];

export function AppShell({ children }: { children: ReactNode }) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [isLoggingOut, setIsLoggingOut] = useState(false);
  const navigate = useNavigate();
  const { user, logout } = useAuth();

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

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between">
      <div className="space-y-6">
        <div className="flex items-center gap-3 px-2 pt-1">
          <BrandMark className="h-9 w-9 shrink-0" />
          <div className="min-w-0">
            <span className="block truncate text-sm font-semibold tracking-tight text-white">
              {publicEnv.appName}
            </span>
            <p className="truncate text-[11px] text-[#7D8594]">Multilingual AI &amp; Speech Studio</p>
          </div>
        </div>

        <nav aria-label="Primary navigation" className="space-y-1.5">
          <p className="px-3 pb-1 text-[10px] font-semibold uppercase tracking-[0.14em] text-[#666F7E]">
            Workspace Modules
          </p>
          {PRIMARY_MODULES.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              onClick={() => setMobileOpen(false)}
              className={({ isActive }) =>
                cn(
                  "flex items-center gap-2.5 rounded-lg px-3 py-2.5 text-[13px] font-medium transition-colors",
                  isActive
                    ? "border border-[#FF6B2C]/30 bg-[#FF6B2C]/14 text-white"
                    : "border border-transparent text-[#9AA2B1] hover:bg-[#171A21] hover:text-[#F5F7FA]",
                )
              }
            >
              <span className="shrink-0 text-[#FF7A42]/90">{item.icon}</span>
              <span className="truncate">{item.label}</span>
            </NavLink>
          ))}
        </nav>
      </div>

      {user && (
        <div className="mt-6 space-y-3 rounded-xl border border-[#222630] bg-[#121419] p-3.5">
          <Link
            to="/profile"
            onClick={() => setMobileOpen(false)}
            className="group block space-y-1"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="truncate text-xs font-semibold text-white group-hover:text-[#FF9A6C]">
                {user.full_name}
              </span>
              <Badge variant={user.is_email_verified ? "success" : "warning"} dot>
                {user.is_active ? "Account" : "Disabled"}
              </Badge>
            </div>
            <p className="truncate font-mono text-[11px] text-[#7D8594]">{user.email}</p>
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
    <div className="flex min-h-screen bg-[#0B0C0E] text-[#F5F7FA]">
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
          <aside className="relative z-10 w-72 max-w-[85vw] overflow-y-auto border-r border-[#232730] bg-[#0E1014] px-4 py-5">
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
        <header className="sticky top-0 z-30 flex h-15 items-center justify-between gap-4 border-b border-[#1D212A] bg-[#0B0C0E]/85 px-4 backdrop-blur-md sm:px-6 lg:px-8">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation menu"
              className="rounded-lg p-2 text-[#A1A9B8] hover:bg-[#171A21] hover:text-white lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="min-w-0">
              <p className="truncate text-xs font-medium text-[#A1A9B8]">
                ResolveAI — Multilingual Speech, Translation &amp; English Q&amp;A
              </p>
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-2.5">
            <Badge
              variant={healthQuery.isLoading ? "neutral" : apiOnline ? "success" : "warning"}
              dot
            >
              {apiStatusLabel}
            </Badge>
          </div>
        </header>

        <main className="flex-1 px-4 py-6 sm:px-6 lg:px-8">
          <div className="mx-auto w-full max-w-5xl">{children}</div>
        </main>
      </div>
    </div>
  );
}
