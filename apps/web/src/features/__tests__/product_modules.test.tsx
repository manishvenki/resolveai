import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MotionConfig } from "framer-motion";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { SettingsWorkspacePayload } from "@resolveai/shared";
import { AppRoutes } from "@/App";
import { AuthProvider } from "@/features/auth/AuthContext";
import { setApiAccessToken } from "@/lib/api/client";

const TEST_USER = {
  id: "user-1",
  full_name: "Maya Patel",
  email: "maya@resolveai.test",
  role: "SUPPORT_AGENT",
  permissions: [
    "profile:read",
    "profile:write",
    "tts:use",
    "stt:use",
    "translate:use",
    "qa:use",
    "settings:read",
    "settings:write",
    "models:read",
    "models:manage",
  ],
  is_email_verified: true,
  is_active: true,
  status: "active",
  status_reason: null,
  suspended_at: null,
  has_google_linked: false,
  created_at: "2026-12-10T00:00:00Z",
  updated_at: "2026-12-10T00:00:00Z",
  last_login_at: "2026-12-10T00:00:00Z",
};

const WORKSPACE_FIXTURE: SettingsWorkspacePayload = {
  settings: {
    default_tts_language: "en",
    default_tts_model_id: "builtin:en_US-lessac-medium",
    speaking_rate: 1.15,
    volume: 1.0,
    sentence_silence: 0.1,
    normalize_audio: true,
    auto_play_audio: false,
    audio_output_format: "wav",
    stt_provider: "groq_whisper",
    stt_model: "whisper-large-v3-turbo",
    stt_default_language: "en",
    stt_auto_detect_language: true,
    translation_provider: "gemini",
    translation_model: "gemini-3.5-flash-lite",
    translation_temperature: 0.2,
    translation_source_language: "en",
    translation_target_language: "hi",
    translation_auto_translate: false,
    translation_auto_speak: false,
    translation_auto_detect_source: true,
    translation_transliteration_enabled: true,
    translation_transliteration_system: "standard",
    qa_provider: "gemini",
    qa_model: "gemini-2.5-flash",
    qa_temperature: 0.3,
    qa_max_tokens: 1024,
    updated_at: "2026-12-11T00:00:00Z",
  },
  capabilities: {
    engine: "piper_onnx",
    supports_speaking_rate: true,
    speaking_rate_min: 0.5,
    speaking_rate_max: 2.0,
    supports_pitch: false,
    pitch_note: "Pitch shifting is not supported natively by Piper ONNX synthesis.",
    supports_volume: true,
    volume_min: 0.1,
    volume_max: 2.0,
    supports_tone_style: false,
    tone_note: "Expressive tones unsupported by standard Piper models.",
    supports_sentence_silence: true,
    sentence_silence_min: 0.0,
    sentence_silence_max: 1.5,
    supports_normalize_audio: true,
  },
  languages: [
    {
      code: "en",
      name: "English",
      native_name: "English",
      bcp47_tag: "en-US",
      stt_supported: true,
      llm_supported: true,
      tts_supported: true,
      tts_voice_id: "en_US-lessac-medium",
      notes: null,
    },
    {
      code: "hi",
      name: "Hindi",
      native_name: "हिन्दी",
      bcp47_tag: "hi-IN",
      stt_supported: true,
      llm_supported: true,
      tts_supported: true,
      tts_voice_id: "hi_IN-rohan-medium",
      notes: null,
    },
  ],
  translation_languages: [
    { code: "en", name: "English", native_name: "English", tts_supported: true },
    { code: "hi", name: "Hindi", native_name: "हिन्दी", tts_supported: true },
    { code: "fr", name: "French", native_name: "Français", tts_supported: false },
  ],
  tts_models: [
    {
      id: "builtin:en_US-lessac-medium",
      model_identifier: "en_US-lessac-medium",
      name: "English (en_US-lessac-medium)",
      voice_name: "en_US-lessac-medium",
      language_code: "en",
      language_name: "English",
      engine: "piper_onnx",
      source: "built_in",
      status: "ready",
      description: "Built-in neural Piper voice.",
      sample_rate_hz: 22050,
      num_speakers: 1,
      onnx_size_bytes: 63200000,
      is_active: true,
      validation_error: null,
      created_at: null,
    },
    {
      id: "custom:abc-123",
      model_identifier: "support_custom_voice",
      name: "Support Custom Voice",
      voice_name: "custom-lessac",
      language_code: "en",
      language_name: "English",
      engine: "piper_onnx",
      source: "custom",
      status: "ready",
      description: "Uploaded voice model",
      sample_rate_hz: 22050,
      num_speakers: 1,
      onnx_size_bytes: 1024000,
      is_active: false,
      validation_error: null,
      created_at: "2026-12-11T00:00:00Z",
    },
  ],
  stt_models: [
    {
      id: "whisper-large-v3-turbo",
      label: "Whisper Large v3 Turbo",
      provider_id: "groq_whisper",
      execution_mode: "external_api",
      notes: "External API",
    },
    {
      id: "whisper-large-v3",
      label: "Whisper Large v3",
      provider_id: "groq_whisper",
      execution_mode: "external_api",
      notes: "External API",
    },
  ],
  llm_models: [
    {
      id: "gemini-3.5-flash-lite",
      label: "Gemini 3.5 Flash Lite",
      provider_id: "gemini",
      execution_mode: "external_api",
      notes: "External API",
    },
    {
      id: "gemini-2.5-flash",
      label: "Gemini 2.5 Flash",
      provider_id: "gemini",
      execution_mode: "external_api",
      notes: "External API",
    },
  ],
  provider_readiness: {
    gemini: {
      provider_id: "gemini",
      category: "llm",
      status: "configured",
      detail: "Configured.",
      verified: false,
    },
    groq_whisper: {
      provider_id: "groq_whisper",
      category: "stt",
      status: "configured",
      detail: "Configured.",
      verified: false,
    },
    piper_tts: {
      provider_id: "piper_tts",
      category: "tts",
      status: "healthy",
      detail: "Ready.",
      verified: true,
    },
  },
};

