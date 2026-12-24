"""Best-effort native desktop notifications using free local Plyer."""

import logging

logger = logging.getLogger(__name__)


def notify(title: str, message: str) -> bool:
    try:
        from plyer import notification

        notification.notify(title=title, message=message[:240], app_name="JARVIS", timeout=10)
        return True
    except Exception:
        logger.exception("Desktop notification could not be displayed")
        return False
