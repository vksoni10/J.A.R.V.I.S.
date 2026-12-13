import { useEffect } from "react";

/** Screen reader users hear the page title when it changes, so each page sets its own. */
export function usePageTitle(title) {
  useEffect(() => {
    document.title = `${title} · JARVIS`;
  }, [title]);
}
