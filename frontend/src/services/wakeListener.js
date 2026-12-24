const FRAME_SAMPLES = 1280; // 80 ms at 16 kHz; this is the openWakeWord input size.
const SOCKET_OPEN = 1;

export function defaultWakeUrl(ticket) {
  const protocol = globalThis.location.protocol === "https:" ? "wss:" : "ws:";
  return `${protocol}//${globalThis.location.host}/ws/voice/wake?ticket=${encodeURIComponent(ticket)}`;
}

function resampleTo16k(input, sourceRate) {
  if (sourceRate === 16_000) return input;
  const length = Math.floor(input.length * 16_000 / sourceRate);
  const output = new Float32Array(length);
  for (let i = 0; i < length; i += 1) output[i] = input[Math.floor(i * sourceRate / 16_000)];
  return output;
}

export async function startWakeListener({
  getTicket,
  onWake = () => {},
  onError = () => {},
  WebSocketImpl = globalThis.WebSocket,
  AudioContextImpl = globalThis.AudioContext,
  mediaDevices = navigator.mediaDevices,
  getStream = () => mediaDevices.getUserMedia({
    audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  }),
  stopStream = (stream) => stream.getTracks().forEach((track) => track.stop()),
} = {}) {
  const stream = await getStream();
  let context;
  let socket;
  let processor;
  let source;
  let muted;
  let paused = false;
  let stopped = false;
  let pending = new Float32Array();

  try {
    const ticket = await getTicket();
    socket = new WebSocketImpl(defaultWakeUrl(ticket));
    socket.binaryType = "arraybuffer";
    socket.onmessage = (event) => {
      try {
        const frame = JSON.parse(event.data);
        if (frame.type === "wake") onWake();
        else if (frame.type === "error") onError(new Error(frame.message));
      } catch {
        // Ignore malformed control frames; binary frames are sent only client to server.
      }
    };
    socket.onclose = (event) => {
      if (!stopped && event.code !== 1000) onError(new Error("Local wake listening disconnected."));
    };
    await new Promise((resolve, reject) => {
      socket.onopen = resolve;
      socket.onerror = () => reject(new Error("Could not connect to local wake listening."));
    });
    context = new AudioContextImpl({ sampleRate: 16_000 });
    await context.resume();
    source = context.createMediaStreamSource(stream);
    processor = context.createScriptProcessor(2048, 1, 1);
    muted = context.createGain();
    muted.gain.value = 0;
    processor.onaudioprocess = (event) => {
      if (paused || stopped || socket.readyState !== SOCKET_OPEN) return;
      const samples = resampleTo16k(event.inputBuffer.getChannelData(0), context.sampleRate);
      const joined = new Float32Array(pending.length + samples.length);
      joined.set(pending);
      joined.set(samples, pending.length);
      let offset = 0;
      while (joined.length - offset >= FRAME_SAMPLES) {
        const pcm = new Int16Array(FRAME_SAMPLES);
        for (let i = 0; i < FRAME_SAMPLES; i += 1) {
          pcm[i] = Math.max(-32768, Math.min(32767, Math.round(joined[offset + i] * 32767)));
        }
        socket.send(pcm.buffer);
        offset += FRAME_SAMPLES;
      }
      pending = joined.slice(offset);
    };
    source.connect(processor);
    processor.connect(muted);
    muted.connect(context.destination);
  } catch (error) {
    stopped = true;
    stopStream(stream);
    await context?.close();
    socket?.close();
    throw error;
  }

  return {
    stream,
    pause: () => { paused = true; },
    resume: () => { paused = false; },
    stop: ({ stopTracks = true } = {}) => {
      stopped = true;
      processor?.disconnect();
      source?.disconnect();
      muted?.disconnect();
      socket?.close(1000);
      void context?.close();
      if (stopTracks) stopStream(stream);
    },
  };
}
