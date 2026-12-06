"""Backend-enforced authentication, RBAC, and operation safety boundary (Section 16)."""

from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass
from enum import Enum

from a64.ontology.schemas import Role


class Permission(str, Enum):
    VIEW = "view"
    COMMENT = "comment"
    EDIT = "edit"
    APPROVE = "approve"
    EXPORT = "export"
    ADMIN = "admin"


_ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.VIEWER: frozenset({Permission.VIEW}),
    Role.EDITOR: frozenset({Permission.VIEW, Permission.COMMENT, Permission.EDIT, Permission.EXPORT}),
    Role.APPROVER: frozenset({Permission.VIEW, Permission.COMMENT, Permission.EDIT, Permission.APPROVE, Permission.EXPORT}),
    Role.ADMIN: frozenset(Permission),
}


@dataclass(frozen=True)
class AuthenticatedActor:
    user_id: str
    role: Role
    auth_method: str


class AuthorizationError(PermissionError):
    """Raised when an actor lacks required backend RBAC permissions."""


class AuthenticationError(ValueError):
    """Raised when a bearer token is invalid or tampered with."""


def issue_signed_token(user_id: str, role: Role, secret: str) -> str:
    """Issue a compact HMAC-SHA256 signed token (payload.signature)."""
    payload = json.dumps({"sub": user_id, "role": role.value}, separators=(",", ":"), sort_keys=True)
    sig = hmac.new(secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def verify_signed_token(token: str, secret: str) -> AuthenticatedActor:
    """Verify HMAC signature and extract actor identity/role; rejects forged tokens."""
    if "." not in token:
        raise AuthenticationError("Malformed authentication token")
    payload_str, provided_sig = token.rsplit(".", 1)
    expected_sig = hmac.new(secret.encode("utf-8"), payload_str.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(provided_sig, expected_sig):
        raise AuthenticationError("Invalid token signature")
    try:
        data = json.loads(payload_str)
        user_id = str(data["sub"]).strip()
        role = Role(data["role"])
    except Exception as exc:
        raise AuthenticationError("Invalid token claims") from exc
    if not user_id:
        raise AuthenticationError("Empty user subject")
    return AuthenticatedActor(user_id=user_id, role=role, auth_method="hmac_bearer")


def require_permission(actor: AuthenticatedActor, permission: Permission) -> None:
    """Enforce RBAC in backend/tool layer; never trust client-supplied role headers."""
    allowed = _ROLE_PERMISSIONS.get(actor.role, frozenset())
    if permission not in allowed:
        raise AuthorizationError(
            f"Actor '{actor.user_id}' with role '{actor.role.value}' lacks '{permission.value}' permission"
        )
