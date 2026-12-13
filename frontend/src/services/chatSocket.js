// The live connection to /ws/chat. Plain JavaScript (no React) so it is easy to test.
//
// Every connection needs a fresh single-use ticket, so a reconnect asks the server for a new one.

export const SOCKET_STATUS = {
  CONNECTING: "connecting",
  OPEN: "open",
  RECONNECTING: "reconnecting",
  CLOSED: "closed",
};

const OPEN_STATE = 1; // WebSocket.OPEN
const AUTH_EXPIRED_CODE = 4401; // the server's "your login is no longer valid"

export function defaultBuildUrl(ticket) {
  const protocol = globalThis.location.protocol === "https:" ? "wss:" : "ws:";
  return `${protocol}//${globalThis.location.host}/ws/chat?ticket=${encodeURIComponent(ticket)}`;
}

export function createChatSocket({
  getTicket,
  buildUrl = defaultBuildUrl,
  WebSocketImpl = globalThis.WebSocket,
  onFrame = () => {},
  onStatus = () => {},
  onAuthFailure = () => {},
  schedule = (fn, ms) => setTimeout(fn, ms),
  cancelSchedule = (handle) => clearTimeout(handle),
  delays = [500, 1000, 2000, 5000, 10000],
} = {}) {
  let socket = null;
  let status = SOCKET_STATUS.CLOSED;
  let attempt = 0;
  let timer = null;
  let stopped = true; // true once close() was called (or an auth failure ended things)
  let generation = 0; // lets stale async work notice it has been superseded

  function setStatus(next) {
    if (status !== next) {
      status = next;
      onStatus(next);
    }
  }

  function scheduleRetry() {
    setStatus(SOCKET_STATUS.RECONNECTING);
    const delay = delays[Math.min(attempt, delays.length - 1)];
    attempt += 1;
    timer = schedule(() => {
      timer = null;
      open();
    }, delay);
  }

  function failAuth(error) {
    stopped = true;
    setStatus(SOCKET_STATUS.CLOSED);
    onAuthFailure(error);
  }

  function handleMessage(data) {
    let frame;
    try {
      frame = JSON.parse(data);
    } catch {
      return; // ignore anything that is not JSON
    }
    if (!frame || typeof frame.type !== "string") return;
    if (frame.type === "ready") {
      attempt = 0;
      setStatus(SOCKET_STATUS.OPEN);
    }
    onFrame(frame);
  }

  async function open() {
    const mine = ++generation;
    stopped = false;
    setStatus(attempt === 0 ? SOCKET_STATUS.CONNECTING : SOCKET_STATUS.RECONNECTING);

    let ticket;
    try {
      ticket = await getTicket();
    } catch (error) {
      if (mine !== generation || stopped) return;
      if (error?.status === 401) failAuth(error);
      else scheduleRetry();
      return;
    }
    if (mine !== generation || stopped) return;

    let created;
    try {
      created = new WebSocketImpl(buildUrl(ticket));
    } catch {
      scheduleRetry();
      return;
    }
    socket = created;
    created.onmessage = (event) => handleMessage(event.data);
    created.onerror = () => {}; // a close event always follows
    created.onclose = (event) => {
      if (socket === created) socket = null;
      if (mine !== generation || stopped) return;
      if (event.code === AUTH_EXPIRED_CODE) failAuth(new Error("The login has expired."));
      else scheduleRetry();
    };
  }

  function send(frame) {
    if (!socket || status !== SOCKET_STATUS.OPEN || socket.readyState !== OPEN_STATE) return false;
    socket.send(JSON.stringify(frame));
    return true;
  }

  return {
    get status() {
      return status;
    },
    connect() {
      if (status !== SOCKET_STATUS.CLOSED) return;
      attempt = 0;
      open();
    },
    send,
    sendMessage: (content, conversationId = null) =>
      send({ type: "message", content, conversation_id: conversationId }),
    cancel: () => send({ type: "cancel" }),
    close() {
      stopped = true;
      generation += 1;
      if (timer !== null) {
        cancelSchedule(timer);
        timer = null;
      }
      if (socket) {
        const closing = socket;
        socket = null;
        try {
          closing.close(1000);
        } catch {
          /* already closed */
        }
      }
      setStatus(SOCKET_STATUS.CLOSED);
    },
  };
}
