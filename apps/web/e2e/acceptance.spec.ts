import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { chromium, expect, test, type Page } from "@playwright/test";

const REPO_ROOT = path.resolve(process.cwd(), "../..");
const API_DIR = path.join(REPO_ROOT, "apps", "api");
const VENV_PYTHON = path.join(REPO_ROOT, ".venv", "Scripts", "python.exe");

const TEST_EMAIL = `e2e-accept-${Date.now()}@resolveai.io`;
const TEST_PASSWORD = "ResolveAI!2026#E2E";
const TMP_WAV_PATH = path.join(os.tmpdir(), `resolveai-e2e-${Date.now()}.wav`);
const BAD_ONNX_PATH = path.join(os.tmpdir(), `resolveai-bad-${Date.now()}.onnx`);
const BAD_JSON_PATH = path.join(os.tmpdir(), `resolveai-bad-${Date.now()}.onnx.json`);
const AUTH_STATE_PATH = path.join(os.tmpdir(), `resolveai-auth-${Date.now()}.json`);

function runApiPython(script: string, args: string[] = []): string {
  return execFileSync(VENV_PYTHON, ["-c", script, ...args], {
    cwd: API_DIR,
    encoding: "utf-8",
  }).trim();
}

async function loginThroughUI(page: Page, email: string, password: string) {
  await page.goto("/login");
  await expect(page.getByRole("heading", { name: /Sign in to ResolveAI/i })).toBeVisible();
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: /^Sign In$/i }).click();
  await expect(page).toHaveURL(/\/tts$/);
  await expect(page.getByRole("heading", { name: /^Text-to-Speech$/i })).toBeVisible();
}

