"""Discover reviewed local MCP plugins and run each only for the duration of a call."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import shutil
from pathlib import Path
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.exc import SQLAlchemyError

from app import __version__
from app.config import Settings
from app.database.database import Database
from app.database.repositories import SettingsRepository
from app.exceptions import (
    InvalidInputError,
    NotFoundError,
    PermissionDeniedError,
    ServiceUnavailableError,
)
from app.security.authorization import PERMISSIONS

_PLUGIN_NAME = re.compile(r"^[a-z][a-z0-9_-]{1,39}$")
_TOOL_NAME = re.compile(r"^[a-z][a-z0-9_-]{0,59}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_PLUGIN_PERMISSIONS = set(PERMISSIONS) - {"manage_plugins"}
PLUGIN_CALL_TIMEOUT_SECONDS = 10


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class PluginTool(BaseModel):
    name: str
    description: str = ""
    permission: str


class PluginManifest(BaseModel):
    name: str
    version: str
    description: str = Field(max_length=500)
    tools: list[PluginTool] = Field(max_length=100)
    requested_permissions: list[str] = Field(max_length=20)
    command: list[str] = Field(min_length=1, max_length=20)
    entry: str
    checksum: str
    min_app_version: str = "0.1.0"


class PluginService:
    """Plugin permissions live in JARVIS and are checked before each namespaced call."""

    def __init__(self, db: Database, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.root = settings.resolve_path(settings.plugin_directory).resolve()

    @staticmethod
    def _version(value: str) -> tuple[int, ...]:
        try:
            return tuple(int(part) for part in value.split("."))
        except ValueError as exc:
            raise InvalidInputError(
                "Plugin versions must use numeric major.minor.patch form."
            ) from exc

    def _manifest(self, name: str) -> tuple[PluginManifest, Path, str]:
        if not _PLUGIN_NAME.fullmatch(name):
            raise NotFoundError("Plugin not found.")
        unresolved_folder = self.root / name
        if unresolved_folder.is_symlink():
            raise PermissionDeniedError("Plugin folders cannot be symbolic links.")
        folder = unresolved_folder.resolve()
        if not folder.is_relative_to(self.root):
            raise NotFoundError("Plugin not found.")
        manifest_path = folder / "manifest.json"
        try:
            if manifest_path.is_symlink():
                raise PermissionDeniedError("Plugin manifest cannot be a symbolic link.")
            raw = manifest_path.read_bytes()
            if len(raw) > 64 * 1024:
                raise InvalidInputError("Plugin manifest exceeds 64 KB.")
            manifest = PluginManifest.model_validate_json(raw)
        except (OSError, ValidationError, ValueError) as exc:
            raise InvalidInputError("Plugin manifest is missing or invalid.") from exc
        if manifest.name != name or any(
            not _TOOL_NAME.fullmatch(tool.name) for tool in manifest.tools
        ):
            raise InvalidInputError(
                "Plugin and tool names must use the documented lowercase format."
            )
        if len({tool.name for tool in manifest.tools}) != len(manifest.tools):
            raise InvalidInputError("Plugin tool names must be unique.")
        requested = set(manifest.requested_permissions)
        if (
            len(requested) != len(manifest.requested_permissions)
            or not requested <= _PLUGIN_PERMISSIONS
        ):
            raise InvalidInputError("Plugin requests an unknown or duplicate permission.")
        if any(tool.permission not in requested for tool in manifest.tools):
            raise InvalidInputError(
                "Every plugin tool permission must appear in requested_permissions."
            )
        if self._version(manifest.min_app_version) > self._version(__version__):
            raise InvalidInputError("Plugin requires a newer JARVIS version.")
        if not _SHA256.fullmatch(manifest.checksum):
            raise InvalidInputError("Plugin entry checksum must be a lowercase SHA-256 digest.")
        entry_part = Path(manifest.entry)
        if entry_part.is_absolute() or ".." in entry_part.parts:
            raise InvalidInputError(
                "Plugin entry must be a relative path inside its plugin folder."
            )
        unresolved_entry = folder / entry_part
        if unresolved_entry.is_symlink():
            raise PermissionDeniedError("Plugin entry cannot be a symbolic link.")
        entry = unresolved_entry.resolve()
        if not entry.is_relative_to(folder) or not entry.is_file():
            raise InvalidInputError("Plugin entry must be a regular file inside its plugin folder.")
        if manifest.entry not in manifest.command[1:]:
            raise InvalidInputError(
                "Plugin command must explicitly run the checksummed entry file."
            )
        digest = _file_sha256(entry)
        if digest != manifest.checksum:
            raise PermissionDeniedError(
                "Plugin entry changed after review; review it again before use."
            )
        executable = manifest.command[0]
        if Path(executable).is_absolute() and not Path(executable).is_file():
            raise InvalidInputError("Plugin command executable does not exist.")
        if not Path(executable).is_absolute() and shutil.which(executable) is None:
            raise InvalidInputError("Plugin command executable is not available on PATH.")
        return manifest, folder, hashlib.sha256(raw).hexdigest()

    async def _grant(self, name: str) -> dict[str, Any]:
        try:
            async with self.db.session_scope() as session:
                raw = await SettingsRepository(session).get(f"plugin.{name}")
        except SQLAlchemyError as exc:
            raise ServiceUnavailableError("Plugin review settings are unavailable.") from exc
        return json.loads(raw) if raw else {"enabled": False, "permissions": [], "checksum": ""}

    async def list_installed(self) -> list[dict[str, Any]]:
        if not self.root.is_dir():
            return []
        result = []
        for folder in sorted(self.root.iterdir()):
            if (
                not folder.is_dir()
                or folder.is_symlink()
                or not _PLUGIN_NAME.fullmatch(folder.name)
            ):
                continue
            try:
                manifest, _, manifest_hash = self._manifest(folder.name)
                grant = await self._grant(manifest.name)
                reviewed = (
                    grant.get("checksum") == manifest.checksum
                    and grant.get("manifest_hash") == manifest_hash
                )
                result.append(
                    {
                        "name": manifest.name,
                        "version": manifest.version,
                        "description": manifest.description,
                        "requested_permissions": manifest.requested_permissions,
                        "tools": [tool.model_dump() for tool in manifest.tools],
                        "enabled": bool(
                            self.settings.enable_plugins and grant.get("enabled") and reviewed
                        ),
                        "reviewed_permissions": grant.get("permissions", []) if reviewed else [],
                        "review_required": not reviewed,
                        "error": None,
                    }
                )
            except (InvalidInputError, PermissionDeniedError, ServiceUnavailableError) as exc:
                result.append(
                    {
                        "name": folder.name,
                        "enabled": False,
                        "review_required": True,
                        "error": exc.message,
                    }
                )
        return result

    async def review(self, name: str, enabled: bool, permissions: list[str]) -> dict[str, Any]:
        if not self.settings.enable_plugins:
            raise ServiceUnavailableError(
                "Plugins are disabled. Set ENABLE_PLUGINS=true after reviewing the risk."
            )
        manifest, _, manifest_hash = self._manifest(name)
        grants = set(permissions)
        if len(grants) != len(permissions) or not grants <= set(manifest.requested_permissions):
            raise InvalidInputError("Grant only unique permissions requested by this plugin.")
        async with self.db.session_scope() as session:
            await SettingsRepository(session).set(
                f"plugin.{name}",
                json.dumps(
                    {
                        "enabled": enabled,
                        "permissions": sorted(grants),
                        "checksum": manifest.checksum,
                        "manifest_hash": manifest_hash,
                    }
                ),
            )
        return {"name": name, "enabled": enabled, "permissions": sorted(grants)}

    def _connect(self, manifest: PluginManifest, folder: Path) -> Any:
        executable = manifest.command[0]
        if not Path(executable).is_absolute():
            executable = shutil.which(executable) or executable
        safe_names = {
            "PATH",
            "SYSTEMROOT",
            "WINDIR",
            "TEMP",
            "TMP",
            "USERPROFILE",
            "APPDATA",
            "LOCALAPPDATA",
        }
        safe_env = {key: value for key, value in os.environ.items() if key.upper() in safe_names}
        params = StdioServerParameters(
            command=executable, args=manifest.command[1:], cwd=folder, env=safe_env
        )
        return stdio_client(params)

    async def tools(self, name: str) -> list[dict[str, Any]]:
        if not self.settings.enable_plugins:
            return []
        manifest, folder, manifest_hash = self._manifest(name)
        grant = await self._grant(name)
        if (
            not grant.get("enabled")
            or grant.get("checksum") != manifest.checksum
            or grant.get("manifest_hash") != manifest_hash
        ):
            return []
        async with (
            self._connect(manifest, folder) as (read, write),
            ClientSession(read, write) as session,
        ):
            try:
                await asyncio.wait_for(session.initialize(), PLUGIN_CALL_TIMEOUT_SECONDS)
                response = await asyncio.wait_for(session.list_tools(), PLUGIN_CALL_TIMEOUT_SECONDS)
            except TimeoutError as exc:
                raise ServiceUnavailableError("Plugin did not respond within 10 seconds.") from exc
        declared = {tool.name: tool for tool in manifest.tools}
        if {tool.name for tool in response.tools} != set(declared):
            raise PermissionDeniedError("Plugin MCP tools do not match its reviewed manifest.")
        return [
            {
                "name": f"{name}__{tool.name}",
                "description": tool.description or declared[tool.name].description,
                "permission": declared[tool.name].permission,
            }
            for tool in response.tools
        ]

    async def permission_for(self, name: str, tool_name: str) -> str:
        prefix = f"{name}__"
        if tool_name.startswith(prefix):
            tool_name = tool_name[len(prefix) :]
        if not self.settings.enable_plugins:
            raise ServiceUnavailableError("Plugins are disabled in local settings.")
        manifest, _, manifest_hash = self._manifest(name)
        grant = await self._grant(name)
        if (
            not grant.get("enabled")
            or grant.get("checksum") != manifest.checksum
            or grant.get("manifest_hash") != manifest_hash
        ):
            raise PermissionDeniedError("Plugin is disabled or needs permission review.")
        tool = next((item for item in manifest.tools if item.name == tool_name), None)
        if tool is None:
            raise NotFoundError("Plugin tool not found.")
        if tool.permission not in grant.get("permissions", []):
            raise PermissionDeniedError("This plugin permission was not granted.")
        return tool.permission

    async def call(self, name: str, tool_name: str, arguments: dict[str, Any]) -> Any:
        if not self.settings.enable_plugins:
            raise ServiceUnavailableError("Plugins are disabled in local settings.")
        manifest, folder, manifest_hash = self._manifest(name)
        prefix = f"{name}__"
        if tool_name.startswith(prefix):
            tool_name = tool_name[len(prefix) :]
        declared = next((tool for tool in manifest.tools if tool.name == tool_name), None)
        if declared is None:
            raise NotFoundError("Plugin tool not found.")
        grant = await self._grant(name)
        if (
            not grant.get("enabled")
            or grant.get("checksum") != manifest.checksum
            or grant.get("manifest_hash") != manifest_hash
        ):
            raise PermissionDeniedError("Plugin is disabled or needs permission review.")
        if declared.permission not in grant.get("permissions", []):
            raise PermissionDeniedError("This plugin permission was not granted.")
        async with (
            self._connect(manifest, folder) as (read, write),
            ClientSession(read, write) as session,
        ):
            try:
                await asyncio.wait_for(session.initialize(), PLUGIN_CALL_TIMEOUT_SECONDS)
                response = await asyncio.wait_for(session.list_tools(), PLUGIN_CALL_TIMEOUT_SECONDS)
                if {tool.name for tool in response.tools} != {item.name for item in manifest.tools}:
                    raise PermissionDeniedError(
                        "Plugin MCP tools do not match its reviewed manifest."
                    )
                result = await asyncio.wait_for(
                    session.call_tool(tool_name, arguments), PLUGIN_CALL_TIMEOUT_SECONDS
                )
            except TimeoutError as exc:
                raise ServiceUnavailableError("Plugin did not respond within 10 seconds.") from exc
        if result.isError:
            raise ServiceUnavailableError("The plugin returned an error.")
        if result.structuredContent is not None:
            encoded = json.dumps(result.structuredContent, ensure_ascii=False, default=str)
            return (
                result.structuredContent
                if len(encoded) <= 10_000
                else {
                    "truncated": True,
                    "preview": encoded[:10_000],
                }
            )
        return [{"text": item.text[:10_000]} for item in result.content if hasattr(item, "text")]
