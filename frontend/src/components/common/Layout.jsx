import { useAuth } from "../../context/AuthContext.jsx";
import { btnSecondary } from "../../styles/classes.js";
import DisplaySettings from "./DisplaySettings.jsx";
import SkipLink from "./SkipLink.jsx";
import { Link } from "react-router-dom";
import CapabilityBadge from "./CapabilityBadge.jsx";
import KeyboardShortcuts from "./KeyboardShortcuts.jsx";

/** The page frame: skip link, header with account and display controls, then the page. */
export default function Layout({ children }) {
  const { user, logout } = useAuth();
  return (
    <div className="flex h-dvh flex-col">
      <SkipLink />
      <header className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-hud-secondary px-4 py-2">
        <Link to="/" className="text-lg font-semibold tracking-widest text-hud-accent">JARVIS</Link>
        <nav aria-label="Main navigation" className="flex min-w-0 flex-1 flex-wrap items-center gap-2">
          {user && <Link to="/" aria-keyshortcuts="Alt+Shift+D" className={btnSecondary}>Dashboard</Link>}
          {user && <Link to="/chat" aria-keyshortcuts="Alt+Shift+C" className={btnSecondary}>Chat</Link>}
          {user && <Link to="/documents" className={btnSecondary}>Documents</Link>}
          {user && <Link to="/memory" className={btnSecondary}>Memory</Link>}
          {user && <Link to="/research" className={btnSecondary}>Research</Link>}
          {user && <Link to="/tasks" className={btnSecondary}>Tasks</Link>}
          {user && <Link to="/automation" className={btnSecondary}>Automation</Link>}
          {user && <Link to="/system" className={btnSecondary}>System</Link>}
          {user && <Link to="/logs" className={btnSecondary}>Logs</Link>}
          {user && <Link to="/feedback" className={btnSecondary}>Feedback</Link>}
          {user && <Link to="/knowledge" className={btnSecondary}>Knowledge</Link>}
          {user && <Link to="/graph" className={btnSecondary}>Graph</Link>}
          {user && <Link to="/plugins" className={btnSecondary}>Plugins</Link>}
          {user && <Link to="/data" className={btnSecondary}>Data &amp; privacy</Link>}
          {user && <Link to="/settings" aria-keyshortcuts="Alt+Shift+S" className={btnSecondary}>Settings</Link>}
        </nav>
        <div className="flex items-center gap-3">
          {user && <CapabilityBadge />}
          <KeyboardShortcuts signedIn={Boolean(user)} />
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
