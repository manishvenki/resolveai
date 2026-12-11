import { useMutation, useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { Check, Copy, Send, Trash2, Volume2 } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import type { QAHistoryMessage } from "@resolveai/shared";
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
  LoadingState,
} from "@/components/ui";
import { ApiClientError } from "@/lib/api/client";
import { askEnglishQuestion } from "@/lib/api/qa";
import { fetchSettingsWorkspace } from "@/lib/api/settings";
import { synthesizeSpeechAudio } from "@/lib/api/tts";

interface QAThreadTurn extends QAHistoryMessage {
  id: string;
  model?: string;
}

export function EnglishQAPage() {
  const workspaceQuery = useQuery({
    queryKey: ["settings-workspace"],
    queryFn: fetchSettingsWorkspace,
  });

  const [selectedModel, setSelectedModel] = useState("");
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState<QAThreadTurn[]>([]);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const initializedRef = useRef(false);

  const llmModels = workspaceQuery.data?.llm_models ?? [];
  const savedSettings = workspaceQuery.data?.settings;

  useEffect(() => {
    if (!workspaceQuery.data || initializedRef.current) return;
    setSelectedModel(workspaceQuery.data.settings.qa_model);
    initializedRef.current = true;
  }, [workspaceQuery.data]);

  useEffect(() => {
    return () => {
      if (audioUrl) URL.revokeObjectURL(audioUrl);
    };
  }, [audioUrl]);

  const askMutation = useMutation({
    mutationFn: askEnglishQuestion,
    onSuccess: (payload) => {
      setErrorMsg(null);
      setTurns((prev) => [
        ...prev,
        { role: "user", content: payload.question, id: `u-${Date.now()}` },
        {
          role: "assistant",
          content: payload.answer,
          id: `a-${Date.now() + 1}`,
          model: payload.model,
        },
      ]);
      setQuestion("");
    },
    onError: (err) => {
      setErrorMsg(
        err instanceof ApiClientError || err instanceof Error
          ? err.message
          : "Unable to get English Q&A answer.",
      );
    },
  });

  const speakMutation = useMutation({
    mutationFn: synthesizeSpeechAudio,
    onSuccess: (blob) => {
      if (audioUrl) URL.revokeObjectURL(audioUrl);
      setAudioUrl(URL.createObjectURL(blob));
    },
    onError: (err) => {
      setErrorMsg(
        err instanceof ApiClientError || err instanceof Error
          ? err.message
          : "Unable to synthesize answer audio.",
      );
    },
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (askMutation.isPending) return;
    if (!question.trim()) {
      setErrorMsg("Please enter an English question before submitting.");
      return;
    }
    setErrorMsg(null);
    askMutation.mutate({
      question: question.trim(),
      history: turns.map(({ role, content }) => ({ role, content })),
      model: selectedModel || null,
      temperature: savedSettings?.qa_temperature ?? 0.3,
      max_tokens: savedSettings?.qa_max_tokens ?? 1024,
    });
  };

  const handleCopy = async (id: string, text: string) => {
    await navigator.clipboard.writeText(text);
    setCopiedId(id);
    window.setTimeout(() => setCopiedId(null), 1800);
  };

  const handleSpeakAnswer = (text: string) => {
    if (speakMutation.isPending) return;
    speakMutation.mutate({
      text: text.slice(0, 4800),
      language_code: "en",
      speaking_rate: savedSettings?.speaking_rate,
      volume: savedSettings?.volume,
      sentence_silence: savedSettings?.sentence_silence,
      normalize_audio: savedSettings?.normalize_audio,
    });
  };

  if (workspaceQuery.isLoading) {
    return <LoadingState title="Loading English Q&A" description="Fetching Gemini Q&A settings..." />;
  }

  if (workspaceQuery.isError) {
    return (
      <ErrorState
        title="Unable to load English Q&A"
        message={
          workspaceQuery.error instanceof Error
            ? workspaceQuery.error.message
            : "Failed to load English Q&A configuration."
        }
        onRetry={() => void workspaceQuery.refetch()}
      />
    );
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="space-y-6"
    >
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-white">
            English Questions &amp; Answers
          </h1>
          <p className="mt-1 text-sm text-[#8F97A6]">
            Ask questions in English and continue multi-turn follow-up discussions powered by
            Google Gemini.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="neutral">
            Temp {(savedSettings?.qa_temperature ?? 0.3).toFixed(2)} &middot; Max{" "}
            {savedSettings?.qa_max_tokens ?? 1024} tokens
          </Badge>
          <Link
            to="/settings"
            className="rounded-lg border border-[#282D38] bg-[#151820] px-3 py-1.5 text-xs font-medium text-[#D1D7E2] hover:border-[#FF6B2C]/50 hover:text-white"
          >
            Q&amp;A Settings
          </Link>
        </div>
      </div>

      {errorMsg && <ErrorState title="Q&A Error" message={errorMsg} />}

      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <CardTitle>Q&amp;A Thread</CardTitle>
              <CardDescription>
                Follow-up questions preserve prior conversation context.
              </CardDescription>
            </div>
            <div className="flex items-center gap-2">
              <select
                aria-label="English Q&A Gemini model"
                value={selectedModel}
                onChange={(e) => setSelectedModel(e.target.value)}
                className="h-9 rounded-lg border border-[#252A34] bg-[#0F1115] px-2.5 text-xs text-[#F5F7FA] focus:border-[#FF6B2C] focus:outline-none"
              >
                {llmModels.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.label} (External API)
                  </option>
                ))}
              </select>
              {turns.length > 0 && (
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  leftIcon={<Trash2 className="h-3.5 w-3.5" />}
                  onClick={() => {
                    setTurns([]);
                    setAudioUrl(null);
                  }}
                >
                  Clear Thread
                </Button>
              )}
            </div>
          </div>
        </CardHeader>
        <CardContent className="space-y-5">
          {turns.length === 0 ? (
            <EmptyState
              title="Start asking in English"
              description="Ask any technical, explanatory, or general English question below. Follow-up prompts retain your conversation thread."
            />
          ) : (
            <div className="space-y-3">
              {turns.map((turn) => (
                <div
                  key={turn.id}
                  className={
                    turn.role === "user"
                      ? "ml-auto max-w-3xl rounded-xl border border-[#FF6B2C]/25 bg-[#FF6B2C]/10 p-4"
                      : "mr-auto max-w-4xl rounded-xl border border-[#242934] bg-[#101319] p-4"
                  }
                >
                  <div className="mb-2 flex items-center justify-between gap-2">
                    <span className="text-[11px] font-semibold uppercase tracking-wider text-[#9AA2B1]">
                      {turn.role === "user" ? "Question" : "Answer"}
                    </span>
                    <div className="flex items-center gap-1.5">
                      {turn.model && <Badge variant="neutral">{turn.model}</Badge>}
                      {turn.role === "assistant" && (
                        <>
                          <Button
                            type="button"
                            variant="ghost"
                            size="sm"
                            leftIcon={
                              copiedId === turn.id ? (
                                <Check className="h-3.5 w-3.5" />
                              ) : (
                                <Copy className="h-3.5 w-3.5" />
                              )
                            }
                            onClick={() => void handleCopy(turn.id, turn.content)}
                          >
                            {copiedId === turn.id ? "Copied" : "Copy"}
                          </Button>
                          <Button
                            type="button"
                            variant="ghost"
                            size="sm"
                            isLoading={speakMutation.isPending}
                            leftIcon={<Volume2 className="h-3.5 w-3.5" />}
                            onClick={() => handleSpeakAnswer(turn.content)}
                          >
                            Listen
                          </Button>
                        </>
                      )}
                    </div>
                  </div>
                  <p className="whitespace-pre-wrap text-sm leading-relaxed text-[#F5F7FA]">
                    {turn.content}
                  </p>
                </div>
              ))}
            </div>
          )}

          {audioUrl && <audio controls autoPlay src={audioUrl} className="w-full" />}

          <form onSubmit={handleSubmit} className="space-y-3 border-t border-[#20242D] pt-4">
            <label
              htmlFor="qa-question-input"
              className="block text-xs font-medium tracking-wide text-[#C7CEDB]"
            >
              {turns.length > 0 ? "Ask a follow-up question in English" : "Your English question"}
            </label>
            <textarea
              id="qa-question-input"
              rows={3}
              maxLength={4000}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Ask a question in English..."
              className="w-full rounded-xl border border-[#252A34] bg-[#0F1115] p-3.5 text-sm leading-relaxed text-[#F5F7FA] placeholder:text-[#636B7A] focus:border-[#FF6B2C] focus:outline-none"
            />
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono text-[11px] text-[#7B8494]">
                {question.length} / 4000 chars
              </span>
              <Button
                type="submit"
                isLoading={askMutation.isPending}
                leftIcon={<Send className="h-4 w-4" />}
              >
                {turns.length > 0 ? "Send Follow-Up" : "Ask Question"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>
    </motion.div>
  );
}