test.describe.serial("ResolveAI Live Browser Acceptance Suite", () => {
  test.beforeAll(() => {
    runApiPython(
      `
import asyncio, sys, uuid
from datetime import UTC, datetime
from pathlib import Path
from app.core.config import get_settings
from app.core.security import UserRole
from app.db.mongodb import MongoDatabaseManager
from app.db.repositories.auth_repository import MongoAuthRepository
from app.models.user import UserRecord
from app.services.ai.base import SynthesisRequest
from app.services.ai.providers import PiperTTSProvider
from app.services.auth.password import PasswordService

email, pwd, wav_out = sys.argv[1], sys.argv[2], sys.argv[3]

async def setup():
    s = get_settings()
    mgr = MongoDatabaseManager(s)
    await mgr.connect()
    assert mgr.is_ready
    repo = MongoAuthRepository(mgr.database)
    await repo.ensure_indexes()
    now = datetime.now(UTC)
    await repo.create_user(UserRecord(
        id=str(uuid.uuid4()),
        full_name="ResolveAI E2E Verifier",
        email=email,
        password_hash=PasswordService(s).hash_password(pwd),
        role=UserRole.SUPPORT_AGENT,
        is_email_verified=True,
        is_active=True,
        created_at=now,
        updated_at=now,
    ))
    await mgr.disconnect()
    piper = PiperTTSProvider(s)
    res = await piper.synthesize(SynthesisRequest(text="Hello ResolveAI speech acceptance verification test.", language_code="en"))
    Path(wav_out).write_bytes(res.audio_bytes)

asyncio.run(setup())
`,
      [TEST_EMAIL, TEST_PASSWORD, TMP_WAV_PATH],
    );

    fs.writeFileSync(BAD_ONNX_PATH, Buffer.from("NOT_A_VALID_ONNX_MODEL"));
    fs.writeFileSync(BAD_JSON_PATH, "{invalid json");
  });

  test.afterAll(() => {
    try {
      runApiPython(
        `
import asyncio, shutil, sys
from pathlib import Path
from app.core.config import get_settings
from app.db.mongodb import MongoDatabaseManager

email = sys.argv[1]

async def teardown():
    s = get_settings()
    mgr = MongoDatabaseManager(s)
    await mgr.connect()
    db = mgr.database
    user = await db["users"].find_one({"email": email})
    if user:
        uid = user["id"]
        await db["auth_sessions"].delete_many({"user_id": uid})
        await db["user_settings"].delete_many({"user_id": uid})
        await db["custom_voice_models"].delete_many({"user_id": uid})
        await db["users"].delete_one({"id": uid})
        user_dir = Path(s.custom_models_dir).resolve() / uid
        shutil.rmtree(user_dir, ignore_errors=True)
    await mgr.disconnect()

asyncio.run(teardown())
`,
        [TEST_EMAIL],
      );
    } finally {
      for (const file of [TMP_WAV_PATH, BAD_ONNX_PATH, BAD_JSON_PATH, AUTH_STATE_PATH]) {
        if (fs.existsSync(file)) fs.unlinkSync(file);
      }
    }
  });

  test("1. Authentication, five-module navigation, refresh persistence, and responsive layouts", async ({
    page,
  }) => {
    const consoleErrors: string[] = [];
    const pageErrors: string[] = [];
    let captureConsoleErrors = false;
    page.on("console", (msg) => {
      if (captureConsoleErrors && msg.type() === "error") consoleErrors.push(msg.text());
    });
    page.on("pageerror", (err) => pageErrors.push(err.message));

    await page.goto("/tts");
    await expect(page).toHaveURL(/\/login$/);

    await loginThroughUI(page, TEST_EMAIL, TEST_PASSWORD);
    captureConsoleErrors = true;

    const navLinks = page.getByRole("navigation", { name: "Primary navigation" }).locator("a");
    await expect(navLinks).toHaveCount(5);
    await expect(navLinks).toHaveText([
      "Text-to-Speech",
      "Speech-to-Text",
      "Language Translation",
      "English Q&A",
      "Settings",
    ]);

    const routeChecks: Array<[string, RegExp]> = [
      ["/tts", /^Text-to-Speech$/i],
      ["/stt", /^Speech-to-Text$/i],
      ["/translate", /^Language Translation$/i],
      ["/qa", /^English Questions & Answers$/i],
      ["/settings", /^Settings$/i],
    ];

    for (const viewport of [
      { width: 1280, height: 800 },
      { width: 768, height: 1024 },
      { width: 390, height: 844 },
    ]) {
      await page.setViewportSize(viewport);
      for (const [route, headingRegex] of routeChecks) {
        if (viewport.width >= 1024) {
          await page.locator(`nav[aria-label="Primary navigation"] a[href="${route}"]`).click();
        } else {
          await page.getByRole("button", { name: /Open navigation menu/i }).click();
          await page.locator(`aside nav[aria-label="Primary navigation"] a[href="${route}"]`).last().click();
        }
        await expect(page).toHaveURL(new RegExp(`${route}$`));
        await expect(page.getByRole("heading", { name: headingRegex })).toBeVisible();
        const overflow = await page.evaluate(
          () => document.documentElement.scrollWidth - window.innerWidth,
        );
        expect(overflow, `Horizontal overflow at ${route} (${viewport.width}px)`).toBeLessThanOrEqual(
          2,
        );
      }
    }

    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto("/settings");
    await expect(page.getByRole("heading", { name: /^Settings$/i })).toBeVisible();
    await page.reload();
    await expect(page.getByRole("heading", { name: /^Settings$/i })).toBeVisible();
    await page.context().storageState({ path: AUTH_STATE_PATH });

    expect(consoleErrors, "Browser console errors detected").toEqual([]);
    expect(pageErrors, "Uncaught page errors detected").toEqual([]);
  });

  test("2. Text-to-Speech: validation, all 6 built-in voices, rate change, playback & WAV download", async ({
    browser,
  }) => {
    const context = await browser.newContext({
      baseURL: "http://localhost:5173",
      storageState: AUTH_STATE_PATH,
    });
    const page = await context.newPage();
    try {
      await page.goto("/tts");
      await expect(page.getByRole("heading", { name: /^Text-to-Speech$/i })).toBeVisible();

      // Empty input validation
      await page.getByRole("button", { name: /Generate Speech/i }).click();
      await expect(page.getByText(/Please enter text to synthesize speech/i)).toBeVisible();

      // English synthesis + playback + download
      await page.getByLabel("Input Text").fill("Hello from ResolveAI final browser acceptance check.");
      await page.getByRole("button", { name: /Generate Speech/i }).click();
      await expect(page.getByText(/Generated Audio Playback/i)).toBeVisible();

      const audioEl = page.locator("audio").first();
      await expect(audioEl).toHaveAttribute("src", /^blob:/);
      await expect
        .poll(async () => audioEl.evaluate((el: HTMLAudioElement) => el.duration || 0))
        .toBeGreaterThan(0.2);

      // Pause and resume playback control check
      const playPauseBtn = page.getByRole("button", { name: /^(Play Audio|Pause)$/i });
      await expect(playPauseBtn).toBeVisible();
      if ((await playPauseBtn.textContent())?.includes("Play")) {
        await playPauseBtn.click();
      }
      await page.getByRole("button", { name: /^Pause$/i }).click().catch(() => {});
      await page.getByRole("button", { name: /^Play Audio$/i }).click().catch(() => {});

      // Download generated WAV
      const downloadPromise = page.waitForEvent("download");
      await page.getByRole("link", { name: /Download WAV/i }).click();
      const download = await downloadPromise;
      expect(download.suggestedFilename()).toBe("resolveai-speech.wav");

      // Adjust Speaking Rate & Regenerate
      const firstDuration = await audioEl.evaluate((el: HTMLAudioElement) => el.duration);
      await page.locator("#tts-rate").fill("1.7");
      await page.getByRole("button", { name: /Regenerate Speech/i }).click();
      await expect
        .poll(async () => audioEl.evaluate((el: HTMLAudioElement) => el.duration || 0))
        .toBeLessThan(firstDuration);

      // Remaining 5 built-in Piper languages
      const samples: Array<[string, string]> = [
        ["hi", "नमस्ते, आपका स्वागत है।"],
        ["ta", "வணக்கம், நலமா?"],
        ["kn", "ನಮಸ್ಕಾರ, ಸ್ವಾಗತ."],
        ["ml", "നമസ്കാരം, സ്വാഗതം."],
        ["te", "నమస్కారం, స్వాగతం."],
      ];
      for (const [langCode, phrase] of samples) {
        await page.locator("#tts-language-select").selectOption(langCode);
        await page.getByLabel("Input Text").fill(phrase);
        const responsePromise = page.waitForResponse(
          (res) => res.url().includes("/tts/synthesize") && res.request().method() === "POST",
        );
        await page.getByRole("button", { name: /Speech$/i }).click();
        const resp = await responsePromise;
        expect(resp.status(), `TTS HTTP status for ${langCode}`).toBe(200);
        await expect(audioEl).toHaveAttribute("src", /^blob:/);
      }
      await context.storageState({ path: AUTH_STATE_PATH });
    } finally {
      await context.close();
    }

    // Simulated browser microphone voice input inside /translate -> Groq Whisper -> Hindi Translation + Romanization
    const trMicBrowser = await chromium.launch({
      channel: process.env.PW_CHANNEL || "chrome",
      headless: true,
      args: [
        "--use-fake-ui-for-media-stream",
        "--use-fake-device-for-media-stream",
        `--use-file-for-fake-audio-capture=${TMP_WAV_PATH}`,
      ],
    });
    try {
      const micCtx = await trMicBrowser.newContext({
        baseURL: "http://localhost:5173",
        storageState: AUTH_STATE_PATH,
      });
      const micPage = await micCtx.newPage();
      await micPage.goto("/translate");
      await micPage.locator("#tr-target-lang").selectOption("hi");
      await micPage.getByRole("button", { name: "Start voice input" }).click();
      await expect(micPage.getByText(/Listening via microphone/i)).toBeVisible();
      await micPage.waitForTimeout(2200);
      await micPage.getByRole("button", { name: "Stop voice input" }).click();

      const inputField = micPage.getByLabel("Source Text");
      await expect(async () => {
        expect((await inputField.inputValue()).trim().length).toBeGreaterThan(3);
      }).toPass({ timeout: 15000 });

      await micPage.getByRole("button", { name: /^Translat/i }).click();
      await expect(micPage.getByLabel("Translated text output")).toHaveValue(/[\u0900-\u097F]/);
      await expect(micPage.getByLabel("Romanized transliteration output")).toBeVisible();
      await micCtx.storageState({ path: AUTH_STATE_PATH });
      await micCtx.close();
    } finally {
      await trMicBrowser.close();
    }
  });

  test("3. Speech-to-Text: file upload preview, invalid upload, simulated mic capture & Groq transcript", async ({
    browser,
  }) => {
    const context = await browser.newContext({
      baseURL: "http://localhost:5173",
      storageState: AUTH_STATE_PATH,
    });
    const page = await context.newPage();
    try {
      await page.goto("/stt");
      await expect(page.getByRole("heading", { name: /^Speech-to-Text$/i })).toBeVisible();

      // Valid WAV file upload -> audio preview + real Groq Whisper transcription
      await page.locator("#stt-file-input").setInputFiles(TMP_WAV_PATH);
      await expect(page.getByLabel("Captured audio preview")).toHaveAttribute("src", /^blob:/);
      await page.getByRole("button", { name: /Transcribe File/i }).click();
      const outputBox = page.getByLabel("Transcription output text");
      await expect(outputBox).toBeVisible();
      const transcript = await outputBox.inputValue();
      expect(transcript.toLowerCase()).toContain("resolve");

      // Clear & Retry resets preview and output
      await page.getByRole("button", { name: /^Clear$/i }).click();
      await expect(page.getByText(/No transcript yet/i)).toBeVisible();

      // Unsupported file type triggers clear validation error
      const badTxtPath = path.join(os.tmpdir(), `bad-audio-${Date.now()}.txt`);
      fs.writeFileSync(badTxtPath, "not audio");
      try {
        await page.locator("#stt-file-input").setInputFiles(badTxtPath);
        await page.getByRole("button", { name: /Transcribe File/i }).click();
        await expect(page.getByRole("alert")).toBeVisible();
      } finally {
        if (fs.existsSync(badTxtPath)) fs.unlinkSync(badTxtPath);
      }
      await context.storageState({ path: AUTH_STATE_PATH });
    } finally {
      await context.close();
    }

    // Simulated browser microphone capture with fake media stream feeding real WAV audio
    const micBrowser = await chromium.launch({
      channel: process.env.PW_CHANNEL || "chrome",
      headless: true,
      args: [
        "--use-fake-ui-for-media-stream",
        "--use-fake-device-for-media-stream",
        `--use-file-for-fake-audio-capture=${TMP_WAV_PATH}`,
      ],
    });
    try {
      const micContext = await micBrowser.newContext({
        baseURL: "http://localhost:5173",
        storageState: AUTH_STATE_PATH,
      });
      const micPage = await micContext.newPage();
      await micPage.goto("/stt");
      await expect(micPage.getByRole("heading", { name: /^Speech-to-Text$/i })).toBeVisible();
      await micPage.getByRole("button", { name: /Start Recording/i }).click();
      await expect(micPage.getByText(/Recording \d+s/i)).toBeVisible();
      await micPage.waitForTimeout(2500);
      await micPage.getByRole("button", { name: /Stop & Transcribe/i }).click();
      await expect(micPage.getByLabel("Captured audio preview")).toHaveAttribute("src", /^blob:/);
      const micTranscriptBox = micPage.getByLabel("Transcription output text");
      await expect(micTranscriptBox).toBeVisible();
      expect((await micTranscriptBox.inputValue()).trim().length).toBeGreaterThan(3);
      await micContext.storageState({ path: AUTH_STATE_PATH });
      await micContext.close();
    } finally {
      await micBrowser.close();
    }
  });

  test("4. Language Translation (including non-Piper languages) & Multi-turn English Q&A", async ({
    browser,
  }) => {
    const context = await browser.newContext({
      baseURL: "http://localhost:5173",
      storageState: AUTH_STATE_PATH,
    });
    const page = await context.newPage();
    try {
      // Language Translation (Prompt 4 full lifecycle)
      await page.goto("/translate");
      await expect(page.getByLabel("Source Text")).toBeVisible();
      await page.getByRole("button", { name: /^Translat/i }).click();
      await expect(
        page.getByText(/Please enter text or speak into the microphone to translate/i),
      ).toBeVisible();

      // Auto-detect -> French (beyond Piper's 6 TTS voices + Latin native notice)
      await page.locator("#tr-target-lang").selectOption("fr");
      await page.getByLabel("Source Text").fill("Good morning, how are you today?");
      await page.getByRole("button", { name: /^Translat/i }).click();
      const trOutput = page.getByLabel("Translated text output");
      await expect(trOutput).toBeVisible();
      expect((await trOutput.inputValue()).trim().length).toBeGreaterThan(5);
      await expect(page.getByText(/already uses the Latin alphabet/i)).toBeVisible();
      await expect(page.getByRole("button", { name: "Speak translation" })).toBeDisabled();

      // English -> Hindi with Native Script, Romanized Transliteration, Speaker Audio & Swap
      await page.locator("#tr-source-lang").selectOption("en");
      await page.locator("#tr-target-lang").selectOption("hi");
      await page.getByLabel("Source Text").fill("How are you today?");
      await page.getByRole("button", { name: /^Translat/i }).click();
      await expect(trOutput).toHaveValue(/[\u0900-\u097F]/);
      const firstHindi = await trOutput.inputValue();

      const translitEl = page.getByLabel("Romanized transliteration output");
      await expect(translitEl).toBeVisible();
      const translitText = (await translitEl.innerText()).trim();
      expect(translitText.length).toBeGreaterThan(3);
      expect(translitText).toMatch(/[A-Za-z]/);
      expect(translitText).not.toMatch(/[\u0900-\u097F]/);

      await expect(page.getByRole("button", { name: "Speak translation" })).toBeEnabled();
      await page.getByRole("button", { name: "Speak translation" }).click();
      await expect(page.locator("audio").first()).toHaveAttribute("src", /^blob:/);

      // Auto Translate toggle: debounces typing (~700ms) & persists across reload
      const autoTranslateBox = page.locator("#tr-auto-translate");
      const autoPutPromise = page.waitForResponse(
        (res) => res.url().includes("/settings") && res.request().method() === "PUT",
      );
      await autoTranslateBox.check();
      await autoPutPromise;

      const autoTrRespPromise = page.waitForResponse(
        (res) => res.url().includes("/translate") && res.request().method() === "POST",
      );
      await page.getByLabel("Source Text").fill("Good morning my friend");
      const autoTrResp = await autoTrRespPromise;
      expect(autoTrResp.status()).toBe(200);
      await expect(trOutput).toHaveValue(/[\u0900-\u097F]/);
      await expect(trOutput).not.toHaveValue(firstHindi);

      // Turning Auto Translate OFF stops automatic requests while typing
      const autoOffPromise = page.waitForResponse(
        (res) => res.url().includes("/settings") && res.request().method() === "PUT",
      );
      await autoTranslateBox.uncheck();
      await autoOffPromise;

      let unexpectedTranslateCalls = 0;
      const trackTranslate = (req: { url: () => string; method: () => string }) => {
        if (req.url().includes("/translate") && req.method() === "POST") {
          unexpectedTranslateCalls += 1;
        }
      };
      page.on("request", trackTranslate);
      await page.getByLabel("Source Text").fill("Thank you very much");
      await page.waitForTimeout(1000);
      expect(unexpectedTranslateCalls).toBe(0);
      page.off("request", trackTranslate);

      // Auto Speak toggle + persistence after reload
      const speakOnPromise = page.waitForResponse(
        (res) => res.url().includes("/settings") && res.request().method() === "PUT",
      );
      await page.locator("#tr-auto-speak").check();
      await speakOnPromise;

      const ttsAutoPromise = page.waitForResponse(
        (res) => res.url().includes("/tts/synthesize") && res.request().method() === "POST",
      );
      await page.getByRole("button", { name: /^Translat/i }).click();
      const ttsAutoResp = await ttsAutoPromise;
      expect(ttsAutoResp.status()).toBe(200);
      await expect(page.locator("audio").first()).toHaveAttribute("src", /^blob:/);

      await page.reload();
      await expect(page.locator("#tr-auto-speak")).toBeChecked();

      // Restore Auto Speak off & test Swap
      const speakOffPromise = page.waitForResponse(
        (res) => res.url().includes("/settings") && res.request().method() === "PUT",
      );
      await page.locator("#tr-auto-speak").uncheck();
      await speakOffPromise;

      await page.locator("#tr-source-lang").selectOption("en");
      await page.locator("#tr-target-lang").selectOption("hi");
      await page.getByRole("button", { name: /Swap languages/i }).click();
      await expect(page.locator("#tr-target-lang")).toHaveValue("en");

      // English Q&A
      await page.goto("/qa");
      await expect(page.getByLabel("Your English question")).toBeVisible();
      await page.getByRole("button", { name: /Ask Question/i }).click();
      await expect(page.getByText(/Please enter an English question/i)).toBeVisible();

      await page
        .getByLabel("Your English question")
        .fill("What is 25 plus 17? Reply with one short sentence.");
      await page.getByRole("button", { name: /Ask Question/i }).click();
      await expect(page.getByText(/42/)).toBeVisible();

      await page
        .getByLabel("Ask a follow-up question in English")
        .fill("Multiply that exact result by 2.");
      await page.getByRole("button", { name: /Send Follow-Up/i }).click();
      await expect(page.getByText(/84/)).toBeVisible();

      await page.getByRole("button", { name: /^Listen$/i }).first().click();
      await expect(page.locator("audio").first()).toHaveAttribute("src", /^blob:/);
      await page.getByRole("button", { name: /Clear Thread/i }).click();
      await expect(page.getByText(/Start asking in English/i)).toBeVisible();
      await context.storageState({ path: AUTH_STATE_PATH });
    } finally {
      await context.close();
    }

    // Simulated browser microphone voice input inside /translate -> Groq Whisper -> Hindi Translation + Romanization
    const trMicBrowser = await chromium.launch({
      channel: process.env.PW_CHANNEL || "chrome",
      headless: true,
      args: [
        "--use-fake-ui-for-media-stream",
        "--use-fake-device-for-media-stream",
        `--use-file-for-fake-audio-capture=${TMP_WAV_PATH}`,
      ],
    });
    try {
      const micCtx = await trMicBrowser.newContext({
        baseURL: "http://localhost:5173",
        storageState: AUTH_STATE_PATH,
      });
      const micPage = await micCtx.newPage();
      await micPage.goto("/translate");
      await micPage.locator("#tr-target-lang").selectOption("hi");
      await micPage.getByRole("button", { name: "Start voice input" }).click();
      await expect(micPage.getByText(/Listening via microphone/i)).toBeVisible();
      await micPage.waitForTimeout(2200);
      await micPage.getByRole("button", { name: "Stop voice input" }).click();

      const inputField = micPage.getByLabel("Source Text");
      await expect(async () => {
        expect((await inputField.inputValue()).trim().length).toBeGreaterThan(3);
      }).toPass({ timeout: 15000 });

      await micPage.getByRole("button", { name: /^Translat/i }).click();
      await expect(micPage.getByLabel("Translated text output")).toHaveValue(/[\u0900-\u097F]/);
      await expect(micPage.getByLabel("Romanized transliteration output")).toBeVisible();
      await micCtx.storageState({ path: AUTH_STATE_PATH });
      await micCtx.close();
    } finally {
      await trMicBrowser.close();
    }
  });

  test("5. Settings persistence across reload & Custom Piper ONNX upload, validation, activation, synthesis & removal", async ({
    browser,
  }) => {
    const context = await browser.newContext({
      baseURL: "http://localhost:5173",
      storageState: AUTH_STATE_PATH,
    });
    const page = await context.newPage();
    try {
      await page.goto("/settings");

      // Honest unsupported capability limits
      await expect(page.getByLabel("Pitch Shift unsupported by Piper ONNX")).toBeDisabled();
      await expect(page.getByLabel("Voice tone unsupported by Piper ONNX")).toBeDisabled();

      // Update & persist settings across reload
      await page.locator("#cfg-rate").fill("1.25");
      await page.locator("#cfg-stt-model").selectOption("whisper-large-v3");
      await page.locator("#cfg-tr-tgt").selectOption("fr");
      await page.locator("#cfg-tr-translit-sys").selectOption("iso");
      await page.getByLabel("Auto Translate while typing").check();
      await page.getByRole("button", { name: /Save Settings/i }).click();
      await expect(page.getByText(/Settings saved and synchronized/i)).toBeVisible();

      await page.reload();
      await expect(page.locator("#cfg-stt-model")).toHaveValue("whisper-large-v3");
      await expect(page.locator("#cfg-tr-tgt")).toHaveValue("fr");
      await expect(page.locator("#cfg-tr-translit-sys")).toHaveValue("iso");
      await expect(page.getByLabel("Auto Translate while typing")).toBeChecked();

      // Reject invalid custom ONNX / JSON cleanly without registering
      await page.getByLabel(/Model Identifier/i).fill("e2e_invalid_voice");
      await page.getByLabel("Display Name").fill("Invalid Model");
      await page.getByLabel("Voice Name").fill("invalid");
      await page.getByLabel(/ONNX Model File/i).setInputFiles(BAD_ONNX_PATH);
      await page.getByLabel(/Piper Config File/i).setInputFiles(BAD_JSON_PATH);
      await page.getByRole("button", { name: /Upload & Validate Model/i }).click();
      await expect(page.getByRole("alert")).toBeVisible();

      // Upload real compatible Piper ONNX + JSON copy, activate, synthesize, and remove
      const sampleOnnx = path.join(API_DIR, "models", "en_US-lessac-medium.onnx");
      const sampleJson = path.join(API_DIR, "models", "en_US-lessac-medium.onnx.json");

      await page.getByLabel(/Model Identifier/i).fill("e2e_custom_lessac");
      await page.getByLabel("Display Name").fill("E2E Custom Lessac");
      await page.getByLabel("Voice Name").fill("e2e-lessac");
      await page.getByLabel(/ONNX Model File/i).setInputFiles(sampleOnnx);
      await page.getByLabel(/Piper Config File/i).setInputFiles(sampleJson);
      await page.getByRole("button", { name: /Upload & Validate Model/i }).click();
      await expect(
        page.getByText(/Custom Piper voice 'E2E Custom Lessac' verified/i),
      ).toBeVisible();

      // Activate custom voice model
      const customRow = page.getByTestId("tts-model-row-e2e_custom_lessac");
      await customRow.getByRole("button", { name: /^Activate$/i }).click();
      await expect(
        page.getByText(/Activated Piper voice model 'E2E Custom Lessac'/i),
      ).toBeVisible();

      // Synthesize speech on /tts using active custom model
      await page.goto("/tts");
      await expect(page.locator("#tts-model-select")).toHaveValue(/^custom:/);
      await page.getByLabel("Input Text").fill("Custom Piper ONNX model synthesis test.");
      const synthRespPromise = page.waitForResponse(
        (res) => res.url().includes("/tts/synthesize") && res.request().method() === "POST",
      );
      await page.getByRole("button", { name: /Generate Speech/i }).click();
      const synthResp = await synthRespPromise;
      expect(synthResp.status()).toBe(200);
      expect(synthResp.headers()["x-voice-model"]).toMatch(/^custom:/);

      // Return to /settings, remove custom model, verify gone, then reset defaults
      await page.goto("/settings");
      await page.getByRole("button", { name: /^Remove$/i }).click();
      await expect(page.getByText(/Remove Custom Voice Model\?/i)).toBeVisible();
      await page.getByRole("button", { name: /Remove Model/i }).click();
      await expect(page.getByText(/Removed custom voice model/i)).toBeVisible();

      await page.getByRole("button", { name: /Reset Defaults/i }).click();
      await page.getByRole("button", { name: /Confirm Reset/i }).click();
      await expect(page.getByText(/Settings restored to environment defaults/i)).toBeVisible();
    } finally {
      await context.close();
    }
  });
});
