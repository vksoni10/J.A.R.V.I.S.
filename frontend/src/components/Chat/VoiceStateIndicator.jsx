/** A visible and screen-reader-friendly summary of microphone and playback state. */
export default function VoiceStateIndicator({ session, recording, processing, speaking }) {
  const label = recording
    ? "Recording command"
    : processing
      ? "Transcribing locally"
      : speaking
        ? "JARVIS is speaking"
        : session
          ? "Listening for Hey JARVIS"
          : "Voice session off";
  return (
    <p role="status" className="text-sm text-hud-muted" aria-live="polite">
      <span aria-hidden="true" className={`mr-2 inline-block h-2 w-2 rounded-full ${session ? "bg-hud-accent" : "bg-hud-muted"}`} />
      {label}
    </p>
  );
}
