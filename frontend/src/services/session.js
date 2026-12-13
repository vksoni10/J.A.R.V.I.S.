// Remembers who is logged in for the lifetime of this browser tab.
//
// The token lives in sessionStorage: it survives a page refresh but disappears when the tab is
// closed and is never shared with other tabs. (The trade-off: script running on the page could
// read it, which is why the backend uses short-lived tokens and the page loads no third-party
// scripts.) A copy is also kept in memory, so logging in still works if storage is blocked.

const KEY = "jarvis.session";

function isExpired(session) {
  return Boolean(session.expires_at) && Date.parse(session.expires_at) <= Date.now();
}

export function createSessionStore(storage = globalThis.sessionStorage) {
  const listeners = new Set();
  let memory = null;

  function removeFromStorage() {
    try {
      storage?.removeItem(KEY);
    } catch {
      /* storage unavailable: nothing to remove */
    }
  }

  function load() {
    if (memory && !isExpired(memory)) return memory;
    memory = null;
    try {
      const raw = storage?.getItem(KEY);
      if (!raw) return null;
      const value = JSON.parse(raw);
      if (!value || typeof value.token !== "string" || !value.user) return null;
      if (isExpired(value)) {
        removeFromStorage();
        return null;
      }
      memory = value;
      return value;
    } catch {
      return null;
    }
  }

  function notify(session) {
    for (const listener of [...listeners]) listener(session);
  }

  return {
    load,
    save(session) {
      memory = session;
      try {
        storage?.setItem(KEY, JSON.stringify(session));
      } catch {
        /* storage unavailable: the login lasts until the page is refreshed */
      }
      notify(session);
    },
    clear() {
      memory = null;
      removeFromStorage();
      notify(null);
    },
    subscribe(listener) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
  };
}
