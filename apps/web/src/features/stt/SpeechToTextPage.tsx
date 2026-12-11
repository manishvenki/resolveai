import { useMutation, useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { Check, Copy, Download, Mic, RotateCcw, Square, Upload } from "lucide-react";
import { useEffect, useRef, useState, type ChangeEvent } from "react";
import { Link } from "react-router-dom";
import type { TranscriptionPayload } from "@resolveai/shared";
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
import { transcribeAudio } from "@/lib/api/stt";

export function SpeechToTextPage() {
  const workspaceQuery = useQuery({
    queryKey: ["settings-workspace"],
    queryFn: fetchSettingsWorkspace,
  });

  const [selectedModel, setSelectedModel] = useState("whisper-large-v3-turbo");
  const [selectedLanguage, setSelectedLanguage] = useState<string>("auto");
  const [isRecording, setIsRecording] = useState(false);
  const [recordingSeconds, setRecordingSeconds] = useState(0);
  const [uploadedFile, setUploadedFile] = useState<File | null>(null);
  const [previewAudioUrl, setPreviewAudioUrl] = useState<string | null>(null);
  const [fileInputKey, setFileInputKey] = useState(0);
  const [result, setResult] = useState<TranscriptionPayload | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<number | null>(null);
  const initializedRef = useRef(false);

  const languages = workspaceQuery.data?.languages ?? [];
  const sttModels = workspaceQuery.data?.stt_models ?? [];

  useEffect(() => {
    if (!workspaceQuery.data || initializedRef.current) return;
    const cfg = workspaceQuery.data.settings;
    setSelectedModel(cfg.stt_model);
    setSelectedLanguage(
      cfg.stt_auto_detect_language ? "auto" : (cfg.stt_default_language ?? "auto"),
    );
    initializedRef.current = true;
  }, [workspaceQuery.data]);

  useEffect(() => {
    return () => {
      if (timerRef.current !== null) window.clearInterval(timerRef.current);
      streamRef.current?.getTracks().forEach((track) => track.stop());
    };
  }, []);

  useEffect(() => {
    return () => {
      if (previewAudioUrl) URL.revokeObjectURL(previewAudioUrl);
    };
  }, [previewAudioUrl]);

  const transcribeMutation = useMutation({
    mutationFn: transcribeAudio,
    onSuccess: (payload) => {
      setErrorMsg(null);
      setResult(payload);
    },
    onError: (err) => {
      setErrorMsg(
        err instanceof ApiClientError || err instanceof Error
          ? err.message
          : "Speech transcription failed.",
      );
    },
  });

  const startRecording = async () => {
    if (isRecording || transcribeMutation.isPending) return;
    setErrorMsg(null);
    if (!navigator.mediaDevices || typeof navigator.mediaDevices.getUserMedia !== "function") {
      setErrorMsg("Microphone capture is unavailable in this browser environment.");
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      chunksRef.current = [];
      const recorder = new MediaRecorder(stream);
      recorderRef.current = recorder;

      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          chunksRef.current.push(event.data);
        }
      };

      recorder.onstop = () => {
        stream.getTracks().forEach((track) => track.stop());
        streamRef.current = null;
        if (timerRef.current !== null) {
          window.clearInterval(timerRef.current);
          timerRef.current = null;
        }
        setIsRecording(false);
        const mimeType = recorder.mimeType || "audio/webm";
        const blob = new Blob(chunksRef.current, { type: mimeType });
        if (blob.size === 0) {
          setErrorMsg("Recorded audio buffer was empty. Please speak and try again.");
          return;
        }
        const ext = mimeType.includes("wav") ? "wav" : mimeType.includes("ogg") ? "ogg" : "webm";
        setPreviewAudioUrl((prev) => {
          if (prev) URL.revokeObjectURL(prev);
          return URL.createObjectURL(blob);
        });
        transcribeMutation.mutate({
          audio: blob,
          filename: `mic-capture.${ext}`,
          language: selectedLanguage === "auto" ? null : selectedLanguage,
          model: selectedModel,
        });
      };

      recorder.start();
      setIsRecording(true);
      setRecordingSeconds(0);
      timerRef.current = window.setInterval(() => {
        setRecordingSeconds((prev) => prev + 1);
      }, 1000);
    } catch (err) {
      setErrorMsg(
        err instanceof Error
          ? `Microphone permission denied or unavailable: ${err.message}`
          : "Unable to access microphone.",
      );
    }
  };

  const stopRecording = () => {
    if (recorderRef.current && recorderRef.current.state !== "inactive") {
      recorderRef.current.stop();
    }
  };

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0] ?? null;
    setUploadedFile(file);
    setErrorMsg(null);
    setPreviewAudioUrl((prev) => {
      if (prev) URL.revokeObjectURL(prev);
      return file ? URL.createObjectURL(file) : null;
    });
  };

  const handleClearAndRetry = () => {
    setUploadedFile(null);
    setResult(null);
    setErrorMsg(null);
    setCopied(false);
    setRecordingSeconds(0);
    setFileInputKey((k) => k + 1);
    setPreviewAudioUrl((prev) => {
      if (prev) URL.revokeObjectURL(prev);
      return null;
    });
  };

  const handleTranscribeFile = () => {
    if (transcribeMutation.isPending) return;
    if (!uploadedFile) {
      setErrorMsg("Select an audio file or record microphone audio first.");
      return;
    }
    if (uploadedFile.size === 0) {
      setErrorMsg("Selected audio file is empty.");
      return;
    }
    setErrorMsg(null);
    transcribeMutation.mutate({
      audio: uploadedFile,
      filename: uploadedFile.name,
      language: selectedLanguage === "auto" ? null : selectedLanguage,
      model: selectedModel,
    });
  };

  const handleCopy = async () => {
    if (!result?.text) return;
    await navigator.clipboard.writeText(result.text);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1800);
  };

  const handleDownloadTxt = () => {
    if (!result?.text) return;
    const blob = new Blob([result.text], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = "resolveai-transcript.txt";
    anchor.click();
    URL.revokeObjectURL(url);
  };

  if (workspaceQuery.isLoading) {
    return <LoadingState title="Loading Speech-to-Text" description="Fetching transcription settings..." />;
  }

  if (workspaceQuery.isError) {
    return (
      <ErrorState
        title="Unable to load Speech-to-Text"
        message={
          workspaceQuery.error instanceof Error
            ? workspaceQuery.error.message
            : "Failed to load Speech-to-Text configuration."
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
          <h1 className="text-2xl font-semibold tracking-tight text-white">Speech-to-Text</h1>
          <p className="mt-1 text-sm text-[#8F97A6]">
            Record microphone speech or upload audio files for turn-based transcription.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant="neutral">External API (Groq Whisper)</Badge>
          <Link
            to="/settings"
            className="rounded-lg border border-[#282D38] bg-[#151820] px-3 py-1.5 text-xs font-medium text-[#D1D7E2] hover:border-[#FF6B2C]/50 hover:text-white"
          >
            STT Settings
          </Link>
        </div>
      </div>

      {errorMsg && <ErrorState title="Transcription Error" message={errorMsg} />}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Audio Capture &amp; Upload</CardTitle>
            <CardDescription>
              Turn-based transcription sent securely to Groq Whisper via the backend.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-5">
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <label
                  htmlFor="stt-model-select"
                  className="block text-xs font-medium tracking-wide text-[#C7CEDB]"
                >
                  Whisper Model
                </label>
                <select
                  id="stt-model-select"
                  value={selectedModel}
                  onChange={(e) => setSelectedModel(e.target.value)}
                  className="h-10 w-full rounded-lg border border-[#252A34] bg-[#0F1115] px-3 text-sm text-[#F5F7FA] focus:border-[#FF6B2C] focus:outline-none"
                >
                  {sttModels.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.label} (External API)
                    </option>
                  ))}
                </select>
              </div>

              <div className="space-y-1.5">
                <label
                  htmlFor="stt-lang-select"
                  className="block text-xs font-medium tracking-wide text-[#C7CEDB]"
                >
                  Language Mode
                </label>
                <select
                  id="stt-lang-select"
                  value={selectedLanguage}
                  onChange={(e) => setSelectedLanguage(e.target.value)}
                  className="h-10 w-full rounded-lg border border-[#252A34] bg-[#0F1115] px-3 text-sm text-[#F5F7FA] focus:border-[#FF6B2C] focus:outline-none"
                >
                  <option value="auto">Auto-detect spoken language</option>
                  {languages.map((lang) => (
                    <option key={lang.code} value={lang.code}>
                      {lang.name} ({lang.native_name})
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="space-y-3 rounded-xl border border-[#252A34] bg-[#0F1218] p-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-[#D1D7E2]">Microphone Recording</span>
                {isRecording && (
                  <Badge variant="danger" dot>
                    Recording {recordingSeconds}s
                  </Badge>
                )}
              </div>
              <div className="flex flex-wrap gap-2.5">
                {!isRecording ? (
                  <Button
                    type="button"
                    disabled={transcribeMutation.isPending}
                    leftIcon={<Mic className="h-4 w-4" />}
                    onClick={() => void startRecording()}
                  >
                    Start Recording
                  </Button>
                ) : (
                  <Button
                    type="button"
                    variant="danger"
                    leftIcon={<Square className="h-4 w-4" />}
                    onClick={stopRecording}
                  >
                    Stop &amp; Transcribe
                  </Button>
                )}
              </div>
            </div>

            <div key={fileInputKey} className="space-y-3 rounded-xl border border-[#252A34] bg-[#0F1218] p-4">
              <label
                htmlFor="stt-file-input"
                className="block text-xs font-medium text-[#D1D7E2]"
              >
                Or Upload Audio File (.wav, .mp3, .webm, .ogg, .m4a, .flac)
              </label>
              <input
                id="stt-file-input"
                type="file"
                accept=".wav,.mp3,.webm,.ogg,.m4a,.flac,.mp4,audio/*"
                onChange={handleFileChange}
                className="block w-full text-xs text-[#9AA2B1] file:mr-3 file:rounded-lg file:border file:border-[#2C3240] file:bg-[#181C25] file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-white hover:file:border-[#FF6B2C]"
              />
              {uploadedFile && (
                <div className="flex items-center justify-between gap-2 text-xs text-[#9AA2B1]">
                  <span className="truncate font-mono">
                    {uploadedFile.name} ({(uploadedFile.size / 1024).toFixed(1)} KB)
                  </span>
                  <Button
                    type="button"
                    size="sm"
                    isLoading={transcribeMutation.isPending}
                    leftIcon={<Upload className="h-3.5 w-3.5" />}
                    onClick={handleTranscribeFile}
                  >
                    Transcribe File
                  </Button>
                </div>
              )}
            </div>

            {previewAudioUrl && (
              <div className="space-y-2 rounded-xl border border-[#252A34] bg-[#0F1218] p-4">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-medium text-[#D1D7E2]">Audio Preview</span>
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    leftIcon={<RotateCcw className="h-3.5 w-3.5" />}
                    onClick={handleClearAndRetry}
                  >
                    Clear &amp; Retry
                  </Button>
                </div>
                <audio
                  controls
                  aria-label="Captured audio preview"
                  src={previewAudioUrl}
                  className="w-full"
                />
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div className="flex items-center justify-between gap-2">
              <CardTitle>Transcript Output</CardTitle>
              {result && (
                <div className="flex items-center gap-2">
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    leftIcon={
                      copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />
                    }
                    onClick={() => void handleCopy()}
                  >
                    {copied ? "Copied" : "Copy"}
                  </Button>
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    leftIcon={<Download className="h-3.5 w-3.5" />}
                    onClick={handleDownloadTxt}
                  >
                    Download TXT
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    leftIcon={<RotateCcw className="h-3.5 w-3.5" />}
                    onClick={handleClearAndRetry}
                  >
                    Clear
                  </Button>
                </div>
              )}
            </div>
            <CardDescription>
              Recognized speech text, detected language, and timing metadata.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {transcribeMutation.isPending ? (
              <LoadingState title="Transcribing Audio" description="Running Groq Whisper transcription..." />
            ) : result ? (
              <>
                <div className="flex flex-wrap gap-2">
                  <Badge variant="accent">Model: {result.model}</Badge>
                  <Badge variant="success">
                    Language: {result.detected_language ?? "unknown"}
                  </Badge>
                  {result.duration_seconds !== null && (
                    <Badge variant="neutral">{result.duration_seconds.toFixed(2)}s</Badge>
                  )}
                  {result.confidence !== null && (
                    <Badge variant="neutral">
                      Confidence: {Math.round(result.confidence * 100)}%
                    </Badge>
                  )}
                </div>
                <textarea
                  readOnly
                  aria-label="Transcription output text"
                  rows={9}
                  value={result.text || "(No speech detected in audio.)"}
                  className="w-full rounded-xl border border-[#252A34] bg-[#0F1115] p-3.5 text-sm leading-relaxed text-[#F5F7FA]"
                />
              </>
            ) : (
              <EmptyState
                title="No transcript yet"
                description="Record from your microphone or upload an audio clip to see the transcribed output here."
              />
            )}
          </CardContent>
        </Card>
      </div>
    </motion.div>
  );
}
