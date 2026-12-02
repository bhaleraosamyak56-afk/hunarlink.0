"""Clerk JWT verification (identity only) + HunarLink MySQL RBAC & account checks.

Security rules:
  1. Never trust user IDs, roles, or admin flags supplied in request bodies.
  2. Clerk proves *who* the caller is (`sub` -> `users.clerk_user_id`).
  3. HunarLink MySQL tables (`users`, `user_role_assignments`, `admin_profiles`,
     `admin_user_roles`, `admin_role_permissions`, `admin_permissions`) are the
     sole source of truth for account status, roles, and permissions.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.admin_security import (
    get_admin_token_version,
    is_admin_jti_revoked,
    verify_admin_session_token,
)
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.models.core_models import (
    AdminCredential,
    AdminPermission,
    AdminProfile,
    AdminRole,
    AdminRolePermission,
    AdminUserRole,
    PlatformRole,
    User,
    UserRoleAssignment,
)

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthenticatedPrincipal:
    user_id: str
    clerk_user_id: str
    email: str
    account_status: str
    roles: frozenset[str] = field(default_factory=frozenset)
    admin_permissions: frozenset[str] = field(default_factory=frozenset)
    is_active_admin: bool = False

    def has_role(self, role_code: str) -> bool:
        return role_code in self.roles

    def has_permission(self, permission_code: str) -> bool:
        return self.is_active_admin and permission_code in self.admin_permissions


_JWKS_CLIENT_CACHE: dict[str, PyJWKClient] = {}


def _get_jwks_client(jwks_url: str) -> PyJWKClient:
    client = _JWKS_CLIENT_CACHE.get(jwks_url)
    if client is None:
        client = PyJWKClient(jwks_url)
        _JWKS_CLIENT_CACHE[jwks_url] = client
    return client


class ClerkTokenVerifier:
    """Verifies Clerk RS256 session JWTs using Clerk's JWKS endpoint."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._jwks_client: PyJWKClient | None = None

    def verify(self, token: str) -> dict:
        issuer = (self.settings.clerk_issuer or "").strip().rstrip("/")
        jwks_url = (self.settings.clerk_jwks_url or "").strip()
        if not jwks_url or not issuer:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Clerk authentication is not configured on this server.",
            )
        if self._jwks_client is None:
            self._jwks_client = _get_jwks_client(jwks_url)
        try:
            signing_key = self._jwks_client.get_signing_key_from_jwt(token)
            options = {"verify_aud": bool(self.settings.clerk_audience)}
            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                issuer=issuer,
                audience=self.settings.clerk_audience or None,
                leeway=30,
                options=options,
            )
            if not claims.get("sub"):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Token missing subject claim.",
                )
            return claims
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired authentication token.",
            )


def get_token_verifier(settings: Settings = Depends(get_settings)) -> ClerkTokenVerifier:
    return ClerkTokenVerifier(settings)


def get_verified_clerk_claims(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    verifier: ClerkTokenVerifier = Depends(get_token_verifier),
) -> dict:
    """Verify the Clerk Bearer JWT and return raw signed claims (for user sync)."""
    if creds is None or creds.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer authentication token.",
        )
    return verifier.verify(creds.credentials)


def load_principal_by_clerk_id(db: Session, clerk_user_id: str) -> AuthenticatedPrincipal:
    user = db.scalar(select(User).where(User.clerk_user_id == clerk_user_id))
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="HunarLink user account not found for authenticated identity.",
        )
    if user.account_status != "ACTIVE":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Account is not active (status={user.account_status}).",
        )

    role_rows = db.scalars(
        select(PlatformRole.code)
        .join(UserRoleAssignment, UserRoleAssignment.platform_role_id == PlatformRole.id)
        .where(
            UserRoleAssignment.user_id == user.id,
            UserRoleAssignment.assignment_status == "ACTIVE",
            PlatformRole.is_active == True,  # noqa: E712
        )
    ).all()

    admin_profile = db.scalar(
        select(AdminProfile).where(
            AdminProfile.user_id == user.id,
            AdminProfile.admin_status == "ACTIVE",
        )
    )
    perms: list[str] = []
    if admin_profile is not None and "ADMIN" in role_rows:
        perms = list(
            db.scalars(
                select(AdminPermission.code)
                .join(
                    AdminRolePermission,
                    AdminRolePermission.admin_permission_id == AdminPermission.id,
                )
                .join(AdminRole, AdminRole.id == AdminRolePermission.admin_role_id)
                .join(AdminUserRole, AdminUserRole.admin_role_id == AdminRole.id)
                .where(
                    AdminUserRole.admin_profile_id == admin_profile.id,
                    AdminUserRole.is_active == True,  # noqa: E712
                    AdminRole.is_active == True,  # noqa: E712
                )
            ).all()
        )

    return AuthenticatedPrincipal(
        user_id=user.id,
        clerk_user_id=user.clerk_user_id,
        email=user.email,
        account_status=user.account_status,
        roles=frozenset(role_rows),
        admin_permissions=frozenset(perms),
        is_active_admin=admin_profile is not None and "ADMIN" in role_rows,
    )


