import { useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { ArrowLeft, Bot } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  ErrorState,
  LoadingState,
} from "@/components/ui";
import { ApiClientError } from "@/lib/api/client";
import { fetchConversationDetail } from "@/lib/api/conversations";

export function ConversationDetailPage() {
  const { conversationId = "" } = useParams<{ conversationId: string }>();

  const detailQuery = useQuery({
    queryKey: ["conversation-detail", conversationId],
    queryFn: () => fetchConversationDetail(conversationId),
    enabled: Boolean(conversationId),
    retry: 1,
  });

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="space-y-6"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          to="/conversations"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-[#9AA2B1] hover:text-white"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Conversation History
        </Link>
        {detailQuery.data?.conversation.status === "active" && (
          <Link to={`/voice?conversationId=${detailQuery.data.conversation.id}`}>
            <Button variant="primary" size="sm" leftIcon={<Bot className="h-3.5 w-3.5" />}>
              Resume in Voice Console
            </Button>
          </Link>
        )}
      </div>

      {detailQuery.isLoading ? (
        <LoadingState title="Loading conversation transcript" />
      ) : detailQuery.isError ? (
        <ErrorState
          title="Could not load conversation"
          message={
            detailQuery.error instanceof ApiClientError
              ? detailQuery.error.message
              : "Conversation unavailable or forbidden."
          }
          onRetry={() => void detailQuery.refetch()}
        />
      ) : detailQuery.data ? (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-8">
            <Card>
              <CardHeader>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <CardTitle className="text-base">Full Transcript</CardTitle>
                    <CardDescription className="font-mono text-xs">
                      {detailQuery.data.conversation.id}
                    </CardDescription>
                  </div>
                  <div className="flex gap-2">
                    <Badge variant="info" className="font-mono uppercase">
                      {detailQuery.data.conversation.language}
                    </Badge>
                    <Badge
                      variant={
                        detailQuery.data.conversation.handling_mode === "human"
                          ? "success"
                          : "neutral"
                      }
                      className="font-mono"
                    >
                      {detailQuery.data.conversation.handling_mode === "human"
                        ? "Human Handoff"
                        : "AI Autonomous"}
                    </Badge>
                    <Badge variant="accent" className="font-mono">
                      {detailQuery.data.conversation.resolution_status}
                    </Badge>
                  </div>
                </div>
              </CardHeader>
              <CardContent className="space-y-3">
                {detailQuery.data.messages.map((msg) => (
                  <div
                    key={msg.id}
                    className="rounded-xl border border-[#222630] bg-[#0F1115] p-3.5 space-y-1.5 text-sm"
                  >
                    <div className="flex items-center justify-between text-xs">
                      <Badge
                        variant={
                          msg.sender_role === "customer"
                            ? "accent"
                            : msg.sender_role === "agent"
                              ? "success"
                              : msg.sender_role === "assistant"
                                ? "info"
                                : "neutral"
                        }
                      >
                        {msg.sender_role === "agent" ? "Support Agent" : msg.message_type}
                      </Badge>
                      <span className="font-mono text-[11px] text-[#7D8594]">
                        {new Date(msg.created_at).toLocaleString()}
                      </span>
                    </div>
                    <p className="text-[#E5E9F0] whitespace-pre-wrap">{msg.content}</p>
                    {msg.intent && (
                      <p className="font-mono text-[11px] text-[#8D96A6]">
                        Intent: {msg.intent}
                      </p>
                    )}
                  </div>
                ))}
              </CardContent>
            </Card>
          </div>

          <div className="lg:col-span-4 space-y-4">
            <Card>
              <CardHeader>
                <CardTitle className="text-sm">Issue Resolution Context</CardTitle>
              </CardHeader>
              <CardContent className="space-y-2.5 text-xs">
                <div className="flex justify-between">
                  <span className="text-[#8D96A6]">Category</span>
                  <span className="font-mono text-white">
                    {detailQuery.data.issue?.category ?? "-"}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-[#8D96A6]">Customer Confirmed</span>
                  <span className="font-mono text-white">
                    {detailQuery.data.issue?.confirmed_by_customer ? "Yes" : "No"}
                  </span>
                </div>
                {detailQuery.data.issue?.resolution_summary && (
                  <p className="text-[#C7CEDB] pt-1">
                    Summary: {detailQuery.data.issue.resolution_summary}
                  </p>
                )}
              </CardContent>
            </Card>

            {detailQuery.data.escalation && (
              <Card>
                <CardHeader>
                  <CardTitle className="text-sm text-[#FCD34D]">
                    Human Escalation Record
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-2 text-xs">
                  <div className="flex justify-between">
                    <span className="text-[#8D96A6]">Priority</span>
                    <Badge variant="warning">{detailQuery.data.escalation.priority}</Badge>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[#8D96A6]">Queue Status</span>
                    <Badge variant="neutral">{detailQuery.data.escalation.status}</Badge>
                  </div>
                  <p className="text-[#E5E9F0]">{detailQuery.data.escalation.reason}</p>
                </CardContent>
              </Card>
            )}
          </div>
        </div>
      ) : null}
    </motion.div>
  );
}
