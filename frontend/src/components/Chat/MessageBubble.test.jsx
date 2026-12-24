import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import MessageBubble from "./MessageBubble.jsx";

describe("MessageBubble", () => {
  it("labels who said it", () => {
    render(<MessageBubble messageRole="user" content="hi" />);
    expect(screen.getByLabelText("You said")).toBeInTheDocument();
    render(<MessageBubble messageRole="assistant" content="hello" />);
    expect(screen.getByLabelText("JARVIS said")).toBeInTheDocument();
  });

  it("shows your own text exactly as typed, never as markup", () => {
    const { container } = render(<MessageBubble messageRole="user" content="<b>not bold</b> & more" />);
    expect(screen.getByText("<b>not bold</b> & more")).toBeInTheDocument();
    expect(container.querySelector("b")).toBeNull();
  });

  it("renders the assistant's Markdown", () => {
    const content = "**bold** words\n\n- one\n- two\n\n```js\nconst a = 1;\n```";
    const { container } = render(<MessageBubble messageRole="assistant" content={content} />);
    expect(screen.getByText("bold").tagName).toBe("STRONG");
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
    const block = container.querySelector("pre");
    expect(block).toHaveTextContent("const a = 1;");
    expect(block).toHaveAttribute("tabindex", "0"); // scrollable code is reachable by keyboard
  });

  it("never renders raw HTML from a reply", () => {
    const content = 'Hello <img src=x onerror="alert(1)"> <script>alert(1)</script> <iframe src="x"></iframe>';
    const { container } = render(<MessageBubble messageRole="assistant" content={content} />);
    for (const tag of ["img", "script", "iframe"]) expect(container.querySelector(tag)).toBeNull();
  });

  it("opens links safely in a new tab and drops script links", () => {
    const { container } = render(
      <MessageBubble messageRole="assistant" content="[site](https://example.com) and [bad](javascript:alert(1))" />,
    );
    const link = screen.getByRole("link", { name: "site" });
    expect(link).toHaveAttribute("href", "https://example.com");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link.getAttribute("rel")).toContain("noreferrer");
    expect(container.querySelector('a[href^="javascript"]')).toBeNull();
  });

  it("shows a thinking indicator before the first word arrives", () => {
    const { container } = render(<MessageBubble messageRole="assistant" content="" streaming />);
    expect(container.querySelector(".typing")).not.toBeNull();
  });

  it("shows nothing extra for an empty finished message", () => {
    const { container } = render(<MessageBubble messageRole="assistant" content="" />);
    expect(container.querySelector(".typing")).toBeNull();
  });

  it("saves feedback and opens the matching answer trace", async () => {
    const user = userEvent.setup();
    const onExplain = vi.fn();
    const onRate = vi.fn(async () => {});
    render(<MessageBubble messageId={17} messageRole="assistant" content="hello" onExplain={onExplain} onRate={onRate} />);
    await user.click(screen.getByRole("button", { name: "Helpful" }));
    expect(onRate).toHaveBeenCalledWith(17, "up");
    expect(await screen.findByText("Feedback saved")).toHaveAttribute("role", "status");
    await user.click(screen.getByRole("button", { name: "Explain" }));
    expect(onExplain).toHaveBeenCalledWith(17);
  });
});
