import { useMutation, useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { Download, Pause, Play, RotateCcw, Settings2, Sparkles, Volume2 } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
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
  SuccessBanner,
} from "@/components/ui";
import { ApiClientError } from "@/lib/api/client";
import { fetchSettingsWorkspace } from "@/lib/api/settings";
import { synthesizeSpeechAudio } from "@/lib/api/tts";

export function TextToSpeechPage() {
  const workspaceQuery = useQuery({
    queryKey: ["settings-workspace"],
    queryFn: fetchSettingsWorkspace,
  });

  const [text, setText] = useState("");
  const [selectedModelId, setSelectedModelId] = useState("");
  const [languageCode, setLanguageCode] = useState("en");
  const [speakingRate, setSpeakingRate] = useState(1.0);
  const [volume, setVolume] = useState(1.0);
  const [sentenceSilence, setSentenceSilence] = useState(0.0);
  const [normalizeAudio, setNormalizeAudio] = useState(true);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [lastSynthesizedMeta, setLastSynthesizedMeta] = useState<string | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const initializedRef = useRef(false);

  const readyModels = (workspaceQuery.data?.tts_models ?? []).filter((m) => m.status === "ready");
  const languages = workspaceQuery.data?.languages ?? [];
  const capabilities = workspaceQuery.data?.capabilities;
  const savedSettings = workspaceQuery.data?.settings;

  useEffect(() => {
    if (!workspaceQuery.data || initializedRef.current) return;
    const cfg = workspaceQuery.data.settings;
    setLanguageCode(cfg.default_tts_language);
    setSpeakingRate(cfg.speaking_rate);
    setVolume(cfg.volume);
    setSentenceSilence(cfg.sentence_silence);
    setNormalizeAudio(cfg.normalize_audio);

    const active = workspaceQuery.data.tts_models.find(
      (m) => m.status === "ready" && (m.id === cfg.default_tts_model_id || m.is_active),
    );
    if (active) {
      setSelectedModelId(active.id);
      setLanguageCode(active.language_code);
    }
    initializedRef.current = true;
  }, [workspaceQuery.data]);

  useEffect(() => {
    return () => {
      if (audioUrl) URL.revokeObjectURL(audioUrl);
    };
  }, [audioUrl]);

  const synthMutation = useMutation({
    mutationFn: synthesizeSpeechAudio,
    onSuccess: (blob) => {
      setErrorMsg(null);
      if (audioUrl) URL.revokeObjectURL(audioUrl);
      const nextUrl = URL.createObjectURL(blob);
      setAudioUrl(nextUrl);
      const chosen = readyModels.find((m) => m.id === selectedModelId);
      setLastSynthesizedMeta(
        `Generated ${(blob.size / 1024).toFixed(1)} KB WAV using ${chosen?.name ?? languageCode} at ${speakingRate.toFixed(2)}x speed.`,
      );
    },
    onError: (err) => {
      setErrorMsg(
        err instanceof ApiClientError || err instanceof Error
          ? err.message
          : "Speech synthesis failed.",
      );
    },
  });

  const handleModelChange = (modelId: string) => {
    setSelectedModelId(modelId);
    const chosen = readyModels.find((m) => m.id === modelId);
    if (chosen) {
      setLanguageCode(chosen.language_code);
    }
  };

  const handleLanguageChange = (nextLang: string) => {
    setLanguageCode(nextLang);
    const matching = readyModels.find((m) => m.language_code === nextLang);
    if (matching) {
      setSelectedModelId(matching.id);
    }
  };

  const handleResetToSaved = () => {
    if (!savedSettings) return;
    setLanguageCode(savedSettings.default_tts_language);
    setSpeakingRate(savedSettings.speaking_rate);
    setVolume(savedSettings.volume);
    setSentenceSilence(savedSettings.sentence_silence);
    setNormalizeAudio(savedSettings.normalize_audio);
    const active = readyModels.find(
      (m) => m.id === savedSettings.default_tts_model_id || m.is_active,
    );
    setSelectedModelId(active?.id ?? "");
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (synthMutation.isPending) return;
    if (!text.trim()) {
      setErrorMsg("Please enter text to synthesize speech.");
      return;
    }
    if (readyModels.length === 0) {
      setErrorMsg("No ready Piper voice models are available.");
      return;
    }
    setErrorMsg(null);
    setIsPlaying(false);
    synthMutation.mutate({
      text: text.trim(),
      language_code: languageCode,
      model_id: selectedModelId || null,
      speaking_rate: speakingRate,
      volume,
      sentence_silence: sentenceSilence,
      normalize_audio: normalizeAudio,
    });
  };

  const handleTogglePlayback = async () => {
    const el = audioRef.current;
    if (!el) return;
    if (el.paused) {
      await el.play();
    } else {
      el.pause();
    }
  };

  if (workspaceQuery.isLoading) {
    return <LoadingState title="Loading Text-to-Speech" description="Fetching speech defaults and Piper voice models..." />;
  }

  if (workspaceQuery.isError) {
    return (
      <ErrorState
        title="Unable to load Text-to-Speech"
        message={
          workspaceQuery.error instanceof Error
            ? workspaceQuery.error.message
            : "Unable to load Text-to-Speech configuration."
        }
        onRetry={() => void workspaceQuery.refetch()}
      />
    );
  }

  const activeModel = readyModels.find((m) => m.id === selectedModelId);

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="space-y-6"
    >
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-white">Text-to-Speech</h1>
          <p className="mt-1 text-sm text-[#8F97A6]">
            Synthesize natural WAV speech locally using built-in and custom Piper ONNX voice models.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant="accent">Local Piper ONNX</Badge>
          <Link
            to="/settings"
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#282D38] bg-[#151820] px-3 py-1.5 text-xs font-medium text-[#D1D7E2] transition-colors hover:border-[#FF6B2C]/50 hover:text-white"
          >
            <Settings2 className="h-3.5 w-3.5" />
            Manage Models
          </Link>
        </div>
      </div>

      {errorMsg && <ErrorState title="Synthesis Error" message={errorMsg} />}
      {lastSynthesizedMeta && (
        <SuccessBanner title="Speech Ready" message={lastSynthesizedMeta} />
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Speech Studio</CardTitle>
            <CardDescription>
              Enter text in your selected language and generate downloadable WAV audio.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSubmit} className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <label
                    htmlFor="tts-language-select"
                    className="block text-xs font-medium tracking-wide text-[#C7CEDB]"
                  >
                    Language
                  </label>
                  <select
                    id="tts-language-select"
                    value={languageCode}
                    onChange={(e) => handleLanguageChange(e.target.value)}
                    className="h-10 w-full rounded-lg border border-[#252A34] bg-[#0F1115] px-3 text-sm text-[#F5F7FA] focus:border-[#FF6B2C] focus:outline-none focus:ring-2 focus:ring-[#FF6B2C]/30"
                  >
                    {languages.map((lang) => (
                      <option key={lang.code} value={lang.code}>
                        {lang.name} ({lang.native_name})
                        {lang.tts_supported ? "" : " — Unavailable"}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="space-y-1.5">
                  <label
                    htmlFor="tts-model-select"
                    className="block text-xs font-medium tracking-wide text-[#C7CEDB]"
                  >
                    Piper Voice Model
                  </label>
                  <select
                    id="tts-model-select"
                    value={selectedModelId}
                    onChange={(e) => handleModelChange(e.target.value)}
                    className="h-10 w-full rounded-lg border border-[#252A34] bg-[#0F1115] px-3 text-sm text-[#F5F7FA] focus:border-[#FF6B2C] focus:outline-none focus:ring-2 focus:ring-[#FF6B2C]/30"
                  >
                    {readyModels.length === 0 && <option value="">No ready voice models</option>}
                    {readyModels.map((model) => (
                      <option key={model.id} value={model.id}>
                        [{model.source === "custom" ? "Custom" : "Built-in"}] {model.name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="space-y-1.5">
                <div className="flex items-center justify-between">
                  <label
                    htmlFor="tts-text-input"
                    className="block text-xs font-medium tracking-wide text-[#C7CEDB]"
                  >
                    Input Text
                  </label>
                  <span className="font-mono text-[11px] text-[#7B8494]">
                    {text.length} / 5000 chars
                  </span>
                </div>
                <textarea
                  id="tts-text-input"
                  rows={6}
                  maxLength={5000}
                  value={text}
                  onChange={(e) => setText(e.target.value)}
                  placeholder="Type or paste the text you want ResolveAI to speak..."
                  className="w-full rounded-xl border border-[#252A34] bg-[#0F1115] p-3.5 text-sm leading-relaxed text-[#F5F7FA] placeholder:text-[#636B7A] focus:border-[#FF6B2C] focus:outline-none focus:ring-2 focus:ring-[#FF6B2C]/30"
                />
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                <div className="flex items-center gap-2">
                  <Button
                    type="submit"
                    isLoading={synthMutation.isPending}
                    leftIcon={<Volume2 className="h-4 w-4" />}
                  >
                    {audioUrl ? "Regenerate Speech" : "Generate Speech"}
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    disabled={!text}
                    onClick={() => setText("")}
                  >
                    Clear Text
                  </Button>
                </div>
                {activeModel && (
                  <div className="flex items-center gap-2 text-xs text-[#8F97A6]">
                    <Badge variant={activeModel.source === "custom" ? "accent" : "neutral"}>
                      {activeModel.source === "custom" ? "Custom Voice" : "Built-in"}
                    </Badge>
                    {activeModel.sample_rate_hz && (
                      <span className="font-mono">{activeModel.sample_rate_hz} Hz</span>
                    )}
                  </div>
                )}
              </div>
            </form>

            {audioUrl && (
              <div className="mt-6 space-y-3 rounded-xl border border-[#262B36] bg-[#0F1218] p-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-2 text-xs font-medium text-[#D1D7E2]">
                    <Sparkles className="h-4 w-4 text-[#FF6B2C]" />
                    <span>Generated Audio Playback</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <Button
                      type="button"
                      size="sm"
                      variant="secondary"
                      leftIcon={
                        isPlaying ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />
                      }
                      onClick={() => void handleTogglePlayback()}
                    >
                      {isPlaying ? "Pause" : "Play Audio"}
                    </Button>
                    <a
                      href={audioUrl}
                      download="resolveai-speech.wav"
                      className="inline-flex items-center gap-1.5 rounded-lg border border-[#2B313E] bg-[#161A23] px-3 py-1.5 text-xs font-medium text-white transition-colors hover:border-[#FF6B2C]/60"
                    >
                      <Download className="h-3.5 w-3.5" />
                      Download WAV
                    </a>
                  </div>
                </div>
                <audio
                  ref={audioRef}
                  controls
                  autoPlay={savedSettings?.auto_play_audio ?? true}
                  src={audioUrl}
                  onPlay={() => setIsPlaying(true)}
                  onPause={() => setIsPlaying(false)}
                  onEnded={() => setIsPlaying(false)}
                  className="w-full"
                />
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div className="flex items-center justify-between gap-2">
              <CardTitle>Speech Parameters</CardTitle>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                leftIcon={<RotateCcw className="h-3.5 w-3.5" />}
                onClick={handleResetToSaved}
                title="Sync sliders with saved Settings defaults"
              >
                Sync Defaults
              </Button>
            </div>
            <CardDescription>
              Initialized from your saved Settings preferences.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-5">
            <div className="space-y-1.5">
              <div className="flex justify-between text-xs">
                <label htmlFor="tts-rate" className="font-medium text-[#C7CEDB]">
                  Speaking Rate
                </label>
                <span className="font-mono text-[#FF9A6C]">{speakingRate.toFixed(2)}x</span>
              </div>
              <input
                id="tts-rate"
                type="range"
                min={capabilities?.speaking_rate_min ?? 0.5}
                max={capabilities?.speaking_rate_max ?? 2.0}
                step={0.05}
                value={speakingRate}
                onChange={(e) => setSpeakingRate(Number(e.target.value))}
                className="w-full accent-[#FF6B2C]"
              />
            </div>

            <div className="space-y-1.5">
              <div className="flex justify-between text-xs">
                <label htmlFor="tts-volume" className="font-medium text-[#C7CEDB]">
                  Volume Gain
                </label>
                <span className="font-mono text-[#FF9A6C]">{volume.toFixed(2)}x</span>
              </div>
              <input
                id="tts-volume"
                type="range"
                min={capabilities?.volume_min ?? 0.1}
                max={capabilities?.volume_max ?? 2.0}
                step={0.05}
                value={volume}
                onChange={(e) => setVolume(Number(e.target.value))}
                className="w-full accent-[#FF6B2C]"
              />
            </div>

            <div className="space-y-1.5">
              <div className="flex justify-between text-xs">
                <label htmlFor="tts-silence" className="font-medium text-[#C7CEDB]">
                  Sentence Pause
                </label>
                <span className="font-mono text-[#FF9A6C]">{sentenceSilence.toFixed(2)}s</span>
              </div>
              <input
                id="tts-silence"
                type="range"
                min={capabilities?.sentence_silence_min ?? 0}
                max={capabilities?.sentence_silence_max ?? 1.5}
                step={0.05}
                value={sentenceSilence}
                onChange={(e) => setSentenceSilence(Number(e.target.value))}
                className="w-full accent-[#FF6B2C]"
              />
            </div>

            <label className="flex items-center justify-between gap-3 rounded-lg border border-[#232730] bg-[#101319] px-3 py-2.5 text-xs text-[#D1D7E2]">
              <span>Normalize output audio</span>
              <input
                type="checkbox"
                checked={normalizeAudio}
                onChange={(e) => setNormalizeAudio(e.target.checked)}
                className="h-4 w-4 accent-[#FF6B2C]"
              />
            </label>

            <div className="rounded-lg border border-[#232730] bg-[#0F1116] p-3 text-[11px] leading-relaxed text-[#7D8594]">
              Piper ONNX synthesizes speaking rate, volume, sentence pause, and normalization
              natively. Pitch shifting and expressive voice tones are unsupported by the Piper
              runtime.
            </div>
          </CardContent>
        </Card>
      </div>
    </motion.div>
  );
}
