import { useCallback, useRef, useState } from "react";

/** Manages local WAV playback, transport controls, and analyser data for the waveform. */
export function useAudioPlayback() {
  const audio = useRef(null);
  const objectUrl = useRef(null);
  const finish = useRef(null);
  const context = useRef(null);
  const [playing, setPlaying] = useState(false);
  const [paused, setPaused] = useState(false);
  const [muted, setMuted] = useState(false);
  const [analyser, setAnalyser] = useState(null);

  const stop = useCallback(() => {
    audio.current?.pause();
    finish.current?.();
  }, []);

  const play = useCallback(async (blob, speed = 1) => {
    stop();
    const url = URL.createObjectURL(blob);
    const element = new Audio(url);
    element.muted = muted;
    element.playbackRate = speed;
    audio.current = element;
    objectUrl.current = url;
    try {
      if (globalThis.AudioContext) {
        const audioContext = new AudioContext();
        const meter = audioContext.createAnalyser();
        meter.fftSize = 128;
        audioContext.createMediaElementSource(element).connect(meter);
        meter.connect(audioContext.destination);
        context.current = audioContext;
        setAnalyser(meter);
        await audioContext.resume();
      }
    } catch {
      setAnalyser(null);
    }

    return new Promise((resolve) => {
      let settled = false;
      const done = () => {
        if (settled) return;
        settled = true;
        element.onended = null;
        element.onerror = null;
        if (audio.current === element) audio.current = null;
        if (objectUrl.current === url) objectUrl.current = null;
        URL.revokeObjectURL(url);
        void context.current?.close();
        context.current = null;
        setAnalyser(null);
        setPlaying(false);
        setPaused(false);
        finish.current = null;
        resolve();
      };
      finish.current = done;
      element.onended = done;
      element.onerror = done;
      setPlaying(true);
      element.play().catch(done);
    });
  }, [muted, stop]);

  const pause = useCallback(() => {
    if (!audio.current) return;
    if (audio.current.paused) {
      void audio.current.play();
      setPaused(false);
    } else {
      audio.current.pause();
      setPaused(true);
    }
  }, []);

  const toggleMute = useCallback(() => {
    setMuted((value) => {
      if (audio.current) audio.current.muted = !value;
      return !value;
    });
  }, []);

  return { play, pause, stop, toggleMute, playing, paused, muted, analyser };
}
