import { useAuth } from "../../context/AuthContext.jsx";
import { btnSecondary } from "../../styles/classes.js";
import DisplaySettings from "./DisplaySettings.jsx";
import SkipLink from "./SkipLink.jsx";
import { Link } from "react-router-dom";

/** The page frame: skip link, header with account and display controls, then the page. */
export default function Layout({ children }) {
  const { user, logout } = useAuth();
  return (
    <div className="flex h-dvh flex-col">
      <SkipLink />
      <header className="flex items-center justify-between gap-3 border-b border-hud-secondary px-4 py-2">
        <p className="text-lg font-semibold tracking-widest text-hud-accent">JARVIS</p>
        <div className="flex items-center gap-3">
          {user && <Link to="/" className={btnSecondary}>Chat</Link>}
          {user && <Link to="/documents" className={btnSecondary}>Documents</Link>}
          {user && <Link to="/memory" className={btnSecondary}>Memory</Link>}
          {user && <Link to="/research" className={btnSecondary}>Research</Link>}
          {user && <Link to="/tasks" className={btnSecondary}>Tasks</Link>}
          {user && <Link to="/automation" className={btnSecondary}>Automation</Link>}
          <DisplaySettings />
          {user && (
            <>
              <span className="hidden text-sm text-hud-muted sm:inline">
                Signed in as <strong className="font-semibold text-hud-text">{user.username}</strong>
              </span>
              <button type="button" onClick={logout} className={btnSecondary}>
                Log out
              </button>
            </>
          )}
        </div>
      </header>
      <main id="main" tabIndex={-1} className="min-h-0 flex-1 outline-none">
        {children}
      </main>
    </div>
  );
}
