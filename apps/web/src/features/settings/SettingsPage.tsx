import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import {
  Activity,
  CheckCircle2,
  Cpu,
  HardDriveUpload,
  Mic,
  RotateCcw,
  Save,
  ShieldCheck,
  Trash2,
  Volume2,
} from "lucide-react";
import { useEffect, useState, type ChangeEvent, type FormEvent } from "react";
import type { ProviderHealth, TTSModelPublic, TransliterationConvention } from "@resolveai/shared";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  ErrorState,
  Input,
  LoadingState,
  Modal,
  SuccessBanner,
} from "@/components/ui";
import { ApiClientError } from "@/lib/api/client";
import {
  activateTtsModel,
  deleteCustomTtsModel,
  fetchSettingsWorkspace,
  resetSettings,
  updateSettings,
  uploadCustomTtsModel,
  verifyTtsModel,
  verifyWorkspaceProviders,
} from "@/lib/api/settings";

export function SettingsPage() {
  const queryClient = useQueryClient();
  const workspaceQuery = useQuery({
    queryKey: ["settings-workspace"],
    queryFn: fetchSettingsWorkspace,
  });

  // Persisted form state synchronized from MongoDB via GET /settings
  const [defaultTtsLanguage, setDefaultTtsLanguage] = useState("en");
  const [defaultTtsModelId, setDefaultTtsModelId] = useState<string>("");
  const [speakingRate, setSpeakingRate] = useState(1.0);
  const [volume, setVolume] = useState(1.0);
  const [sentenceSilence, setSentenceSilence] = useState(0.0);
  const [normalizeAudio, setNormalizeAudio] = useState(true);
  const [autoPlayAudio, setAutoPlayAudio] = useState(true);
  const [sttModel, setSttModel] = useState("whisper-large-v3-turbo");
  const [sttAutoDetect, setSttAutoDetect] = useState(true);
  const [sttDefaultLanguage, setSttDefaultLanguage] = useState("en");
  const [translationModel, setTranslationModel] = useState("");
  const [translationTemperature, setTranslationTemperature] = useState(0.2);
  const [translationSourceLang, setTranslationSourceLang] = useState("auto");
  const [translationTargetLang, setTranslationTargetLang] = useState("hi");
  const [translationAutoTranslate, setTranslationAutoTranslate] = useState(false);
  const [translationAutoSpeak, setTranslationAutoSpeak] = useState(false);
  const [translationAutoDetectSource, setTranslationAutoDetectSource] = useState(true);
  const [translationTranslitEnabled, setTranslationTranslitEnabled] = useState(true);
  const [translationTranslitSystem, setTranslationTranslitSystem] =
    useState<TransliterationConvention>("standard");
  const [qaModel, setQaModel] = useState("");
  const [qaTemperature, setQaTemperature] = useState(0.3);
  const [qaMaxTokens, setQaMaxTokens] = useState(1024);

  // Custom voice upload form state
  const [customIdentifier, setCustomIdentifier] = useState("");
  const [customName, setCustomName] = useState("");
  const [customVoiceName, setCustomVoiceName] = useState("");
  const [customLanguage, setCustomLanguage] = useState("en");
  const [customDescription, setCustomDescription] = useState("");
  const [onnxFile, setOnnxFile] = useState<File | null>(null);
  const [configFile, setConfigFile] = useState<File | null>(null);
  const [fileInputKey, setFileInputKey] = useState(0);

  // UI notices & confirmation dialogs
  const [noticeMsg, setNoticeMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [liveProviders, setLiveProviders] = useState<Record<string, ProviderHealth> | null>(null);
  const [modelToDelete, setModelToDelete] = useState<TTSModelPublic | null>(null);
  const [confirmResetOpen, setConfirmResetOpen] = useState(false);

  useEffect(() => {
    const cfg = workspaceQuery.data?.settings;
    if (!cfg) return;
    setDefaultTtsLanguage(cfg.default_tts_language);
    setDefaultTtsModelId(cfg.default_tts_model_id ?? "");
    setSpeakingRate(cfg.speaking_rate);
    setVolume(cfg.volume);
    setSentenceSilence(cfg.sentence_silence);
    setNormalizeAudio(cfg.normalize_audio);
    setAutoPlayAudio(cfg.auto_play_audio);
    setSttModel(cfg.stt_model);
    setSttAutoDetect(cfg.stt_auto_detect_language);
    setSttDefaultLanguage(cfg.stt_default_language ?? "en");
    setTranslationModel(cfg.translation_model);
    setTranslationTemperature(cfg.translation_temperature);
    setTranslationSourceLang(cfg.translation_source_language ?? "auto");
    setTranslationTargetLang(cfg.translation_target_language);
    setTranslationAutoTranslate(cfg.translation_auto_translate);
    setTranslationAutoSpeak(cfg.translation_auto_speak);
    setTranslationAutoDetectSource(cfg.translation_auto_detect_source);
    setTranslationTranslitEnabled(cfg.translation_transliteration_enabled);
    setTranslationTranslitSystem(cfg.translation_transliteration_system);
    setQaModel(cfg.qa_model);
    setQaTemperature(cfg.qa_temperature);
    setQaMaxTokens(cfg.qa_max_tokens);
  }, [workspaceQuery.data]);

  const invalidateWorkspace = async () => {
    await queryClient.invalidateQueries({ queryKey: ["settings-workspace"] });
  };

  const saveMutation = useMutation({
    mutationFn: updateSettings,
    onSuccess: async () => {
      setErrorMsg(null);
      setNoticeMsg("Settings saved and synchronized across all ResolveAI modules.");
      await invalidateWorkspace();
    },
    onError: (err) => {
      setNoticeMsg(null);
      setErrorMsg(
        err instanceof ApiClientError || err instanceof Error
          ? err.message
          : "Failed to save settings.",
      );
    },
  });

  const resetMutation = useMutation({
    mutationFn: resetSettings,
    onSuccess: async () => {
      setConfirmResetOpen(false);
      setErrorMsg(null);
      setNoticeMsg("Settings restored to environment defaults.");
      await invalidateWorkspace();
    },
    onError: (err) => {
      setConfirmResetOpen(false);
      setErrorMsg(
        err instanceof ApiClientError || err instanceof Error
          ? err.message
          : "Failed to reset settings.",
      );
    },
  });

  const verifyProvidersMutation = useMutation({
    mutationFn: verifyWorkspaceProviders,
    onSuccess: (results) => {
      setErrorMsg(null);
      setLiveProviders(results);
      setNoticeMsg("Completed live connectivity checks for Gemini, Groq Whisper, and Piper TTS.");
    },
    onError: (err) => {
      setErrorMsg(
        err instanceof ApiClientError || err instanceof Error
          ? err.message
          : "Provider verification failed.",
      );
    },
  });

  const uploadMutation = useMutation({
    mutationFn: uploadCustomTtsModel,
    onSuccess: async (created) => {
      setErrorMsg(null);
      setNoticeMsg(
        `Custom Piper voice '${created.name}' verified (${created.sample_rate_hz ?? "?"} Hz) and added.`,
      );
      setCustomIdentifier("");
      setCustomName("");
      setCustomVoiceName("");
      setCustomDescription("");
      setOnnxFile(null);
      setConfigFile(null);
      setFileInputKey((k) => k + 1);
      await invalidateWorkspace();
    },
    onError: (err) => {
      setNoticeMsg(null);
      setErrorMsg(
        err instanceof ApiClientError || err instanceof Error
          ? err.message
          : "Custom voice model upload failed validation.",
      );
    },
  });

  const activateMutation = useMutation({
    mutationFn: activateTtsModel,
    onSuccess: async (activated) => {
      setErrorMsg(null);
      setNoticeMsg(`Activated Piper voice model '${activated.name}'.`);
      await invalidateWorkspace();
    },
    onError: (err) => {
      setErrorMsg(
        err instanceof ApiClientError || err instanceof Error
          ? err.message
          : "Could not activate voice model.",
      );
    },
  });

  const verifyModelMutation = useMutation({
    mutationFn: verifyTtsModel,
    onSuccess: async (verified) => {
      setErrorMsg(null);
      setNoticeMsg(
        `Model '${verified.name}' loaded and synthesized test WAV (${verified.sample_rate_hz} Hz) cleanly.`,
      );
      await invalidateWorkspace();
    },
    onError: async (err) => {
      await invalidateWorkspace();
      setErrorMsg(
        err instanceof ApiClientError || err instanceof Error
          ? err.message
          : "Voice model verification failed.",
      );
    },
  });

  const deleteModelMutation = useMutation({
    mutationFn: deleteCustomTtsModel,
    onSuccess: async (res) => {
      setModelToDelete(null);
      setErrorMsg(null);
      setNoticeMsg(res.message);
      await invalidateWorkspace();
    },
    onError: (err) => {
      setModelToDelete(null);
      setErrorMsg(
        err instanceof ApiClientError || err instanceof Error
          ? err.message
          : "Failed to delete custom voice model.",
      );
    },
  });

  const handleSaveSettings = (e: FormEvent) => {
    e.preventDefault();
    if (saveMutation.isPending) return;
    setErrorMsg(null);
    saveMutation.mutate({
      default_tts_language: defaultTtsLanguage,
      default_tts_model_id: defaultTtsModelId || null,
      speaking_rate: speakingRate,
      volume,
      sentence_silence: sentenceSilence,
      normalize_audio: normalizeAudio,
      auto_play_audio: autoPlayAudio,
      stt_model: sttModel,
      stt_auto_detect_language: sttAutoDetect,
      stt_default_language: sttDefaultLanguage,
      translation_model: translationModel,
      translation_temperature: translationTemperature,
      translation_source_language: translationSourceLang === "auto" ? null : translationSourceLang,
      translation_target_language: translationTargetLang,
      translation_auto_translate: translationAutoTranslate,
      translation_auto_speak: translationAutoSpeak,
      translation_auto_detect_source: translationAutoDetectSource,
      translation_transliteration_enabled: translationTranslitEnabled,
      translation_transliteration_system: translationTranslitSystem,
      qa_model: qaModel,
      qa_temperature: qaTemperature,
      qa_max_tokens: qaMaxTokens,
    });
  };

  const handleUploadCustom = (e: FormEvent) => {
    e.preventDefault();
    if (uploadMutation.isPending) return;
    if (!customIdentifier.trim() || !customName.trim() || !customVoiceName.trim()) {
      setErrorMsg("Model identifier, display name, and voice name are required.");
      return;
    }
    if (!onnxFile || !configFile) {
      setErrorMsg("Both an .onnx model file and its matching .onnx.json config file are required.");
      return;
    }
    setErrorMsg(null);
    const formData = new FormData();
    formData.append("model_identifier", customIdentifier.trim().toLowerCase());
    formData.append("name", customName.trim());
    formData.append("voice_name", customVoiceName.trim());
    formData.append("language_code", customLanguage);
    if (customDescription.trim()) {
      formData.append("description", customDescription.trim());
    }
    formData.append("onnx_file", onnxFile, onnxFile.name);
    formData.append("config_file", configFile, configFile.name);
    uploadMutation.mutate(formData);
  };

  if (workspaceQuery.isLoading) {
    return <LoadingState title="Loading Settings" description="Loading speech, custom Piper models, and AI settings..." />;
  }

  if (workspaceQuery.isError || !workspaceQuery.data) {
    return (
      <ErrorState
        title="Unable to load Settings"
        message={
          workspaceQuery.error instanceof Error
            ? workspaceQuery.error.message
            : "Failed to load Settings."
        }
        onRetry={() => void workspaceQuery.refetch()}
      />
    );
  }

  const {
    capabilities,
    languages,
    translation_languages,
    tts_models,
    stt_models,
    llm_models,
    provider_readiness,
  } = workspaceQuery.data;
  const translationLanguages =
    translation_languages ??
    languages.map((l) => ({
      code: l.code,
      name: l.name,
      native_name: l.native_name,
      tts_supported: l.tts_supported,
    }));
  const displayedProviders = liveProviders ?? provider_readiness;

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="space-y-6"
    >
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-white">Settings</h1>
          <p className="mt-1 text-sm text-[#8F97A6]">
            Configure speech synthesis, manage built-in &amp; custom Piper models, and choose STT
            &amp; Gemini models.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            variant="secondary"
            size="sm"
            isLoading={verifyProvidersMutation.isPending}
            leftIcon={<Activity className="h-3.5 w-3.5" />}
            onClick={() => verifyProvidersMutation.mutate()}
          >
            Verify Live Providers
          </Button>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            leftIcon={<RotateCcw className="h-3.5 w-3.5" />}
            onClick={() => setConfirmResetOpen(true)}
          >
            Reset Defaults
          </Button>
        </div>
      </div>

      {errorMsg && <ErrorState title="Settings Error" message={errorMsg} />}
      {noticeMsg && <SuccessBanner title="Updated" message={noticeMsg} />}

      {/* Persisted Preferences Form across Speech, STT, and AI Models */}
      <form onSubmit={handleSaveSettings} className="space-y-6">
        <div className="grid gap-6 lg:grid-cols-2">
          {/* Section A: Speech Configuration */}
          <Card>
            <CardHeader>
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Volume2 className="h-4 w-4 text-[#FF6B2C]" />
                  <CardTitle>Speech Configuration</CardTitle>
                </div>
                <Badge variant="accent">Piper ONNX (Local)</Badge>
              </div>
              <CardDescription>
                Defaults applied across Text-to-Speech, translated audio, and spoken Q&amp;A.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <label
                    htmlFor="cfg-tts-lang"
                    className="block text-xs font-medium text-[#C7CEDB]"
                  >
                    Default Language
                  </label>
                  <select
                    id="cfg-tts-lang"
                    value={defaultTtsLanguage}
                    onChange={(e) => setDefaultTtsLanguage(e.target.value)}
                    className="h-10 w-full rounded-lg border border-[#252A34] bg-[#0F1115] px-3 text-sm text-[#F5F7FA]"
                  >
                    {languages.map((lang) => (
                      <option key={lang.code} value={lang.code}>
                        {lang.name} ({lang.native_name})
                      </option>
                    ))}
                  </select>
                </div>

                <div className="space-y-1.5">
                  <label
                    htmlFor="cfg-tts-model"
                    className="block text-xs font-medium text-[#C7CEDB]"
                  >
                    Default Voice Model
                  </label>
                  <select
                    id="cfg-tts-model"
                    value={defaultTtsModelId}
                    onChange={(e) => setDefaultTtsModelId(e.target.value)}
                    className="h-10 w-full rounded-lg border border-[#252A34] bg-[#0F1115] px-3 text-sm text-[#F5F7FA]"
                  >
                    <option value="">Auto-select by language</option>
                    {tts_models
                      .filter((m) => m.status === "ready")
                      .map((model) => (
                        <option key={model.id} value={model.id}>
                          [{model.source === "custom" ? "Custom" : "Built-in"}] {model.name}
                        </option>
                      ))}
                  </select>
                </div>
              </div>

              <div className="space-y-1.5">
                <div className="flex justify-between text-xs">
                  <label htmlFor="cfg-rate" className="font-medium text-[#C7CEDB]">
                    Speaking Rate
                  </label>
                  <span className="font-mono text-[#FF9A6C]">{speakingRate.toFixed(2)}x</span>
                </div>
                <input
                  id="cfg-rate"
                  type="range"
                  min={capabilities.speaking_rate_min}
                  max={capabilities.speaking_rate_max}
                  step={0.05}
                  value={speakingRate}
                  onChange={(e) => setSpeakingRate(Number(e.target.value))}
                  className="w-full accent-[#FF6B2C]"
                />
              </div>

              <div className="space-y-1.5">
                <div className="flex justify-between text-xs">
                  <label htmlFor="cfg-volume" className="font-medium text-[#C7CEDB]">
                    Volume Gain
                  </label>
                  <span className="font-mono text-[#FF9A6C]">{volume.toFixed(2)}x</span>
                </div>
                <input
                  id="cfg-volume"
                  type="range"
                  min={capabilities.volume_min}
                  max={capabilities.volume_max}
                  step={0.05}
                  value={volume}
                  onChange={(e) => setVolume(Number(e.target.value))}
                  className="w-full accent-[#FF6B2C]"
                />
              </div>

              <div className="space-y-1.5">
                <div className="flex justify-between text-xs">
                  <label htmlFor="cfg-silence" className="font-medium text-[#C7CEDB]">
                    Sentence Pause
                  </label>
                  <span className="font-mono text-[#FF9A6C]">{sentenceSilence.toFixed(2)}s</span>
                </div>
                <input
                  id="cfg-silence"
                  type="range"
                  min={capabilities.sentence_silence_min}
                  max={capabilities.sentence_silence_max}
                  step={0.05}
                  value={sentenceSilence}
                  onChange={(e) => setSentenceSilence(Number(e.target.value))}
                  className="w-full accent-[#FF6B2C]"
                />
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                <label className="flex items-center justify-between gap-2 rounded-lg border border-[#232730] bg-[#101319] px-3 py-2 text-xs text-[#D1D7E2]">
                  <span>Normalize Audio</span>
                  <input
                    type="checkbox"
                    checked={normalizeAudio}
                    onChange={(e) => setNormalizeAudio(e.target.checked)}
                    className="h-4 w-4 accent-[#FF6B2C]"
                  />
                </label>
                <label className="flex items-center justify-between gap-2 rounded-lg border border-[#232730] bg-[#101319] px-3 py-2 text-xs text-[#D1D7E2]">
                  <span>Auto-play Output (WAV)</span>
                  <input
                    type="checkbox"
                    checked={autoPlayAudio}
                    onChange={(e) => setAutoPlayAudio(e.target.checked)}
                    className="h-4 w-4 accent-[#FF6B2C]"
                  />
                </label>
              </div>

              {/* Honest disclosure for controls unsupported by Piper ONNX */}
              <div className="space-y-2 rounded-xl border border-[#252A34] bg-[#0D1015] p-3.5">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-[#7D8594]">
                  Engine Capability Limits (Honest Disclosure)
                </p>
                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <div className="flex items-center justify-between text-xs text-[#7D8594]">
                      <span>Pitch Shift</span>
                      <Badge variant="neutral">Unsupported</Badge>
                    </div>
                    <input
                      type="range"
                      disabled
                      aria-label="Pitch Shift unsupported by Piper ONNX"
                      value={1}
                      readOnly
                      className="mt-1 w-full cursor-not-allowed opacity-40"
                    />
                    <p className="text-[11px] text-[#697181]">{capabilities.pitch_note}</p>
                  </div>
                  <div>
                    <div className="flex items-center justify-between text-xs text-[#7D8594]">
                      <span>Voice Tone / Style</span>
                      <Badge variant="neutral">Unsupported</Badge>
                    </div>
                    <select
                      disabled
                      aria-label="Voice tone unsupported by Piper ONNX"
                      className="mt-1 h-9 w-full cursor-not-allowed rounded-lg border border-[#20242E] bg-[#0B0D12] px-2.5 text-xs text-[#697181] opacity-60"
                    >
                      <option>Standard Neural Output Only</option>
                    </select>
                    <p className="text-[11px] text-[#697181]">{capabilities.tone_note}</p>
                  </div>
                </div>
              </div>
            </CardContent>
          </Card>

          {/* Section C & D: STT & AI Model Configuration */}
          <div className="space-y-6">
            <Card>
              <CardHeader>
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Mic className="h-4 w-4 text-[#FF6B2C]" />
                    <CardTitle>Speech-to-Text Configuration</CardTitle>
                  </div>
                  <Badge variant="neutral">External Groq API</Badge>
                </div>
                <CardDescription>
                  Cloud-hosted Groq Whisper models (not installed locally; API key secured on
                  backend).
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-1.5">
                  <label htmlFor="cfg-stt-model" className="block text-xs font-medium text-[#C7CEDB]">
                    Transcription Model
                  </label>
                  <select
                    id="cfg-stt-model"
                    value={sttModel}
                    onChange={(e) => setSttModel(e.target.value)}
                    className="h-10 w-full rounded-lg border border-[#252A34] bg-[#0F1115] px-3 text-sm text-[#F5F7FA]"
                  >
                    {stt_models.map((m) => (
                      <option key={m.id} value={m.id}>
                        {m.label} (External API)
                      </option>
                    ))}
                  </select>
                </div>

                <div className="grid gap-4 sm:grid-cols-2 sm:items-end">
                  <label className="flex items-center justify-between gap-2 rounded-lg border border-[#232730] bg-[#101319] px-3 py-2.5 text-xs text-[#D1D7E2]">
                    <span>Auto-detect spoken language</span>
                    <input
                      type="checkbox"
                      checked={sttAutoDetect}
                      onChange={(e) => setSttAutoDetect(e.target.checked)}
                      className="h-4 w-4 accent-[#FF6B2C]"
                    />
                  </label>

                  <div className="space-y-1.5">
                    <label
                      htmlFor="cfg-stt-lang"
                      className="block text-xs font-medium text-[#C7CEDB]"
                    >
                      Fallback STT Language
                    </label>
                    <select
                      id="cfg-stt-lang"
                      disabled={sttAutoDetect}
                      value={sttDefaultLanguage}
                      onChange={(e) => setSttDefaultLanguage(e.target.value)}
                      className="h-10 w-full rounded-lg border border-[#252A34] bg-[#0F1115] px-3 text-sm text-[#F5F7FA] disabled:opacity-45"
                    >
                      {languages.map((lang) => (
                        <option key={lang.code} value={lang.code}>
                          {lang.name}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Cpu className="h-4 w-4 text-[#FF6B2C]" />
                    <CardTitle>AI Model Configuration</CardTitle>
                  </div>
                  <Badge variant="neutral">External Gemini API</Badge>
                </div>
                <CardDescription>
                  Select Gemini models and valid sampling limits for Translation and English Q&amp;A.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <label
                      htmlFor="cfg-tr-model"
                      className="block text-xs font-medium text-[#C7CEDB]"
                    >
                      Translation Model
                    </label>
                    <select
                      id="cfg-tr-model"
                      value={translationModel}
                      onChange={(e) => setTranslationModel(e.target.value)}
                      className="h-10 w-full rounded-lg border border-[#252A34] bg-[#0F1115] px-3 text-sm text-[#F5F7FA]"
                    >
                      {llm_models.map((m) => (
                        <option key={m.id} value={m.id}>
                          {m.label}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="space-y-1.5">
                    <div className="flex justify-between text-xs">
                      <label htmlFor="cfg-tr-temp" className="font-medium text-[#C7CEDB]">
                        Translation Temp
                      </label>
                      <span className="font-mono text-[#FF9A6C]">
                        {translationTemperature.toFixed(2)}
                      </span>
                    </div>
                    <input
                      id="cfg-tr-temp"
                      type="range"
                      min={0}
                      max={1}
                      step={0.05}
                      value={translationTemperature}
                      onChange={(e) => setTranslationTemperature(Number(e.target.value))}
                      className="mt-2 w-full accent-[#FF6B2C]"
                    />
                  </div>
                </div>

                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="space-y-1.5">
                      <label
                        htmlFor="cfg-tr-src"
                        className="block text-xs font-medium text-[#C7CEDB]"
                      >
                        Fallback Translation Source
                      </label>
                      <select
                        id="cfg-tr-src"
                        disabled={translationAutoDetectSource}
                        value={translationSourceLang}
                        onChange={(e) => setTranslationSourceLang(e.target.value)}
                        className="h-10 w-full rounded-lg border border-[#252A34] bg-[#0F1115] px-3 text-sm text-[#F5F7FA] disabled:opacity-45"
                      >
                        <option value="auto">Auto-detect</option>
                        {translationLanguages.map((lang) => (
                          <option key={lang.code} value={lang.code}>
                            {lang.name}
                          </option>
                        ))}
                      </select>
                    </div>

                    <div className="space-y-1.5">
                      <label
                        htmlFor="cfg-tr-tgt"
                        className="block text-xs font-medium text-[#C7CEDB]"
                      >
                        Default Translation Target
                      </label>
                      <select
                        id="cfg-tr-tgt"
                        value={translationTargetLang}
                        onChange={(e) => setTranslationTargetLang(e.target.value)}
                        className="h-10 w-full rounded-lg border border-[#252A34] bg-[#0F1115] px-3 text-sm text-[#F5F7FA]"
                      >
                        {translationLanguages.map((lang) => (
                          <option key={lang.code} value={lang.code}>
                            {lang.name}
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>

                  <div className="grid gap-3 sm:grid-cols-2">
                    <label className="flex items-center justify-between gap-2 rounded-lg border border-[#232730] bg-[#101319] px-3 py-2 text-xs text-[#D1D7E2]">
                      <span>Auto Translate while typing</span>
                      <input
                        type="checkbox"
                        checked={translationAutoTranslate}
                        onChange={(e) => setTranslationAutoTranslate(e.target.checked)}
                        className="h-4 w-4 accent-[#FF6B2C]"
                      />
                    </label>
                    <label className="flex items-center justify-between gap-2 rounded-lg border border-[#232730] bg-[#101319] px-3 py-2 text-xs text-[#D1D7E2]">
                      <span>Auto Speak translated audio</span>
                      <input
                        type="checkbox"
                        checked={translationAutoSpeak}
                        onChange={(e) => setTranslationAutoSpeak(e.target.checked)}
                        className="h-4 w-4 accent-[#FF6B2C]"
                      />
                    </label>
                    <label className="flex items-center justify-between gap-2 rounded-lg border border-[#232730] bg-[#101319] px-3 py-2 text-xs text-[#D1D7E2]">
                      <span>Auto-detect source language</span>
                      <input
                        type="checkbox"
                        checked={translationAutoDetectSource}
                        onChange={(e) => setTranslationAutoDetectSource(e.target.checked)}
                        className="h-4 w-4 accent-[#FF6B2C]"
                      />
                    </label>
                    <label className="flex items-center justify-between gap-2 rounded-lg border border-[#232730] bg-[#101319] px-3 py-2 text-xs text-[#D1D7E2]">
                      <span>Romanized Transliteration</span>
                      <input
                        type="checkbox"
                        checked={translationTranslitEnabled}
                        onChange={(e) => setTranslationTranslitEnabled(e.target.checked)}
                        className="h-4 w-4 accent-[#FF6B2C]"
                      />
                    </label>
                  </div>

                  <div className="space-y-1.5">
                    <label
                      htmlFor="cfg-tr-translit-sys"
                      className="block text-xs font-medium text-[#C7CEDB]"
                    >
                      Transliteration Convention
                    </label>
                    <select
                      id="cfg-tr-translit-sys"
                      disabled={!translationTranslitEnabled}
                      value={translationTranslitSystem}
                      onChange={(e) =>
                        setTranslationTranslitSystem(e.target.value as TransliterationConvention)
                      }
                      className="h-10 w-full rounded-lg border border-[#252A34] bg-[#0F1115] px-3 text-sm text-[#F5F7FA] disabled:opacity-45"
                    >
                      <option value="standard">Standard Phonetic (Readable Romanization)</option>
                      <option value="iso">ISO / Academic Romanization</option>
                      <option value="simplified">Simplified ASCII Pronunciation</option>
                    </select>
                  </div>

                <div className="grid gap-4 sm:grid-cols-3">
                  <div className="space-y-1.5">
                    <label
                      htmlFor="cfg-qa-model"
                      className="block text-xs font-medium text-[#C7CEDB]"
                    >
                      English Q&amp;A Model
                    </label>
                    <select
                      id="cfg-qa-model"
                      value={qaModel}
                      onChange={(e) => setQaModel(e.target.value)}
                      className="h-10 w-full rounded-lg border border-[#252A34] bg-[#0F1115] px-3 text-sm text-[#F5F7FA]"
                    >
                      {llm_models.map((m) => (
                        <option key={m.id} value={m.id}>
                          {m.label}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="space-y-1.5">
                    <div className="flex justify-between text-xs">
                      <label htmlFor="cfg-qa-temp" className="font-medium text-[#C7CEDB]">
                        Q&amp;A Temp
                      </label>
                      <span className="font-mono text-[#FF9A6C]">{qaTemperature.toFixed(2)}</span>
                    </div>
                    <input
                      id="cfg-qa-temp"
                      type="range"
                      min={0}
                      max={1.5}
                      step={0.05}
                      value={qaTemperature}
                      onChange={(e) => setQaTemperature(Number(e.target.value))}
                      className="mt-2 w-full accent-[#FF6B2C]"
                    />
                  </div>

                  <Input
                    label="Q&A Max Tokens"
                    type="number"
                    min={128}
                    max={4096}
                    step={64}
                    value={qaMaxTokens}
                    onChange={(e) => setQaMaxTokens(Number(e.target.value))}
                  />
                </div>
              </CardContent>
            </Card>
          </div>
        </div>

        <div className="flex justify-end">
          <Button
            type="submit"
            isLoading={saveMutation.isPending}
            leftIcon={<Save className="h-4 w-4" />}
          >
            Save Settings
          </Button>
        </div>
      </form>

      {/* Provider Status Strip */}
      <Card>
        <CardHeader>
          <CardTitle>Configured AI &amp; Speech Providers</CardTitle>
          <CardDescription>
            Runtime health across local Piper ONNX and backend-managed external APIs.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="grid gap-3 sm:grid-cols-3">
            {Object.values(displayedProviders).map((prov) => (
              <div
                key={prov.provider_id}
                className="rounded-xl border border-[#232730] bg-[#101319] p-3.5 space-y-1.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-xs font-semibold text-white">
                    {prov.provider_id}
                  </span>
                  <Badge
                    variant={
                      prov.status === "healthy"
                        ? "success"
                        : prov.status === "configured"
                          ? "accent"
                          : "warning"
                    }
                    dot
                  >
                    {prov.status}
                  </Badge>
                </div>
                <p className="text-xs text-[#8F97A6]">{prov.detail}</p>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>

      {/* Section B: TTS Model Management + Custom Piper ONNX Upload */}
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>TTS Voice Models (Built-in &amp; Custom Piper)</CardTitle>
            <CardDescription>
              Activate built-in Piper ONNX voices or manage your uploaded custom Piper ONNX models.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {tts_models.map((model) => (
              <div
                key={model.id}
                data-testid={`tts-model-row-${model.model_identifier}`}
                className="flex flex-col gap-3 rounded-xl border border-[#232730] bg-[#101319] p-4 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="min-w-0 space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-medium text-sm text-white">{model.name}</span>
                    <Badge variant={model.source === "custom" ? "accent" : "neutral"}>
                      {model.source === "custom" ? "Custom ONNX" : "Built-in"}
                    </Badge>
                    <Badge variant={model.status === "ready" ? "success" : "danger"} dot>
                      {model.status}
                    </Badge>
                    {model.is_active && (
                      <Badge variant="success">
                        <CheckCircle2 className="mr-1 h-3 w-3" />
                        Active Default
                      </Badge>
                    )}
                  </div>
                  <p className="font-mono text-xs text-[#8F97A6]">
                    ID: {model.model_identifier} &middot; Voice: {model.voice_name} &middot; Lang:{" "}
                    {model.language_name} ({model.language_code})
                    {model.sample_rate_hz ? ` · ${model.sample_rate_hz} Hz` : ""}
                    {model.onnx_size_bytes
                      ? ` · ${(model.onnx_size_bytes / (1024 * 1024)).toFixed(1)} MB`
                      : ""}
                  </p>
                  {model.description && <p className="text-xs text-[#7D8594]">{model.description}</p>}
                  {model.validation_error && (
                    <p className="text-xs text-[#FCA5A5]">{model.validation_error}</p>
                  )}
                </div>

                <div className="flex shrink-0 flex-wrap items-center gap-2">
                  <Button
                    type="button"
                    size="sm"
                    variant="secondary"
                    isLoading={
                      verifyModelMutation.isPending && verifyModelMutation.variables === model.id
                    }
                    leftIcon={<ShieldCheck className="h-3.5 w-3.5" />}
                    onClick={() => verifyModelMutation.mutate(model.id)}
                  >
                    Verify
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant={model.is_active ? "ghost" : "primary"}
                    disabled={model.status !== "ready" || model.is_active}
                    isLoading={activateMutation.isPending && activateMutation.variables === model.id}
                    onClick={() => activateMutation.mutate(model.id)}
                  >
                    {model.is_active ? "Active" : "Activate"}
                  </Button>
                  {model.source === "custom" && (
                    <Button
                      type="button"
                      size="sm"
                      variant="danger"
                      leftIcon={<Trash2 className="h-3.5 w-3.5" />}
                      onClick={() => setModelToDelete(model)}
                    >
                      Remove
                    </Button>
                  )}
                </div>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <HardDriveUpload className="h-4 w-4 text-[#FF6B2C]" />
              <CardTitle>Add Custom Piper Model</CardTitle>
            </div>
            <CardDescription>
              Upload a compatible Piper <code>.onnx</code> model and matching{" "}
              <code>.onnx.json</code> config. Files are stored privately and tested with a real
              synthesis probe before activation.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleUploadCustom} noValidate className="space-y-3.5">
              <Input
                label="Model Identifier (slug)"
                placeholder="e.g. custom_en_support"
                required
                value={customIdentifier}
                onChange={(e) => setCustomIdentifier(e.target.value)}
                hint="Lowercase letters, digits, '.', '_', '-'."
              />
              <Input
                label="Display Name"
                placeholder="e.g. Support Agent Custom Voice"
                required
                value={customName}
                onChange={(e) => setCustomName(e.target.value)}
              />
              <Input
                label="Voice Name"
                placeholder="e.g. custom-lessac"
                required
                value={customVoiceName}
                onChange={(e) => setCustomVoiceName(e.target.value)}
              />
              <div className="space-y-1.5">
                <label
                  htmlFor="custom-model-lang"
                  className="block text-xs font-medium text-[#C7CEDB]"
                >
                  Language
                </label>
                <select
                  id="custom-model-lang"
                  value={customLanguage}
                  onChange={(e) => setCustomLanguage(e.target.value)}
                  className="h-10 w-full rounded-lg border border-[#252A34] bg-[#0F1115] px-3 text-sm text-[#F5F7FA]"
                >
                  {languages.map((lang) => (
                    <option key={lang.code} value={lang.code}>
                      {lang.name} ({lang.native_name})
                    </option>
                  ))}
                </select>
              </div>
              <Input
                label="Description (optional)"
                placeholder="Notes about speaker or accent"
                value={customDescription}
                onChange={(e) => setCustomDescription(e.target.value)}
              />

              <div key={fileInputKey} className="space-y-3">
                <div className="space-y-1">
                  <label
                    htmlFor="custom-onnx-file"
                    className="block text-xs font-medium text-[#C7CEDB]"
                  >
                    ONNX Model File (.onnx)
                  </label>
                  <input
                    id="custom-onnx-file"
                    type="file"
                    accept=".onnx"
                    required
                    onChange={(e: ChangeEvent<HTMLInputElement>) =>
                      setOnnxFile(e.target.files?.[0] ?? null)
                    }
                    className="block w-full text-xs text-[#9AA2B1] file:mr-2.5 file:rounded-lg file:border file:border-[#2C3240] file:bg-[#181C25] file:px-2.5 file:py-1.5 file:text-xs file:font-medium file:text-white"
                  />
                </div>
                <div className="space-y-1">
                  <label
                    htmlFor="custom-cfg-file"
                    className="block text-xs font-medium text-[#C7CEDB]"
                  >
                    Piper Config File (.onnx.json)
                  </label>
                  <input
                    id="custom-cfg-file"
                    type="file"
                    accept=".json,.onnx.json"
                    required
                    onChange={(e: ChangeEvent<HTMLInputElement>) =>
                      setConfigFile(e.target.files?.[0] ?? null)
                    }
                    className="block w-full text-xs text-[#9AA2B1] file:mr-2.5 file:rounded-lg file:border file:border-[#2C3240] file:bg-[#181C25] file:px-2.5 file:py-1.5 file:text-xs file:font-medium file:text-white"
                  />
                </div>
              </div>

              <Button
                type="submit"
                className="w-full"
                isLoading={uploadMutation.isPending}
                leftIcon={<HardDriveUpload className="h-4 w-4" />}
              >
                {uploadMutation.isPending
                  ? "Uploading & Verifying Synthesis..."
                  : "Upload & Validate Model"}
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>

      {/* Delete Confirmation Modal */}
      <Modal
        open={modelToDelete !== null}
        onClose={() => setModelToDelete(null)}
        title="Remove Custom Voice Model?"
        description={
          modelToDelete
            ? `This will permanently delete '${modelToDelete.name}' and its private ONNX files from local storage.`
            : ""
        }
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setModelToDelete(null)}>
              Cancel
            </Button>
            <Button
              variant="danger"
              isLoading={deleteModelMutation.isPending}
              onClick={() => {
                if (modelToDelete) deleteModelMutation.mutate(modelToDelete.id);
              }}
            >
              Remove Model
            </Button>
          </div>
        }
      >
        <p className="text-sm text-[#A1A9B8]">
          Built-in voice models remain untouched. If this custom model was active, synthesis will
          revert to your default language voice.
        </p>
      </Modal>

      {/* Reset Settings Confirmation Modal */}
      <Modal
        open={confirmResetOpen}
        onClose={() => setConfirmResetOpen(false)}
        title="Reset Settings to Defaults?"
        description="Restore speech sliders, active voice selection, STT model, and Gemini defaults."
        footer={
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setConfirmResetOpen(false)}>
              Cancel
            </Button>
            <Button
              variant="danger"
              isLoading={resetMutation.isPending}
              onClick={() => resetMutation.mutate()}
            >
              Confirm Reset
            </Button>
          </div>
        }
      >
        <p className="text-sm text-[#A1A9B8]">
          Your uploaded custom Piper voice files will stay installed, while preferences revert to
          environment defaults.
        </p>
      </Modal>
    </motion.div>
  );
}
