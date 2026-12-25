import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { btnSecondary } from "../../styles/classes.js";

const ROUTES = { d: "/", c: "/chat", s: "/settings" };

function isEditing(target) {
  return target instanceof HTMLElement && (
    target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)
  );
}

/** Keeps the app's supported keyboard shortcuts visible and discoverable. */
export default function KeyboardShortcuts({ signedIn }) {
  const [open, setOpen] = useState(false);
  const trigger = useRef(null);
  const heading = useRef(null);
  const dialog = useRef(null);
  const navigate = useNavigate();

  function close() {
    setOpen(false);
    trigger.current?.focus();
  }

  useEffect(() => {
    if (open) heading.current?.focus();
  }, [open]);

  useEffect(() => {
    function onKeyDown(event) {
      if (open && event.key === "Tab") {
        const items = [...dialog.current.querySelectorAll("a[href], button:not([disabled])")];
        const first = items[0];
        const last = items.at(-1);
        if (document.activeElement === heading.current) {
          event.preventDefault();
          (event.shiftKey ? last : first).focus();
        } else if (event.shiftKey && document.activeElement === first) {
          event.preventDefault();
          last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first.focus();
        }
        return;
      }
      if (event.key === "Escape" && open) {
        setOpen(false);
        trigger.current?.focus();
        return;
      }
      if (isEditing(event.target) || event.ctrlKey || event.metaKey) return;
      if (event.key === "?" && !event.altKey) {
        event.preventDefault();
        if (open) {
          setOpen(false);
          trigger.current?.focus();
        } else setOpen(true);
      } else if (signedIn && event.altKey && event.shiftKey && ROUTES[event.key.toLowerCase()]) {
        event.preventDefault();
        navigate(ROUTES[event.key.toLowerCase()]);
      }

    }
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [navigate, open, signedIn]);

  return <>
    <button
      ref={trigger}
      type="button"
      className={btnSecondary}
      aria-keyshortcuts="?"
      aria-haspopup="dialog"
      onClick={() => setOpen(true)}
    >Keyboard shortcuts</button>
    {open && <section
      role="dialog"
      ref={dialog}
      aria-modal="true"
      aria-labelledby="keyboard-shortcuts-title"
      className="fixed inset-0 z-50 grid place-items-center bg-black/70 p-4"
    >
      <div className="w-full max-w-md space-y-4 rounded-lg border border-hud-border bg-hud-panel p-5 shadow-xl">
        <h2 id="keyboard-shortcuts-title" ref={heading} tabIndex={-1} className="text-lg font-semibold">Keyboard shortcuts</h2>
        <dl className="grid grid-cols-[1fr_auto] gap-x-6 gap-y-2 text-sm">
          <dt>Open or close this guide</dt><dd><kbd>?</kbd></dd>
          {signedIn && <>
            <dt><Link to="/" onClick={close}>Dashboard</Link></dt><dd><kbd>Alt</kbd> + <kbd>Shift</kbd> + <kbd>D</kbd></dd>
            <dt><Link to="/chat" onClick={close}>Chat</Link></dt><dd><kbd>Alt</kbd> + <kbd>Shift</kbd> + <kbd>C</kbd></dd>
            <dt><Link to="/settings" onClick={close}>Settings</Link></dt><dd><kbd>Alt</kbd> + <kbd>Shift</kbd> + <kbd>S</kbd></dd>
          </>}
        </dl>
        <p className="text-sm text-hud-muted">Navigation shortcuts are ignored while typing in a form field.</p>
        <button type="button" className={btnSecondary} onClick={close}>Close</button>
      </div>
    </section>}
  </>;
}
