"""Path-guarded preview and execution of approved Downloads organization moves."""

import shutil

from app.automation.command_templates import organization_folder
from app.config import Settings, split_list
from app.exceptions import InvalidInputError
from app.security.path_guard import resolve_allowed_path


def preview_organization(root_value: str, settings: Settings) -> list[dict[str, str]]:
    try:
        root = resolve_allowed_path(root_value, split_list(settings.allowed_directories))
    except (ValueError, OSError) as exc:
        raise InvalidInputError("Choose a folder inside configured allowed directories.") from exc
    if not root.is_dir():
        raise ValueError("The selected allowed folder does not exist.")
    moves = []
    for source in sorted(root.iterdir(), key=lambda item: item.name.casefold()):
        category = organization_folder(source)
        if source.is_file() and category:
            destination = root / category / source.name
            resolve_allowed_path(destination, split_list(settings.allowed_directories))
            if destination.exists():
                continue
            moves.append({"source": str(source), "destination": str(destination)})
    return moves


def execute_organization(
    root_value: str, moves: list[dict[str, str]], settings: Settings
) -> dict[str, int]:
    try:
        root = resolve_allowed_path(root_value, split_list(settings.allowed_directories))
    except (ValueError, OSError) as exc:
        raise InvalidInputError(
            "The selected folder is outside configured allowed directories."
        ) from exc
    moved = 0
    for action in moves:
        try:
            source = resolve_allowed_path(
                action["source"], split_list(settings.allowed_directories)
            )
            destination = resolve_allowed_path(
                action["destination"], split_list(settings.allowed_directories)
            )
        except (ValueError, OSError) as exc:
            raise InvalidInputError("A planned file path is outside allowed directories.") from exc
        if source.parent != root or source.is_symlink() or not source.is_file():
            raise InvalidInputError("A planned source changed or is outside the selected folder.")
        expected = organization_folder(source)
        if expected is None or destination != root / expected / source.name:
            raise InvalidInputError(
                "A planned destination is not an allowed organization template."
            )
        destination.parent.mkdir(exist_ok=True)
        if destination.exists():
            raise InvalidInputError("A destination file already exists; preview again.")
        shutil.move(str(source), str(destination))
        moved += 1
    return {"moved": moved}
