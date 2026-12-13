import { useEffect, useRef, useState } from "react";
import { Navigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext.jsx";
import { useServices } from "../context/ServicesContext.jsx";
import { usePageTitle } from "../hooks/usePageTitle.js";
import { btnPrimary, btnSecondary, inputClass } from "../styles/classes.js";

function describeError(error) {
  return { message: error?.message ?? "Something went wrong.", problems: error?.details?.problems ?? [] };
}

export default function LoginPage() {
  const { api } = useServices();
  const { status, login, register } = useAuth();
  const [info, setInfo] = useState(null); // { has_users, registration_open }
  const [mode, setMode] = useState("login");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const usernameRef = useRef(null);

  const registering = mode === "register";
  usePageTitle(registering ? "Create account" : "Log in");

  useEffect(() => {
    let cancelled = false;
    api
      .authStatus()
      .then((result) => {
        if (cancelled) return;
        setInfo(result);
        if (!result.has_users) setMode("register"); // first run: there is nobody to log in as
      })
      .catch((failure) => {
        if (!cancelled) setError(describeError(failure));
      });
    return () => {
      cancelled = true;
    };
  }, [api]);

  useEffect(() => {
    usernameRef.current?.focus();
  }, [mode]);

  if (status === "authenticated") return <Navigate to="/" replace />;

  async function onSubmit(event) {
    event.preventDefault();
    setError(null);
    if (registering && password !== confirm) {
      setError({ message: "The two passwords do not match.", problems: [] });
      return;
    }
    setBusy(true);
    try {
      await (registering ? register : login)(username.trim(), password);
    } catch (failure) {
      setError(describeError(failure));
    } finally {
      setBusy(false);
    }
  }

  function switchMode(next) {
    setMode(next);
    setError(null);
    setPassword("");
    setConfirm("");
  }

  const canRegister = Boolean(info?.has_users && info?.registration_open);

  return (
    <div className="mx-auto flex h-full max-w-md flex-col justify-center px-4 py-8">
      <h1 className="text-2xl font-semibold">
        {registering ? "Create your account" : "Log in to JARVIS"}
      </h1>
      <p className="mt-2 text-hud-muted">
        {registering
          ? info && !info.has_users
            ? "This is the first account on this computer, so it becomes the administrator."
            : "Choose a username and a password of at least 10 characters."
          : "Your assistant runs privately on this computer."}
      </p>

      <form onSubmit={onSubmit} noValidate className="mt-6 space-y-4">
        {error && (
          <div role="alert" className="rounded-md border border-hud-danger px-3 py-2 text-hud-danger">
            <p>{error.message}</p>
            {error.problems.length > 0 && (
              <ul className="mt-1 list-disc pl-5">
                {error.problems.map((problem) => (
                  <li key={problem}>{problem}</li>
                ))}
              </ul>
            )}
          </div>
        )}

        <div>
          <label htmlFor="username" className="mb-1 block text-sm font-medium">
            Username
          </label>
          <input
            id="username"
            ref={usernameRef}
            className={inputClass}
            type="text"
            autoComplete="username"
            autoCapitalize="none"
            spellCheck={false}
            required
            value={username}
            onChange={(event) => setUsername(event.target.value)}
          />
        </div>

        <div>
          <label htmlFor="password" className="mb-1 block text-sm font-medium">
            Password
          </label>
          <input
            id="password"
            className={inputClass}
            type="password"
            autoComplete={registering ? "new-password" : "current-password"}
            required
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </div>

        {registering && (
          <div>
            <label htmlFor="confirm" className="mb-1 block text-sm font-medium">
              Confirm password
            </label>
            <input
              id="confirm"
              className={inputClass}
              type="password"
              autoComplete="new-password"
              required
              value={confirm}
              onChange={(event) => setConfirm(event.target.value)}
            />
          </div>
        )}

        <button type="submit" disabled={busy || !username.trim() || !password} className={`${btnPrimary} w-full`}>
          {busy ? "Please wait…" : registering ? "Create account" : "Log in"}
        </button>
      </form>

      <div className="mt-4">
        {!registering && canRegister && (
          <button type="button" onClick={() => switchMode("register")} className={btnSecondary}>
            Create an account
          </button>
        )}
        {registering && info?.has_users && (
          <button type="button" onClick={() => switchMode("login")} className={btnSecondary}>
            I already have an account
          </button>
        )}
        {!registering && info?.has_users && !info.registration_open && (
          <p className="text-sm text-hud-muted">New accounts are turned off on this computer.</p>
        )}
      </div>
    </div>
  );
}
