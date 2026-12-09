import { Eye, EyeOff, Lock } from "lucide-react";
import { useState, type InputHTMLAttributes } from "react";
import { Input } from "@/components/ui";
import { cn } from "@/lib/cn";

export interface PasswordRule {
  id: string;
  label: string;
  passed: boolean;
}

export function evaluatePasswordStrength(password: string): {
  rules: PasswordRule[];
  score: number;
  label: string;
} {
  const rules: PasswordRule[] = [
    { id: "len", label: "At least 10 characters", passed: password.length >= 10 },
    { id: "upper", label: "Uppercase letter", passed: /[A-Z]/.test(password) },
    { id: "lower", label: "Lowercase letter", passed: /[a-z]/.test(password) },
    { id: "digit", label: "Number", passed: /[0-9]/.test(password) },
    { id: "special", label: "Special character", passed: /[^A-Za-z0-9\s]/.test(password) },
  ];

  const score = rules.filter((r) => r.passed).length;
  const label =
    score <= 1 ? "Weak" : score <= 3 ? "Fair" : score === 4 ? "Strong" : "Enterprise Strong";

  return { rules, score, label };
}

export interface PasswordInputProps extends Omit<InputHTMLAttributes<HTMLInputElement>, "type"> {
  label: string;
  error?: string;
  hint?: string;
  showStrength?: boolean;
}

export function PasswordInput({
  label,
  error,
  hint,
  showStrength = false,
  value = "",
  ...props
}: PasswordInputProps) {
  const [visible, setVisible] = useState(false);
  const stringValue = typeof value === "string" ? value : "";
  const strength = showStrength ? evaluatePasswordStrength(stringValue) : null;

  return (
    <div className="space-y-2">
      <Input
        {...props}
        type={visible ? "text" : "password"}
        label={label}
        value={value}
        error={error}
        hint={hint}
        leftIcon={<Lock className="h-4 w-4" />}
        rightSlot={
          <button
            type="button"
            onClick={() => setVisible((prev) => !prev)}
            aria-label={visible ? `Hide ${label}` : `Show ${label}`}
            className="rounded p-1 text-[#8D96A6] transition-colors hover:bg-[#1E222B] hover:text-white cursor-pointer"
          >
            {visible ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
          </button>
        }
      />

      {strength && stringValue.length > 0 && (
        <div className="space-y-1.5 rounded-lg border border-[#232730] bg-[#0E1014] p-2.5">
          <div className="flex items-center justify-between text-[11px]">
            <span className="text-[#8D96A6]">Password strength</span>
            <span
              className={cn(
                "font-medium",
                strength.score === 5
                  ? "text-[#6EE7B7]"
                  : strength.score >= 3
                    ? "text-[#FCD34D]"
                    : "text-[#FCA5A5]",
              )}
            >
              {strength.label}
            </span>
          </div>
          <div className="grid grid-cols-5 gap-1">
            {[1, 2, 3, 4, 5].map((step) => (
              <div
                key={step}
                className={cn(
                  "h-1 rounded-full transition-colors",
                  step <= strength.score
                    ? strength.score === 5
                      ? "bg-[#10B981]"
                      : strength.score >= 3
                        ? "bg-[#F59E0B]"
                        : "bg-[#EF4444]"
                    : "bg-[#232730]",
                )}
              />
            ))}
          </div>
          <ul className="grid grid-cols-1 sm:grid-cols-2 gap-x-2 gap-y-0.5 pt-0.5 text-[11px]">
            {strength.rules.map((rule) => (
              <li
                key={rule.id}
                className={rule.passed ? "text-[#6EE7B7]" : "text-[#7D8594]"}
              >
                {rule.passed ? "✓" : "•"} {rule.label}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
