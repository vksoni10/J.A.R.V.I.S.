from pathlib import Path

import pytest

from app.automation.code_sandbox import run_python
from app.automation.file_manager import execute_organization, preview_organization
from app.config import Settings
from app.exceptions import InvalidInputError


def test_code_sandbox_runs_small_calculations_and_rejects_imports() -> None:
    assert run_python("print(sum(range(5)))") == "10\n"
    with pytest.raises(InvalidInputError):
        run_python("import socket")
    with pytest.raises(InvalidInputError):
        run_python("print((1).__class__)")


def test_organize_preview_and_execution_stay_inside_allowed_root(tmp_path: Path) -> None:
    source = tmp_path / "invoice.pdf"
    source.write_text("sample", encoding="utf-8")
    settings = Settings(allowed_directories=str(tmp_path))
    moves = preview_organization(str(tmp_path), settings)
    assert moves == [
        {"source": str(source), "destination": str(tmp_path / "Documents" / "invoice.pdf")}
    ]
    assert execute_organization(str(tmp_path), moves, settings) == {"moved": 1}
    assert (tmp_path / "Documents" / "invoice.pdf").is_file()
    with pytest.raises(InvalidInputError):
        preview_organization(str(tmp_path.parent), settings)


def test_organize_execution_rejects_path_traversal(tmp_path: Path) -> None:
    root = tmp_path / "Downloads"
    root.mkdir()
    outside = tmp_path / "secret.pdf"
    outside.write_text("private", encoding="utf-8")
    settings = Settings(allowed_directories=str(root))
    with pytest.raises(InvalidInputError):
        execute_organization(
            str(root),
            [{"source": str(outside), "destination": str(root / "Documents" / outside.name)}],
            settings,
        )
