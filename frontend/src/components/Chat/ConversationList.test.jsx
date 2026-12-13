
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import ConversationList from "./ConversationList.jsx";

const conversations = [
  { id: 1, title: "Hash maps", updated_at: new Date().toISOString() },
  { id: 2, title: "Python tips", updated_at: new Date().toISOString() },
];

function setup(props = {}) {
  const handlers = {
    onSelect: vi.fn(),
    onNew: vi.fn(),
    onDelete: vi.fn(),
  };

  render(
    <ConversationList
      conversations={conversations}
      activeId={1}
      loaded
      {...handlers}
      {...props}
    />
  );

  return handlers;
}

describe("ConversationList", () => {
  it("is a labelled navigation region listing every conversation", () => {
    setup();

    expect(
      screen.getByRole("navigation", { name: "Conversations" })
    ).toBeInTheDocument();

    expect(
      screen.getByRole("button", { name: "Hash maps" })
    ).toBeInTheDocument();

    expect(
      screen.getByRole("button", { name: "Python tips" })
    ).toBeInTheDocument();
  });

  it("marks the open conversation for assistive technology", () => {
    setup();

    expect(
      screen.getByRole("button", { name: "Hash maps" })
    ).toHaveAttribute("aria-current", "page");

    expect(
      screen.getByRole("button", { name: "Python tips" })
    ).not.toHaveAttribute("aria-current");
  });

  it("selects a conversation and starts a new chat", async () => {
    const user = userEvent.setup();
    const { onSelect, onNew } = setup();

    await user.click(
      screen.getByRole("button", { name: "Python tips" })
    );

    expect(onSelect).toHaveBeenCalledWith(2);

    await user.click(
      screen.getByRole("button", { name: "New chat" })
    );

    expect(onNew).toHaveBeenCalledTimes(1);
  });

  it("asks before deleting, and focuses the safe choice", async () => {
    const user = userEvent.setup();
    const { onDelete } = setup();

    await user.click(
      screen.getByRole("button", {
        name: "Delete conversation: Hash maps",
      })
    );

    expect(
      screen.getByText(/Delete .Hash maps.\?/)
    ).toBeInTheDocument();

    expect(
      screen.getByRole("button", { name: "Cancel" })
    ).toHaveFocus();

    expect(onDelete).not.toHaveBeenCalled();

    await user.click(
      screen.getByRole("button", { name: "Yes, delete" })
    );

    expect(onDelete).toHaveBeenCalledWith(1);

    expect(
      screen.queryByRole("button", { name: "Yes, delete" })
    ).not.toBeInTheDocument();
  });

  it("lets you change your mind about deleting", async () => {
    const user = userEvent.setup();
    const { onDelete } = setup();

    await user.click(
      screen.getByRole("button", {
        name: "Delete conversation: Hash maps",
      })
    );

    await user.click(
      screen.getByRole("button", { name: "Cancel" })
    );

    expect(onDelete).not.toHaveBeenCalled();

    expect(
      screen.getByRole("button", { name: "Hash maps" })
    ).toBeInTheDocument();
  });

  it("explains the loading and empty states", () => {
    const { unmount } = render(
      <ConversationList
        conversations={[]}
        activeId={null}
        loaded={false}
        onSelect={vi.fn()}
        onNew={vi.fn()}
        onDelete={vi.fn()}
      />
    );

    expect(
      screen.getByText("Loading conversations…")
    ).toBeInTheDocument();

    unmount();

    render(
      <ConversationList
        conversations={[]}
        activeId={null}
        loaded
        onSelect={vi.fn()}
        onNew={vi.fn()}
        onDelete={vi.fn()}
      />
    );

    expect(
      screen.getByText("No conversations yet.")
    ).toBeInTheDocument();
  });
});
