import { describe, expect, it, vi } from "vitest";
import { createSessionStore } from "./session.js";

function fakeStorage(initial = {}) {
  const data = new Map(Object.entries(initial));
  return {
    data,
    getItem: (k) => (data.has(k) ? data.get(k) : null),
    setItem: (k, v) => void data.set(k, String(v)),
    removeItem: (k) => void data.delete(k),
  };
}

const future = () => new Date(Date.now() + 3600_000).toISOString();
const past = () => new Date(Date.now() - 3600_000).toISOString();
const session = (expires_at = future()) => ({ token: "jv_abc", expires_at, user: { username: "ada" } });

describe("session store", () => {
  it("starts empty", () => {
    expect(createSessionStore(fakeStorage()).load()).toBeNull();
  });

  it("saves and loads a login, also after a page refresh", () => {
    const storage = fakeStorage();
    createSessionStore(storage).save(session());
    const afterRefresh = createSessionStore(storage); // a new store reading the same storage
    expect(afterRefresh.load().user.username).toBe("ada");
  });

  it("forgets expired logins", () => {
    const storage = fakeStorage();
    createSessionStore(storage).save(session(past()));
    const store = createSessionStore(storage);
    expect(store.load()).toBeNull();
    expect(storage.data.size).toBe(0);
  });

  it("ignores damaged saved data", () => {
    for (const junk of ["not json", "null", '{"token": 5}', '{"token": "x"}']) {
      expect(createSessionStore(fakeStorage({ "jarvis.session": junk })).load()).toBeNull();
    }
  });

  it("clear() removes the login", () => {
    const storage = fakeStorage();
    const store = createSessionStore(storage);
    store.save(session());
    store.clear();
    expect(store.load()).toBeNull();
    expect(storage.data.size).toBe(0);
  });

  it("tells subscribers about every change, until they unsubscribe", () => {
    const store = createSessionStore(fakeStorage());
    const listener = vi.fn();
    const unsubscribe = store.subscribe(listener);
    store.save(session());
    store.clear();
    expect(listener.mock.calls.map(([value]) => value && value.token)).toEqual(["jv_abc", null]);
    unsubscribe();
    store.save(session());
    expect(listener).toHaveBeenCalledTimes(2);
  });

  it("still works for this visit when storage is blocked", () => {
    const blocked = {
      getItem: () => { throw new Error("blocked"); },
      setItem: () => { throw new Error("blocked"); },
      removeItem: () => { throw new Error("blocked"); },
    };
    const store = createSessionStore(blocked);
    store.save(session());
    expect(store.load().token).toBe("jv_abc");
    store.clear();
    expect(store.load()).toBeNull();
  });
});
