import { describe, expect, it, vi } from "vitest";
import { defaultWakeUrl, startWakeListener } from "./wakeListener.js";

describe("local wake listener URL", () => {
  it("uses the authenticated local WebSocket endpoint and encodes the ticket", () => {
    expect(defaultWakeUrl("ticket / one")).toBe(
      `${globalThis.location.protocol === "https:" ? "wss:" : "ws:"}//${globalThis.location.host}/ws/voice/wake?ticket=ticket%20%2F%20one`,
    );
  });

  it("sends fixed-size local PCM frames and stops the microphone with the session", async () => {
    let socket;
    let processor;
    const track = { stop: vi.fn() };
    class FakeSocket {
      readyState = 0;
      sent = [];
      constructor() {
        socket = this;
        setTimeout(() => { this.readyState = 1; this.onopen(); }, 0);
      }
      send(frame) { this.sent.push(frame); }
      close() { this.readyState = 3; this.onclose({ code: 1000 }); }
    }
    class FakeAudioContext {
      sampleRate = 16_000;
      async resume() {}
      async close() {}
      createMediaStreamSource() { return { connect() {}, disconnect() {} }; }
      createScriptProcessor() {
        processor = { connect() {}, disconnect() {}, onaudioprocess: null };
        return processor;
      }
      createGain() { return { gain: {}, connect() {}, disconnect() {} }; }
      get destination() { return {}; }
    }
    const listener = await startWakeListener({
      getTicket: async () => "one-time-ticket",
      WebSocketImpl: FakeSocket,
      AudioContextImpl: FakeAudioContext,
      mediaDevices: { getUserMedia: async () => ({ getTracks: () => [track] }) },
    });
    processor.onaudioprocess({ inputBuffer: { getChannelData: () => new Float32Array(2048).fill(0.2) } });
    expect(socket.sent).toHaveLength(1);
    expect(socket.sent[0].byteLength).toBe(2560);
    listener.stop();
    expect(track.stop).toHaveBeenCalledOnce();
  });
});
