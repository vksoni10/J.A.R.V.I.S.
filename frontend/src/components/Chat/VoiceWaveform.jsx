import { useEffect, useRef } from "react";

/** Draws the live playback waveform from the browser's local Web Audio analyser. */
export default function VoiceWaveform({ analyser, active }) {
  const canvas = useRef(null);

  useEffect(() => {
    if (!analyser || !active || !canvas.current) return undefined;
    const element = canvas.current;
    const context = element.getContext("2d");
    if (!context) return undefined;
    const samples = new Uint8Array(analyser.fftSize);
    let handle = 0;
    const draw = () => {
      analyser.getByteTimeDomainData(samples);
      const { width, height } = element;
      context.clearRect(0, 0, width, height);
      context.strokeStyle = "#5eead4";
      context.lineWidth = 2;
      context.beginPath();
      const slice = width / samples.length;
      for (let i = 0; i < samples.length; i += 1) {
        const x = i * slice;
        const y = (samples[i] / 255) * height;
        if (i === 0) context.moveTo(x, y);
        else context.lineTo(x, y);
      }
      context.stroke();
      handle = requestAnimationFrame(draw);
    };
    draw();
    return () => {
      cancelAnimationFrame(handle);
      context.clearRect(0, 0, element.width, element.height);
    };
  }, [analyser, active]);

  if (!analyser || !active) return null;

  return (
    <canvas
      ref={canvas}
      width="320"
      height="64"
      role="img"
      aria-label={active ? "Live speech waveform" : "Speech waveform idle"}
      className="h-12 w-full max-w-sm rounded border border-hud-secondary bg-hud-bg"
    />
  );
}
