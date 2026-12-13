import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import ChatInput from "./ChatInput.jsx";

const box = () => screen.getByRole("textbox", { name: "Message JARVIS" });

describe("ChatInput", () => {
  it("has a labelled message box and a Send button that waits for text", () => {
    render(<ChatInput onSend={vi.fn()} onStop={vi.fn()} />);
    expect(box()).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
  });

  it("sends trimmed text on Enter and clears the box", async () => {
    const user = userEvent.setup();
    const onSend = vi.fn(() => true);
    render(<ChatInput onSend={onSend} onStop={vi.fn()} />);
    await user.type(box(), "  hello there  {Enter}");
    expect(onSend).toHaveBeenCalledWith("hello there");
    expect(box()).toHaveValue("");
  });

  it("sends with the Send button too", async () => {
    const user = userEvent.setup();
    const onSend = vi.fn(() => true);
    render(<ChatInput onSend={onSend} onStop={vi.fn()} />);
    await user.type(box(), "hi");
    await user.click(screen.getByRole("button", { name: "Send" }));
    expect(onSend).toHaveBeenCalledWith("hi");
  });

  it("starts a new line on Shift+Enter instead of sending", async () => {
    const user = userEvent.setup();
    const onSend = vi.fn(() => true);
    render(<ChatInput onSend={onSend} onStop={vi.fn()} />);
    await user.type(box(), "line one{Shift>}{Enter}{/Shift}line two");
    expect(onSend).not.toHaveBeenCalled();
    expect(box()).toHaveValue("line one\nline two");
  });

  it("does not send blank messages", async () => {
    const user = userEvent.setup();
    const onSend = vi.fn(() => true);
    render(<ChatInput onSend={onSend} onStop={vi.fn()} />);
    await user.type(box(), "   {Enter}");
    expect(onSend).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
  });

  it("keeps the text when the message could not be sent", async () => {
    const user = userEvent.setup();
    render(<ChatInput onSend={vi.fn(() => false)} onStop={vi.fn()} />);
    await user.type(box(), "important{Enter}");
    expect(box()).toHaveValue("important");
  });

  it("offers Stop while a reply is being written, and Escape stops it too", async () => {
    const user = userEvent.setup();
    const onStop = vi.fn();
    render(<ChatInput onSend={vi.fn()} onStop={onStop} generating />);
    expect(screen.queryByRole("button", { name: "Send" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Stop" }));
    expect(onStop).toHaveBeenCalledTimes(1);
    await user.click(box());
    await user.keyboard("{Escape}");
    expect(onStop).toHaveBeenCalledTimes(2);
  });

  it("does not send while a reply is being written", async () => {
    const user = userEvent.setup();
    const onSend = vi.fn(() => true);
    render(<ChatInput onSend={onSend} onStop={vi.fn()} generating />);
    await user.type(box(), "another{Enter}");
    expect(onSend).not.toHaveBeenCalled();
  });

  it("explains why sending is unavailable, and still lets you type", async () => {
    const user = userEvent.setup();
    render(<ChatInput onSend={vi.fn()} onStop={vi.fn()} disabledReason="Connecting to JARVIS…" />);
    await user.type(box(), "typing ahead");
    expect(box()).toHaveValue("typing ahead");
    expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
    expect(screen.getByText(/Connecting to JARVIS/)).toBeInTheDocument();
  });

  it("refuses messages over the server's limit and says so", () => {
    render(<ChatInput onSend={vi.fn()} onStop={vi.fn()} />);
    fireEvent.change(box(), { target: { value: "x".repeat(20001) } });
    expect(screen.getByRole("alert")).toHaveTextContent("too long");
    expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
  });
});
