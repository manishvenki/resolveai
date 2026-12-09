import type { HTMLAttributes, ReactNode } from "react";
import { cn } from "@/lib/cn";

export type BadgeVariant =
  | "neutral"
  | "accent"
  | "success"
  | "warning"
  | "danger"
  | "info";

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  variant?: BadgeVariant;
  dot?: boolean;
  children: ReactNode;
}

const badgeStyles: Record<BadgeVariant, { pill: string; dot: string }> = {
  neutral: {
    pill: "bg-[#1C2028] text-[#B8C0CE] border-[#2C323E]",
    dot: "bg-[#8D96A6]",
  },
  accent: {
    pill: "bg-[#FF6B2C]/14 text-[#FF9A6C] border-[#FF6B2C]/35",
    dot: "bg-[#FF6B2C]",
  },
  success: {
    pill: "bg-[#10B981]/12 text-[#6EE7B7] border-[#10B981]/30",
    dot: "bg-[#34D399]",
  },
  warning: {
    pill: "bg-[#F59E0B]/12 text-[#FCD34D] border-[#F59E0B]/30",
    dot: "bg-[#FBBF24]",
  },
  danger: {
    pill: "bg-[#EF4444]/12 text-[#FCA5A5] border-[#EF4444]/30",
    dot: "bg-[#F87171]",
  },
  info: {
    pill: "bg-[#38BDF8]/12 text-[#7DD3FC] border-[#38BDF8]/30",
    dot: "bg-[#38BDF8]",
  },
};

export function Badge({
  variant = "neutral",
  dot = false,
  className,
  children,
  ...props
}: BadgeProps) {
  const styles = badgeStyles[variant];
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium tracking-wide",
        styles.pill,
        className,
      )}
      {...props}
    >
      {dot && (
        <span
          className={cn("h-1.5 w-1.5 rounded-full shrink-0", styles.dot)}
          aria-hidden="true"
        />
      )}
      {children}
    </span>
  );
}
