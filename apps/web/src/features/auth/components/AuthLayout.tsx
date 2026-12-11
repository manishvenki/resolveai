import { motion } from "framer-motion";
import type { ReactNode } from "react";
import { BrandMark } from "@/components/layout/BrandMark";
import { Badge } from "@/components/ui";
import { publicEnv } from "@/lib/env";

export function AuthLayout({
  title,
  subtitle,
  children,
  footer,
}: {
  title: string;
  subtitle: string;
  children: ReactNode;
  footer?: ReactNode;
}) {
  return (
    <div className="min-h-screen flex flex-col justify-center bg-[#0B0C0E] px-4 py-10 sm:px-6">
      <motion.div
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.22 }}
        className="mx-auto w-full max-w-md space-y-6"
      >
        <div className="flex flex-col items-center text-center space-y-3">
          <div className="flex items-center gap-3">
            <BrandMark className="h-10 w-10" />
            <div className="text-left">
              <div className="flex items-center gap-2">
                <span className="text-base font-semibold tracking-tight text-white">
                  {publicEnv.appName}
                </span>
                <Badge variant="accent" className="text-[10px]">
                  Voice &amp; AI
                </Badge>
              </div>
              <p className="text-[11px] text-[#7D8594]">
                Multilingual Speech, Translation &amp; English Q&amp;A
              </p>
            </div>
          </div>

          <div className="pt-2">
            <h1 className="text-2xl font-semibold tracking-tight text-white">{title}</h1>
            <p className="mt-1 text-xs leading-relaxed text-[#9AA2B1]">{subtitle}</p>
          </div>
        </div>

        <div className="enterprise-card rounded-2xl p-6 sm:p-7 space-y-5">{children}</div>

        {footer && <div className="text-center text-xs text-[#8D96A6]">{footer}</div>}
      </motion.div>
    </div>
  );
}
