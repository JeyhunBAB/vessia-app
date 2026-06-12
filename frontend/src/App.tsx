import { Canvas, useFrame } from "@react-three/fiber";
import {
  CheckCircle2,
  Languages,
  Loader2,
  Mic,
  Plus,
  RefreshCw,
  Send,
  SlidersHorizontal,
  Square,
  StickyNote,
  Trello,
  Volume2
} from "lucide-react";
import { FormEvent, useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";

type Message = {
  role: "user" | "assistant";
  content: string;
  translation?: string;
};

type Health = {
  app?: string;
  ollama?: {
    model: string;
    reachable: boolean;
    model_available: boolean;
  };
  tools?: Record<string, boolean>;
  voice?: Partial<VoiceControls>;
  voice_options?: Record<string, VoiceOption[]>;
  connectors?: {
    trello_configured: boolean;
    miro_configured: boolean;
  };
};

type BackendStatus = "unknown" | "ok" | "offline";

type ApiChatResponse = {
  transcript?: string;
  reply: string;
  audio_url?: string;
  actions?: Array<Record<string, unknown>>;
};

const API_BASE = import.meta.env.VITE_API_BASE ?? "";
const languages = [
  { value: "fr", label: "French" },
  { value: "ru", label: "Russian" },
  { value: "en", label: "English" },
  { value: "az", label: "Azerbaijani" },
  { value: "tr", label: "Turkish" }
];

type VoiceControls = {
  speed: number;
  expressiveness: number;
  intonation: number;
  pause: number;
};

type VoiceOption = {
  id: string;
  label: string;
  description: string;
  available: boolean;
};

const DEFAULT_VOICE_CONTROLS: VoiceControls = {
  speed: 1,
  expressiveness: 0.667,
  intonation: 0.8,
  pause: 0.2
};

const voiceControlDefs: Array<{
  key: keyof VoiceControls;
  label: string;
  min: number;
  max: number;
  step: number;
}> = [
  { key: "speed", label: "Speed", min: 0.85, max: 1.15, step: 0.05 },
  { key: "expressiveness", label: "Expressiveness", min: 0.35, max: 0.95, step: 0.05 },
  { key: "intonation", label: "Intonation", min: 0.35, max: 1.0, step: 0.05 },
  { key: "pause", label: "Pause", min: 0, max: 0.8, step: 0.05 }
];

const voicePresetDefs: Array<{ name: string; values: VoiceControls }> = [
  {
    name: "Calm",
    values: { speed: 0.9, expressiveness: 0.45, intonation: 0.55, pause: 0.45 }
  },
  {
    name: "Excited",
    values: { speed: 1.18, expressiveness: 0.95, intonation: 1.15, pause: 0.1 }
  },
  {
    name: "Sad",
    values: { speed: 0.82, expressiveness: 0.35, intonation: 0.45, pause: 0.55 }
  },
  {
    name: "Storyteller",
    values: { speed: 0.95, expressiveness: 0.8, intonation: 1.05, pause: 0.35 }
  }
];

function normalizeVoiceControls(value: Partial<VoiceControls>): VoiceControls {
  return {
    speed:
      typeof value.speed === "number"
        ? Math.min(1.15, Math.max(0.85, value.speed))
        : DEFAULT_VOICE_CONTROLS.speed,
    expressiveness:
      typeof value.expressiveness === "number"
        ? Math.min(0.95, Math.max(0.35, value.expressiveness))
        : DEFAULT_VOICE_CONTROLS.expressiveness,
    intonation:
      typeof value.intonation === "number"
        ? Math.min(1.0, Math.max(0.35, value.intonation))
        : DEFAULT_VOICE_CONTROLS.intonation,
    pause:
      typeof value.pause === "number"
        ? Math.min(0.8, Math.max(0, value.pause))
        : DEFAULT_VOICE_CONTROLS.pause
  };
}

function formatVoiceValue(key: keyof VoiceControls, value: number): string {
  if (key === "speed") return `${value.toFixed(2)}x`;
  if (key === "pause") return `${value.toFixed(2)}s`;
  return value.toFixed(2);
}

type WindowWithWebkitAudioContext = Window & typeof globalThis & {
  webkitAudioContext?: typeof AudioContext;
};

function createBrowserAudioContext(): AudioContext | null {
  const AudioContextCtor =
    window.AudioContext ?? (window as WindowWithWebkitAudioContext).webkitAudioContext;
  return AudioContextCtor ? new AudioContextCtor({ latencyHint: "interactive" }) : null;
}

function formatBackendError(error: unknown): string {
  if (error instanceof Error) {
    if (error.message.includes("Failed to fetch")) {
      return "Backend unavailable";
    }
    return error.message || "Backend unavailable";
  }
  return "Backend unavailable";
}

function formatConversationError(error: unknown): string {
  if (error && typeof error === "object" && "name" in error) {
    const name = String(error.name || "");
    if (name === "NotAllowedError") return "Microphone permission denied";
    if (name === "NotFoundError") return "No microphone found";
    if (name === "NotReadableError") return "Microphone is busy or unavailable";
    if (name === "AbortError") return "Microphone access interrupted";
    if (name === "SecurityError") return "Microphone access is blocked";
  }
  if (error instanceof Error) {
    if (error.message.includes("Failed to fetch")) {
      return "Backend unavailable";
    }
    return error.message || "Conversation failed";
  }
  return "Conversation failed";
}

function voiceControlsMatch(left: VoiceControls, right: VoiceControls): boolean {
  return (Object.keys(left) as Array<keyof VoiceControls>).every(
    (key) => Math.abs(left[key] - right[key]) < 0.001
  );
}

function Avatar({ amplitude, active }: { amplitude: number; active: boolean }) {
  const groupRef = useRef<THREE.Group>(null);
  const mouthRef = useRef<THREE.Mesh>(null);

  useFrame((state) => {
    if (!groupRef.current || !mouthRef.current) return;
    const pulse = active ? Math.sin(state.clock.elapsedTime * 3) * 0.05 : 0;
    const mouthAmplitude = active ? amplitude : 0;
    groupRef.current.rotation.y = Math.sin(state.clock.elapsedTime * 0.8) * 0.12;
    groupRef.current.position.y = pulse;
    mouthRef.current.scale.y = 0.25 + mouthAmplitude * 2.4;
    mouthRef.current.position.y = -0.48 - mouthAmplitude * 0.05;
  });

  return (
    <group ref={groupRef}>
      <mesh position={[0, 0.05, 0]}>
        <sphereGeometry args={[1.05, 48, 48]} />
        <meshStandardMaterial color="#f0bd9a" roughness={0.7} />
      </mesh>
      <mesh position={[-0.36, 0.18, 0.91]}>
        <sphereGeometry args={[0.08, 24, 24]} />
        <meshStandardMaterial color="#283033" />
      </mesh>
      <mesh position={[0.36, 0.18, 0.91]}>
        <sphereGeometry args={[0.08, 24, 24]} />
        <meshStandardMaterial color="#283033" />
      </mesh>
      <mesh position={[0, -0.1, 0.98]} rotation={[0, 0, 0]}>
        <boxGeometry args={[0.18, 0.28, 0.14]} />
        <meshStandardMaterial color="#da8f73" roughness={0.8} />
      </mesh>
      <mesh ref={mouthRef} position={[0, -0.5, 0.94]}>
        <boxGeometry args={[0.46, 0.12, 0.08]} />
        <meshStandardMaterial color="#5c2028" roughness={0.5} />
      </mesh>
      <mesh position={[0, 1.0, 0]}>
        <sphereGeometry args={[0.92, 32, 18, 0, Math.PI * 2, 0, Math.PI * 0.55]} />
        <meshStandardMaterial color="#324247" roughness={0.9} />
      </mesh>
      <mesh position={[0, -1.15, 0]}>
        <cylinderGeometry args={[0.48, 0.62, 0.8, 32]} />
        <meshStandardMaterial color="#2f6f73" roughness={0.65} />
      </mesh>
    </group>
  );
}

function AvatarStage({ amplitude, speaking }: { amplitude: number; speaking: boolean }) {
  return (
    <div className="avatar-stage" aria-label="Animated voice avatar">
      <Canvas camera={{ position: [0, 0.15, 4.6], fov: 42 }}>
        <color attach="background" args={["#dceee7"]} />
        <ambientLight intensity={1.6} />
        <directionalLight position={[3, 4, 4]} intensity={2.1} />
        <directionalLight position={[-3, -1, 2]} intensity={0.7} color="#ffcf91" />
        <Avatar amplitude={amplitude} active={speaking} />
      </Canvas>
    </div>
  );
}

export default function App() {
  const [language, setLanguage] = useState("fr");
  const [frenchTutorMode, setFrenchTutorMode] = useState(true);
  const [voiceVariant, setVoiceVariant] = useState("alan");
  const [messages, setMessages] = useState<Message[]>([]);
  const [text, setText] = useState("");
  const [isRecording, setIsRecording] = useState(false);
  const [isBusy, setIsBusy] = useState(false);
  const [status, setStatus] = useState("Ready");
  const [health, setHealth] = useState<Health>({});
  const [backendStatus, setBackendStatus] = useState<BackendStatus>("unknown");
  const [backendDetail, setBackendDetail] = useState("");
  const [voiceIssue, setVoiceIssue] = useState<string | null>(null);
  const [amplitude, setAmplitude] = useState(0);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [trelloCardName, setTrelloCardName] = useState("");
  const [miroStickyText, setMiroStickyText] = useState("");
  const [boardSummary, setBoardSummary] = useState("");
  const [showTranslation, setShowTranslation] = useState(false);
  const [voiceControls, setVoiceControls] = useState<VoiceControls>(DEFAULT_VOICE_CONTROLS);

  const audioRef = useRef<HTMLAudioElement | null>(null);
  const analyserRef = useRef<AnalyserNode | null>(null);
  const sourceRef = useRef<MediaElementAudioSourceNode | null>(null);
  const audioContextRef = useRef<AudioContext | null>(null);
  const animationRef = useRef<number | null>(null);
  const transcriptRef = useRef<HTMLDivElement | null>(null);

  const conversationActiveRef = useRef(false);
  const micStreamRef = useRef<MediaStream | null>(null);
  const micContextRef = useRef<AudioContext | null>(null);
  const activeRecorderRef = useRef<MediaRecorder | null>(null);
  const messagesRef = useRef<Message[]>([]);
  const languageRef = useRef(language);
  const frenchTutorModeRef = useRef(frenchTutorMode);
  const voiceVariantRef = useRef(voiceVariant);
  const voiceControlsRef = useRef(voiceControls);
  const voiceControlsEditedRef = useRef(false);

  const latestHistory = useMemo(() => messages.slice(-8), [messages]);
  const englishVoiceOptions = health.voice_options?.en ?? [];
  const activeVoicePreset = voicePresetDefs.find((preset) =>
    voiceControlsMatch(preset.values, voiceControls)
  )?.name;
  const backendAlert = backendStatus === "offline" ? backendDetail || "Backend unavailable" : null;
  const activeIssue = voiceIssue ?? backendAlert;

  useEffect(() => {
    messagesRef.current = messages;
  }, [messages]);

  useEffect(() => {
    languageRef.current = language;
  }, [language]);

  useEffect(() => {
    frenchTutorModeRef.current = frenchTutorMode;
  }, [frenchTutorMode]);

  useEffect(() => {
    voiceVariantRef.current = voiceVariant;
  }, [voiceVariant]);

  useEffect(() => {
    voiceControlsRef.current = voiceControls;
  }, [voiceControls]);

  useEffect(() => {
    if (language !== "en") return;
    const availableOptions = englishVoiceOptions.filter((option) => option.available);
    if (availableOptions.length === 0) return;
    if (!availableOptions.some((option) => option.id === voiceVariant)) {
      setVoiceVariant(availableOptions[0].id);
    }
  }, [englishVoiceOptions, language, voiceVariant]);

  useEffect(() => {
    void refreshHealth();
    return () => {
      conversationActiveRef.current = false;
      if (animationRef.current) cancelAnimationFrame(animationRef.current);
      audioContextRef.current?.close().catch(() => undefined);
      micStreamRef.current?.getTracks().forEach((track) => track.stop());
      micContextRef.current?.close().catch(() => undefined);
    };
  }, []);

  useEffect(() => {
    if (!showTranslation) return;
    const pending = messages
      .map((message, index) => ({ message, index }))
      .filter(({ message }) => !message.translation);
    if (pending.length === 0) return;
    let cancelled = false;
    void Promise.all(
      pending.map(async ({ message, index }) => ({
        index,
        translation: await translateText(message.content)
      }))
    ).then((results) => {
      if (cancelled) return;
      setMessages((current) => {
        const next = [...current];
        for (const { index, translation } of results) {
          if (translation && next[index] && !next[index].translation) {
            next[index] = { ...next[index], translation };
          }
        }
        return next;
      });
    });
    return () => {
      cancelled = true;
    };
  }, [showTranslation, messages]);

  useEffect(() => {
    const transcript = transcriptRef.current;
    if (!transcript) return;
    transcript.scrollTop = transcript.scrollHeight;
  }, [messages, showTranslation]);

  async function translateText(text: string): Promise<string | null> {
    try {
      const response = await fetch(`${API_BASE}/api/translate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text, target_language: "en" })
      });
      if (!response.ok) return null;
      const payload = (await response.json()) as { translation?: string };
      return payload.translation ?? null;
    } catch {
      return null;
    }
  }

  async function refreshHealth(): Promise<{ ok: boolean; detail: string }> {
    try {
      const response = await fetch(`${API_BASE}/api/health`);
      if (!response.ok) {
        const detail = await safeError(response);
        throw new Error(detail || `Health check failed with HTTP ${response.status}`);
      }
      const payload = (await response.json()) as Health;
      setHealth(payload);
      setBackendStatus(payload.app === "ok" ? "ok" : "offline");
      setBackendDetail(payload.app === "ok" ? "Backend online" : "Backend unhealthy");
      if (payload.voice && !voiceControlsEditedRef.current) {
        setVoiceControls(normalizeVoiceControls(payload.voice));
      }
      return { ok: payload.app === "ok", detail: payload.app === "ok" ? "Backend online" : "Backend unhealthy" };
    } catch (error) {
      setHealth({});
      setBackendStatus("offline");
      const detail = formatBackendError(error);
      setBackendDetail(detail);
      return { ok: false, detail };
    }
  }

  function updateVoiceControl(key: keyof VoiceControls, value: number) {
    voiceControlsEditedRef.current = true;
    setVoiceControls((current) => ({ ...current, [key]: value }));
  }

  function applyVoicePreset(values: VoiceControls) {
    voiceControlsEditedRef.current = true;
    setVoiceControls(values);
  }

  function selectVoiceVariant(nextVariant: string) {
    setVoiceVariant(nextVariant);
  }

  async function startConversation() {
    if (conversationActiveRef.current) return;
    conversationActiveRef.current = true;
    setIsRecording(true);
    setStatus("Listening");
    setVoiceIssue(null);

    let stream: MediaStream | null = null;
    let micCtx: AudioContext | null = null;
    let nextStatus = "Ready";
    try {
      const backend = await refreshHealth();
      if (!backend.ok) {
        throw new Error(backend.detail);
      }

      micCtx = createBrowserAudioContext();
      if (!micCtx) throw new Error("Browser audio capture is not supported");
      micContextRef.current = micCtx;
      await micCtx.resume().catch(() => undefined);

      stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true
        }
      });
      micStreamRef.current = stream;
      if (micCtx.state !== "running") {
        await micCtx.resume().catch(() => undefined);
      }
      const source = micCtx.createMediaStreamSource(stream);
      const analyser = micCtx.createAnalyser();
      analyser.fftSize = 1024;
      source.connect(analyser);
      const muteTap = micCtx.createGain();
      muteTap.gain.value = 0;
      analyser.connect(muteTap);
      muteTap.connect(micCtx.destination);

      while (conversationActiveRef.current) {
        setStatus("Listening");
        const blob = await captureUntilSilence(stream, analyser);
        if (!conversationActiveRef.current) break;
        if (!blob) continue;
        setStatus("Thinking");
        try {
          const audioUrl = await postVoice(blob);
          if (!conversationActiveRef.current) break;
          if (audioUrl) {
            await playAssistantAudio(audioUrl);
          }
        } catch (error) {
          nextStatus = formatConversationError(error);
          setVoiceIssue(nextStatus);
          setStatus(nextStatus);
          conversationActiveRef.current = false;
        }
      }
    } catch (error) {
      nextStatus = formatConversationError(error);
      setVoiceIssue(nextStatus);
      setStatus(nextStatus);
    } finally {
      conversationActiveRef.current = false;
      activeRecorderRef.current = null;
      stream?.getTracks().forEach((track) => track.stop());
      micStreamRef.current = null;
      await micCtx?.close().catch(() => undefined);
      micContextRef.current = null;
      setIsRecording(false);
      setStatus(nextStatus);
    }
  }

  function stopConversation() {
    conversationActiveRef.current = false;
    try {
      activeRecorderRef.current?.stop();
    } catch {
      // ignore
    }
    const audio = audioRef.current;
    if (audio && !audio.paused) audio.pause();
    setVoiceIssue(null);
    setStatus("Ready");
  }

  async function restartVoiceFlow() {
    stopConversation();
    clearAmplitude();
    setAudioUrl(null);
    setVoiceIssue(null);
    const backend = await refreshHealth();
    if (!backend.ok) {
      setVoiceIssue(backend.detail);
      setStatus(backend.detail);
      return;
    }
    await startConversation();
  }

  async function captureUntilSilence(
    stream: MediaStream,
    analyser: AnalyserNode
  ): Promise<Blob | null> {
    return new Promise((resolve) => {
      const recorder = new MediaRecorder(stream);
      activeRecorderRef.current = recorder;
      const chunks: Blob[] = [];
      const buffer = new Uint8Array(analyser.fftSize);
      const SILENCE_MS = 3000;
      // Browser mic capture can land closer to ~0.015-0.035 RMS on quieter
      // laptop setups, so keep the gate low and require sustained speech.
      const SPEECH_RMS = 0.015;
      const MIN_SPEECH_MS = 1000;
      const PRE_SPEECH_RESET_MS = 1200;
      const NO_SPEECH_RESET_MS = 30000;
      const MAX_UTTERANCE_MS = 60000;
      let speechMs = 0;
      let silenceStart = 0;
      let preSpeechSilenceMs = 0;
      let peakRms = 0;
      let noSignalHintShown = false;
      let raf = 0;
      let lastTickAt = performance.now();
      const startedAt = performance.now();

      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) chunks.push(event.data);
      };
      recorder.onstop = () => {
        cancelAnimationFrame(raf);
        if (activeRecorderRef.current === recorder) activeRecorderRef.current = null;
        setAmplitude(0);
        if (!conversationActiveRef.current || speechMs < MIN_SPEECH_MS) {
          resolve(null);
        } else {
          resolve(new Blob(chunks, { type: recorder.mimeType || "audio/webm" }));
        }
      };

      const stopRecorder = () => {
        try {
          if (recorder.state !== "inactive") recorder.stop();
        } catch {
          // ignore
        }
      };

      function tick() {
        if (!conversationActiveRef.current) {
          stopRecorder();
          return;
        }
        const now = performance.now();
        const dt = Math.min(100, Math.max(0, now - lastTickAt));
        lastTickAt = now;
        analyser.getByteTimeDomainData(buffer);
        let sumSquares = 0;
        for (let i = 0; i < buffer.length; i++) {
          const v = (buffer[i] - 128) / 128;
          sumSquares += v * v;
        }
        const rms = Math.sqrt(sumSquares / buffer.length);
        peakRms = Math.max(peakRms, rms);
        setAmplitude(Math.min(1, rms / 0.05));
        if (rms > SPEECH_RMS) {
          if (noSignalHintShown) {
            noSignalHintShown = false;
            setStatus("Listening");
          }
          speechMs += dt;
          silenceStart = 0;
          preSpeechSilenceMs = 0;
        } else if (speechMs >= MIN_SPEECH_MS) {
          if (silenceStart === 0) silenceStart = now;
          if (now - silenceStart >= SILENCE_MS) {
            stopRecorder();
            return;
          }
        } else if (speechMs > 0) {
          preSpeechSilenceMs += dt;
          if (preSpeechSilenceMs >= PRE_SPEECH_RESET_MS) {
            speechMs = 0;
            preSpeechSilenceMs = 0;
          }
        }
        if (speechMs < MIN_SPEECH_MS && now - startedAt > NO_SPEECH_RESET_MS) {
          stopRecorder();
          return;
        }
        if (!noSignalHintShown && speechMs < MIN_SPEECH_MS && now - startedAt > 4000 && peakRms < SPEECH_RMS) {
          noSignalHintShown = true;
          setStatus("No mic signal detected");
        }
        if (speechMs >= MIN_SPEECH_MS && now - startedAt > MAX_UTTERANCE_MS) {
          stopRecorder();
          return;
        }
        raf = requestAnimationFrame(tick);
      }

      recorder.start(250);
      raf = requestAnimationFrame(tick);
    });
  }

  async function postVoice(blob: Blob): Promise<string | null> {
    const form = new FormData();
    form.append("audio", blob, "voice.webm");
    form.append("language", languageRef.current);
    if (languageRef.current === "fr") {
      form.append("french_tutor_mode", String(frenchTutorModeRef.current));
    }
    if (languageRef.current === "en") {
      form.append("voice_variant", voiceVariantRef.current);
    }
    form.append("history_json", JSON.stringify(messagesRef.current.slice(-8)));
    form.append("voice_speed", String(voiceControlsRef.current.speed));
    form.append("voice_expressiveness", String(voiceControlsRef.current.expressiveness));
    form.append("voice_intonation", String(voiceControlsRef.current.intonation));
    form.append("voice_pause", String(voiceControlsRef.current.pause));
    const response = await fetch(`${API_BASE}/api/voice`, { method: "POST", body: form });
    if (!response.ok) {
      const detail = await safeError(response);
      throw new Error(detail || `Request failed with HTTP ${response.status}`);
    }
    const payload = (await response.json()) as ApiChatResponse;
    setMessages((current) => {
      const next = [...current];
      if (payload.transcript) next.push({ role: "user", content: payload.transcript });
      next.push({ role: "assistant", content: payload.reply });
      return next;
    });
    return payload.audio_url ? `${API_BASE}${payload.audio_url}` : null;
  }

  async function playAssistantAudio(audioUrl: string): Promise<void> {
    const audio = audioRef.current;
    if (!audio) return;
    setStatus("Speaking");
    setAudioUrl(audioUrl);
    audio.src = audioUrl;
    audio.load();
    micStreamRef.current?.getAudioTracks().forEach((track) => {
      track.enabled = false;
    });
    try {
      await new Promise<void>((resolve) => {
        const cleanup = () => {
          audio.removeEventListener("ended", onDone);
          audio.removeEventListener("error", onDone);
          resolve();
        };
        const onDone = cleanup;
        audio.addEventListener("ended", onDone);
        audio.addEventListener("error", onDone);
        requestAnimationFrame(() => {
          void audio.play().catch(() => cleanup());
        });
      });
    } finally {
      micStreamRef.current?.getAudioTracks().forEach((track) => {
        track.enabled = true;
      });
    }
  }

  async function sendText(event: FormEvent) {
    event.preventDefault();
    const message = text.trim();
    if (!message) return;
    setText("");
    setMessages((current) => [...current, { role: "user", content: message }]);
    setIsBusy(true);
    setStatus("Thinking");

    try {
      const response = await fetch(`${API_BASE}/api/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message,
          language,
          french_tutor_mode: language === "fr" ? frenchTutorMode : null,
          voice_variant: language === "en" ? voiceVariantRef.current : null,
          history: latestHistory,
          voice_speed: voiceControlsRef.current.speed,
          voice_expressiveness: voiceControlsRef.current.expressiveness,
          voice_intonation: voiceControlsRef.current.intonation,
          voice_pause: voiceControlsRef.current.pause
        })
      });
      await handleAssistantResponse(response, message);
    } catch (error) {
      setStatus(error instanceof Error ? error.message : "Chat request failed");
    } finally {
      setIsBusy(false);
    }
  }

  async function handleAssistantResponse(response: Response, originalText?: string) {
    if (!response.ok) {
      const detail = await safeError(response);
      throw new Error(detail || `Request failed with HTTP ${response.status}`);
    }
    const payload = (await response.json()) as ApiChatResponse;
    setMessages((current) => {
      const next = [...current];
      if (payload.transcript && payload.transcript !== originalText) {
        next.push({ role: "user", content: payload.transcript });
      }
      next.push({ role: "assistant", content: payload.reply });
      return next;
    });
    setStatus("Speaking");
    if (payload.audio_url) {
      const nextAudioUrl = `${API_BASE}${payload.audio_url}`;
      await playAssistantAudio(nextAudioUrl);
      if (!conversationActiveRef.current) setStatus("Ready");
    } else {
      setStatus("Ready");
    }
  }

  async function safeError(response: Response) {
    try {
      const payload = await response.json();
      return typeof payload.detail === "string" ? payload.detail : "";
    } catch {
      return "";
    }
  }

  function attachAnalyser() {
    const audio = audioRef.current;
    if (!audio) return;
    if (!audioContextRef.current) {
      audioContextRef.current = new AudioContext();
    }
    const context = audioContextRef.current;
    if (!sourceRef.current) {
      sourceRef.current = context.createMediaElementSource(audio);
      analyserRef.current = context.createAnalyser();
      analyserRef.current.fftSize = 128;
      sourceRef.current.connect(analyserRef.current);
      analyserRef.current.connect(context.destination);
    }
    void context.resume();
    tickAmplitude();
  }

  function tickAmplitude() {
    const analyser = analyserRef.current;
    if (!analyser) return;
    const data = new Uint8Array(analyser.frequencyBinCount);
    analyser.getByteFrequencyData(data);
    const average = data.reduce((sum, value) => sum + value, 0) / data.length;
    setAmplitude(Math.min(1, average / 120));
    animationRef.current = requestAnimationFrame(tickAmplitude);
  }

  function clearAmplitude() {
    if (animationRef.current) cancelAnimationFrame(animationRef.current);
    setAmplitude(0);
    setStatus("Ready");
  }

  async function loadTrelloBoard() {
    setIsBusy(true);
    try {
      const response = await fetch(`${API_BASE}/api/trello/board`);
      if (!response.ok) throw new Error(await safeError(response));
      const board = await response.json();
      const lists = Array.isArray(board.lists) ? board.lists.map((item: { name: string }) => item.name) : [];
      setBoardSummary(`Trello: ${board.name || "board"} - ${lists.join(", ") || "no lists"}`);
    } catch (error) {
      setBoardSummary(error instanceof Error ? error.message : "Trello check failed");
    } finally {
      setIsBusy(false);
    }
  }

  async function createTrelloCard() {
    const name = trelloCardName.trim();
    if (!name) return;
    setIsBusy(true);
    try {
      const response = await fetch(`${API_BASE}/api/trello/cards`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name })
      });
      if (!response.ok) throw new Error(await safeError(response));
      const card = await response.json();
      setTrelloCardName("");
      setBoardSummary(`Trello card created: ${card.name || name}`);
    } catch (error) {
      setBoardSummary(error instanceof Error ? error.message : "Trello card failed");
    } finally {
      setIsBusy(false);
    }
  }

  async function loadMiroBoard() {
    setIsBusy(true);
    try {
      const response = await fetch(`${API_BASE}/api/miro/board`);
      if (!response.ok) throw new Error(await safeError(response));
      const board = await response.json();
      setBoardSummary(`Miro: ${board.name || "board"}`);
    } catch (error) {
      setBoardSummary(error instanceof Error ? error.message : "Miro check failed");
    } finally {
      setIsBusy(false);
    }
  }

  async function createMiroSticky() {
    const content = miroStickyText.trim();
    if (!content) return;
    setIsBusy(true);
    try {
      const response = await fetch(`${API_BASE}/api/miro/sticky-notes`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ content })
      });
      if (!response.ok) throw new Error(await safeError(response));
      setMiroStickyText("");
      setBoardSummary("Miro sticky note created");
    } catch (error) {
      setBoardSummary(error instanceof Error ? error.message : "Miro sticky failed");
    } finally {
      setIsBusy(false);
    }
  }

  return (
    <main className="app-shell">
      <header className="topbar">
        <div>
          <h1>Vessia</h1>
          <p>A vessel for thoughts and conversations.</p>
        </div>
        <div className="health-strip">
          <span
            className={backendStatus === "ok" ? "ok" : backendStatus === "offline" ? "warn" : "neutral"}
            title={backendDetail || "Checking backend"}
          >
            <CheckCircle2 size={16} /> {backendStatus === "offline" ? "Backend offline" : "Backend"}
          </span>
          <span className={health.ollama?.model_available ? "ok" : "warn"}>
            <CheckCircle2 size={16} /> {health.ollama?.model || "Ollama"}
          </span>
          <span className={health.connectors?.trello_configured ? "ok" : "warn"}>Trello</span>
          <span className={health.connectors?.miro_configured ? "ok" : "warn"}>Miro</span>
        </div>
      </header>

      <section className="workspace">
        <section className="voice-panel">
          <AvatarStage amplitude={amplitude} speaking={status === "Speaking"} />
          <div className="voice-controls">
            <select value={language} onChange={(event) => setLanguage(event.target.value)}>
              {languages.map((item) => (
                <option value={item.value} key={item.value}>
                  {item.label}
                </option>
              ))}
            </select>
            {language === "fr" && (
              <button
                className={`icon-button ${frenchTutorMode ? "primary" : "ghost"}`}
                onClick={() => setFrenchTutorMode((value) => !value)}
                title={frenchTutorMode ? "French tutor mode on" : "French tutor mode off"}
                aria-pressed={frenchTutorMode}
              >
                <span>Tutor FR</span>
              </button>
            )}
            <button
              className={isRecording ? "danger icon-button" : "primary icon-button"}
              onClick={isRecording ? stopConversation : startConversation}
              disabled={!isRecording && isBusy}
              title={isRecording ? "Stop conversation" : "Start continuous conversation"}
            >
              {isRecording ? <Square size={20} /> : <Mic size={20} />}
              <span>{isRecording ? "Stop" : "Speak"}</span>
            </button>
            <button
              className={`icon-button ${showTranslation ? "primary" : "ghost"}`}
              onClick={() => setShowTranslation((value) => !value)}
              title={showTranslation ? "Hide English translation" : "Show English translation"}
              aria-pressed={showTranslation}
            >
              <Languages size={18} />
              <span>EN</span>
            </button>
            <button className="ghost icon-button" onClick={refreshHealth} title="Refresh health">
              <RefreshCw size={18} />
            </button>
            <span className={`status-pill${activeIssue ? " warn" : ""}`}>
              {isBusy && <Loader2 size={16} className="spin" />} {status}
            </span>
          </div>
          {activeIssue && !isRecording && (
            <div className="voice-alert" role="status" aria-live="polite">
              <span>{activeIssue}</span>
              <button
                className="ghost icon-button"
                onClick={() => void restartVoiceFlow()}
                disabled={isBusy}
                title="Restart voice flow"
              >
                <RefreshCw size={18} />
                <span>Restart</span>
              </button>
            </div>
          )}
          <div className="voice-tuning" aria-label="Voice controls">
            <div className="voice-tuning-head">
              <div className="voice-tuning-title">
                <SlidersHorizontal size={18} />
                <span>Voice</span>
              </div>
              <div className="voice-presets" aria-label="Voice presets">
                {voicePresetDefs.map((preset) => (
                  <button
                    type="button"
                    className={preset.name === activeVoicePreset ? "selected" : ""}
                    aria-pressed={preset.name === activeVoicePreset}
                    onClick={() => applyVoicePreset(preset.values)}
                    key={preset.name}
                  >
                    {preset.name}
                  </button>
                ))}
              </div>
            </div>
            {language === "en" && englishVoiceOptions.length > 0 && (
              <div className="voice-variant-panel" aria-label="English voice choices">
                <div className="voice-tuning-title">
                  <Volume2 size={18} />
                  <span>English voice</span>
                </div>
                <div className="voice-variant-grid">
                  {englishVoiceOptions.map((option) => (
                    <button
                      type="button"
                      className={`voice-variant-card${voiceVariant === option.id ? " selected" : ""}`}
                      aria-pressed={voiceVariant === option.id}
                      disabled={!option.available}
                      onClick={() => selectVoiceVariant(option.id)}
                      key={option.id}
                    >
                      <span className="voice-variant-name">{option.label}</span>
                      <span className="voice-variant-note">{option.description}</span>
                    </button>
                  ))}
                </div>
              </div>
            )}
            <div className="voice-slider-grid">
              {voiceControlDefs.map((item) => (
                <label className="voice-slider" key={item.key}>
                  <span className="voice-slider-label">
                    <span>{item.label}</span>
                    <output>{formatVoiceValue(item.key, voiceControls[item.key])}</output>
                  </span>
                  <input
                    type="range"
                    min={item.min}
                    max={item.max}
                    step={item.step}
                    value={voiceControls[item.key]}
                    onChange={(event) =>
                      updateVoiceControl(item.key, Number(event.currentTarget.value))
                    }
                  />
                </label>
              ))}
            </div>
          </div>
          <audio
            ref={audioRef}
            src={audioUrl ?? undefined}
            onPlay={attachAnalyser}
            onEnded={clearAmplitude}
            onPause={clearAmplitude}
          />
        </section>

        <section className="conversation">
          <div ref={transcriptRef} className="transcript" aria-live="polite">
            {messages.length === 0 ? (
              <div className="empty-state">
                <Volume2 size={24} />
                <span>Start speaking or type a message.</span>
              </div>
            ) : (
              messages.map((message, index) => (
                <article className={`bubble ${message.role}`} key={`${message.role}-${index}`}>
                  <div className="bubble-text">{message.content}</div>
                  {showTranslation && (
                    <div className="bubble-translation">
                      {message.translation ?? "Translating..."}
                    </div>
                  )}
                </article>
              ))
            )}
          </div>
          <form className="chat-form" onSubmit={sendText}>
            <input
              value={text}
              onChange={(event) => setText(event.target.value)}
              placeholder="Ask Vessia or mention Trello/Miro..."
            />
            <button className="primary square-button" type="submit" disabled={isBusy || isRecording || !text.trim()} title="Send">
              <Send size={20} />
            </button>
          </form>
        </section>

        <aside className="boards-panel">
          <div className="board-row">
            <button className="ghost icon-button" onClick={loadTrelloBoard}>
              <Trello size={18} />
              <span>Trello</span>
            </button>
            <div className="inline-action">
              <input
                value={trelloCardName}
                onChange={(event) => setTrelloCardName(event.target.value)}
                placeholder="Card title"
              />
              <button className="square-button" onClick={createTrelloCard} title="Create Trello card">
                <Plus size={18} />
              </button>
            </div>
          </div>
          <div className="board-row">
            <button className="ghost icon-button" onClick={loadMiroBoard}>
              <StickyNote size={18} />
              <span>Miro</span>
            </button>
            <div className="inline-action">
              <input
                value={miroStickyText}
                onChange={(event) => setMiroStickyText(event.target.value)}
                placeholder="Sticky text"
              />
              <button className="square-button" onClick={createMiroSticky} title="Create Miro sticky note">
                <Plus size={18} />
              </button>
            </div>
          </div>
          <p className="board-summary">{boardSummary || "Board actions appear here."}</p>
        </aside>
      </section>
    </main>
  );
}
