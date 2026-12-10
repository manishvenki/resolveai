import { useMutation, useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { Cpu, Radio, RefreshCw } from "lucide-react";
import { useState } from "react";
import type { ProviderHealth } from "@resolveai/shared";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  ErrorState,
} from "@/components/ui";
import { ApiClientError, getApiAccessToken } from "@/lib/api/client";
import { fetchHealthStatus, verifyAiProvidersLive } from "@/lib/api/system";
import { resolveWsUrl } from "@/lib/env";

type WsTestStatus = "idle" | "connecting" | "connected" | "error";

export function EnvironmentPage() {
  const [wsStatus, setWsStatus] = useState<WsTestStatus>("idle");
  const [wsLog, setWsLog] = useState<string[]>([]);
  const [liveResults, setLiveResults] = useState<Record<string, ProviderHealth> | null>(null);
  const [verifyError, setVerifyError] = useState<string | null>(null);

  const healthQuery = useQuery({
    queryKey: ["system-health"],
    queryFn: fetchHealthStatus,
    retry: 1,
  });

  const verifyMutation = useMutation({
    mutationFn: verifyAiProvidersLive,
    onSuccess: (data) => {
      setLiveResults(data);
      setVerifyError(null);
    },
    onError: (err) => {
      setVerifyError(
        err instanceof ApiClientError ? err.message : "Live provider verification failed.",
      );
    },
  });

  const testWebSocketHandshake = () => {
    setWsStatus("connecting");
    const token = getApiAccessToken();
    const wsPath = token ? `/ws/operations?token=${encodeURIComponent(token)}` : "/ws/session";
    const wsUrl = resolveWsUrl(wsPath);
    setWsLog([`Connecting to ${token ? "/ws/operations" : "/ws/session"}...`]);

    const socket = new WebSocket(wsUrl);

    socket.onopen = () => {
      setWsStatus("connected");
      setWsLog((prev) => [...prev, "WebSocket open. Sending ping heartbeat..."]);
      socket.send(JSON.stringify({ event: "ping" }));
    };

    socket.onmessage = (event) => {
      const msg = String(event.data);
      setWsLog((prev) => [...prev, `Received: ${msg}`]);
      if (msg.includes('"pong"')) {
        socket.close(1000, "WebSocket diagnostics probe complete");
      }
    };

    socket.onerror = () => {
      setWsStatus("error");
      setWsLog((prev) => [...prev, "WebSocket connection error."]);
    };

    socket.onclose = (event) => {
      setWsLog((prev) => [
        ...prev,
        `Closed (code ${event.code}${event.reason ? `: ${event.reason}` : ""}).`,
      ]);
    };
  };

  const providers = liveResults ?? healthQuery.data?.dependencies.ai_providers ?? {};

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="space-y-6"
    >
      <div>
        <Badge variant="neutral">System Administration</Badge>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight text-white">
          System &amp; Provider Diagnostics
        </h1>
        <p className="mt-1 text-sm text-[#9AA2B1]">
          Run active AI provider checks and WebSocket connectivity verification.
        </p>
      </div>

      {verifyError && <ErrorState title="Provider verification error" message={verifyError} />}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between gap-2">
              <div>
                <CardTitle className="flex items-center gap-2">
                  <Cpu className="h-4 w-4 text-[#FF6B2C]" />
                  Live AI &amp; Voice Provider Checks
                </CardTitle>
                <CardDescription>
                  Executes live metadata &amp; local synthesis checks across Gemini, Groq, and Piper.
                </CardDescription>
              </div>
              <Button
                variant="secondary"
                size="sm"
                leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
                isLoading={verifyMutation.isPending}
                onClick={() => verifyMutation.mutate()}
              >
                Verify Providers
              </Button>
            </div>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            {Object.values(providers).map((p) => (
              <div
                key={p.provider_id}
                className="rounded-lg border border-[#232730] bg-[#0B0C0E] p-3 space-y-1"
              >
                <div className="flex items-center justify-between">
                  <span className="font-mono font-semibold text-white">{p.provider_id}</span>
                  <Badge
                    variant={
                      p.status === "healthy"
                        ? "success"
                        : p.status === "configured"
                          ? "info"
                          : p.status === "degraded"
                            ? "warning"
                            : "danger"
                    }
                    dot
                  >
                    {p.status}
                  </Badge>
                </div>
                <p className="text-[11px] text-[#9AA2B1]">{p.detail}</p>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div className="flex items-center justify-between gap-2">
              <div>
                <CardTitle className="flex items-center gap-2">
                  <Radio className="h-4 w-4 text-[#FF6B2C]" />
                  WebSocket Diagnostics Probe
                </CardTitle>
                <CardDescription>
                  Tests real-time authenticated WebSocket connectivity and heartbeat round-trip.
                </CardDescription>
              </div>
              <Badge
                variant={
                  wsStatus === "connected"
                    ? "success"
                    : wsStatus === "error"
                      ? "danger"
                      : "neutral"
                }
                dot
              >
                {wsStatus}
              </Badge>
            </div>
          </CardHeader>
          <CardContent className="space-y-4">
            <Button
              variant="secondary"
              size="sm"
              leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
              isLoading={wsStatus === "connecting"}
              onClick={testWebSocketHandshake}
            >
              Run WebSocket Probe
            </Button>

            <div className="rounded-lg border border-[#232730] bg-[#0B0C0E] p-3 font-mono text-[11px] text-[#A1A9B8] min-h-24 max-h-44 overflow-y-auto space-y-1">
              {wsLog.length === 0 ? (
                <span className="text-[#5F6775]">
                  Click &quot;Run WebSocket Probe&quot; to test WebSocket ping/pong.
                </span>
              ) : (
                wsLog.map((line, index) => <div key={index}>{line}</div>)
              )}
            </div>
          </CardContent>
        </Card>
      </div>
    </motion.div>
  );
}
