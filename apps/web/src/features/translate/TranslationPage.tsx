import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import {
  ArrowLeftRight,
  Check,
  Copy,
  Languages,
  Loader2,
  Mic,
  Pause,
  Play,
  RefreshCw,
  RotateCcw,
  Square,
  Volume2,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import type {
  TranslateResponsePayload,
  UpdateUserSettingsRequest,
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
  LoadingState,
} from "@/components/ui";
import { ApiClientError } from "@/lib/api/client";
import { fetchSettingsWorkspace, updateSettings } from "@/lib/api/settings";
import { transcribeAudio } from "@/lib/api/stt";
import { translateText } from "@/lib/api/translate";
import { synthesizeSpeechAudio } from "@/lib/api/tts";

const AUTO_TRANSLATE_DEBOUNCE_MS = 700;

export function TranslationPage() {
  const queryClient = useQueryClient();
  const workspaceQuery = useQuery({
    queryKey: ["settings-workspace"],
    queryFn: fetchSettingsWorkspace,
  });

  // Workspace preferences synchronized with Settings
  const [sourceLanguage, setSourceLanguage] = useState<string>("auto");
  const [targetLanguage, setTargetLanguage] = useState<string>("hi");
  const [selectedModel, setSelectedModel] = useState<string>("");
  const [autoTranslate, setAutoTranslate] = useState(false);
  const [autoSpeak, setAutoSpeak] = useState(false);
  const [translitEnabled, setTranslitEnabled] = useState(true);

  // Source input & voice capture states
  const [sourceText, setSourceText] = useState("");
  const [isRecording, setIsRecording] = useState(false);
  const [recordingSeconds, setRecordingSeconds] = useState(0);
  const [isTranscribing, setIsTranscribing] = useState(false);
  const [micError, setMicError] = useState<string | null>(null);

  // Translation & sequence / cancellation state
  const [translation, setTranslation] = useState<TranslateResponsePayload | null>(null);
  const [isTranslating, setIsTranslating] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [copiedTarget, setCopiedTarget] = useState<"native" | "translit" | null>(null);

  // Target audio playback & cache state
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [audioLoading, setAudioLoading] = useState(false);
  const [audioError, setAudioError] = useState<string | null>(null);
  const [autoplayBlocked, setAutoplayBlocked] = useState(false);
  const [isPlaying, setIsPlaying] = useState(false);

  const initializedRef = useRef(false);
  const latestSeqRef = useRef(0);
  const abortControllerRef = useRef<AbortController | null>(null);
  const debounceTimerRef = useRef<number | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const pendingPlayRef = useRef<{ url: string; fromAutoSpeak: boolean } | null>(null);
  const cachedAudioKeyRef = useRef<string | null>(null);
  const cachedAudioUrlRef = useRef<string | null>(null);
  const lastAutoSpokenKeyRef = useRef<string | null>(null);
  const skipNextDebounceRef = useRef(false);

  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const micChunksRef = useRef<Blob[]>([]);
  const micTimerRef = useRef<number | null>(null);

  const languages = workspaceQuery.data?.languages ?? [];
  const translationLanguages =
    workspaceQuery.data?.translation_languages ??
    languages.map((lang) => ({
      code: lang.code,
      name: lang.name,
      native_name: lang.native_name,
      tts_supported: lang.tts_supported,
    }));
  const llmModels = workspaceQuery.data?.llm_models ?? [];
  const savedSettings = workspaceQuery.data?.settings;

  const translatedLangInfo = translation
    ? translationLanguages.find((l) => l.code === translation.target_language)
    : undefined;
  const translatedTargetSupportsTts = translatedLangInfo?.tts_supported ?? false;
  const currentTargetSupportsTts =
    translationLanguages.find((l) => l.code === targetLanguage)?.tts_supported ?? false;

  useEffect(() => {
    if (!workspaceQuery.data || initializedRef.current) return;
    const cfg = workspaceQuery.data.settings;
    setSourceLanguage(
      cfg.translation_auto_detect_source ? "auto" : (cfg.translation_source_language ?? "auto"),
    );
    setTargetLanguage(cfg.translation_target_language);
    setSelectedModel(cfg.translation_model);
    setAutoTranslate(cfg.translation_auto_translate);
    setAutoSpeak(cfg.translation_auto_speak);
    setTranslitEnabled(cfg.translation_transliteration_enabled);
    initializedRef.current = true;
  }, [workspaceQuery.data]);

  useEffect(() => {
    return () => {
      if (debounceTimerRef.current !== null) window.clearTimeout(debounceTimerRef.current);
      if (micTimerRef.current !== null) window.clearInterval(micTimerRef.current);
      abortControllerRef.current?.abort();
      streamRef.current?.getTracks().forEach((track) => track.stop());
      if (cachedAudioUrlRef.current) URL.revokeObjectURL(cachedAudioUrlRef.current);
    };
  }, []);

  const persistPreferenceMutation = useMutation({
    mutationFn: (patch: UpdateUserSettingsRequest) => updateSettings(patch),
    onSuccess: (updated) => {
      queryClient.setQueryData(["settings-workspace"], (prev: unknown) => {
        if (!prev || typeof prev !== "object") return prev;
        return { ...(prev as Record<string, unknown>), settings: updated };
      });
    },
  });

  const buildAudioCacheKey = useCallback(
    (payload: TranslateResponsePayload) =>
      `${payload.target_language}::${payload.translated_text}::${savedSettings?.speaking_rate ?? 1}::${savedSettings?.volume ?? 1}::${savedSettings?.sentence_silence ?? 0}`,
    [savedSettings?.speaking_rate, savedSettings?.volume, savedSettings?.sentence_silence],
  );

  const startPlayback = useCallback(async (el: HTMLAudioElement, fromAutoSpeak: boolean) => {
    el.currentTime = 0;
    try {
      await el.play();
      setIsPlaying(true);
    } catch {
      setIsPlaying(false);
      if (fromAutoSpeak) {
        setAutoplayBlocked(true);
      }
    }
  }, []);

  useEffect(() => {
    if (!audioUrl) return;
    const pending = pendingPlayRef.current;
    if (!pending || pending.url !== audioUrl) return;
    const el = audioRef.current;
    if (!el) return;
    pendingPlayRef.current = null;
    void startPlayback(el, pending.fromAutoSpeak);
  }, [audioUrl, startPlayback]);

  const playBlobUrl = useCallback(
    async (url: string, fromAutoSpeak: boolean) => {
      setAutoplayBlocked(false);
      if (audioUrl === url && audioRef.current) {
        await startPlayback(audioRef.current, fromAutoSpeak);
        return;
      }
      pendingPlayRef.current = { url, fromAutoSpeak };
      setAudioUrl(url);
    },
    [audioUrl, startPlayback],
  );

  const synthesizeAndPlay = useCallback(
    async (
      payload: TranslateResponsePayload,
      opts: { forceRegenerate?: boolean; fromAutoSpeak?: boolean } = {},
    ) => {
      const langMeta = translationLanguages.find((l) => l.code === payload.target_language);
      if (!langMeta?.tts_supported) {
        setAudioError(
          `No Piper ONNX voice is installed for '${langMeta?.name ?? payload.target_language}'.`,
        );
        return;
      }

      const key = buildAudioCacheKey(payload);
      if (!opts.forceRegenerate && cachedAudioKeyRef.current === key && cachedAudioUrlRef.current) {
        await playBlobUrl(cachedAudioUrlRef.current, Boolean(opts.fromAutoSpeak));
        return;
      }

      setAudioError(null);
      setAudioLoading(true);
      try {
        const blob = await synthesizeSpeechAudio({
          text: payload.translated_text,
          language_code: payload.target_language,
          speaking_rate: savedSettings?.speaking_rate,
          volume: savedSettings?.volume,
          sentence_silence: savedSettings?.sentence_silence,
          normalize_audio: savedSettings?.normalize_audio,
        });
        if (cachedAudioUrlRef.current) {
          URL.revokeObjectURL(cachedAudioUrlRef.current);
        }
        const nextUrl = URL.createObjectURL(blob);
        cachedAudioKeyRef.current = key;
        cachedAudioUrlRef.current = nextUrl;
        await playBlobUrl(nextUrl, Boolean(opts.fromAutoSpeak));
      } catch (err) {
        setAudioError(
          err instanceof ApiClientError || err instanceof Error
            ? err.message
            : "Unable to generate speech audio for this translation.",
        );
      } finally {
        setAudioLoading(false);
      }
    },
    [
      buildAudioCacheKey,
      playBlobUrl,
      savedSettings?.normalize_audio,
      savedSettings?.sentence_silence,
      savedSettings?.speaking_rate,
      savedSettings?.volume,
      translationLanguages,
    ],
  );

  const runTranslation = useCallback(
    async (params: {
      text: string;
      src: string;
      tgt: string;
      model: string;
      includeTranslit: boolean;
      triggerAutoSpeak: boolean;
    }) => {
      const trimmed = params.text.trim();
      if (!trimmed) return;

      const seq = ++latestSeqRef.current;
      abortControllerRef.current?.abort();
      const controller = new AbortController();
      abortControllerRef.current = controller;

      setIsTranslating(true);
      setErrorMsg(null);

      try {
        const payload = await translateText(
          {
            text: trimmed,
            source_language: params.src === "auto" ? null : params.src,
            target_language: params.tgt,
            model: params.model || null,
            temperature: savedSettings?.translation_temperature ?? 0.2,
            include_transliteration: params.includeTranslit,
            transliteration_system: savedSettings?.translation_transliteration_system ?? "standard",
          },
          controller.signal,
        );

        if (seq !== latestSeqRef.current) return;

        setTranslation(payload);
        setAudioError(null);
        setAutoplayBlocked(false);

        const nextKey = buildAudioCacheKey(payload);
        if (cachedAudioKeyRef.current !== nextKey) {
          setAudioUrl(null);
          setIsPlaying(false);
        }

        if (params.triggerAutoSpeak && lastAutoSpokenKeyRef.current !== nextKey) {
          const langSupported =
            translationLanguages.find((l) => l.code === payload.target_language)?.tts_supported ??
            false;
          if (langSupported) {
            lastAutoSpokenKeyRef.current = nextKey;
            void synthesizeAndPlay(payload, { fromAutoSpeak: true });
          }
        }
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
        if (seq !== latestSeqRef.current) return;
        setErrorMsg(
          err instanceof ApiClientError || err instanceof Error
            ? err.message
            : "Translation failed.",
        );
      } finally {
        if (seq === latestSeqRef.current) {
          setIsTranslating(false);
        }
      }
    },
    [
      buildAudioCacheKey,
      savedSettings?.translation_temperature,
      savedSettings?.translation_transliteration_system,
      synthesizeAndPlay,
      translationLanguages,
    ],
  );

  // Debounced live Auto Translate effect
  useEffect(() => {
    if (!initializedRef.current) return;
    if (!autoTranslate) {
      if (debounceTimerRef.current !== null) {
        window.clearTimeout(debounceTimerRef.current);
        debounceTimerRef.current = null;
      }
      return;
    }

    if (skipNextDebounceRef.current) {
      skipNextDebounceRef.current = false;
      return;
    }

    const trimmed = sourceText.trim();
    if (!trimmed) {
      latestSeqRef.current += 1;
      abortControllerRef.current?.abort();
      setIsTranslating(false);
      return;
    }

    if (debounceTimerRef.current !== null) {
      window.clearTimeout(debounceTimerRef.current);
    }

    debounceTimerRef.current = window.setTimeout(() => {
      void runTranslation({
        text: sourceText,
        src: sourceLanguage,
        tgt: targetLanguage,
        model: selectedModel,
        includeTranslit: translitEnabled,
        triggerAutoSpeak: autoSpeak,
      });
    }, AUTO_TRANSLATE_DEBOUNCE_MS);

    return () => {
      if (debounceTimerRef.current !== null) {
        window.clearTimeout(debounceTimerRef.current);
        debounceTimerRef.current = null;
      }
    };
  }, [
    sourceText,
    sourceLanguage,
    targetLanguage,
    selectedModel,
    autoTranslate,
    autoSpeak,
    translitEnabled,
    runTranslation,
  ]);

  const handleSourceLanguageChange = (nextSrc: string) => {
    if (nextSrc !== "auto" && nextSrc === targetLanguage) {
      const swappedTarget = sourceLanguage !== "auto" ? sourceLanguage : nextSrc === "en" ? "hi" : "en";
      setTargetLanguage(swappedTarget);
    }
    setSourceLanguage(nextSrc);
    persistPreferenceMutation.mutate({
      translation_auto_detect_source: nextSrc === "auto",
      translation_source_language: nextSrc === "auto" ? null : nextSrc,
    });
  };

  const handleTargetLanguageChange = (nextTgt: string) => {
    if (sourceLanguage !== "auto" && nextTgt === sourceLanguage) {
      setSourceLanguage(targetLanguage);
    }
    setTargetLanguage(nextTgt);
    persistPreferenceMutation.mutate({ translation_target_language: nextTgt });
  };

  const handleSwap = () => {
    if (sourceLanguage === "auto") return;
    const prevSource = sourceLanguage;
    const prevTarget = targetLanguage;
    setSourceLanguage(prevTarget);
    setTargetLanguage(prevSource);
    persistPreferenceMutation.mutate({
      translation_auto_detect_source: false,
      translation_source_language: prevTarget,
      translation_target_language: prevSource,
    });
    if (translation?.translated_text) {
      skipNextDebounceRef.current = true;
      setSourceText(translation.translated_text);
      setTranslation(null);
      setAudioUrl(null);
      if (autoTranslate) {
        void runTranslation({
          text: translation.translated_text,
          src: prevTarget,
          tgt: prevSource,
          model: selectedModel,
          includeTranslit: translitEnabled,
          triggerAutoSpeak: autoSpeak,
        });
      }
    }
  };

  const handleToggleAutoTranslate = (checked: boolean) => {
    setAutoTranslate(checked);
    persistPreferenceMutation.mutate({ translation_auto_translate: checked });
  };

  const handleToggleAutoSpeak = (checked: boolean) => {
    setAutoSpeak(checked);
    persistPreferenceMutation.mutate({ translation_auto_speak: checked });
  };

  const handleToggleTranslit = (checked: boolean) => {
    setTranslitEnabled(checked);
    persistPreferenceMutation.mutate({ translation_transliteration_enabled: checked });
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (debounceTimerRef.current !== null) {
      window.clearTimeout(debounceTimerRef.current);
      debounceTimerRef.current = null;
    }
    if (!sourceText.trim()) {
      setErrorMsg("Please enter text or speak into the microphone to translate.");
      return;
    }
    skipNextDebounceRef.current = true;
    void runTranslation({
      text: sourceText,
      src: sourceLanguage,
      tgt: targetLanguage,
      model: selectedModel,
      includeTranslit: translitEnabled,
      triggerAutoSpeak: autoSpeak,
    });
  };

  const handleClear = () => {
    if (debounceTimerRef.current !== null) {
      window.clearTimeout(debounceTimerRef.current);
      debounceTimerRef.current = null;
    }
    latestSeqRef.current += 1;
    abortControllerRef.current?.abort();
    setSourceText("");
    setTranslation(null);
    setErrorMsg(null);
    setMicError(null);
    setAudioError(null);
    setAutoplayBlocked(false);
    setAudioUrl(null);
    setIsPlaying(false);
    setIsTranslating(false);
  };

  const handleStartVoiceInput = async () => {
    if (isRecording || isTranscribing) return;
    setMicError(null);
    setErrorMsg(null);

    if (!navigator.mediaDevices || typeof navigator.mediaDevices.getUserMedia !== "function") {
      setMicError("Microphone access is unavailable in this browser.");
      return;
    }
    if (typeof MediaRecorder === "undefined") {
      setMicError("Audio recording (MediaRecorder) is unsupported in this browser.");
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      micChunksRef.current = [];

      const recorder = new MediaRecorder(stream);
      recorderRef.current = recorder;

      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          micChunksRef.current.push(event.data);
        }
      };

      recorder.onstop = async () => {
        stream.getTracks().forEach((track) => track.stop());
        streamRef.current = null;
        if (micTimerRef.current !== null) {
          window.clearInterval(micTimerRef.current);
          micTimerRef.current = null;
        }
        setIsRecording(false);

        const mimeType = recorder.mimeType || "audio/webm";
        const blob = new Blob(micChunksRef.current, { type: mimeType });
        if (blob.size === 0) {
          setMicError("Recorded audio was empty. Please speak clearly and try again.");
          return;
        }

        const ext = mimeType.includes("wav") ? "wav" : mimeType.includes("ogg") ? "ogg" : "webm";
        setIsTranscribing(true);
        try {
          const sttResult = await transcribeAudio({
            audio: blob,
            filename: `translate-voice.${ext}`,
            language: sourceLanguage === "auto" ? null : sourceLanguage,
            model: savedSettings?.stt_model ?? null,
          });
          const recognized = sttResult.text.trim();
          if (!recognized) {
            setMicError("No speech could be recognized in the recording.");
            return;
          }
          setSourceText(recognized);
        } catch (err) {
          setMicError(
            err instanceof ApiClientError || err instanceof Error
              ? err.message
              : "Speech recognition failed.",
          );
        } finally {
          setIsTranscribing(false);
        }
      };

      recorder.start();
      setIsRecording(true);
      setRecordingSeconds(0);
      micTimerRef.current = window.setInterval(() => {
        setRecordingSeconds((prev) => prev + 1);
      }, 1000);
    } catch (err) {
      const msg =
        err instanceof Error || (typeof DOMException !== "undefined" && err instanceof DOMException)
          ? err.message
          : typeof err === "object" &&
              err !== null &&
              "message" in err &&
              typeof (err as { message?: unknown }).message === "string"
            ? (err as { message: string }).message
            : null;
      setMicError(
        msg
          ? `Microphone permission denied or unavailable: ${msg}`
          : "Unable to access microphone.",
      );
    }
  };

  const handleStopVoiceInput = () => {
    if (recorderRef.current && recorderRef.current.state !== "inactive") {
      recorderRef.current.stop();
    }
  };

  const handleCopy = async (kind: "native" | "translit", value: string) => {
    await navigator.clipboard.writeText(value);
    setCopiedTarget(kind);
    window.setTimeout(() => setCopiedTarget(null), 1800);
  };

  const handleSpeakerClick = async () => {
    if (!translation || !translatedTargetSupportsTts) return;
    const key = buildAudioCacheKey(translation);
    if (cachedAudioKeyRef.current === key && audioUrl && audioRef.current) {
      if (!isPlaying) {
        try {
          setAutoplayBlocked(false);
          await audioRef.current.play();
          setIsPlaying(true);
        } catch {
          setIsPlaying(false);
          setAutoplayBlocked(true);
        }
      } else {
        audioRef.current.pause();
        setIsPlaying(false);
      }
      return;
    }
    await synthesizeAndPlay(translation, { forceRegenerate: false, fromAutoSpeak: false });
  };

  if (workspaceQuery.isLoading) {
    return (
      <LoadingState
        title="Loading Language Translation"
        description="Fetching translation defaults and voice capabilities..."
      />
    );
  }

  if (workspaceQuery.isError) {
    return (
      <ErrorState
        title="Unable to load Translation"
        message={
          workspaceQuery.error instanceof Error
            ? workspaceQuery.error.message
            : "Failed to load Language Translation configuration."
        }
        onRetry={() => void workspaceQuery.refetch()}
      />
    );
  }

  const detectedSourceDescriptor =
    translation && translation.source_language !== "auto"
      ? translationLanguages.find((l) => l.code === translation.source_language)
      : undefined;

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="space-y-6"
    >
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-white">Language Translation</h1>
          <p className="mt-1 text-sm text-[#8F97A6]">
            Translate typed or spoken input with native-script output, romanized pronunciation, and
            localized speech playback.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="neutral">
            Temp {(savedSettings?.translation_temperature ?? 0.2).toFixed(2)}
          </Badge>
          <Link
            to="/settings"
            className="rounded-lg border border-[#282D38] bg-[#151820] px-3 py-1.5 text-xs font-medium text-[#D1D7E2] hover:border-[#FF6B2C]/50 hover:text-white"
          >
            Translation Settings
          </Link>
        </div>
      </div>

      {errorMsg && (
        <ErrorState
          title="Translation Error"
          message={errorMsg}
          onRetry={
            sourceText.trim()
              ? () =>
                  void runTranslation({
                    text: sourceText,
                    src: sourceLanguage,
                    tgt: targetLanguage,
                    model: selectedModel,
                    includeTranslit: translitEnabled,
                    triggerAutoSpeak: autoSpeak,
                  })
              : undefined
          }
        />
      )}
      {micError && <ErrorState title="Voice Input Error" message={micError} />}

      <Card>
        <CardHeader>
          <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
            <div>
              <CardTitle>Interactive Translator</CardTitle>
              <CardDescription>
                Powered by Gemini translation + transliteration, Groq Whisper voice input, and
                Piper TTS playback.
              </CardDescription>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-[#252A34] bg-[#101319] px-3 py-1.5 text-xs text-[#D1D7E2]">
                <input
                  id="tr-auto-translate"
                  type="checkbox"
                  checked={autoTranslate}
                  onChange={(e) => handleToggleAutoTranslate(e.target.checked)}
                  className="h-3.5 w-3.5 accent-[#FF6B2C]"
                />
                <span>Auto Translate</span>
              </label>

              <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-[#252A34] bg-[#101319] px-3 py-1.5 text-xs text-[#D1D7E2]">
                <input
                  id="tr-auto-speak"
                  type="checkbox"
                  checked={autoSpeak}
                  onChange={(e) => handleToggleAutoSpeak(e.target.checked)}
                  className="h-3.5 w-3.5 accent-[#FF6B2C]"
                />
                <span>Auto Speak</span>
              </label>

              <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-[#252A34] bg-[#101319] px-3 py-1.5 text-xs text-[#D1D7E2]">
                <input
                  id="tr-transliteration-toggle"
                  type="checkbox"
                  checked={translitEnabled}
                  onChange={(e) => handleToggleTranslit(e.target.checked)}
                  className="h-3.5 w-3.5 accent-[#FF6B2C]"
                />
                <span>Transliteration</span>
              </label>
            </div>
          </div>
          {autoSpeak && !currentTargetSupportsTts && (
            <p className="text-[11px] text-[#FBBF24]">
              Auto Speak is active, but the selected target language has no Piper TTS voice installed
              (speech output supports English, Hindi, Tamil, Kannada, Malayalam, and Telugu).
            </p>
          )}
        </CardHeader>

        <CardContent>
          <form onSubmit={handleSubmit} className="space-y-5">
            {/* A. Language Selection Header */}
            <div className="grid gap-3 md:grid-cols-[1fr_auto_1fr_1fr] md:items-end">
              <div className="space-y-1.5">
                <label
                  htmlFor="tr-source-lang"
                  className="block text-xs font-medium tracking-wide text-[#C7CEDB]"
                >
                  Source Language
                </label>
                <select
                  id="tr-source-lang"
                  value={sourceLanguage}
                  onChange={(e) => handleSourceLanguageChange(e.target.value)}
                  className="h-10 w-full rounded-lg border border-[#252A34] bg-[#0F1115] px-3 text-sm text-[#F5F7FA] focus:border-[#FF6B2C] focus:outline-none"
                >
                  <option value="auto">Auto-detect</option>
                  {translationLanguages.map((lang) => (
                    <option key={lang.code} value={lang.code}>
                      {lang.name} ({lang.native_name})
                    </option>
                  ))}
                </select>
              </div>

              <Button
                type="button"
                variant="secondary"
                size="md"
                disabled={sourceLanguage === "auto"}
                onClick={handleSwap}
                title={
                  sourceLanguage === "auto"
                    ? "Select a specific source language to swap"
                    : "Swap source and target languages"
                }
                aria-label="Swap languages"
              >
                <ArrowLeftRight className="h-4 w-4" />
              </Button>

              <div className="space-y-1.5">
                <label
                  htmlFor="tr-target-lang"
                  className="block text-xs font-medium tracking-wide text-[#C7CEDB]"
                >
                  Target Language
                </label>
                <select
                  id="tr-target-lang"
                  value={targetLanguage}
                  onChange={(e) => handleTargetLanguageChange(e.target.value)}
                  className="h-10 w-full rounded-lg border border-[#252A34] bg-[#0F1115] px-3 text-sm text-[#F5F7FA] focus:border-[#FF6B2C] focus:outline-none"
                >
                  {translationLanguages.map((lang) => (
                    <option key={lang.code} value={lang.code}>
                      {lang.name} ({lang.native_name})
                    </option>
                  ))}
                </select>
              </div>

              <div className="space-y-1.5">
                <label
                  htmlFor="tr-model-select"
                  className="block text-xs font-medium tracking-wide text-[#C7CEDB]"
                >
                  Gemini Model
                </label>
                <select
                  id="tr-model-select"
                  value={selectedModel}
                  onChange={(e) => setSelectedModel(e.target.value)}
                  className="h-10 w-full rounded-lg border border-[#252A34] bg-[#0F1115] px-3 text-sm text-[#F5F7FA] focus:border-[#FF6B2C] focus:outline-none"
                >
                  {llmModels.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* B & C. Responsive Side-by-Side Source & Output Panels */}
            <div className="grid gap-5 lg:grid-cols-2">
              {/* Source Input Panel */}
              <div className="space-y-3 rounded-xl border border-[#232730] bg-[#101319] p-4">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <label htmlFor="tr-input-text" className="font-medium text-[#C7CEDB]">
                    Source Text
                  </label>
                  <div className="flex items-center gap-2">
                    {autoTranslate && (
                      <Badge variant="accent">Live Auto ({AUTO_TRANSLATE_DEBOUNCE_MS}ms)</Badge>
                    )}
                    <span className="font-mono text-[#7B8494]">{sourceText.length} / 8000</span>
                  </div>
                </div>

                <textarea
                  id="tr-input-text"
                  rows={6}
                  maxLength={8000}
                  value={sourceText}
                  onChange={(e) => setSourceText(e.target.value)}
                  placeholder="Type, paste, or use the microphone to speak what you want to translate..."
                  className="w-full rounded-xl border border-[#252A34] bg-[#0F1115] p-3.5 text-sm leading-relaxed text-[#F5F7FA] placeholder:text-[#636B7A] focus:border-[#FF6B2C] focus:outline-none"
                />

                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    {!isRecording ? (
                      <Button
                        type="button"
                        variant="secondary"
                        size="sm"
                        disabled={isTranscribing}
                        aria-label="Start voice input"
                        leftIcon={<Mic className="h-3.5 w-3.5 text-[#FF7A42]" />}
                        onClick={() => void handleStartVoiceInput()}
                      >
                        {isTranscribing ? "Transcribing..." : "Voice Input"}
                      </Button>
                    ) : (
                      <Button
                        type="button"
                        variant="danger"
                        size="sm"
                        aria-label="Stop voice input"
                        leftIcon={<Square className="h-3.5 w-3.5" />}
                        onClick={handleStopVoiceInput}
                      >
                        Stop ({recordingSeconds}s)
                      </Button>
                    )}

                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      disabled={!sourceText && !translation}
                      leftIcon={<RotateCcw className="h-3.5 w-3.5" />}
                      onClick={handleClear}
                    >
                      Clear
                    </Button>
                  </div>

                  <Button
                    type="submit"
                    disabled={isRecording || isTranscribing}
                    leftIcon={
                      isTranslating && !autoTranslate ? (
                        <Loader2 className="h-4 w-4 animate-spin" />
                      ) : (
                        <Languages className="h-4 w-4" />
                      )
                    }
                  >
                    {isTranslating && !autoTranslate ? "Translating..." : "Translate"}
                  </Button>
                </div>

                {(isRecording || isTranscribing) && (
                  <div
                    role="status"
                    aria-live="polite"
                    className="flex items-center gap-2 rounded-lg border border-[#FF6B2C]/30 bg-[#FF6B2C]/10 px-3 py-2 text-xs text-[#FFB38E]"
                  >
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    <span>
                      {isRecording
                        ? `Listening via microphone (${recordingSeconds}s)... Click Stop when finished.`
                        : "Recognizing speech via Groq Whisper..."}
                    </span>
                  </div>
                )}
              </div>

              {/* Translation Output Panel: Native Script + Romanized Transliteration + Audio Playback */}
              <div className="space-y-4 rounded-xl border border-[#232730] bg-[#101319] p-4">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span className="font-medium text-[#C7CEDB]">Translation Output</span>
                  <div className="flex flex-wrap items-center gap-2">
                    {isTranslating && (
                      <span
                        role="status"
                        aria-live="polite"
                        className="inline-flex items-center gap-1.5 text-[#FF9A6C]"
                      >
                        <Loader2 className="h-3 w-3 animate-spin" />
                        Translating...
                      </span>
                    )}
                    {translation && (
                      <>
                        <Badge variant="success">
                          Detected:{" "}
                          {detectedSourceDescriptor
                            ? `${detectedSourceDescriptor.name} (${detectedSourceDescriptor.code})`
                            : translation.source_language}
                        </Badge>
                        <Badge variant="neutral">{translation.model}</Badge>
                      </>
                    )}
                  </div>
                </div>

                {isTranslating && !translation ? (
                  <LoadingState
                    title="Translating Text"
                    description="Generating native-script translation and transliteration via Google Gemini..."
                  />
                ) : translation ? (
                  <div className="space-y-4">
                    {/* 1. Native Script Output */}
                    <div className="space-y-2 rounded-xl border border-[#262B36] bg-[#0F1115] p-3.5">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[11px] font-semibold uppercase tracking-wider text-[#9AA2B1]">
                          Native Script (
                          {translatedLangInfo?.name ?? translation.target_language})
                        </span>
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          aria-label="Copy native translation"
                          leftIcon={
                            copiedTarget === "native" ? (
                              <Check className="h-3.5 w-3.5" />
                            ) : (
                              <Copy className="h-3.5 w-3.5" />
                            )
                          }
                          onClick={() => void handleCopy("native", translation.translated_text)}
                        >
                          {copiedTarget === "native" ? "Copied" : "Copy"}
                        </Button>
                      </div>
                      <textarea
                        readOnly
                        lang={translation.target_language}
                        aria-label="Translated text output"
                        rows={3}
                        value={translation.translated_text}
                        className="w-full resize-none bg-transparent text-base font-medium leading-relaxed text-white focus:outline-none"
                      />
                    </div>

                    {/* 2. Romanized Transliteration (directly below Native Script) */}
                    <div className="space-y-2 rounded-xl border border-[#242934] bg-[#0D1016] p-3.5">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span className="text-[11px] font-semibold uppercase tracking-wider text-[#9AA2B1]">
                            Romanized Transliteration
                          </span>
                          {translation.transliteration_system && (
                            <Badge variant="neutral">{translation.transliteration_system}</Badge>
                          )}
                        </div>
                        {translation.transliteration && (
                          <Button
                            type="button"
                            variant="ghost"
                            size="sm"
                            aria-label="Copy transliteration"
                            leftIcon={
                              copiedTarget === "translit" ? (
                                <Check className="h-3.5 w-3.5" />
                              ) : (
                                <Copy className="h-3.5 w-3.5" />
                              )
                            }
                            onClick={() =>
                              void handleCopy("translit", translation.transliteration!)
                            }
                          >
                            {copiedTarget === "translit" ? "Copied" : "Copy Romanized"}
                          </Button>
                        )}
                      </div>

                      {translation.transliteration_available && translation.transliteration ? (
                        <p
                          aria-label="Romanized transliteration output"
                          className="font-mono text-sm leading-relaxed text-[#FF9A6C]"
                        >
                          {translation.transliteration}
                        </p>
                      ) : (
                        <p className="text-xs text-[#7D8594]">
                          {translation.transliteration_note ||
                            "Romanized transliteration is unavailable for this output."}
                        </p>
                      )}
                    </div>

                    {/* 3. Audio Playback of Translated Native Output */}
                    <div className="space-y-2.5 rounded-xl border border-[#242934] bg-[#0D1016] p-3.5">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <Button
                            type="button"
                            variant="secondary"
                            size="sm"
                            aria-label={isPlaying ? "Pause translation audio" : "Speak translation"}
                            disabled={!translatedTargetSupportsTts}
                            isLoading={audioLoading}
                            leftIcon={
                              isPlaying ? (
                                <Pause className="h-3.5 w-3.5 text-[#FF7A42]" />
                              ) : audioUrl ? (
                                <Play className="h-3.5 w-3.5 text-[#FF7A42]" />
                              ) : (
                                <Volume2 className="h-3.5 w-3.5 text-[#FF7A42]" />
                              )
                            }
                            onClick={() => void handleSpeakerClick()}
                          >
                            {isPlaying
                              ? "Pause Audio"
                              : audioUrl
                                ? "Play Audio"
                                : "Speak Translation"}
                          </Button>

                          {translatedTargetSupportsTts && (
                            <Button
                              type="button"
                              variant="ghost"
                              size="sm"
                              disabled={audioLoading}
                              leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
                              onClick={() =>
                                void synthesizeAndPlay(translation, {
                                  forceRegenerate: true,
                                  fromAutoSpeak: false,
                                })
                              }
                            >
                              Regenerate Audio
                            </Button>
                          )}
                        </div>

                        <Badge variant={translatedTargetSupportsTts ? "accent" : "neutral"}>
                          {translatedTargetSupportsTts ? "Piper ONNX Voice" : "No TTS Voice"}
                        </Badge>
                      </div>

                      {!translatedTargetSupportsTts && (
                        <p className="text-[11px] text-[#7D8594]">
                          No Piper ONNX voice is installed for{" "}
                          {translatedLangInfo?.name ?? translation.target_language}. Speech playback
                          supports English, Hindi, Tamil, Kannada, Malayalam, and Telugu only.
                        </p>
                      )}

                      {audioError && <ErrorState title="Audio Generation Error" message={audioError} />}

                      {autoplayBlocked && audioUrl && (
                        <p role="status" className="text-xs text-[#FCD34D]">
                          Browser autoplay was blocked. Click Play Audio or press play below to
                          listen.
                        </p>
                      )}

                      {audioUrl && (
                        <audio
                          ref={audioRef}
                          controls
                          aria-label="Translated speech audio playback"
                          src={audioUrl}
                          onPlay={() => {
                            setIsPlaying(true);
                            setAutoplayBlocked(false);
                          }}
                          onPause={() => setIsPlaying(false)}
                          onEnded={() => setIsPlaying(false)}
                          className="w-full"
                        />
                      )}
                    </div>
                  </div>
                ) : (
                  <EmptyState
                    title="Translation output awaits"
                    description="Type text or use Voice Input on the left to translate into native script with phonetic transliteration and audio playback."
                  />
                )}
              </div>
            </div>
          </form>
        </CardContent>
      </Card>
    </motion.div>
  );
}
