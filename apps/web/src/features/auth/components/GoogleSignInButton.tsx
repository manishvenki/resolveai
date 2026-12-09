import { AlertCircle, Loader2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { publicEnv } from "@/lib/env";

interface GoogleCredentialResponse {
  credential?: string;
}

interface GoogleAccountsId {
  initialize: (options: {
    client_id: string;
    callback: (response: GoogleCredentialResponse) => void;
    cancel_on_tap_outside?: boolean;
  }) => void;
  renderButton: (
    parent: HTMLElement,
    options: {
      theme?: "outline" | "filled_blue" | "filled_black";
      size?: "large" | "medium" | "small";
      text?: "signin_with" | "signup_with" | "continue_with";
      shape?: "rectangular" | "pill";
      width?: number;
    },
  ) => void;
}

declare global {
  interface Window {
    google?: {
      accounts?: {
        id?: GoogleAccountsId;
      };
    };
  }
}

const GIS_SCRIPT_SRC = "https://accounts.google.com/gsi/client";

export interface GoogleSignInButtonProps {
  onCredential: (idToken: string) => Promise<void> | void;
  onError: (message: string) => void;
  disabled?: boolean;
  label?: "signin_with" | "signup_with" | "continue_with";
}

export function GoogleSignInButton({
  onCredential,
  onError,
  disabled = false,
  label = "continue_with",
}: GoogleSignInButtonProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const onCredentialRef = useRef(onCredential);
  const onErrorRef = useRef(onError);
  const [scriptState, setScriptState] = useState<"loading" | "ready" | "error">(
    publicEnv.googleClientId ? "loading" : "error",
  );

  onCredentialRef.current = onCredential;
  onErrorRef.current = onError;

  useEffect(() => {
    const clientId = publicEnv.googleClientId;
    if (!clientId) {
      setScriptState("error");
      return;
    }

    let cancelled = false;

    const mountGisButton = () => {
      if (cancelled || !containerRef.current || !window.google?.accounts?.id) {
        return false;
      }
      try {
        containerRef.current.innerHTML = "";
        window.google.accounts.id.initialize({
          client_id: clientId,
          callback: (response) => {
            if (!response.credential) {
              onErrorRef.current("Google sign-in was cancelled or returned no credential.");
              return;
            }
            void onCredentialRef.current(response.credential);
          },
          cancel_on_tap_outside: true,
        });
        window.google.accounts.id.renderButton(containerRef.current, {
          theme: "filled_black",
          size: "large",
          text: label,
          shape: "rectangular",
          width: 340,
        });
        setScriptState("ready");
        return true;
      } catch {
        setScriptState("error");
        onErrorRef.current("Unable to initialize Google Identity Services.");
        return false;
      }
    };

    if (mountGisButton()) {
      return () => {
        cancelled = true;
      };
    }

    let script = document.querySelector<HTMLScriptElement>(
      `script[src="${GIS_SCRIPT_SRC}"]`,
    );
    const handleLoad = () => {
      if (!mountGisButton() && !cancelled) {
        setScriptState("error");
        onErrorRef.current("Google Sign-In failed to initialize.");
      }
    };
    const handleError = () => {
      if (!cancelled) {
        setScriptState("error");
        onErrorRef.current("Unable to load Google Identity Services script.");
      }
    };

    if (!script) {
      script = document.createElement("script");
      script.src = GIS_SCRIPT_SRC;
      script.async = true;
      script.defer = true;
      document.head.appendChild(script);
    }

    script.addEventListener("load", handleLoad);
    script.addEventListener("error", handleError);

    return () => {
      cancelled = true;
      script?.removeEventListener("load", handleLoad);
      script?.removeEventListener("error", handleError);
    };
  }, [label]);

  if (!publicEnv.googleClientId) {
    return (
      <div
        className="rounded-lg border border-[#252A34] bg-[#0F1115] px-3.5 py-2.5 text-xs text-[#8D96A6] flex items-center gap-2"
        role="note"
      >
        <AlertCircle className="h-4 w-4 text-[#FF6B2C] shrink-0" />
        <span>Google Sign-In is unavailable until VITE_GOOGLE_CLIENT_ID is configured.</span>
      </div>
    );
  }

  return (
    <div className="space-y-2">
      {scriptState === "loading" && (
        <div className="flex h-10 items-center justify-center gap-2 rounded-lg border border-[#252A34] bg-[#0F1115] text-xs text-[#8D96A6]">
          <Loader2 className="h-3.5 w-3.5 animate-spin text-[#FF6B2C]" />
          Loading Google Sign-In...
        </div>
      )}
      {scriptState === "error" && (
        <div
          className="rounded-lg border border-[#7F1D1D]/60 bg-[#1B1014] px-3 py-2 text-xs text-[#FCA5A5]"
          role="alert"
        >
          Google Sign-In could not be loaded. Check network access or try email login.
        </div>
      )}
      <div
        ref={containerRef}
        aria-disabled={disabled}
        className={
          disabled
            ? "pointer-events-none opacity-50 flex justify-center"
            : "flex justify-center"
        }
      />
    </div>
  );
}
