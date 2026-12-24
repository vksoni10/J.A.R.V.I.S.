"""Resolve file targets inside user-approved roots, rejecting traversal and symlink escapes."""

from __future__ import annotations

import os
from collections.abc import Sequence
from pathlib import Path


class UnsafePathError(ValueError):
    """A requested path is outside the allowed roots or traverses a symlink."""


def resolve_allowed_path(path: str | Path, roots: Sequence[str | Path]) -> Path:
    candidate = Path(os.path.abspath(Path(path).expanduser()))
    for root_value in roots:
        root = Path(root_value).expanduser().resolve(strict=True)
        try:
            relative = candidate.relative_to(root)
        except ValueError:
            continue

        # Check existing path components so a link cannot redirect a later write.
        current = root
        for part in relative.parts:
            current = current / part
            if current.is_symlink():
                raise UnsafePathError("symbolic links are not allowed in tool paths")
        return candidate.resolve(strict=False)
    raise UnsafePathError("path is outside the allowed directories")
