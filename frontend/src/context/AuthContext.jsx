import { createContext, useContext, useEffect, useMemo, useState } from "react";
import { useServices } from "./ServicesContext.jsx";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const { api, sessionStore } = useServices();
  const [state, setState] = useState(() => {
    const saved = sessionStore.load();
    // A saved login is checked with the server before we trust it.
    return saved ? { status: "loading", user: saved.user } : { status: "anonymous", user: null };
  });

  // If the login disappears (logout, expiry, a 401 anywhere), go back to anonymous.
  useEffect(
    () =>
      sessionStore.subscribe((session) => {
        if (!session) setState({ status: "anonymous", user: null });
      }),
    [sessionStore],
  );

  useEffect(() => {
    if (state.status !== "loading") return undefined;
    let cancelled = false;
    api
      .me()
      .then((user) => {
        if (!cancelled) setState({ status: "authenticated", user });
      })
      .catch((error) => {
        if (cancelled) return;
        if (error.status === 401) sessionStore.clear();
        // Any other problem (server down): keep the saved login and let the page explain.
        else setState((current) => ({ ...current, status: "authenticated" }));
      });
    return () => {
      cancelled = true;
    };
  }, [api, sessionStore, state.status]);

  const value = useMemo(() => {
    async function start(request) {
      const result = await request();
      sessionStore.save({ token: result.token, expires_at: result.expires_at, user: result.user });
      setState({ status: "authenticated", user: result.user });
    }
    return {
      status: state.status, // loading | anonymous | authenticated
      user: state.user,
      login: (username, password) => start(() => api.login(username, password)),
      register: (username, password) => start(() => api.register(username, password)),
      async logout() {
        try {
          await api.logout();
        } catch {
          /* the login was already gone */
        }
        sessionStore.clear();
      },
    };
  }, [api, sessionStore, state]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside <AuthProvider>");
  return value;
}
