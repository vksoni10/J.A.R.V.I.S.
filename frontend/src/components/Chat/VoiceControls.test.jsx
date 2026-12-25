import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import VoiceControls, { isSleepCommand, takeCompleteSentences } from "./VoiceControls.jsx";

describe("voice session stop phrase", () => {
  it("ends the session for spoken sleep or stop-listening commands", () => {
    expect(isSleepCommand("Go to sleep, JARVIS")).toBe(true);
    expect(isSleepCommand("please stop listening now")).toBe(true);
    expect(isSleepCommand("What time is it?")).toBe(false);
  });

  it("keeps incomplete streamed speech until sentence punctuation arrives", () => {
    expect(takeCompleteSentences("First sentence. Partial")).toEqual({
      sentences: ["First sentence."],
      remainder: "Partial",
    });
    expect(takeCompleteSentences(" response!")).toEqual({
      sentences: ["response!"],
      remainder: "",
    });
  });
});

describe("VoiceControls", () => {
  it("shows local voice controls only when the backend reports support", async () => {
    const api = {
      voiceStatus: vi.fn().mockResolvedValue({
        enabled: true,
        speech_to_text: true,
        text_to_speech: false,
      }),
    };
    render(<VoiceControls api={api} onTranscript={vi.fn()} lastReply="Hi" />);
    const start = screen.getByRole("button", { name: "Start voice session" });
    await waitFor(() => expect(start).toBeEnabled());
    expect(screen.getByRole("button", { name: "Repeat" })).toBeDisabled();
  });

  it("keeps controls disabled while local voice is disabled", async () => {
    const api = { voiceStatus: vi.fn().mockResolvedValue({ enabled: false }) };
    render(<VoiceControls api={api} onTranscript={vi.fn()} lastReply="" />);
    expect(await screen.findByRole("button", { name: "Start voice session" })).toBeDisabled();
  });

  it("lists only the backend's installed language and voice choices", async () => {
    const api = {
      voiceStatus: vi.fn().mockResolvedValue({
        enabled: true,
        speech_to_text: true,
        text_to_speech: true,
        voices: [{ id: "en_US-ljspeech-medium", language: "en_US", name: "ljspeech-medium" }],
      }),
    };
    render(<VoiceControls api={api} onTranscript={vi.fn()} lastReply="Hi" />);
    expect(await screen.findByRole("combobox", { name: "Voice language" })).toHaveValue("en_US");
    expect(screen.getByRole("combobox", { name: "Voice" })).toHaveValue("en_US-ljspeech-medium");
    expect(screen.getByRole("button", { name: "Repeat" })).toBeEnabled();
  });
});
