import { useMutation, useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { ArrowLeftRight, Check, Copy, Languages, Volume2 } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import type { TranslateResponsePayload } from "@resolveai/shared";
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
import { fetchSettingsWorkspace } from "@/lib/api/settings";
import { translateText } from "@/lib/api/translate";
import { synthesizeSpeechAudio } from "@/lib/api/tts";

export function TranslationPage() {
  const workspaceQuery = useQuery({
    queryKey: ["settings-workspace"],
    queryFn: fetchSettingsWorkspace,
  });

  const [sourceLanguage, setSourceLanguage] = useState<string>("auto");
  const [targetLanguage, setTargetLanguage] = useState<string>("hi");
  const [selectedModel, setSelectedModel] = useState<string>("");
  const [sourceText, setSourceText] = useState("");
  const [translation, setTranslation] = useState<TranslateResponsePayload | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const initializedRef = useRef(false);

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
  const translatedTargetSupportsTts = translation
    ? (translationLanguages.find((l) => l.code === translation.target_language)?.tts_supported ??
      false)
    : false;

  useEffect(() => {
    if (!workspaceQuery.data || initializedRef.current) return;
    const cfg = workspaceQuery.data.settings;
    setSourceLanguage(cfg.translation_source_language ?? "auto");
    setTargetLanguage(cfg.translation_target_language);
    setSelectedModel(cfg.translation_model);
    initializedRef.current = true;
  }, [workspaceQuery.data]);

  useEffect(() => {
    return () => {
      if (audioUrl) URL.revokeObjectURL(audioUrl);
    };
  }, [audioUrl]);

  const translateMutation = useMutation({
    mutationFn: translateText,
    onSuccess: (payload) => {
      setErrorMsg(null);
      setTranslation(payload);
    },
    onError: (err) => {
      setErrorMsg(
        err instanceof ApiClientError || err instanceof Error
          ? err.message
          : "Translation failed.",
      );
    },
  });

  const speakMutation = useMutation({
    mutationFn: synthesizeSpeechAudio,
    onSuccess: (blob) => {
      setErrorMsg(null);
      if (audioUrl) URL.revokeObjectURL(audioUrl);
      setAudioUrl(URL.createObjectURL(blob));
    },
    onError: (err) => {
      setErrorMsg(
        err instanceof ApiClientError || err instanceof Error
          ? err.message
          : "Unable to speak translated output.",
      );
    },
  });

  const handleSwap = () => {
    if (sourceLanguage === "auto") return;
    const prevSource = sourceLanguage;
    setSourceLanguage(targetLanguage);
    setTargetLanguage(prevSource);
    if (translation?.translated_text) {
      setSourceText(translation.translated_text);
      setTranslation(null);
    }
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (translateMutation.isPending) return;
    if (!sourceText.trim()) {
      setErrorMsg("Please enter text to translate.");
      return;
    }
    setErrorMsg(null);
    translateMutation.mutate({
      text: sourceText.trim(),
      source_language: sourceLanguage === "auto" ? null : sourceLanguage,
      target_language: targetLanguage,
      model: selectedModel || null,
      temperature: savedSettings?.translation_temperature ?? 0.2,
    });
  };

  const handleCopy = async () => {
    if (!translation?.translated_text) return;
    await navigator.clipboard.writeText(translation.translated_text);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1800);
  };

  const handleSpeakTranslation = () => {
    if (!translation?.translated_text || speakMutation.isPending) return;
    speakMutation.mutate({
      text: translation.translated_text,
      language_code: translation.target_language,
      speaking_rate: savedSettings?.speaking_rate,
      volume: savedSettings?.volume,
      sentence_silence: savedSettings?.sentence_silence,
      normalize_audio: savedSettings?.normalize_audio,
    });
  };

  if (workspaceQuery.isLoading) {
    return <LoadingState title="Loading Language Translation" description="Fetching translation defaults..." />;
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
            Translate text across supported languages with saved Gemini preferences and optional
            spoken playback.
          </p>
        </div>
        <div className="flex items-center gap-2">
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

      {errorMsg && <ErrorState title="Translation Error" message={errorMsg} />}

      <Card>
        <CardHeader>
          <CardTitle>Translator</CardTitle>
          <CardDescription>
            Choose source detection or explicit source/target languages powered by Google Gemini.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit} className="space-y-4">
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
                  onChange={(e) => setSourceLanguage(e.target.value)}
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
                title="Swap source and target languages"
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
                  onChange={(e) => setTargetLanguage(e.target.value)}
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

            <div className="grid gap-4 lg:grid-cols-2">
              <div className="space-y-2">
                <div className="flex items-center justify-between text-xs">
                  <label htmlFor="tr-input-text" className="font-medium text-[#C7CEDB]">
                    Source Text
                  </label>
                  <span className="font-mono text-[#7B8494]">{sourceText.length} / 8000</span>
                </div>
                <textarea
                  id="tr-input-text"
                  rows={7}
                  maxLength={8000}
                  value={sourceText}
                  onChange={(e) => setSourceText(e.target.value)}
                  placeholder="Enter text to translate..."
                  className="w-full rounded-xl border border-[#252A34] bg-[#0F1115] p-3.5 text-sm leading-relaxed text-[#F5F7FA] placeholder:text-[#636B7A] focus:border-[#FF6B2C] focus:outline-none"
                />
                <div className="flex items-center gap-2">
                  <Button
                    type="submit"
                    isLoading={translateMutation.isPending}
                    leftIcon={<Languages className="h-4 w-4" />}
                  >
                    Translate
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    disabled={!sourceText}
                    onClick={() => {
                      setSourceText("");
                      setTranslation(null);
                    }}
                  >
                    Clear
                  </Button>
                </div>
              </div>

              <div className="space-y-2">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-medium text-[#C7CEDB]">Translated Output</span>
                  {translation && (
                    <div className="flex items-center gap-2">
                      <Badge variant="success">Detected: {translation.source_language}</Badge>
                      <Badge variant="neutral">{translation.model}</Badge>
                    </div>
                  )}
                </div>

                {translateMutation.isPending ? (
                  <LoadingState title="Translating Text" description="Calling external Google Gemini API..." />
                ) : translation ? (
                  <div className="space-y-3">
                    <textarea
                      readOnly
                      aria-label="Translated text output"
                      rows={7}
                      value={translation.translated_text}
                      className="w-full rounded-xl border border-[#252A34] bg-[#0F1218] p-3.5 text-sm leading-relaxed text-[#F5F7FA]"
                    />
                    <div className="flex flex-wrap items-center gap-2">
                      <Button
                        type="button"
                        variant="secondary"
                        size="sm"
                        leftIcon={
                          copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />
                        }
                        onClick={() => void handleCopy()}
                      >
                        {copied ? "Copied" : "Copy Output"}
                      </Button>
                      <Button
                        type="button"
                        variant="secondary"
                        size="sm"
                        disabled={!translatedTargetSupportsTts}
                        isLoading={speakMutation.isPending}
                        leftIcon={<Volume2 className="h-3.5 w-3.5" />}
                        onClick={handleSpeakTranslation}
                      >
                        Speak Translation
                      </Button>
                    </div>
                    {!translatedTargetSupportsTts && (
                      <p className="text-[11px] text-[#7D8594]">
                        Speech playback is available for English, Hindi, Tamil, Kannada, Malayalam,
                        and Telugu only.
                      </p>
                    )}
                    {audioUrl && <audio controls autoPlay src={audioUrl} className="w-full" />}
                  </div>
                ) : (
                  <EmptyState
                    title="Translation output awaits"
                    description="Submit text on the left to translate it into your chosen target language."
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
