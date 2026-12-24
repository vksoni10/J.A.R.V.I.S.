import { useCallback, useEffect, useRef } from "react";

const AUDIO_CONSTRAINTS = {
  channelCount: 1,
  echoCancellation: true,
  noiseSuppression: true,
  autoGainControl: true,
};

/** Owns the browser mic tracks so every voice route can stop its session cleanly. */
export function useMicrophone() {
  const streams = useRef(new Set());

  const start = useCallback(async () => {
    if (!navigator.mediaDevices?.getUserMedia) throw new Error("Microphone capture is unavailable.");
    const stream = await navigator.mediaDevices.getUserMedia({ audio: AUDIO_CONSTRAINTS });
    streams.current.add(stream);
    return stream;
  }, []);

  const stop = useCallback((stream) => {
    stream?.getTracks().forEach((track) => track.stop());
    streams.current.delete(stream);
  }, []);

  useEffect(() => () => {
    streams.current.forEach((stream) => stream.getTracks().forEach((track) => track.stop()));
    streams.current.clear();
  }, []);

  return { start, stop };
}
