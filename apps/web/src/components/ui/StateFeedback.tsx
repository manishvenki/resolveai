import { AlertTriangle, CheckCircle2, Inbox, Loader2 } from "lucide-react";
import type { ReactNode } from "react";
import { Button } from "@/components/ui/Button";

export function LoadingState({
  title = "Loading platform state",
  description = "Fetching live service readiness from the ResolveAI API...",
}: {
  title?: string;
  description?: string;
}) {
  return (
    <div
      className="enterprise-card rounded-xl px-6 py-10 flex flex-col items-center justify-center text-center"
      role="status"
      aria-live="polite"
    >
      <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-[#FF6B2C]/12 border border-[#FF6B2C]/25 text-[#FF6B2C]">
        <Loader2 className="h-5 w-5 animate-spin" aria-hidden="true" />
      </div>
      <h4 className="mt-4 text-sm font-semibold text-[#F5F7FA]">{title}</h4>
      <p className="mt-1 max-w-md text-xs text-[#8D96A6]">{description}</p>
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="enterprise-card rounded-xl px-6 py-10 flex flex-col items-center justify-center text-center">
      <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-[#1A1D24] border border-[#2A2F3A] text-[#8D96A6]">
        <Inbox className="h-5 w-5" aria-hidden="true" />
      </div>
      <h4 className="mt-4 text-sm font-semibold text-[#F5F7FA]">{title}</h4>
      <p className="mt-1 max-w-md text-xs text-[#8D96A6] leading-relaxed">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorState({
  title = "Unable to connect to backend",
  message,
  onRetry,
}: {
  title?: string;
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      className="rounded-xl border border-[#7F1D1D]/60 bg-[#1B1014] px-5 py-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
      role="alert"
    >
      <div className="flex items-start gap-3.5">
        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-[#EF4444]/15 text-[#FCA5A5]">
          <AlertTriangle className="h-4.5 w-4.5" aria-hidden="true" />
        </div>
        <div>
          <h4 className="text-sm font-semibold text-[#FECACA]">{title}</h4>
          <p className="mt-0.5 text-xs text-[#FCA5A5]/85 leading-relaxed">{message}</p>
        </div>
      </div>
      {onRetry && (
        <Button variant="secondary" size="sm" onClick={onRetry} className="shrink-0">
          Retry check
        </Button>
      )}
    </div>
  );
}

export function SuccessBanner({
  title,
  message,
}: {
  title: string;
  message: string;
}) {
  return (
    <div className="rounded-xl border border-[#10B981]/30 bg-[#0D1E19] px-5 py-4 flex items-start gap-3.5">
      <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#10B981]/15 text-[#6EE7B7]">
        <CheckCircle2 className="h-4.5 w-4.5" aria-hidden="true" />
      </div>
      <div>
        <h4 className="text-sm font-semibold text-[#D1FAE5]">{title}</h4>
        <p className="mt-0.5 text-xs text-[#A7F3D0]/85 leading-relaxed">{message}</p>
      </div>
    </div>
  );
}
