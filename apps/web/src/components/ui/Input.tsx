import { useId, type InputHTMLAttributes, type ReactNode } from "react";
import { cn } from "@/lib/cn";

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  hint?: string;
  error?: string;
  leftIcon?: ReactNode;
  rightSlot?: ReactNode;
}

export function Input({
  label,
  hint,
  error,
  leftIcon,
  rightSlot,
  className,
  id,
  ...props
}: InputProps) {
  const generatedId = useId();
  const inputId = id ?? generatedId;
  const hintId = `${inputId}-hint`;
  const errorId = `${inputId}-error`;

  return (
    <div className="w-full space-y-1.5">
      {label && (
        <label
          htmlFor={inputId}
          className="block text-xs font-medium tracking-wide text-[#C7CEDB]"
        >
          {label}
        </label>
      )}
      <div className="relative flex items-center">
        {leftIcon && (
          <span
            className="pointer-events-none absolute left-3 text-[#707887]"
            aria-hidden="true"
          >
            {leftIcon}
          </span>
        )}
        <input
          id={inputId}
          aria-invalid={Boolean(error)}
          aria-describedby={error ? errorId : hint ? hintId : undefined}
          className={cn(
            "w-full h-10 rounded-lg bg-[#0F1115] border text-sm text-[#F5F7FA] placeholder:text-[#636B7A]",
            "transition-colors duration-150",
            "focus:outline-none focus:ring-2 focus:ring-[#FF6B2C]/35",
            leftIcon ? "pl-9.5" : "pl-3.5",
            rightSlot ? "pr-10" : "pr-3.5",
            error
              ? "border-[#EF4444]/70 focus:border-[#EF4444]"
              : "border-[#252A34] hover:border-[#343B49] focus:border-[#FF6B2C]",
            "disabled:opacity-50 disabled:cursor-not-allowed",
            className,
          )}
          {...props}
        />
        {rightSlot && (
          <div className="absolute right-2.5 flex items-center">{rightSlot}</div>
        )}
      </div>
      {error ? (
        <p id={errorId} className="text-xs text-[#FCA5A5]" role="alert">
          {error}
        </p>
      ) : (
        hint && (
          <p id={hintId} className="text-xs text-[#7B8494]">
            {hint}
          </p>
        )
      )}
    </div>
  );
}
