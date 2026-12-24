"""Bounded Python subset runner: no imports, attribute access, I/O or network APIs."""

import ast
import subprocess
import sys
import tempfile
from pathlib import Path

from app.exceptions import InvalidInputError

ALLOWED_CALLS = {"print", "range", "len", "sum", "min", "max", "sorted", "abs"}
ALLOWED_NODES = (
    ast.Module,
    ast.Expr,
    ast.Assign,
    ast.Name,
    ast.Load,
    ast.Store,
    ast.Constant,
    ast.BinOp,
    ast.UnaryOp,
    ast.Add,
    ast.Sub,
    ast.Mult,
    ast.Div,
    ast.FloorDiv,
    ast.Mod,
    ast.Pow,
    ast.USub,
    ast.UAdd,
    ast.List,
    ast.Tuple,
    ast.Dict,
    ast.For,
    ast.Call,
    ast.keyword,
    ast.Compare,
    ast.Eq,
    ast.NotEq,
    ast.Lt,
    ast.LtE,
    ast.Gt,
    ast.GtE,
    ast.If,
    ast.IfExp,
    ast.BoolOp,
    ast.And,
    ast.Or,
)


def run_python(code: str) -> str:
    if not code.strip() or len(code) > 5000:
        raise InvalidInputError("Sandbox code must be between 1 and 5,000 characters.")
    try:
        tree = ast.parse(code, mode="exec")
    except SyntaxError as exc:
        raise InvalidInputError("Sandbox code has invalid Python syntax.") from exc
    if len(list(ast.walk(tree))) > 500:
        raise InvalidInputError("Sandbox code is too complex.")
    assigned = {
        node.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)
    }
    for node in ast.walk(tree):
        if not isinstance(node, ALLOWED_NODES):
            raise InvalidInputError(f"Sandbox code does not allow {type(node).__name__}.")
        if isinstance(node, ast.Name) and (
            node.id.startswith("__")
            or (
                isinstance(node.ctx, ast.Load)
                and node.id not in ALLOWED_CALLS
                and node.id not in assigned
            )
        ):
            raise InvalidInputError("Sandbox code uses an unavailable name.")
        if isinstance(node, ast.Call) and (
            not isinstance(node.func, ast.Name) or node.func.id not in ALLOWED_CALLS
        ):
            raise InvalidInputError("Sandbox code may call only safe built-in functions.")
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, int)
            and abs(node.value) > 100_000
        ):
            raise InvalidInputError("Sandbox numeric constants are limited to 100,000.")
    with tempfile.TemporaryDirectory(prefix="jarvis-code-") as folder:
        try:
            result = subprocess.run(
                [sys.executable, "-I", "-S", "-c", code],
                cwd=Path(folder),
                capture_output=True,
                text=True,
                timeout=3,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise InvalidInputError("Sandbox code exceeded the 3-second limit.") from exc
    if result.returncode:
        raise InvalidInputError("Sandbox code failed. Check its inputs and try again.")
    output = result.stdout[:10_000]
    if len(result.stdout) > 10_000:
        raise InvalidInputError("Sandbox output exceeded 10,000 characters.")
    return output
