"""Start the JARVIS backend:  python scripts/start_backend.py"""

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"


def main() -> None:
    sys.path.insert(0, str(BACKEND_DIR))
    import uvicorn

    from app.config import get_settings
    from app.exceptions import ConfigError

    try:
        settings = get_settings()
    except ConfigError as exc:
        print(f"\nJARVIS could not start.\n{exc.message}\n")
        raise SystemExit(1) from exc

    reload = settings.app_env == "development"
    uvicorn.run(
        "app.main:create_app",
        factory=True,
        host=settings.backend_host,
        port=settings.backend_port,
        reload=reload,
        reload_dirs=[str(BACKEND_DIR)] if reload else None,
        app_dir=str(BACKEND_DIR),
        access_log=False,
        log_config=None,
    )


if __name__ == "__main__":
    main()
