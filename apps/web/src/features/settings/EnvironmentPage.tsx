import { motion } from "framer-motion";
import { Radio, RefreshCw } from "lucide-react";
import { useState } from "react";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui";
import { publicEnv, resolveWsUrl } from "@/lib/env";

type WsTestStatus = "idle" | "connecting" | "connected" | "error";

export function EnvironmentPage() {
  const [wsStatus, setWsStatus] = useState<WsTestStatus>("idle");
  const [wsLog, setWsLog] = useState<string[]>([]);

  const testWebSocketHandshake = () => {
    setWsStatus("connecting");
    const wsUrl = resolveWsUrl("/ws/session");
    setWsLog([`Connecting to ${wsUrl}...`]);

    const socket = new WebSocket(wsUrl);

    socket.onopen = () => {
      setWsStatus("connected");
      setWsLog((prev) => [...prev, "WebSocket open. Sending ping heartbeat..."]);
      socket.send(JSON.stringify({ event: "ping" }));
    };

    socket.onmessage = (event) => {
      setWsLog((prev) => [...prev, `Received: ${String(event.data)}`]);
      if (String(event.data).includes('"pong"')) {
        socket.close(1000, "Stage 1 handshake verification complete");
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

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="space-y-6"
    >
      <div>
        <Badge variant="neutral">Diagnostics</Badge>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight text-white">
          Runtime Configuration &amp; Transport Diagnostics
        </h1>
        <p className="mt-1 text-sm text-[#9AA2B1]">
          Inspect public frontend configuration and verify WebSocket session readiness.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <Card>
          <CardHeader>
            <CardTitle>Public Client Environment</CardTitle>
            <CardDescription>
              Only non-sensitive VITE_* variables are exposed to the browser.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <div className="flex items-center justify-between border-b border-[#1E222B] pb-2">
              <span className="text-[#8D96A6]">VITE_APP_NAME</span>
              <span className="font-mono text-[#F5F7FA]">{publicEnv.appName}</span>
            </div>
            <div className="flex items-center justify-between border-b border-[#1E222B] pb-2">
              <span className="text-[#8D96A6]">VITE_APP_ENV</span>
              <span className="font-mono text-[#F5F7FA]">{publicEnv.appEnv}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-[#8D96A6]">VITE_API_BASE_URL</span>
              <span className="font-mono text-[#FF9A6C]">{publicEnv.apiBaseUrl}</span>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div className="flex items-center justify-between gap-2">
              <div>
                <CardTitle className="flex items-center gap-2">
                  <Radio className="h-4 w-4 text-[#FF6B2C]" />
                  WebSocket Handshake Probe
                </CardTitle>
                <CardDescription>
                  Verifies /api/v1/ws/session readiness for Stage 2 voice streaming.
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
              Run Handshake Test
            </Button>

            <div className="rounded-lg border border-[#232730] bg-[#0B0C0E] p-3 font-mono text-[11px] text-[#A1A9B8] min-h-24 max-h-44 overflow-y-auto space-y-1">
              {wsLog.length === 0 ? (
                <span className="text-[#5F6775]">
                  Click &quot;Run Handshake Test&quot; to test WebSocket ping/pong.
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
