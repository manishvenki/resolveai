import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  Languages,
  Loader2,
  Mic,
  MicOff,
  PhoneOff,
  Play,
  Send,
  Square,
  Volume2,
  VolumeX,
} from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import type {
  ConversationDetailPayload,
  ConversationMessagePublic,
  EscalationPriority,
  RetrievedKnowledgeSnippet,
} from "@resolveai/shared";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
  ErrorState,
  Input,
  LoadingState,
  Modal,
  SuccessBanner,
} from "@/components/ui";
import { useAuth } from "@/features/auth/AuthContext";
import { ApiClientError, getApiAccessToken } from "@/lib/api/client";
import {
  createConversation,
  endConversation,
  fetchConversationDetail,
  sendConversationMessage,
  sendConversationVoiceTurn,
} from "@/lib/api/conversations";
import { confirmIssueResolved, escalateIssue } from "@/lib/api/issues";
import {
  fetchSupportedLanguages,
  synthesizeSpeechAudio,
} from "@/lib/api/voice";
import { resolveWsUrl } from "@/lib/env";

type MicPermissionState = "idle" | "recording" | "denied" | "unsupported";

export function VoiceSupportPage() {
  const { hasPermission } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const initialConversationId = searchParams.get("conversationId");
  const queryClient = useQueryClient();

  const [selectedLanguage, setSelectedLanguage] = useState("en");
  const [activeConversationId, setActiveConversationId] = useState<string | null>(
    initialConversationId,
  );
  const [detail, setDetail] = useState<ConversationDetailPayload | null>(null);
  const [retrievedSnippets, setRetrievedSnippets] = useState<
    RetrievedKnowledgeSnippet[]
  >([]);
  const [suggestedAction, setSuggestedAction] = useState<string | null>(null);

  const [textMessage, setTextMessage] = useState("");
  const [micState, setMicState] = useState<MicPermissionState>("idle");
  const [micError, setMicError] = useState<string | null>(null);
  const [voiceStatusNote, setVoiceStatusNote] = useState<string | null>(null);
  const [wsConnected, setWsConnected] = useState(false);
  const [wsStageLabel, setWsStageLabel] = useState<string | null>(null);

  // Audio playback state
  const [isMuted, setIsMuted] = useState(false);
  const [isPlayingAudio, setIsPlayingAudio] = useState(false);
  const [synthesizingMsgId, setSynthesizingMsgId] = useState<string | null>(null);
  const [ttsError, setTtsError] = useState<string | null>(null);

  // Dialogs
  const [resolveOpen, setResolveOpen] = useState(false);
  const [resolveSummary, setResolveSummary] = useState("");
  const [escalateOpen, setEscalateOpen] = useState(false);
  const [escalateReason, setEscalateReason] = useState("");
  const [escalatePriority, setEscalatePriority] =
    useState<EscalationPriority>("medium");
  const [actionNotice, setActionNotice] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const audioPlayerRef = useRef<HTMLAudioElement | null>(null);
  const objectUrlRef = useRef<string | null>(null);

  const languagesQuery = useQuery({
    queryKey: ["voice-languages"],
    queryFn: fetchSupportedLanguages,
    retry: 1,
  });

  // Load existing conversation if opened via ?conversationId=
  useEffect(() => {
    if (!initialConversationId) return;
    if (detail?.conversation?.id === initialConversationId) return;
    let active = true;
    void fetchConversationDetail(initialConversationId)
      .then((res) => {
        if (!active || !res.conversation) return;
        setDetail(res);
        setSelectedLanguage(res.conversation.language);
        setActiveConversationId(res.conversation.id);
      })
      .catch((err) => {
        if (!active) return;
        setActionError(
          err instanceof ApiClientError
            ? err.message
            : "Could not load requested conversation.",
        );
      });
    return () => {
      active = false;
    };
  }, [initialConversationId, detail?.conversation?.id]);

  // Authenticated WebSocket subscription for live conversation events
  useEffect(() => {
    if (!activeConversationId) {
      setWsConnected(false);
      setWsStageLabel(null);
      return;
    }
    const token = getApiAccessToken();
    if (!token) return;

    const wsUrl = resolveWsUrl(
      `/ws/voice/${activeConversationId}?token=${encodeURIComponent(token)}`,
    );
    const socket = new WebSocket(wsUrl);

    socket.onopen = () => setWsConnected(true);
    socket.onclose = () => setWsConnected(false);
    socket.onerror = () => setWsConnected(false);
    socket.onmessage = (event) => {
      try {
        const data = JSON.parse(String(event.data)) as { event?: string };
        if (data.event && data.event !== "pong") {
          setWsStageLabel(data.event);
          if (
            (data.event === "ticket.message.created" ||
              data.event === "ticket.status.updated" ||
              data.event === "conversation.handoff.started" ||
              data.event === "conversation.handoff.completed") &&
            activeConversationId
          ) {
            void fetchConversationDetail(activeConversationId)
              .then((fresh) => setDetail(fresh))
              .catch(() => undefined);
          }
        }
      } catch {
        // ignore non-JSON frames
      }
    };

    return () => {
      socket.close();
    };
  }, [activeConversationId]);

  // Clean up audio object URL & microphone stream on unmount
  useEffect(() => {
    return () => {
      if (objectUrlRef.current) {
        URL.revokeObjectURL(objectUrlRef.current);
      }
      mediaStreamRef.current?.getTracks().forEach((t) => t.stop());
    };
  }, []);

  const currentLangMeta = languagesQuery.data?.find(
    (l) => l.code === selectedLanguage,
  );

  const stopPlayback = () => {
    if (audioPlayerRef.current) {
      audioPlayerRef.current.pause();
      audioPlayerRef.current.currentTime = 0;
    }
    setIsPlayingAudio(false);
  };

  const playAssistantMessage = async (msg: ConversationMessagePublic) => {
    if (isMuted) return;
    setTtsError(null);
    setSynthesizingMsgId(msg.id);
    try {
      stopPlayback();
      const wavBlob = await synthesizeSpeechAudio({
        text: msg.content,
        language: msg.language || selectedLanguage,
      });
      if (objectUrlRef.current) {
        URL.revokeObjectURL(objectUrlRef.current);
      }
      const url = URL.createObjectURL(wavBlob);
      objectUrlRef.current = url;
      const audio = new Audio(url);
      audioPlayerRef.current = audio;
      audio.onended = () => setIsPlayingAudio(false);
      audio.onerror = () => {
        setIsPlayingAudio(false);
        setTtsError("Audio playback failed in this browser.");
      };
      setIsPlayingAudio(true);
      await audio.play();
    } catch (err) {
      setIsPlayingAudio(false);
      setTtsError(
        err instanceof ApiClientError
          ? err.message
          : "Speech synthesis is unavailable for this language.",
      );
    } finally {
      setSynthesizingMsgId(null);
    }
  };

  const startSessionMutation = useMutation({
    mutationFn: () => createConversation(selectedLanguage),
    onSuccess: async (created) => {
      setDetail(created);
      setActiveConversationId(created.conversation.id);
      setSearchParams({ conversationId: created.conversation.id });
      setRetrievedSnippets([]);
      setSuggestedAction(null);
      setActionError(null);
      setActionNotice("Started new multilingual support session.");
      await queryClient.invalidateQueries({ queryKey: ["conversations"] });
    },
    onError: (err) => {
      setActionError(
        err instanceof ApiClientError
          ? err.message
          : "Unable to start support conversation.",
      );
    },
  });

  const sendMessageMutation = useMutation({
    mutationFn: (content: string) =>
      sendConversationMessage(activeConversationId!, {
        content,
        message_type: "USER_TEXT",
        language: selectedLanguage,
      }),
    onSuccess: async (turn) => {
      setTextMessage("");
      setActionError(null);
      setRetrievedSnippets(turn.retrieved_knowledge);
      setSuggestedAction(turn.suggested_next_action);
      setDetail((prev) => ({
        conversation: turn.conversation,
        messages: [
          ...(prev?.messages ?? []),
          turn.customer_message,
          ...(turn.assistant_message ? [turn.assistant_message] : []),
        ],
        issue: turn.issue,
        escalation: turn.escalation ?? prev?.escalation ?? null,
      }));
      await queryClient.invalidateQueries({ queryKey: ["conversations"] });
      if (
        !isMuted &&
        currentLangMeta?.tts_supported &&
        turn.assistant_message &&
        turn.assistant_message.sender_role === "assistant"
      ) {
        void playAssistantMessage(turn.assistant_message);
      }
    },
    onError: (err) => {
      setActionError(
        err instanceof ApiClientError
          ? err.message
          : "Failed to process conversation turn.",
      );
    },
  });

  const voiceTurnMutation = useMutation({
    mutationFn: (blob: Blob) =>
      sendConversationVoiceTurn(
        activeConversationId!,
        blob,
        selectedLanguage,
        blob.type.includes("wav") ? "recording.wav" : "recording.webm",
      ),
    onSuccess: async (res) => {
      setActionError(null);
      setVoiceStatusNote(
        `Transcribed (${res.transcription.provider_id}): "${res.transcription.text}"`,
      );
      setRetrievedSnippets(res.turn.retrieved_knowledge);
      setSuggestedAction(res.turn.suggested_next_action);
      setDetail((prev) => ({
        conversation: res.turn.conversation,
        messages: [
          ...(prev?.messages ?? []),
          res.turn.customer_message,
          ...(res.turn.assistant_message ? [res.turn.assistant_message] : []),
        ],
        issue: res.turn.issue,
        escalation: res.turn.escalation ?? prev?.escalation ?? null,
      }));
      await queryClient.invalidateQueries({ queryKey: ["conversations"] });
      if (
        !isMuted &&
        currentLangMeta?.tts_supported &&
        res.turn.assistant_message &&
        res.turn.assistant_message.sender_role === "assistant"
      ) {
        void playAssistantMessage(res.turn.assistant_message);
      }
    },
    onError: (err) => {
      setActionError(
        err instanceof ApiClientError
          ? err.message
          : "Voice turn transcription or AI processing failed.",
      );
    },
  });

  const endSessionMutation = useMutation({
    mutationFn: () => endConversation(activeConversationId!),
    onSuccess: async (endedConv) => {
      stopPlayback();
      setDetail((prev) =>
        prev ? { ...prev, conversation: endedConv } : prev,
      );
      setActionNotice("Conversation ended cleanly.");
      await queryClient.invalidateQueries({ queryKey: ["conversations"] });
    },
    onError: (err) => {
      setActionError(
        err instanceof ApiClientError ? err.message : "Failed to end session.",
      );
    },
  });

  const resolveMutation = useMutation({
    mutationFn: () =>
      confirmIssueResolved(detail!.issue!.id, resolveSummary.trim()),
    onSuccess: async (updatedIssue) => {
      setResolveOpen(false);
      setResolveSummary("");
      setDetail((prev) =>
        prev
          ? {
              ...prev,
              issue: updatedIssue,
              conversation: { ...prev.conversation, resolution_status: "RESOLVED" },
            }
          : prev,
      );
      setActionNotice("Issue marked as RESOLVED after your confirmation.");
      await queryClient.invalidateQueries({ queryKey: ["issues"] });
    },
    onError: (err) => {
      setActionError(
        err instanceof ApiClientError ? err.message : "Failed to confirm resolution.",
      );
    },
  });

  const escalateMutation = useMutation({
    mutationFn: () =>
      escalateIssue(detail!.issue!.id, escalateReason.trim(), escalatePriority),
    onSuccess: async (createdEsc) => {
      setEscalateOpen(false);
      setEscalateReason("");
      setDetail((prev) =>
        prev
          ? {
              ...prev,
              escalation: createdEsc,
              issue: prev.issue ? { ...prev.issue, status: "ESCALATED" } : null,
              conversation: {
                ...prev.conversation,
                resolution_status: "ESCALATED",
                escalation_id: createdEsc.id,
              },
            }
          : prev,
      );
      setActionNotice(
        `Escalation record ${createdEsc.id.slice(0, 8)} created for human support.`,
      );
      await queryClient.invalidateQueries({ queryKey: ["escalations"] });
    },
    onError: (err) => {
      setActionError(
        err instanceof ApiClientError ? err.message : "Escalation request failed.",
      );
    },
  });

  const startRecording = async () => {
    setMicError(null);
    setVoiceStatusNote(null);
    if (
      typeof navigator === "undefined" ||
      !navigator.mediaDevices?.getUserMedia ||
      typeof MediaRecorder === "undefined"
    ) {
      setMicState("unsupported");
      setMicError(
        "Microphone capture is not supported in this browser environment. Use the text input below.",
      );
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      mediaStreamRef.current = stream;
      audioChunksRef.current = [];
      const recorder = new MediaRecorder(stream);
      mediaRecorderRef.current = recorder;

      recorder.ondataavailable = (ev) => {
        if (ev.data.size > 0) {
          audioChunksRef.current.push(ev.data);
        }
      };
      recorder.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        mediaStreamRef.current = null;
        setMicState("idle");
        const blob = new Blob(audioChunksRef.current, {
          type: recorder.mimeType || "audio/webm",
        });
        if (blob.size > 0 && activeConversationId) {
          voiceTurnMutation.mutate(blob);
        }
      };

      recorder.start();
      setMicState("recording");
    } catch {
      setMicState("denied");
      setMicError(
        "Microphone permission was denied or no input device is available.",
      );
    }
  };

  const stopRecording = () => {
    if (mediaRecorderRef.current && mediaRecorderRef.current.state === "recording") {
      mediaRecorderRef.current.stop();
    }
  };

  const handleSendText = (e: FormEvent) => {
    e.preventDefault();
    if (!textMessage.trim() || !activeConversationId) return;
    sendMessageMutation.mutate(textMessage.trim());
  };

  const isEnded = detail?.conversation?.status === "ended";
  const isBusy =
    sendMessageMutation.isPending || voiceTurnMutation.isPending;

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="space-y-6"
    >
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="accent" dot>
              Multilingual Voice &amp; AI Support
            </Badge>
            {activeConversationId && (
              <Badge variant={wsConnected ? "success" : "neutral"} dot>
                {wsConnected
                  ? `Live WS${wsStageLabel ? ` · ${wsStageLabel}` : ""}`
                  : "Turn-Based HTTP"}
              </Badge>
            )}
          </div>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight text-white">
            Voice Support Console
          </h1>
          <p className="mt-1 text-sm text-[#9AA2B1]">
            Speak or type in your supported language. Audio uploads are transcribed via
            Groq Whisper (turn-based), grounded against the Knowledge Base, and synthesized
            via local Piper TTS models where installed.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <Button
            variant="secondary"
            size="md"
            leftIcon={isMuted ? <VolumeX className="h-4 w-4" /> : <Volume2 className="h-4 w-4" />}
            onClick={() => {
              if (!isMuted) stopPlayback();
              setIsMuted((prev) => !prev);
            }}
          >
            {isMuted ? "Unmute Audio" : "Mute Audio"}
          </Button>

          {!activeConversationId || isEnded ? (
            <Button
              variant="primary"
              size="md"
              isLoading={startSessionMutation.isPending}
              leftIcon={<Bot className="h-4 w-4" />}
              onClick={() => startSessionMutation.mutate()}
            >
              Start Conversation
            </Button>
          ) : (
            <Button
              variant="danger"
              size="md"
              isLoading={endSessionMutation.isPending}
              leftIcon={<PhoneOff className="h-4 w-4" />}
              onClick={() => endSessionMutation.mutate()}
            >
              End Conversation
            </Button>
          )}
        </div>
      </div>

      {/* Language Selector & Capabilities */}
      <Card>
        <CardContent className="pt-5">
          {languagesQuery.isLoading ? (
            <LoadingState title="Checking language & provider capabilities" />
          ) : languagesQuery.isError ? (
            <ErrorState
              title="Could not load language capabilities"
              message={
                languagesQuery.error instanceof ApiClientError
                  ? languagesQuery.error.message
                  : "Backend API unreachable."
              }
              onRetry={() => void languagesQuery.refetch()}
            />
          ) : (
            <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
              <div className="flex items-center gap-3">
                <Languages className="h-5 w-5 text-[#FF6B2C] shrink-0" />
                <div>
                  <label
                    htmlFor="voice-language-select"
                    className="block text-xs font-medium text-[#8D96A6]"
                  >
                    Conversation Language
                  </label>
                  <select
                    id="voice-language-select"
                    value={selectedLanguage}
                    onChange={(e) => setSelectedLanguage(e.target.value)}
                    disabled={Boolean(activeConversationId && !isEnded)}
                    className="mt-1 h-9 rounded-lg border border-[#2C323E] bg-[#0B0C0E] px-3 text-xs text-white focus:border-[#FF6B2C] focus:outline-none disabled:opacity-60"
                  >
                    {(languagesQuery.data ?? []).map((lang) => (
                      <option key={lang.code} value={lang.code}>
                        {lang.name} ({lang.native_name})
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              {currentLangMeta && (
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <Badge variant={currentLangMeta.stt_supported ? "success" : "warning"}>
                    STT: {currentLangMeta.stt_supported ? "Whisper Ready" : "Unconfigured"}
                  </Badge>
                  <Badge variant={currentLangMeta.llm_supported ? "success" : "warning"}>
                    AI: {currentLangMeta.llm_supported ? "Gemini Ready" : "Unconfigured"}
                  </Badge>
                  <Badge variant={currentLangMeta.tts_supported ? "success" : "neutral"}>
                    TTS: {currentLangMeta.tts_supported ? "Piper Ready" : "Text Fallback"}
                  </Badge>
                </div>
              )}
            </div>
          )}
          {currentLangMeta?.notes && (
            <p className="mt-2.5 text-[11px] text-[#8D96A6]">{currentLangMeta.notes}</p>
          )}
        </CardContent>
      </Card>

      {actionNotice && <SuccessBanner title="Session Update" message={actionNotice} />}
      {voiceStatusNote && <SuccessBanner title="Speech Transcribed" message={voiceStatusNote} />}
      {(actionError || micError || ttsError) && (
        <ErrorState
          title="Voice Support Notice"
          message={actionError || micError || ttsError || ""}
          onRetry={() => {
            setActionError(null);
            setMicError(null);
            setTtsError(null);
          }}
        />
      )}

      {detail?.conversation.handling_mode === "human" && (
        <SuccessBanner
          title="Human Support Specialist Active"
          message="A human support specialist is handling this conversation. Autonomous AI auto-replies are paused."
        />
      )}

      {!activeConversationId ? (
        <EmptyState
          title="Ready to start a support session"
          description="Select your preferred language above and click Start Conversation to begin voice or text troubleshooting."
        />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* Left: Transcript & Voice Controls */}
          <div className="lg:col-span-8 space-y-4">
            <Card>
              <CardHeader>
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <CardTitle className="text-base">Conversation Transcript</CardTitle>
                    <CardDescription className="font-mono text-xs">
                      Session {detail?.conversation.id.slice(0, 12) ?? activeConversationId.slice(0, 12)}
                    </CardDescription>
                  </div>
                  {isPlayingAudio && (
                    <Button variant="secondary" size="sm" onClick={stopPlayback}>
                      <Square className="h-3.5 w-3.5 mr-1" /> Stop Playback
                    </Button>
                  )}
                </div>
              </CardHeader>
              <CardContent className="space-y-3 max-h-[460px] overflow-y-auto">
                {(detail?.messages ?? []).map((msg) => (
                  <div
                    key={msg.id}
                    className={`rounded-xl border p-3.5 text-sm ${
                      msg.sender_role === "customer"
                        ? "border-[#FF6B2C]/30 bg-[#FF6B2C]/8 ml-6"
                        : msg.sender_role === "agent"
                          ? "border-[#10B981]/35 bg-[#10B981]/10 mr-6"
                          : msg.sender_role === "assistant"
                            ? "border-[#262B36] bg-[#14171E] mr-6"
                            : "border-[#1E222B] bg-[#0E1014] text-xs text-[#8D96A6]"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 mb-1.5">
                      <div className="flex items-center gap-2">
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
                        {msg.detected_language && (
                          <span className="font-mono text-[10px] text-[#8D96A6]">
                            lang:{msg.detected_language}
                          </span>
                        )}
                        {msg.confidence !== null && (
                          <span className="font-mono text-[10px] text-[#8D96A6]">
                            conf:{Math.round(msg.confidence * 100)}%
                          </span>
                        )}
                      </div>

                      {msg.sender_role === "assistant" && (
                        <Button
                          variant="ghost"
                          size="sm"
                          disabled={isMuted || !currentLangMeta?.tts_supported}
                          isLoading={synthesizingMsgId === msg.id}
                          leftIcon={<Play className="h-3 w-3" />}
                          onClick={() => void playAssistantMessage(msg)}
                        >
                          Listen
                        </Button>
                      )}
                    </div>

                    <p className="text-[#F5F7FA] whitespace-pre-wrap leading-relaxed">
                      {msg.content}
                    </p>

                    {msg.referenced_article_ids.length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {msg.referenced_article_ids.map((aid) => (
                          <Badge key={aid} variant="neutral" className="font-mono text-[10px]">
                            KB:{aid.slice(0, 8)}
                          </Badge>
                        ))}
                      </div>
                    )}
                  </div>
                ))}

                {isBusy && (
                  <div className="flex items-center gap-2 rounded-xl border border-[#262B36] bg-[#14171E] p-3 text-xs text-[#FF9A6C]">
                    <Loader2 className="h-4 w-4 animate-spin" />
                    <span>
                      {voiceTurnMutation.isPending
                        ? "Transcribing speech and retrieving grounded knowledge..."
                        : "Analyzing issue and retrieving grounded knowledge..."}
                    </span>
                  </div>
                )}
              </CardContent>
            </Card>

            {/* Voice Recording + Text Input Controls */}
            {!isEnded && (
              <Card>
                <CardContent className="pt-5 space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#232730] bg-[#0E1014] p-3.5">
                    <div className="flex items-center gap-3">
                      {micState === "recording" ? (
                        <span className="flex h-3 w-3 rounded-full bg-[#FF6B2C] animate-pulse" />
                      ) : (
                        <Mic className="h-4 w-4 text-[#FF6B2C]" />
                      )}
                      <div>
                        <p className="text-xs font-medium text-white">
                          {micState === "recording"
                            ? "Listening... Click Stop & Send when finished speaking"
                            : "Turn-Based Voice Input"}
                        </p>
                        <p className="text-[11px] text-[#8D96A6]">
                          Record microphone speech for Whisper transcription or type below.
                        </p>
                      </div>
                    </div>

                    {micState === "recording" ? (
                      <Button
                        variant="danger"
                        size="md"
                        leftIcon={<MicOff className="h-4 w-4" />}
                        onClick={stopRecording}
                      >
                        Stop &amp; Send Voice
                      </Button>
                    ) : (
                      <Button
                        variant="secondary"
                        size="md"
                        disabled={isBusy}
                        leftIcon={<Mic className="h-4 w-4 text-[#FF6B2C]" />}
                        onClick={() => void startRecording()}
                      >
                        Record Voice
                      </Button>
                    )}
                  </div>

                  <form onSubmit={handleSendText} className="flex gap-2">
                    <input
                      type="text"
                      value={textMessage}
                      onChange={(e) => setTextMessage(e.target.value)}
                      placeholder="Describe your issue or reply to troubleshooting steps..."
                      disabled={isBusy}
                      aria-label="Customer message"
                      className="flex-1 h-10 rounded-lg border border-[#2C323E] bg-[#0B0C0E] px-3.5 text-sm text-white placeholder-[#666F7E] focus:border-[#FF6B2C] focus:outline-none"
                    />
                    <Button
                      type="submit"
                      variant="primary"
                      size="md"
                      isLoading={sendMessageMutation.isPending}
                      disabled={!textMessage.trim() || isBusy}
                      leftIcon={<Send className="h-4 w-4" />}
                    >
                      Send
                    </Button>
                  </form>
                </CardContent>
              </Card>
            )}
          </div>

          {/* Right: Issue Resolution State & Grounded Knowledge */}
          <div className="lg:col-span-4 space-y-4">
            <Card>
              <CardHeader>
                <CardTitle className="text-sm">Autonomous Issue Resolution</CardTitle>
                <CardDescription>
                  Server-validated classification and resolution state
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3 text-xs">
                <div className="flex items-center justify-between border-b border-[#1E222B] pb-2">
                  <span className="text-[#8D96A6]">Resolution Status</span>
                  <Badge variant="accent" className="font-mono">
                    {detail?.issue?.status ?? detail?.conversation.resolution_status ?? "NEW"}
                  </Badge>
                </div>
                <div className="flex items-center justify-between border-b border-[#1E222B] pb-2">
                  <span className="text-[#8D96A6]">Category</span>
                  <span className="font-mono text-white">
                    {detail?.issue?.category ?? detail?.conversation.issue_category ?? "general_enquiries"}
                  </span>
                </div>
                <div className="flex items-center justify-between border-b border-[#1E222B] pb-2">
                  <span className="text-[#8D96A6]">Intent</span>
                  <span className="font-mono text-[#B8C0CE]">
                    {detail?.issue?.intent_id ?? detail?.conversation.intent_id ?? "-"}
                  </span>
                </div>

                {suggestedAction && (
                  <div className="rounded-lg border border-[#FF6B2C]/25 bg-[#FF6B2C]/8 p-2.5">
                    <span className="text-[11px] font-semibold text-[#FF9A6C] block">
                      Next Recommended Action
                    </span>
                    <p className="text-xs text-[#E5E9F0] mt-0.5">{suggestedAction}</p>
                  </div>
                )}

                {detail?.issue && detail.issue.attempted_steps.length > 0 && (
                  <div className="space-y-1">
                    <span className="text-[#8D96A6] block">Attempted Troubleshooting Steps</span>
                    <ul className="space-y-1 list-disc list-inside text-[#D1D7E2]">
                      {detail.issue.attempted_steps.map((step) => (
                        <li key={step}>{step}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {detail?.escalation && (
                  <div className="rounded-lg border border-[#F59E0B]/30 bg-[#F59E0B]/10 p-3 space-y-1.5">
                    <span className="font-semibold text-[#FCD34D] block">
                      Escalated to Human Support
                    </span>
                    <p className="text-[11px] text-[#F5F7FA]">{detail.escalation.reason}</p>
                    <p className="font-mono text-[10px] text-[#9AA2B1]">
                      Priority: {detail.escalation.priority} · ID: {detail.escalation.id.slice(0, 8)}
                    </p>
                    {detail.escalation.ticket_id && hasPermission("tickets:read") && (
                      <Link
                        to={`/tickets/${detail.escalation.ticket_id}`}
                        className="inline-block text-[11px] font-medium text-[#FF9A6C] hover:underline"
                      >
                        Open Support Ticket &rarr;
                      </Link>
                    )}
                  </div>
                )}

                {detail?.issue &&
                  detail.issue.status !== "RESOLVED" &&
                  detail.issue.status !== "ESCALATED" &&
                  detail.issue.status !== "CLOSED" && (
                    <div className="flex flex-col gap-2 pt-2">
                      <Button
                        variant="secondary"
                        size="sm"
                        leftIcon={<CheckCircle2 className="h-3.5 w-3.5 text-[#6EE7B7]" />}
                        onClick={() => setResolveOpen(true)}
                      >
                        Confirm Issue Resolved
                      </Button>
                      <Button
                        variant="danger"
                        size="sm"
                        leftIcon={<AlertTriangle className="h-3.5 w-3.5" />}
                        onClick={() => setEscalateOpen(true)}
                      >
                        Request Human Agent
                      </Button>
                    </div>
                  )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="text-sm">Grounded Knowledge Sources</CardTitle>
                <CardDescription>
                  Published KB articles retrieved during this turn
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-2.5 text-xs">
                {retrievedSnippets.length === 0 ? (
                  <p className="text-[#7D8594]">
                    No KB snippets cited for the latest turn yet.
                  </p>
                ) : (
                  retrievedSnippets.map((snip) => (
                    <div
                      key={snip.article_id}
                      className="rounded-lg border border-[#222630] bg-[#0F1115] p-2.5 space-y-1"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-medium text-white truncate">
                          {snip.title}
                        </span>
                        <Badge variant="neutral" className="font-mono text-[10px]">
                          {snip.relevance_score}
                        </Badge>
                      </div>
                      <p className="text-[11px] text-[#9AA2B1] line-clamp-3">
                        {snip.excerpt}
                      </p>
                    </div>
                  ))
                )}
              </CardContent>
            </Card>
          </div>
        </div>
      )}

      {/* Confirm Resolved Modal */}
      <Modal
        open={resolveOpen}
        onClose={() => setResolveOpen(false)}
        title="Confirm Issue Resolution"
        description="Marks this issue RESOLVED based on your explicit confirmation."
        footer={
          <>
            <Button variant="secondary" size="sm" onClick={() => setResolveOpen(false)}>
              Cancel
            </Button>
            <Button
              variant="primary"
              size="sm"
              isLoading={resolveMutation.isPending}
              onClick={() => resolveMutation.mutate()}
            >
              Confirm Resolved
            </Button>
          </>
        }
      >
        <Input
          label="Resolution Notes (optional)"
          value={resolveSummary}
          onChange={(e) => setResolveSummary(e.target.value)}
          placeholder="Steps resolved the login issue cleanly"
        />
      </Modal>

      {/* Escalate to Human Modal */}
      <Modal
        open={escalateOpen}
        onClose={() => setEscalateOpen(false)}
        title="Escalate to Human Support"
        description="Creates a persistent escalation record with your full transcript and context."
        footer={
          <>
            <Button variant="secondary" size="sm" onClick={() => setEscalateOpen(false)}>
              Cancel
            </Button>
            <Button
              variant="danger"
              size="sm"
              isLoading={escalateMutation.isPending}
              disabled={escalateReason.trim().length < 3}
              onClick={() => escalateMutation.mutate()}
            >
              Create Escalation Record
            </Button>
          </>
        }
      >
        <div className="space-y-3">
          <Input
            label="Reason for Escalation"
            value={escalateReason}
            onChange={(e) => setEscalateReason(e.target.value)}
            placeholder="Need billing adjustment review from human specialist"
            required
          />
          <div>
            <label
              htmlFor="esc-priority"
              className="block text-xs font-medium text-[#C7CEDB] mb-1.5"
            >
              Priority
            </label>
            <select
              id="esc-priority"
              value={escalatePriority}
              onChange={(e) =>
                setEscalatePriority(e.target.value as EscalationPriority)
              }
              className="w-full h-9.5 rounded-lg border border-[#2C323E] bg-[#0B0C0E] px-3 text-xs text-white focus:border-[#FF6B2C] focus:outline-none"
            >
              <option value="low">low</option>
              <option value="medium">medium</option>
              <option value="high">high</option>
              <option value="urgent">urgent</option>
            </select>
          </div>
        </div>
      </Modal>
    </motion.div>
  );
}
