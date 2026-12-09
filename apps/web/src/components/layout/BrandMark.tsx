export function BrandMark({ className = "h-8 w-8" }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 36 36"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
    >
      <rect
        x="1"
        y="1"
        width="34"
        height="34"
        rx="9"
        fill="url(#resolveai_bg)"
        stroke="#2F3542"
        strokeWidth="1.2"
      />
      <path
        d="M11 18C11 14.134 14.134 11 18 11C21.866 11 25 14.134 25 18"
        stroke="#FF6B2C"
        strokeWidth="2.4"
        strokeLinecap="round"
      />
      <path
        d="M14.5 18V22.5M18 15.5V24.5M21.5 18V22.5"
        stroke="#F5F7FA"
        strokeWidth="2.2"
        strokeLinecap="round"
      />
      <defs>
        <linearGradient
          id="resolveai_bg"
          x1="2"
          y1="2"
          x2="34"
          y2="34"
          gradientUnits="userSpaceOnUse"
        >
          <stop stopColor="#1D212A" />
          <stop offset="1" stopColor="#0E1014" />
        </linearGradient>
      </defs>
    </svg>
  );
}