function apiOk(data: unknown) {
  return new Response(
    JSON.stringify({
      success: true,
      data,
      error: null,
      meta: { request_id: "req-1", timestamp: "2026-12-11T00:00:00Z", version: "0.1.0" },
    }),
    { status: 200, headers: { "Content-Type": "application/json" } },
  );
}

function renderAt(route: string) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <MotionConfig reducedMotion="user">
      <QueryClientProvider client={queryClient}>
        <AuthProvider>
          <MemoryRouter initialEntries={[route]}>
            <AppRoutes />
          </MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>
    </MotionConfig>,
  );
}

describe("ResolveAI Five-Module Product & Settings Flows", () => {
  beforeEach(() => {
    setApiAccessToken(null);
    Object.defineProperty(URL, "createObjectURL", {
      configurable: true,
      writable: true,
      value: vi.fn(() => "blob:http://localhost:5173/audio-1"),
    });
    Object.defineProperty(URL, "revokeObjectURL", {
      configurable: true,
      writable: true,
      value: vi.fn(),
    });
    vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue(undefined);
    vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => {});
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  function installDefaultFetchMock(
    overrides?: (url: string, init?: RequestInit) => Response | null | Promise<Response | null>,
  ) {
    return vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (overrides) {
        const custom = await overrides(url, init);
        if (custom) return custom;
      }
      if (url.endsWith("/auth/refresh")) {
        return apiOk({
          access_token: "test-jwt",
          token_type: "Bearer",
          expires_in_seconds: 900,
          user: TEST_USER,
        });
      }
      if (url.endsWith("/health")) {
        return apiOk({
          service: "ResolveAI API",
          environment: "test",
          version: "0.1.0",
          status: "healthy",
          uptime_seconds: 1,
          dependencies: { database: { status: "healthy" }, ai_providers: {} },
        });
      }
      if (url.endsWith("/settings") && (!init?.method || init.method === "GET")) {
        return apiOk(WORKSPACE_FIXTURE);
      }
      return apiOk({});
    });
  }

  it("exposes strictly the 5 product modules in primary navigation and synthesizes TTS", async () => {
    const fetchMock = installDefaultFetchMock((url, init) => {
      if (url.endsWith("/tts/synthesize") && init?.method === "POST") {
        return new Response("RIFFtestwav", {
          status: 200,
          headers: { "Content-Type": "audio/wav" },
        });
      }
      return null;
    });

    const user = userEvent.setup({ delay: null, applyAccept: false });
    renderAt("/tts");

    expect(await screen.findByLabelText("Input Text")).toBeInTheDocument();

    const nav = screen.getByRole("navigation", { name: "Primary navigation" });
    const links = nav.querySelectorAll("a");
    expect(links).toHaveLength(5);
    expect(Array.from(links).map((a) => a.textContent)).toEqual([
      "Text-to-Speech",
      "Speech-to-Text",
      "Language Translation",
      "English Q&A",
      "Settings",
    ]);

    await user.type(screen.getByLabelText("Input Text"), "Hello ResolveAI!");
    await user.click(screen.getByRole("button", { name: /Generate Speech/i }));

    expect(await screen.findByText(/Generated Audio Playback/i)).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/tts/synthesize"),
      expect.objectContaining({
        method: "POST",
        body: expect.stringContaining('"speaking_rate":1.15'),
      }),
    );
  });

  it("handles Speech-to-Text audio upload transcription cleanly", async () => {
    installDefaultFetchMock((url, init) => {
      if (url.endsWith("/stt/transcribe") && init?.method === "POST") {
        return apiOk({
          provider_id: "groq_whisper",
          model: "whisper-large-v3-turbo",
          text: "Hello from uploaded clip.",
          detected_language: "en",
          duration_seconds: 1.2,
          confidence: 0.96,
          mode: "external_api_turn_based",
        });
      }
      return null;
    });

    const user = userEvent.setup({ delay: null, applyAccept: false });
    renderAt("/stt");

    expect(await screen.findByRole("heading", { name: /^Speech-to-Text$/i })).toBeInTheDocument();
    expect(screen.getByText(/External API \(Groq Whisper\)/i)).toBeInTheDocument();

    const file = new File(["wavbytes"], "sample.wav", { type: "audio/wav" });
    const fileInput = screen.getByLabelText(/Or Upload Audio File/i);
    await user.upload(fileInput, file);
    await user.click(screen.getByRole("button", { name: /Transcribe File/i }));

    expect(await screen.findByDisplayValue("Hello from uploaded clip.")).toBeInTheDocument();
  });

  it("translates text and supports multi-turn English Q&A", async () => {
    installDefaultFetchMock((url, init) => {
      if (url.endsWith("/translate") && init?.method === "POST") {
        return apiOk({
          provider_id: "gemini",
          model: "gemini-3.5-flash-lite",
          source_language: "en",
          target_language: "hi",
          original_text: "Good morning",
          translated_text: "सुप्रभात",
          transliteration: "Suprabhat",
          transliteration_system: "standard",
          transliteration_available: true,
          transliteration_note: null,
        });
      }
      if (url.endsWith("/qa/ask") && init?.method === "POST") {
        return apiOk({
          provider_id: "gemini",
          model: "gemini-2.5-flash",
          question: "How does Piper work?",
          answer: "Piper runs ONNX voice synthesis locally.",
          finish_reason: "STOP",
        });
      }
      return null;
    });

    const user = userEvent.setup({ delay: null, applyAccept: false });
    const view1 = renderAt("/translate");
    const trInput = await screen.findByLabelText("Source Text");
    await user.type(trInput, "Good morning");
    await user.click(screen.getByRole("button", { name: /^Translate$/i }));
    expect(await screen.findByDisplayValue("सुप्रभात")).toBeInTheDocument();
    expect(screen.getByLabelText("Romanized transliteration output")).toHaveTextContent(
      "Suprabhat",
    );
    view1.unmount();

    renderAt("/qa");
    const qaInput = await screen.findByLabelText("Your English question");
    await user.type(qaInput, "How does Piper work?");
    await user.click(screen.getByRole("button", { name: /Ask Question/i }));
    expect(await screen.findByText("Piper runs ONNX voice synthesis locally.")).toBeInTheDocument();
  });

  it("saves Settings and renders honest Piper capability limits", async () => {
    const fetchMock = installDefaultFetchMock((url, init) => {
      if (url.endsWith("/settings") && init?.method === "PUT") {
        return apiOk({ ...WORKSPACE_FIXTURE.settings, speaking_rate: 1.5 });
      }
      return null;
    });

    const user = userEvent.setup({ delay: null });
    renderAt("/settings");

    // Honest unsupported capability disclosure
    expect(await screen.findByLabelText("Pitch Shift unsupported by Piper ONNX")).toBeDisabled();
    expect(screen.getByLabelText("Voice tone unsupported by Piper ONNX")).toBeDisabled();

    // Save updated settings
    await user.click(screen.getByRole("button", { name: /Save Settings/i }));
    expect(await screen.findByText(/Settings saved and synchronized/i)).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/settings"),
      expect.objectContaining({ method: "PUT" }),
    );
  }, 15000);

  it("uploads, activates, and deletes a custom Piper ONNX voice model", async () => {
    const fetchMock = installDefaultFetchMock((url, init) => {
      if (url.endsWith("/models/tts/custom") && init?.method === "POST") {
        return apiOk({
          ...WORKSPACE_FIXTURE.tts_models[1],
          id: "custom:new-1",
          name: "New Custom Voice",
          model_identifier: "new_custom_voice",
        });
      }
      if (url.includes("/activate") && init?.method === "POST") {
        return apiOk({ ...WORKSPACE_FIXTURE.tts_models[1], is_active: true });
      }
      if (url.includes("/models/tts/custom") && init?.method === "DELETE") {
        return apiOk({ message: "Removed custom voice model 'Support Custom Voice'." });
      }
      return null;
    });

    const user = userEvent.setup({ delay: null, applyAccept: false });
    renderAt("/settings");

    await screen.findByLabelText(/Model Identifier/i);
    await user.type(screen.getByLabelText(/Model Identifier/i), "new_custom_voice");
    await user.type(screen.getByLabelText("Display Name"), "New Custom Voice");
    await user.type(screen.getByLabelText("Voice Name"), "custom-v1");
    await user.upload(
      screen.getByLabelText(/ONNX Model File/i),
      new File(["onnx"], "voice.onnx", { type: "application/octet-stream" }),
    );
    await user.upload(
      screen.getByLabelText(/Piper Config File/i),
      new File(['{"audio":{"sample_rate":22050}}'], "voice.onnx.json", {
        type: "application/json",
      }),
    );
    await user.click(screen.getByRole("button", { name: /Upload & Validate Model/i }));

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("/models/tts/custom"),
        expect.objectContaining({ method: "POST" }),
      );
    });
    expect(
      await screen.findByText(/Custom Piper voice 'New Custom Voice' verified/i),
    ).toBeInTheDocument();

    // Activate existing custom model
    await user.click(screen.getAllByRole("button", { name: /^Activate$/i })[0]);
    expect(await screen.findByText(/Activated Piper voice model/i)).toBeInTheDocument();

    // Delete custom voice model with confirmation dialog
    await user.click(screen.getByRole("button", { name: /^Remove$/i }));
    expect(await screen.findByText(/Remove Custom Voice Model\?/i)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Remove Model/i }));
    expect(await screen.findByText(/Removed custom voice model/i)).toBeInTheDocument();
  }, 15000);

  it("debounces auto-translate, ignores stale responses, and respects manual mode", async () => {
    let translateCalls = 0;
    let releaseFirst!: () => void;
    const firstGate = new Promise<void>((resolve) => {
      releaseFirst = resolve;
    });

    const fetchMock = installDefaultFetchMock(async (url, init) => {
      if (url.endsWith("/settings") && init?.method === "PUT") {
        const parsed = JSON.parse(String(init.body));
        return apiOk({ ...WORKSPACE_FIXTURE.settings, ...parsed });
      }
      if (url.endsWith("/translate") && init?.method === "POST") {
        translateCalls += 1;
        const body = JSON.parse(String(init.body));
        if (body.text === "First slow text") {
          await firstGate;
          return apiOk({
            provider_id: "gemini",
            model: "gemini-3.5-flash-lite",
            source_language: "en",
            target_language: "hi",
            original_text: "First slow text",
            translated_text: "पहला धीमा पाठ",
            transliteration: "Pehla dheema paath",
            transliteration_system: "standard",
            transliteration_available: true,
            transliteration_note: null,
          });
        }
        return apiOk({
          provider_id: "gemini",
          model: "gemini-3.5-flash-lite",
          source_language: "en",
          target_language: "hi",
          original_text: body.text,
          translated_text: `अनुवाद: ${body.text}`,
          transliteration: `Anuvaad: ${body.text}`,
          transliteration_system: "standard",
          transliteration_available: true,
          transliteration_note: null,
        });
      }
      return null;
    });

    const user = userEvent.setup({ delay: null });
    renderAt("/translate");
    const trInput = await screen.findByLabelText("Source Text");

    // Stale response guard in manual mode
    await user.type(trInput, "First slow text");
    await user.click(screen.getByRole("button", { name: /^Translate$/i }));

    await user.clear(trInput);
    await user.type(trInput, "Newer fast text");
    await user.click(screen.getByRole("button", { name: /^Translat/i }));
    expect(await screen.findByDisplayValue("अनुवाद: Newer fast text")).toBeInTheDocument();

    // Release slow stale request and verify newer translation stays intact
    releaseFirst();
    await new Promise((r) => setTimeout(r, 40));
    expect(screen.getByLabelText("Translated text output")).toHaveValue("अनुवाद: Newer fast text");

    // Enable Auto Translate -> persists setting & debounces fast typing (~700ms)
    const callsBeforeAuto = translateCalls;
    await user.click(screen.getByLabelText("Auto Translate"));
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/settings"),
      expect.objectContaining({
        method: "PUT",
        body: expect.stringContaining('"translation_auto_translate":true'),
      }),
    );

    await user.clear(trInput);
    await user.type(trInput, "Live voice message");
    // Immediately after typing, debounce should prevent firing yet
    expect(translateCalls).toBe(callsBeforeAuto);

    await waitFor(
      () => {
        expect(screen.getByLabelText("Translated text output")).toHaveValue(
          "अनुवाद: Live voice message",
        );
      },
      { timeout: 2500 },
    );
    expect(translateCalls).toBe(callsBeforeAuto + 1);
  });

  it("captures microphone voice input into Source Text and plays/caches native audio", async () => {
    const trackStop = vi.fn();
    const getUserMediaMock = vi.fn().mockResolvedValue({
      getTracks: () => [{ stop: trackStop }],
    });
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true,
      value: { getUserMedia: getUserMediaMock },
    });

    class FakeMediaRecorder {
      static isTypeSupported = vi.fn(() => true);
      state: "inactive" | "recording" = "inactive";
      mimeType = "audio/webm";
      ondataavailable: ((e: { data: Blob }) => void) | null = null;
      onstop: (() => void) | null = null;
      start() {
        this.state = "recording";
      }
      stop() {
        this.state = "inactive";
        this.ondataavailable?.({ data: new Blob(["audio"], { type: "audio/webm" }) });
        this.onstop?.();
      }
    }
    vi.stubGlobal("MediaRecorder", FakeMediaRecorder);

    let ttsCalls = 0;
    const fetchMock = installDefaultFetchMock((url, init) => {
      if (url.endsWith("/stt/transcribe") && init?.method === "POST") {
        return apiOk({
          provider_id: "groq_whisper",
          model: "whisper-large-v3-turbo",
          text: "How are you doing today?",
          detected_language: "en",
          duration_seconds: 1.4,
          confidence: 0.95,
          mode: "external_api_turn_based",
        });
      }
      if (url.endsWith("/translate") && init?.method === "POST") {
        return apiOk({
          provider_id: "gemini",
          model: "gemini-3.5-flash-lite",
          source_language: "en",
          target_language: "hi",
          original_text: "How are you doing today?",
          translated_text: "आज आप कैसे हैं?",
          transliteration: "Aaj aap kaise hain?",
          transliteration_system: "standard",
          transliteration_available: true,
          transliteration_note: null,
        });
      }
      if (url.endsWith("/tts/synthesize") && init?.method === "POST") {
        ttsCalls += 1;
        return new Response("RIFFmockwav", {
          status: 200,
          headers: { "Content-Type": "audio/wav" },
        });
      }
      if (url.endsWith("/settings") && init?.method === "PUT") {
        const parsed = JSON.parse(String(init.body));
        return apiOk({ ...WORKSPACE_FIXTURE.settings, ...parsed });
      }
      return null;
    });

    const user = userEvent.setup({ delay: null });
    renderAt("/translate");

    await user.click(await screen.findByRole("button", { name: "Start voice input" }));
    await user.click(await screen.findByRole("button", { name: "Stop voice input" }));

    expect(await screen.findByDisplayValue("How are you doing today?")).toBeInTheDocument();
    expect(trackStop).toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: /^Translate$/i }));
    expect(await screen.findByDisplayValue("आज आप कैसे हैं?")).toBeInTheDocument();

    // Speak translation fetches Piper WAV for the native script & caches it
    await user.click(screen.getByRole("button", { name: "Speak translation" }));
    await waitFor(() => expect(ttsCalls).toBe(1));
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/tts/synthesize"),
      expect.objectContaining({
        method: "POST",
        body: expect.stringContaining('"language_code":"hi"'),
      }),
    );

    // Pause + replay uses cached audio without calling /tts/synthesize again
    await user.click(await screen.findByRole("button", { name: "Pause translation audio" }));
    await user.click(await screen.findByRole("button", { name: "Speak translation" }));
    expect(ttsCalls).toBe(1);

    // Explicit Regenerate Audio bypasses cache
    await user.click(screen.getByRole("button", { name: /Regenerate Audio/i }));
    await waitFor(() => expect(ttsCalls).toBe(2));

    // Microphone permission denial surfaces explicit guidance without crashing
    getUserMediaMock.mockRejectedValueOnce(new DOMException("Denied", "NotAllowedError"));
    await user.click(screen.getByRole("button", { name: "Start voice input" }));
    expect(
      await screen.findByText(/Microphone permission denied or unavailable/i),
    ).toBeInTheDocument();
  });
});
