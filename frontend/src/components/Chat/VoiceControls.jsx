import { useCallback, useEffect, useRef, useState } from "react";
import { useAudioPlayback } from "../../hooks/useAudioPlayback.js";
import { useMicrophone } from "../../hooks/useMicrophone.js";
import { startWakeListener } from "../../services/wakeListener.js";
import VoiceStateIndicator from "./VoiceStateIndicator.jsx";
import VoiceWaveform from "./VoiceWaveform.jsx";

const MAX_COMMAND_MS = 20_000;
const SPEECH_STOP_MS = 900;

export function isSleepCommand(text) {
  return /\b(go to sleep|stop listening|end voice session|jarvis stop)\b/i.test(text);
}

export function takeCompleteSentences(text) {
  const matches = [...text.matchAll(/[^.!?]+[.!?]+(?:["')\]]+)?(?:\s+|$)/g)];
  const boundary = matches.reduce((end, match) => match.index + match[0].length, 0);
  return { sentences: matches.map((match) => match[0].trim()).filter(Boolean), remainder: text.slice(boundary) };
}

function recorderFor(stream) {
  const mimeType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus") ? "audio/webm;codecs=opus" : "";
  return new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
}

/** Push to talk starts a local wake-word session; every session has an explicit stop. */
export default function VoiceControls({ api, onTranscript, onInterrupt = () => {}, lastReply, streamingText, generating = false, persona = null }) {
  const microphone = useMicrophone();
  const playback = useAudioPlayback();
  const { play: playAudio, stop: stopAudio } = playback;
  const recorder = useRef(null);
  const wakeListener = useRef(null);
  const session = useRef(false);
  const captureKind = useRef("initial");
  const commandTimer = useRef(null);
  const speechMonitor = useRef(null);
  const monitorContext = useRef(null);
  const streamedText = useRef("");
  const speechRemainder = useRef("");
  const speechQueue = useRef([]);
  const speechPumpRunning = useRef(false);
  const speechGeneration = useRef(0);
  const [features, setFeatures] = useState({ speech_to_text: false, text_to_speech: false, voices: [] });
  const [recording, setRecording] = useState(false);
  const [sessionActive, setSessionActive] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [transcript, setTranscript] = useState("");
  const [voiceId, setVoiceId] = useState("");
  const [language, setLanguage] = useState("");
  const [speed, setSpeed] = useState(1);
  const [lastSpoken, setLastSpoken] = useState("");

  useEffect(() => {
    let mounted = true;
    api.voiceStatus().then((status) => {
      if (!mounted) return;
      setFeatures(status);
      const voices = status.voices ?? [];
      if (voices.length) {
        setVoiceId(voices[0].id);
        setLanguage(voices[0].language);
      }
    }).catch(() => {});
    return () => {
      mounted = false;
      session.current = false;
      clearTimeout(commandTimer.current);
      clearInterval(speechMonitor.current);
      void monitorContext.current?.close();
      wakeListener.current?.stop();
      stopAudio();
    };
  }, [api, stopAudio]);

  useEffect(() => {
    if (!persona) return;
    setVoiceId(persona.voice_id || features.voices?.[0]?.id || "");
    setSpeed(persona.voice_speed ?? 1);
  }, [features.voices, persona, persona?.id, persona?.voice_id, persona?.voice_speed]);

  const stopSpeech = useCallback(() => {
    speechGeneration.current += 1;
    speechQueue.current = [];
    streamedText.current = "";
    speechRemainder.current = "";
    stopAudio();
  }, [stopAudio]);

  async function startWakeSession() {
    if (!session.current || wakeListener.current) return;
    try {
      const listener = await startWakeListener({
        getTicket: async () => (await api.wsTicket()).ticket,
        getStream: microphone.start,
        stopStream: microphone.stop,
        onWake: () => beginWakeCommand(),
        onError: (error) => {
          if (!session.current) return;
          setMessage(error.message);
          endSession();
        },
      });
      if (!session.current) listener.stop();
      else {
        wakeListener.current = listener;
        setMessage("Voice session active. Say “Hey JARVIS” to speak, or stop listening to end it.");
      }
    } catch (error) {
      setMessage(error.message);
      endSession();
    }
  }

  function endSession() {
    session.current = false;
    setSessionActive(false);
    wakeListener.current?.stop();
    wakeListener.current = null;
    if (recorder.current?.state === "recording") {
      captureKind.current = "discard";
      recorder.current.stop();
    }
    clearTimeout(commandTimer.current);
    stopSpeech();
  }

  function beginCapture(stream, kind) {
    const chunks = [];
    const current = recorderFor(stream);
    recorder.current = current;
    captureKind.current = kind;
    current.ondataavailable = (event) => { if (event.data.size) chunks.push(event.data); };
    current.onstop = async () => {
      clearTimeout(commandTimer.current);
      clearInterval(speechMonitor.current);
      speechMonitor.current = null;
      void monitorContext.current?.close();
      monitorContext.current = null;
      setRecording(false);
      microphone.stop(stream);
      if (captureKind.current === "discard") return;
      setBusy(true);
      try {
        const result = await api.transcribeAudio(new Blob(chunks, { type: current.mimeType }));
        const text = result.text?.trim();
        if (!text) {
          if (kind === "initial") setMessage("I couldn't hear any words. Press the button to try again.");
          else if (session.current) await startWakeSession();
          return;
        }
        setTranscript(text);
        if (kind === "wake" && isSleepCommand(text)) {
          endSession();
          setMessage("Voice session ended.");
          return;
        }
        if (onTranscript(text) === false) {
          setMessage("JARVIS is not connected yet. Try the voice command again.");
          if (kind === "wake" && session.current) await startWakeSession();
          return;
        }
        if (kind === "initial") {
          streamedText.current = "";
          speechRemainder.current = "";
          session.current = true;
          setSessionActive(true);
          void startWakeSession();
        } else if (session.current) await startWakeSession();
      } catch (error) {
        setMessage(error.message);
        if (kind === "wake" && session.current) await startWakeSession();
      } finally {
        setBusy(false);
      }
    };
    current.start();
    setRecording(true);
    if (kind === "wake") monitorForSpeech(stream, current);
  }

  function monitorForSpeech(stream, current) {
    try {
      const context = new AudioContext({ sampleRate: 16_000 });
      monitorContext.current = context;
      const analyser = context.createAnalyser();
      analyser.fftSize = 512;
      context.createMediaStreamSource(stream).connect(analyser);
      const samples = new Uint8Array(analyser.fftSize);
      let speechStarted = false;
      let lastSpeechAt = Date.now();
      speechMonitor.current = setInterval(() => {
        analyser.getByteTimeDomainData(samples);
        let energy = 0;
        for (const sample of samples) {
          const value = (sample - 128) / 128;
          energy += value * value;
        }
        if (Math.sqrt(energy / samples.length) > 0.018) {
          speechStarted = true;
          lastSpeechAt = Date.now();
        } else if (speechStarted && Date.now() - lastSpeechAt >= SPEECH_STOP_MS && current.state === "recording") current.stop();
      }, 100);
    } catch {
      // The hard recording limit still protects browsers without Web Audio analysis support.
    }
  }

  async function beginInitialCapture() {
    setMessage("");
    try {
      beginCapture(await microphone.start(), "initial");
      setMessage("Listening. Press Stop recording when your first command is complete.");
    } catch {
      setMessage("Microphone access is unavailable. Check browser permission and try again.");
    }
  }

  function beginWakeCommand() {
    if (!session.current || busy || recording) return;
    stopSpeech(); // Wake detection is the barge-in signal for current local playback.
    onInterrupt();
    const listener = wakeListener.current;
    if (!listener) return;
    listener.stop({ stopTracks: false });
    wakeListener.current = null;
    beginCapture(listener.stream, "wake");
    setMessage("Hey JARVIS heard. Say a command (or “go to sleep, JARVIS”).");
    commandTimer.current = setTimeout(() => {
      if (recorder.current?.state === "recording") recorder.current.stop();
    }, MAX_COMMAND_MS);
  }

  const speak = useCallback(async (text) => {
    if (!features.text_to_speech || !text) return;
    const generation = speechGeneration.current;
    try {
      const blob = await api.synthesizeSpeech(text, { voiceId, speed });
      if (generation !== speechGeneration.current) return;
      setLastSpoken(text);
      await playAudio(blob, speed);
    } catch (error) {
      setMessage(error.message);
    }
  }, [api, features.text_to_speech, playAudio, speed, voiceId]);

  const pumpSpeechQueue = useCallback(async () => {
    if (speechPumpRunning.current) return;
    speechPumpRunning.current = true;
    const generation = speechGeneration.current;
    try {
      while (speechQueue.current.length && generation === speechGeneration.current && session.current) await speak(speechQueue.current.shift());
    } finally {
      speechPumpRunning.current = false;
      if (speechQueue.current.length && generation === speechGeneration.current && session.current) void pumpSpeechQueue();
    }
  }, [speak]);

  useEffect(() => {
    if (!sessionActive || !features.text_to_speech) return;
    if (generating && streamingText !== null) {
      const delta = streamingText.startsWith(streamedText.current) ? streamingText.slice(streamedText.current.length) : streamingText;
      if (!streamingText.startsWith(streamedText.current)) speechRemainder.current = "";
      streamedText.current = streamingText;
      const parsed = takeCompleteSentences(speechRemainder.current + delta);
      speechRemainder.current = parsed.remainder;
      speechQueue.current.push(...parsed.sentences);
    } else if (!generating && speechRemainder.current.trim()) {
      speechQueue.current.push(speechRemainder.current.trim());
      speechRemainder.current = "";
      streamedText.current = "";
    }
    if (speechQueue.current.length) void pumpSpeechQueue();
  }, [sessionActive, features.text_to_speech, generating, streamingText, lastReply, pumpSpeechQueue]);

  const voices = features.voices ?? [];
  const languages = [...new Set(voices.map((voice) => voice.language))];
  const languageVoices = voices.filter((voice) => voice.language === language);
  const speaking = playback.playing;

  return (
    <div className="space-y-2 px-4 py-2">
      <div className="flex flex-wrap items-center gap-2">
        {!sessionActive ? (
          <button type="button" onClick={() => recording ? recorder.current?.stop() : void beginInitialCapture()} disabled={!features.speech_to_text || busy} aria-pressed={recording} className="rounded border border-hud-secondary px-3 py-1 text-sm disabled:opacity-50">
            {recording ? "Stop recording" : busy ? "Processing voice…" : "Start voice session"}
          </button>
        ) : (
          <>
            <button type="button" onClick={() => recording ? recorder.current?.stop() : beginWakeCommand()} disabled={busy} className="rounded border border-hud-secondary px-3 py-1 text-sm disabled:opacity-50">{recording ? "Stop command" : "Push to talk"}</button>
            <button type="button" onClick={endSession} className="rounded border border-hud-secondary px-3 py-1 text-sm">Stop listening</button>
          </>
        )}
        <button type="button" onClick={playback.toggleMute} disabled={!speaking} aria-pressed={playback.muted} className="rounded border border-hud-secondary px-3 py-1 text-sm disabled:opacity-50">{playback.muted ? "Unmute" : "Mute"}</button>
        <button type="button" onClick={playback.pause} disabled={!speaking} className="rounded border border-hud-secondary px-3 py-1 text-sm disabled:opacity-50">{playback.paused ? "Resume" : "Pause"}</button>
        <button type="button" onClick={stopSpeech} disabled={!speaking && !speechQueue.current.length} className="rounded border border-hud-secondary px-3 py-1 text-sm disabled:opacity-50">Stop speech</button>
        <button type="button" onClick={() => void speak(lastSpoken || lastReply)} disabled={!features.text_to_speech || speaking || !(lastSpoken || lastReply)} className="rounded border border-hud-secondary px-3 py-1 text-sm disabled:opacity-50">Repeat</button>
        {languages.length > 0 && <label className="text-sm">Language <select aria-label="Voice language" value={language} onChange={(event) => { const next = event.target.value; setLanguage(next); setVoiceId(voices.find((voice) => voice.language === next)?.id ?? ""); }} className="rounded border border-hud-secondary bg-hud-bg px-2 py-1">{languages.map((item) => <option key={item} value={item}>{item}</option>)}</select></label>}
        {languageVoices.length > 0 && <label className="text-sm">Voice <select aria-label="Voice" value={voiceId} onChange={(event) => setVoiceId(event.target.value)} className="rounded border border-hud-secondary bg-hud-bg px-2 py-1">{languageVoices.map((voice) => <option key={voice.id} value={voice.id}>{voice.name || voice.id}</option>)}</select></label>}
        <label className="text-sm">Speed <input aria-label="Speech speed" type="range" min="0.5" max="2" step="0.1" value={speed} onChange={(event) => setSpeed(Number(event.target.value))} /><span className="ml-1">{speed.toFixed(1)}×</span></label>
      </div>
      <div className="flex flex-wrap items-center gap-4">
        <VoiceStateIndicator session={sessionActive} recording={recording} processing={busy} speaking={speaking} />
        <VoiceWaveform analyser={playback.analyser} active={speaking && !playback.muted} />
      </div>
      {transcript && <p className="text-sm text-hud-muted"><strong className="text-hud-text">You said:</strong> {transcript}</p>}
      {message && <p role="status" className="text-sm text-hud-muted">{message}</p>}
    </div>
  );
}
