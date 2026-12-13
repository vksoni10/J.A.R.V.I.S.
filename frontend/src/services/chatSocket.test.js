import { describe, expect, it } from "vitest";
import { createChatSocket, SOCKET_STATUS } from "./chatSocket.js";

class FakeSocket {
  static instances = [];
  constructor(url) {
    this.url = url;
    this.readyState = 1;
    this.sent = [];
    this.closedWith = null;
    FakeSocket.instances.push(this);
  }
  send(data) { this.sent.push(JSON.parse(data)); }
  close(code) { this.closedWith = code; this.readyState = 3; }
  receive(frame) { this.onmessage({ data: typeof frame === "string" ? frame : JSON.stringify(frame) }); }
  drop(code = 1006) { this.readyState = 3; this.onclose({ code }); }
}

const flush = () => new Promise((resolve) => setTimeout(resolve, 0));

function setup(overrides = {}) {
  FakeSocket.instances = [];
  const timers = [];
  let tickets = 0;
  const events = { frames: [], statuses: [], authFailures: 0 };
  const socket = createChatSocket({
    getTicket: overrides.getTicket ?? (async () => `ticket-${++tickets}`),
    buildUrl: (ticket) => `ws://test/ws/chat?ticket=${ticket}`,
    WebSocketImpl: FakeSocket,
    onFrame: (frame) => events.frames.push(frame),
    onStatus: (status) => events.statuses.push(status),
    onAuthFailure: () => { events.authFailures += 1; },
    schedule: (fn, ms) => { timers.push({ fn, ms, cancelled: false }); return timers.length - 1; },
    cancelSchedule: (handle) => { timers[handle].cancelled = true; },
  });
  const runTimer = async () => {
    const timer = timers.find((t) => !t.cancelled && !t.ran);
    timer.ran = true;
    timer.fn();
    await flush();
  };
  return { socket, events, timers, runTimer, latest: () => FakeSocket.instances.at(-1) };
}

async function connected(context) {
  context.socket.connect();
  await flush();
  context.latest().receive({ type: "ready", user: "ada" });
}

describe("connecting", () => {
  it("asks for a ticket, opens the socket with it, and is open once the server says ready", async () => {
    const context = setup();
    context.socket.connect();
    await flush();
    expect(context.latest().url).toBe("ws://test/ws/chat?ticket=ticket-1");
    expect(context.socket.status).toBe(SOCKET_STATUS.CONNECTING);
    context.latest().receive({ type: "ready", user: "ada" });
    expect(context.socket.status).toBe(SOCKET_STATUS.OPEN);
    expect(context.events.statuses).toEqual(["connecting", "open"]);
    expect(context.events.frames).toEqual([{ type: "ready", user: "ada" }]);
  });

  it("passes every frame on and ignores junk", async () => {
    const context = setup();
    await connected(context);
    context.latest().receive({ type: "token", content: "Hi" });
    context.latest().receive("not json");
    context.latest().receive("[1, 2]");
    context.latest().receive({ no_type: true });
    expect(context.events.frames.map((f) => f.type)).toEqual(["ready", "token"]);
  });
});

describe("sending", () => {
  it("refuses to send until the connection is ready", async () => {
    const context = setup();
    expect(context.socket.sendMessage("hi")).toBe(false);
    context.socket.connect();
    await flush();
    expect(context.socket.sendMessage("hi")).toBe(false); // opened but not ready yet
    context.latest().receive({ type: "ready" });
    expect(context.socket.sendMessage("hi", 7)).toBe(true);
    expect(context.latest().sent).toEqual([{ type: "message", content: "hi", conversation_id: 7 }]);
  });

  it("starts a new conversation when no id is given, and can cancel", async () => {
    const context = setup();
    await connected(context);
    context.socket.sendMessage("first question");
    context.socket.cancel();
    expect(context.latest().sent).toEqual([
      { type: "message", content: "first question", conversation_id: null },
      { type: "cancel" },
    ]);
  });
});

describe("reconnecting", () => {
  it("reconnects with a fresh ticket after an unexpected drop", async () => {
    const context = setup();
    await connected(context);
    context.latest().drop(1006);
    expect(context.socket.status).toBe(SOCKET_STATUS.RECONNECTING);
    expect(context.timers[0].ms).toBe(500);
    await context.runTimer();
    expect(FakeSocket.instances).toHaveLength(2);
    expect(context.latest().url).toContain("ticket-2");
    context.latest().receive({ type: "ready" });
    expect(context.socket.status).toBe(SOCKET_STATUS.OPEN);
  });

  it("waits longer after each failed attempt, and starts over after a success", async () => {
    const context = setup();
    context.socket.connect();
    await flush();
    for (let i = 0; i < 3; i += 1) {
      context.latest().drop(1006);
      await context.runTimer();
    }
    expect(context.timers.map((t) => t.ms)).toEqual([500, 1000, 2000]);
    context.latest().receive({ type: "ready" });
    context.latest().drop(1006);
    expect(context.timers.at(-1).ms).toBe(500);
  });

  it("retries when the ticket request fails for a reason other than login", async () => {
    let calls = 0;
    const getTicket = async () => {
      calls += 1;
      if (calls === 1) throw Object.assign(new Error("offline"), { status: 0 });
      return "ticket-ok";
    };
    const context = setup({ getTicket });
    context.socket.connect();
    await flush();
    expect(context.socket.status).toBe(SOCKET_STATUS.RECONNECTING);
    await context.runTimer();
    expect(context.latest().url).toContain("ticket-ok");
  });
});

describe("expired logins", () => {
  it("stops and reports when the server closes with 4401", async () => {
    const context = setup();
    await connected(context);
    context.latest().drop(4401);
    expect(context.events.authFailures).toBe(1);
    expect(context.socket.status).toBe(SOCKET_STATUS.CLOSED);
    expect(context.timers).toHaveLength(0);
  });

  it("stops and reports when the ticket request is refused", async () => {
    const context = setup({ getTicket: async () => { throw Object.assign(new Error("no"), { status: 401 }); } });
    context.socket.connect();
    await flush();
    expect(context.events.authFailures).toBe(1);
    expect(context.socket.status).toBe(SOCKET_STATUS.CLOSED);
  });
});

describe("closing", () => {
  it("closes the socket and never reconnects afterwards", async () => {
    const context = setup();
    await connected(context);
    const live = context.latest();
    context.socket.close();
    expect(live.closedWith).toBe(1000);
    expect(context.socket.status).toBe(SOCKET_STATUS.CLOSED);
    live.drop(1006); // a late close event must not trigger a retry
    expect(context.timers).toHaveLength(0);
  });

  it("cancels a pending retry", async () => {
    const context = setup();
    await connected(context);
    context.latest().drop(1006);
    context.socket.close();
    expect(context.timers[0].cancelled).toBe(true);
  });

  it("ignores a ticket that arrives after close()", async () => {
    let release;
    const getTicket = () => new Promise((resolve) => { release = resolve; });
    const context = setup({ getTicket });
    context.socket.connect();
    context.socket.close();
    release("late-ticket");
    await flush();
    expect(FakeSocket.instances).toHaveLength(0);
  });

  it("can connect again after being closed", async () => {
    const context = setup();
    await connected(context);
    context.socket.close();
    await connected(context);
    expect(context.socket.status).toBe(SOCKET_STATUS.OPEN);
    expect(FakeSocket.instances).toHaveLength(2);
  });
});