def load_admin_principal_by_user_id(db: Session, user_id: str) -> AuthenticatedPrincipal:
    """Load an authenticated Admin strictly from live DB credential & RBAC tables."""
    user = db.scalar(select(User).where(User.id == user_id))
    if user is None or user.account_status != "ACTIVE":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Administrator account is inactive or not found.",
        )
    cred = db.scalar(
        select(AdminCredential).where(
            AdminCredential.user_id == user.id,
            AdminCredential.is_active == True,  # noqa: E712
        )
    )
    if cred is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator credential has been revoked.",
        )
    principal = load_principal_by_clerk_id(db, user.clerk_user_id)
    if not principal.is_active_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges are no longer active.",
        )
    return principal


def get_current_principal(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
    verifier: ClerkTokenVerifier = Depends(get_token_verifier),
    settings: Settings = Depends(get_settings),
) -> AuthenticatedPrincipal:
    if creds is None or creds.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer authentication token.",
        )
    # 1. Dedicated HunarLink Admin Email+Password HS256 JWT (strictly verified against DB)
    admin_claims = verify_admin_session_token(creds.credentials, settings)
    if admin_claims is not None:
        if is_admin_jti_revoked(db, admin_claims.get("jti")):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Administrator session has been logged out or revoked.",
            )
        user_id = str(admin_claims["sub"])
        claim_tv = admin_claims.get("tv")
        if claim_tv is not None and int(claim_tv) != get_admin_token_version(db, user_id):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="All administrator sessions were signed out. Please sign in again.",
            )
        principal = load_admin_principal_by_user_id(db, user_id)
        request.state.actor_user_id = principal.user_id
        return principal

    # 2. Standard Buyer / Artisan Clerk RS256 JWKS JWT
    claims = verifier.verify(creds.credentials)
    principal = load_principal_by_clerk_id(db, str(claims["sub"]))
    request.state.actor_user_id = principal.user_id
    return principal


def get_optional_principal(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
    verifier: ClerkTokenVerifier = Depends(get_token_verifier),
    settings: Settings = Depends(get_settings),
) -> AuthenticatedPrincipal | None:
    """Return authenticated principal when provided (or test-overridden), else None."""
    override = request.app.dependency_overrides.get(get_current_principal)
    if override is not None:
        return override()
    if creds is None or creds.scheme.lower() != "bearer":
        return None
    return get_current_principal(
        request=request,
        creds=creds,
        db=db,
        verifier=verifier,
        settings=settings,
    )


def require_platform_role(*required_roles: str) -> Callable:
    def _dep(
        principal: AuthenticatedPrincipal = Depends(get_current_principal),
    ) -> AuthenticatedPrincipal:
        if not any(principal.has_role(role) for role in required_roles):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Requires one of roles: {', '.join(required_roles)}.",
            )
        return principal

    return _dep


def require_admin_permission(permission_code: str) -> Callable:
    def _dep(
        principal: AuthenticatedPrincipal = Depends(get_current_principal),
    ) -> AuthenticatedPrincipal:
        if not principal.has_permission(permission_code):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required Admin permission: {permission_code}.",
            )
        return principal

    return _dep


def require_any_admin_permission(*permission_codes: str) -> Callable:
    def _dep(
        principal: AuthenticatedPrincipal = Depends(get_current_principal),
    ) -> AuthenticatedPrincipal:
        if not principal.is_active_admin or not any(
            principal.has_permission(code) for code in permission_codes
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing one of required Admin permissions: {', '.join(permission_codes)}.",
            )
        return principal

    return _dep
