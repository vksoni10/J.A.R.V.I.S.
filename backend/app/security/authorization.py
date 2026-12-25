"""Roles and permissions.

Authentication answers "who are you?"; authorization answers "what may you do?". Every
sensitive tool added in later steps asks `has_permission` before it runs.
"""

from __future__ import annotations

PERMISSIONS: tuple[str, ...] = (
    "read_documents",
    "write_files",
    "delete_files",
    "browse_internet",
    "execute_tools",
    "manage_tasks",
    "manage_memories",
    "access_system_info",
    "manage_models",
    "manage_plugins",
)

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    # The first account created on a machine is the owner and may do everything.
    "admin": frozenset(PERMISSIONS),
    # Additional accounts start with the safe, everyday permissions only (least privilege).
    "user": frozenset({"read_documents", "browse_internet", "manage_tasks", "manage_memories"}),
}


def permissions_for(role: str) -> frozenset[str]:
    return ROLE_PERMISSIONS.get(role, frozenset())


def has_permission(role: str, permission: str) -> bool:
    return permission in permissions_for(role)
