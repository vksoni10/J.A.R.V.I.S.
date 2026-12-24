"""Small deterministic file organization templates; no model-generated shell commands."""

from pathlib import Path

FOLDERS = {
    ".pdf": "Documents",
    ".docx": "Documents",
    ".txt": "Documents",
    ".md": "Documents",
    ".png": "Images",
    ".jpg": "Images",
    ".jpeg": "Images",
    ".webp": "Images",
    ".zip": "Archives",
    ".7z": "Archives",
    ".rar": "Archives",
    ".exe": "Installers",
    ".msi": "Installers",
}


def organization_folder(path: Path) -> str | None:
    return FOLDERS.get(path.suffix.lower())
