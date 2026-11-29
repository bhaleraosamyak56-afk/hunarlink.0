"""Clerk JWT -> HunarLink DB user synchronization & Artisan onboarding endpoints.

Security invariants:
  1. Identity (`clerk_user_id`) comes ONLY from the cryptographically verified
     Clerk RS256 JWT `sub` claim — never from the request body.
  2. Self-sync can ONLY assign `CUSTOMER` or `DIRECT_SELLER` roles; `ADMIN`
     can never be granted via API.
  3. Artisan verification submissions persist `verification_status='SUBMITTED'`
     (never self-assigned `APPROVED`), preserving ASIGS anti-fraud guardrails.
"""
from __future__ import annotations

import hashlib
import io
import re
import uuid
from datetime import date, datetime

import segno
from fastapi import APIRouter, Body, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials
import httpx  # noqa: F401 (shared httpx module patched by tests)
from sqlalchemy import inspect as sa_inspect, select
from sqlalchemy.orm import Session

from app.core.admin_security import (
    build_totp_uri,
    create_admin_session_token,
    decrypt_totp_secret,
    encrypt_totp_secret,
    generate_totp_secret,
    is_totp_secret_encrypted,
    revoke_admin_jti,
    verify_admin_password,
    verify_admin_session_token,
    verify_totp_code,
)
from app.core.audit import record_audit_log
from app.core.auth import (
    AuthenticatedPrincipal,
    bearer_scheme,
    get_current_principal,
    get_verified_clerk_claims,
    require_admin_permission,
)
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.security import SlidingWindowRateLimiter, get_client_ip
from app.models.base import new_uuid, utcnow
from app.models.core_models import (
    AdminCredential,
    AdminPermission,
    AdminProfile,
    AdminRole,
    AdminRolePermission,
    AdminSecurityState,
    AdminUserRole,
    PlatformRole,
    Product,
    ProductReview,
    RetailOrder,
    RetailOrderItem,
    SellerDocument,
    SellerProductListing,
    SellerProfile,
    SellerVerificationApplication,
    User,
    UserAddress,
    UserConsent,
    UserLoginLog,
    UserPreference,
    UserRoleAssignment,
    Wishlist,
    WishlistItem,
)
from app.models.guardrail_models import FileSecurityScan
from app.modules.auth.deletion import execute_user_deletion, get_active_role_codes
from app.modules.auth.role_views import derive_account_role
from app.modules.guardrails.rules.input_validation import validate_safe_text
from app.modules.guardrails.schemas import GuardrailOutcome
from app.modules.auth.schemas import (
    AccountCheckRequest,
    AccountCheckResponse,
    AdminMfaDisableRequest,
    AdminMfaSetupResponse,
    AdminMfaStatusResponse,
    AdminMfaVerifyRequest,
    AdminPasswordLoginRequest,
    AdminPasswordLoginResponse,
    ArtisanVerificationSubmitRequest,
    ArtisanVerificationSubmitResponse,
    AuthSyncRequest,
    AuthUserProfileResponse,
    ConsentBatchUpdateRequest,
    ConsentItemResponse,
    DeleteAccountRequest,
    DeleteAccountResponse,
    SellerProfileBrief,
    UserAddressCreateRequest,
    UserAddressResponse,
    UserPreferencesResponse,
    UserPreferencesUpdateRequest,
    WishlistResponse,
    WishlistSyncRequest,
)

router = APIRouter(prefix="/auth", tags=["Authentication & User Sync"])
_admin_login_limiter = SlidingWindowRateLimiter(max_requests=5, window_seconds=60)

ROLE_CODE_MAP = {
    "buyer": ("CUSTOMER", "Retail Customer"),
    "artisan": ("DIRECT_SELLER", "Direct Artisan Seller"),
}


def _ensure_platform_role(db: Session, code: str, default_name: str) -> PlatformRole:
    role = db.scalar(select(PlatformRole).where(PlatformRole.code == code))
    if role is None:
        role = PlatformRole(id=new_uuid(), code=code, name=default_name, is_active=True)
        db.add(role)
        db.flush()
    return role


def _ensure_user_role(db: Session, user_id: str, role_code: str, role_name: str) -> None:
    role = _ensure_platform_role(db, role_code, role_name)
    existing = db.scalar(
        select(UserRoleAssignment).where(
            UserRoleAssignment.user_id == user_id,
            UserRoleAssignment.platform_role_id == role.id,
        )
    )
    if existing is None:
        db.add(
            UserRoleAssignment(
                id=new_uuid(),
                user_id=user_id,
                platform_role_id=role.id,
                assignment_status="ACTIVE",
                granted_at=utcnow(),
            )
        )
        db.flush()
    elif existing.assignment_status != "ACTIVE":
        existing.assignment_status = "ACTIVE"
        existing.granted_at = utcnow()


def _slugify_store(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "artisan-atelier"
    return f"{base[:150]}-{uuid.uuid4().hex[:6]}"


def _load_admin_access(db: Session, user_id: str, role_codes: list[str]) -> tuple[bool, list[str]]:
    if "ADMIN" not in role_codes:
        return False, []
    admin_profile = db.scalar(
        select(AdminProfile).where(
            AdminProfile.user_id == user_id,
            AdminProfile.admin_status == "ACTIVE",
        )
    )
    if admin_profile is None:
        return False, []
    perms = sorted(
        set(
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
    )
    return True, perms


def _build_seller_brief(db: Session, seller: SellerProfile | None) -> SellerProfileBrief | None:
    if seller is None:
        return None
    latest_app = db.scalar(
        select(SellerVerificationApplication)
        .where(SellerVerificationApplication.seller_profile_id == seller.id)
        .order_by(SellerVerificationApplication.created_at.desc())
        .limit(1)
    )
    meta = (
        latest_app.submitted_metadata
        if latest_app and isinstance(latest_app.submitted_metadata, dict)
        else {}
    )
    return SellerProfileBrief(
        seller_profile_id=seller.id,
        store_name=seller.store_name,
        store_slug=seller.store_slug,
        craft_specialty=seller.craft_specialty,
        workshop_district=seller.workshop_district,
        verification_path=seller.verification_path,
        verification_status=seller.verification_status,
        profile_status=seller.profile_status,
        claimed_gi_authorized_user_no=seller.claimed_gi_authorized_user_no,
        latest_application_id=latest_app.id if latest_app else None,
        latest_application_number=latest_app.application_number if latest_app else None,
        latest_application_status=latest_app.application_status if latest_app else None,
        artisan_card_scan_id=meta.get("artisan_card_scan_id"),
        review_decision_notes=latest_app.review_decision_notes if latest_app else None,
    )


def _build_user_response(
    db: Session, user: User, *, is_new_user: bool = False
) -> AuthUserProfileResponse:
    role_codes = sorted(
        set(
            db.scalars(
                select(PlatformRole.code)
                .join(
                    UserRoleAssignment,
                    UserRoleAssignment.platform_role_id == PlatformRole.id,
                )
                .where(
                    UserRoleAssignment.user_id == user.id,
                    UserRoleAssignment.assignment_status == "ACTIVE",
                    PlatformRole.is_active == True,  # noqa: E712
                )
            ).all()
        )
    )
    is_admin, admin_permissions = _load_admin_access(db, user.id, role_codes)
    seller = db.scalar(select(SellerProfile).where(SellerProfile.user_id == user.id))
    seller_brief = _build_seller_brief(db, seller)
    is_artisan = ("DIRECT_SELLER" in role_codes) or (seller is not None)
    artisan_verified = bool(
        seller is not None
        and seller.verification_status == "APPROVED"
        and seller.profile_status == "ACTIVE"
    )
    resolved_account_role = user.account_role or derive_account_role(
        role_codes,
        account_status=user.account_status,
        has_seller_profile=seller is not None,
        is_admin=is_admin,
    )
    return AuthUserProfileResponse(
        synced=True,
        is_new_user=is_new_user,
        user_id=user.id,
        clerk_user_id=user.clerk_user_id,
        email=user.email,
        email_verified=user.email_verified,
        first_name=user.first_name,
        last_name=user.last_name,
        display_name=user.display_name,
        phone=user.phone,
        account_role=resolved_account_role,
        account_status=user.account_status,
        roles=role_codes,
        is_artisan=is_artisan,
        artisan_verified=artisan_verified,
        is_admin=is_admin,
        admin_permissions=admin_permissions,
        seller_profile=seller_brief,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


def _get_user_active_roles(db: Session, user_id: str) -> list[str]:
    return sorted(
        set(
            db.scalars(
                select(PlatformRole.code)
                .join(
                    UserRoleAssignment,
                    UserRoleAssignment.platform_role_id == PlatformRole.id,
                )
                .where(
                    UserRoleAssignment.user_id == user_id,
                    UserRoleAssignment.assignment_status == "ACTIVE",
                    PlatformRole.is_active == True,  # noqa: E712
                )
            ).all()
        )
    )


def _is_admin_account(db: Session, user_id: str, role_codes: list[str]) -> bool:
    if "ADMIN" in role_codes:
        return True
    if (
        db.scalar(
            select(AdminProfile.id).where(
                AdminProfile.user_id == user_id,
                AdminProfile.admin_status == "ACTIVE",
            )
        )
        is not None
    ):
        return True
    try:
        if sa_inspect(db.connection()).has_table("admin_credentials"):
            if (
                db.scalar(
                    select(AdminCredential.id).where(
                        AdminCredential.user_id == user_id,
                        AdminCredential.is_active == True,  # noqa: E712
                    )
                )
                is not None
            ):
                return True
    except Exception:
        pass
    return False


def _maybe_create_table(db: Session, model_cls, settings: Settings | None = None) -> None:
    cfg = settings if isinstance(settings, Settings) else get_settings()
    if not cfg.is_production:
        model_cls.__table__.create(bind=db.get_bind(), checkfirst=True)


def _verify_clerk_identity_email(
    *,
    clerk_user_id: str,
    claimed_email: str,
    claimed_email_verified: bool,
    claims: dict,
    settings: Settings,
) -> tuple[str, bool]:
    """Verify sync email & email_verified against signed JWT claims or Clerk Backend API."""
    if "email" in claims and claims.get("email"):
        token_email = str(claims["email"]).strip().lower()
        if claimed_email != token_email:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Email address does not match the authenticated Clerk session.",
            )
        if "email_verified" in claims:
            return token_email, bool(claims["email_verified"])
        return token_email, (False if settings.is_production else bool(claimed_email_verified))

    clerk_secret = settings.clerk_secret_key.get_secret_value().strip()
    if clerk_secret:
        try:
            resp = httpx.get(
                f"https://api.clerk.com/v1/users/{clerk_user_id}",
                headers={"Authorization": f"Bearer {clerk_secret}"},
                timeout=8.0,
            )
            if resp.status_code == 200:
                user_json = resp.json()
                emails = user_json.get("email_addresses") or []
                for entry in emails:
                    if not isinstance(entry, dict):
                        continue
                    addr = str(entry.get("email_address") or "").strip().lower()
                    if addr == claimed_email:
                        ver = entry.get("verification") or {}
                        return addr, (ver.get("status") == "verified")
                if emails:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Email address is not registered on the authenticated Clerk account.",
                    )
            elif settings.is_production:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Could not verify email status with Clerk.",
                )
        except HTTPException:
            raise
        except httpx.HTTPError as exc:
            if settings.is_production:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Could not verify email status with Clerk.",
                ) from exc

    if "email_verified" in claims:
        return claimed_email, bool(claims["email_verified"])
    return claimed_email, (False if settings.is_production else bool(claimed_email_verified))


def _record_auth_event(
    db: Session,
    *,
    user: User,
    role_code: str,
    event_type: str,
    auth_method: str,
    request: Request,
) -> None:
    if not get_settings().is_production and not sa_inspect(db.connection()).has_table("user_login_logs"):
        UserLoginLog.__table__.create(bind=db.get_bind(), checkfirst=True)
    ip_addr = get_client_ip(request, trust_proxy=get_settings().trust_proxy_headers)
    ua = request.headers.get("user-agent")
    db.add(
        UserLoginLog(
            id=new_uuid(),
            user_id=user.id,
            role_code=role_code,
            auth_event_type=event_type,
            auth_method=auth_method,
            email=user.email,
            ip_address=ip_addr[:64] if ip_addr else None,
            user_agent=ua[:500] if ua else None,
        )
    )


_account_check_limiter = SlidingWindowRateLimiter(max_requests=30, window_seconds=60)


@router.post("/check-account", response_model=AccountCheckResponse)
def check_existing_account(
    payload: AccountCheckRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AccountCheckResponse:
    """Check whether an email already exists in the HunarLink DB and enforce role isolation."""
    client_ip = get_client_ip(request, trust_proxy=settings.trust_proxy_headers)
    allowed, retry_after = _account_check_limiter.allow(f"check-account:{client_ip}")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many account check requests. Retry in {retry_after}s.",
        )

    clean_email = payload.email.strip().lower()
    user = db.scalar(select(User).where(User.email == clean_email))
    if user is None:
        return AccountCheckResponse(exists=False)

    role_codes = _get_user_active_roles(db, user.id)
    seller = db.scalar(select(SellerProfile).where(SellerProfile.user_id == user.id))
    is_admin = _is_admin_account(db, user.id, role_codes)
    is_buyer = "CUSTOMER" in role_codes
    is_artisan = ("DIRECT_SELLER" in role_codes) or (seller is not None)

    has_requested_role: bool | None = None
    role_conflict = False
    conflict_message: str | None = None

    if payload.requested_role == "buyer":
        if is_admin:
            has_requested_role = False
            role_conflict = True
            conflict_message = (
                "This email belongs to an Administrator account. Please sign in at /admin."
            )
        elif not is_buyer:
            has_requested_role = False
            role_conflict = True
            conflict_message = (
                "This email is registered as an Artisan (DIRECT_SELLER), not a Buyer. "
                "Please switch to the Artisan role or register with a separate Buyer email."
            )
        else:
            has_requested_role = True
    elif payload.requested_role == "artisan":
        if is_admin:
            has_requested_role = False
            role_conflict = True
            conflict_message = (
                "This email belongs to an Administrator account. Please sign in at /admin."
            )
        elif not is_artisan:
            has_requested_role = False
            role_conflict = True
            conflict_message = (
                "This email is registered as a Buyer (CUSTOMER), not an Artisan. "
                "Please switch to Buyer or register with a separate Artisan email."
            )
        else:
            has_requested_role = True

    resolved_account_role = derive_account_role(
        role_codes,
        account_status=user.account_status,
        has_seller_profile=seller is not None,
        is_admin=is_admin,
    )
    return AccountCheckResponse(
        exists=True,
        account_role=resolved_account_role,
        roles=role_codes,
        is_buyer=is_buyer,
        is_artisan=is_artisan,
        is_admin=is_admin,
        artisan_verified=bool(seller is not None and seller.verification_status == "APPROVED"),
        artisan_verification_status=seller.verification_status if seller is not None else "UNVERIFIED",
        has_requested_role=has_requested_role,
        role_conflict=role_conflict,
        conflict_message=conflict_message,
        last_login_at=None,
    )


@router.post("/sync", response_model=AuthUserProfileResponse)
def sync_authenticated_user(
    payload: AuthSyncRequest,
    request: Request,
    claims: dict = Depends(get_verified_clerk_claims),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthUserProfileResponse:
    """Upsert a Clerk-authenticated user into HunarLink's database (`users` + roles).

    Enforces strict role isolation:
      - New registration grants ONLY the requested role (`CUSTOMER` or `DIRECT_SELLER`).
      - Existing accounts cannot sign in under a different role (returns 403).
      - Admin accounts (`admin_credentials` / `ADMIN`) cannot sign in via Buyer/Artisan portals.
      - Records `REGISTER` vs `LOGIN` events in `user_login_logs` and `users.last_login_at`.
    """
    clerk_user_id = str(claims["sub"]).strip()
    raw_email = payload.email.strip().lower()
    if "@" not in raw_email:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="A valid email address is required.",
        )
    clean_email, verified_email = _verify_clerk_identity_email(
        clerk_user_id=clerk_user_id,
        claimed_email=raw_email,
        claimed_email_verified=bool(payload.email_verified),
        claims=claims,
        settings=settings,
    )

    user = db.scalar(select(User).where(User.clerk_user_id == clerk_user_id))
    is_new_user = False
    role_code, role_name = ROLE_CODE_MAP[payload.requested_role]

    if user is None:
        existing_by_email = db.scalar(select(User).where(User.email == clean_email))
        if existing_by_email is not None:
            if payload.auth_mode == "signup":
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="This account already exists in HunarLink. You cannot register again — please log in instead.",
                )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email is already registered under a different identity.",
            )
        if payload.auth_mode == "signin":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No registered HunarLink account found for this email. Please register first.",
            )
        is_new_user = True
        first_name = payload.first_name.strip() or clean_email.split("@")[0][:100]
        last_name = (payload.last_name or "").strip() or None
        display_name = (payload.display_name or "").strip() or (
            f"{first_name} {last_name}".strip() if last_name else first_name
        )
        account_role_val = "ARTISAN" if payload.requested_role == "artisan" else "BUYER"
        user = User(
            id=new_uuid(),
            clerk_user_id=clerk_user_id,
            email=clean_email,
            email_verified=verified_email,
            phone=(payload.phone or "").strip() or None,
            first_name=first_name[:100],
            last_name=last_name[:100] if last_name else None,
            display_name=display_name[:160],
            preferred_currency="INR",
            account_role=account_role_val,
            account_status="ACTIVE",
            last_login_at=None,
        )
        db.add(user)
        db.flush()
        _ensure_user_role(db, user.id, role_code, role_name)
        _record_auth_event(
            db,
            user=user,
            role_code=role_code,
            event_type="REGISTER",
            auth_method="clerk_signup" if payload.auth_mode == "signup" else "clerk_sync",
            request=request,
        )
    else:
        if payload.auth_mode == "signup":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This account already exists in HunarLink. You cannot register again — please log in instead.",
            )
        if user.account_status != "ACTIVE":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Account is not active (status={user.account_status}).",
            )

        existing_roles = _get_user_active_roles(db, user.id)
        if _is_admin_account(db, user.id, existing_roles):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Administrator accounts must sign in through the dedicated /admin login portal.",
            )
        if payload.requested_role == "buyer" and "CUSTOMER" not in existing_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Role mismatch: this email is registered as an Artisan (DIRECT_SELLER), not a Buyer. Please sign in with the Artisan role.",
            )
        if payload.requested_role == "artisan" and "DIRECT_SELLER" not in existing_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Role mismatch: this email is registered as a Buyer (CUSTOMER), not an Artisan. Please register a separate Artisan account.",
            )

        if payload.first_name.strip():
            user.first_name = payload.first_name.strip()[:100]
        if payload.last_name is not None:
            user.last_name = payload.last_name.strip()[:100] or None
        if payload.display_name is not None and payload.display_name.strip():
            user.display_name = payload.display_name.strip()[:160]
        if payload.phone is not None and payload.phone.strip():
            user.phone = payload.phone.strip()[:32]
        if verified_email:
            user.email_verified = True
        user.account_role = "ARTISAN" if payload.requested_role == "artisan" else "BUYER"
        user.last_login_at = utcnow()
        user.updated_at = utcnow()

        _record_auth_event(
            db,
            user=user,
            role_code=role_code,
            event_type="LOGIN",
            auth_method="clerk_signin" if payload.auth_mode == "signin" else "clerk_sync",
            request=request,
        )

    if payload.dpdp_consent_accepted is not None:
        _upsert_user_consent(
            db,
            user_id=user.id,
            consent_scope="essential_account",
            granted=bool(payload.dpdp_consent_accepted),
            policy_version=payload.policy_version,
            source_surface="auth_sync",
            request=request,
        )
        _upsert_user_consent(
            db,
            user_id=user.id,
            consent_scope="order_fulfilment",
            granted=bool(payload.dpdp_consent_accepted),
            policy_version=payload.policy_version,
            source_surface="auth_sync",
            request=request,
        )
    if payload.age_confirmed is not None:
        _upsert_user_consent(
            db,
            user_id=user.id,
            consent_scope="age_18_plus_confirmation",
            granted=bool(payload.age_confirmed),
            policy_version=payload.policy_version,
            source_surface="auth_sync",
            request=request,
        )
    if payload.marketing_opt_in is not None:
        _upsert_user_consent(
            db,
            user_id=user.id,
            consent_scope="marketing_updates",
            granted=bool(payload.marketing_opt_in),
            policy_version=payload.policy_version,
            source_surface="auth_sync",
            request=request,
        )

    record_audit_log(
        db,
        actor_user_id=user.id,
        actor_role=role_code,
        action="USER_SYNC_CREATED" if is_new_user else "USER_SYNC_UPDATED",
        target_type="users",
        target_id=user.id,
        correlation_id=getattr(request.state, "correlation_id", "") or str(uuid.uuid4()),
        new_values={
            "requested_role": payload.requested_role,
            "is_new_user": is_new_user,
            "auth_event_type": "REGISTER" if is_new_user else "LOGIN",
        },
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )

    db.commit()
    db.refresh(user)
    return _build_user_response(db, user, is_new_user=is_new_user)


def _hash_client_ip(request: Request) -> str | None:
    ip = get_client_ip(request, trust_proxy=get_settings().trust_proxy_headers)
    if not ip or ip == "unknown":
        return None
    return hashlib.sha256(ip.encode("utf-8")).hexdigest()


def _upsert_user_consent(
    db: Session,
    *,
    user_id: str,
    consent_scope: str,
    granted: bool,
    policy_version: str,
    source_surface: str | None,
    request: Request,
) -> UserConsent:
    _maybe_create_table(db, UserConsent)
    now = utcnow()
    row = db.scalar(
        select(UserConsent).where(
            UserConsent.user_id == user_id,
            UserConsent.consent_scope == consent_scope,
        )
    )
    ip_hash = _hash_client_ip(request)
    ua = (request.headers.get("user-agent") or "")[:255] or None
    if row is None:
        row = UserConsent(
            id=new_uuid(),
            user_id=user_id,
            consent_scope=consent_scope,
            policy_version=policy_version[:32],
            granted=bool(granted),
            source_surface=source_surface[:64] if source_surface else None,
            ip_hash=ip_hash,
            user_agent=ua,
            granted_at=now if granted else None,
            withdrawn_at=None if granted else now,
            created_at=now,
            updated_at=now,
        )
        db.add(row)
        db.flush()
    else:
        row.policy_version = policy_version[:32]
        row.granted = bool(granted)
        row.source_surface = source_surface[:64] if source_surface else row.source_surface
        row.ip_hash = ip_hash
        row.user_agent = ua
        if granted:
            row.granted_at = now
        else:
            row.withdrawn_at = now
        row.updated_at = now
    return row


_DEFAULT_CONSENT_SCOPES = (
    "essential_account",
    "order_fulfilment",
    "age_18_plus_confirmation",
    "marketing_updates",
    "analytics_telemetry",
)


@router.get("/me", response_model=AuthUserProfileResponse)
def get_my_profile(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> AuthUserProfileResponse:
    """Return the authenticated caller's DB profile, roles, and seller status."""
    user = db.scalar(select(User).where(User.id == principal.user_id))
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    return _build_user_response(db, user, is_new_user=False)


@router.get("/consents", response_model=list[ConsentItemResponse])
def list_my_consents(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> list[ConsentItemResponse]:
    """Return DPDP Act 2023 consent preferences recorded for the signed-in Data Principal."""
    _maybe_create_table(db, UserConsent)
    rows = list(
        db.scalars(select(UserConsent).where(UserConsent.user_id == principal.user_id)).all()
    )
    by_scope = {r.consent_scope: r for r in rows}
    results: list[ConsentItemResponse] = []
    for scope in _DEFAULT_CONSENT_SCOPES:
        r = by_scope.get(scope)
        if r is not None:
            results.append(
                ConsentItemResponse(
                    consent_scope=r.consent_scope,
                    policy_version=r.policy_version,
                    granted=bool(r.granted),
                    source_surface=r.source_surface,
                    granted_at=r.granted_at,
                    withdrawn_at=r.withdrawn_at,
                    updated_at=r.updated_at,
                )
            )
        else:
            results.append(
                ConsentItemResponse(
                    consent_scope=scope,
                    policy_version="2026-11-v1",
                    granted=(scope in {"essential_account", "order_fulfilment"}),
                    source_surface="implicit_contractual",
                )
            )
    return results


@router.put("/consents", response_model=list[ConsentItemResponse])
def update_my_consents(
    payload: ConsentBatchUpdateRequest,
    request: Request,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> list[ConsentItemResponse]:
    """Grant or withdraw specific DPDP consent scopes without dark patterns."""
    changed: list[dict] = []
    for pref in payload.consents:
        if pref.consent_scope == "essential_account" and not pref.granted:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Essential account processing cannot be disabled while the account remains active. Use Account Deletion to erase your account.",
            )
        row = _upsert_user_consent(
            db,
            user_id=principal.user_id,
            consent_scope=pref.consent_scope,
            granted=pref.granted,
            policy_version=pref.policy_version,
            source_surface=pref.source_surface or "profile_privacy_center",
            request=request,
        )
        changed.append(
            {
                "consent_scope": row.consent_scope,
                "granted": bool(row.granted),
                "policy_version": row.policy_version,
            }
        )

    record_audit_log(
        db,
        actor_user_id=principal.user_id,
        actor_role="USER",
        action="DPDP_CONSENT_UPDATED",
        target_type="user_consents",
        target_id=principal.user_id,
        correlation_id=getattr(request.state, "correlation_id", "") or str(uuid.uuid4()),
        new_values={"updates": changed},
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    db.commit()
    return list_my_consents(principal=principal, db=db)


@router.get("/me/export")
def export_my_personal_data(
    request: Request,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """DPDP Section 11 Data Principal right to access & portable JSON export of personal data."""
    user = db.scalar(select(User).where(User.id == principal.user_id))
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    _maybe_create_table(db, UserConsent, settings)
    _maybe_create_table(db, UserLoginLog, settings)
    _maybe_create_table(db, UserPreference, settings)
    _maybe_create_table(db, Wishlist, settings)
    _maybe_create_table(db, WishlistItem, settings)

    pref = db.scalar(select(UserPreference).where(UserPreference.user_id == user.id))
    wl = db.scalar(select(Wishlist).where(Wishlist.user_id == user.id, Wishlist.is_default == True))  # noqa: E712
    wl_ids: list[str] = []
    if wl is not None:
        wl_items = list(
            db.scalars(
                select(WishlistItem)
                .where(WishlistItem.wishlist_id == wl.id)
                .order_by(WishlistItem.created_at.desc())
            ).all()
        )
        wl_ids = [item.seller_listing_id or item.product_id for item in wl_items]

    addresses = list(
        db.scalars(
            select(UserAddress).where(UserAddress.user_id == user.id, UserAddress.is_active == True)  # noqa: E712
        ).all()
    )
    consents = list_my_consents(principal=principal, db=db)
    orders = list(
        db.scalars(
            select(RetailOrder)
            .where(RetailOrder.customer_user_id == user.id)
            .order_by(RetailOrder.created_at.desc())
        ).all()
    )
    order_items_by_oid: dict[str, list[dict]] = {}
    if orders:
        oids = [o.id for o in orders]
        for oi in db.scalars(
            select(RetailOrderItem).where(RetailOrderItem.retail_order_id.in_(oids))
        ).all():
            order_items_by_oid.setdefault(oi.retail_order_id, []).append(
                {
                    "product_id": oi.product_id,
                    "title": oi.title_snapshot,
                    "sku": oi.sku_snapshot,
                    "quantity": oi.quantity,
                    "unit_price": str(oi.unit_price),
                    "line_total": str(oi.line_total),
                }
            )

    reviews = list(
        db.scalars(
            select(ProductReview)
            .where(ProductReview.reviewer_user_id == user.id)
            .order_by(ProductReview.created_at.desc())
        ).all()
    )
    seller = db.scalar(select(SellerProfile).where(SellerProfile.user_id == user.id))
    login_logs = list(
        db.scalars(
            select(UserLoginLog)
            .where(UserLoginLog.user_id == user.id)
            .order_by(UserLoginLog.created_at.desc())
            .limit(50)
        ).all()
    )

    record_audit_log(
        db,
        actor_user_id=user.id,
        actor_role="USER",
        action="DPDP_DATA_EXPORTED",
        target_type="users",
        target_id=user.id,
        correlation_id=getattr(request.state, "correlation_id", "") or str(uuid.uuid4()),
        new_values={"orders_count": len(orders), "addresses_count": len(addresses)},
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    db.commit()

    return {
        "exported_at": utcnow().isoformat(),
        "dpdp_notice_version": "2026-11-v1",
        "data_fiduciary": "HunarLink Craft Marketplace",
        "profile": {
            "user_id": user.id,
            "clerk_user_id": user.clerk_user_id,
            "email": user.email,
            "email_verified": bool(user.email_verified),
            "first_name": user.first_name,
            "last_name": user.last_name,
            "display_name": user.display_name,
            "phone": user.phone,
            "account_role": user.account_role,
            "account_status": user.account_status,
            "roles": get_active_role_codes(db, user.id),
            "created_at": user.created_at.isoformat() if user.created_at else None,
            "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
        },
        "addresses": [
            {
                "id": a.id,
                "label": a.address_label,
                "recipient_name": a.recipient_name,
                "recipient_phone": a.recipient_phone,
                "line1": a.line1,
                "line2": a.line2,
                "city": a.city,
                "state_province": a.state_province,
                "postal_code": a.postal_code,
                "is_default": bool(a.is_default),
            }
            for a in addresses
        ],
        "consents": [c.model_dump(mode="json") for c in consents],
        "preferences": (
            {
                "gender": pref.gender or "",
                "dob": pref.dob or "",
                "preferred_payment": pref.preferred_payment or "Razorpay UPI Checkout",
                "preferred_upi_masked": pref.preferred_upi_masked or "",
                "avatar_color": pref.avatar_color or "#B4471F",
            }
            if pref is not None
            else {}
        ),
        "wishlist_product_ids": wl_ids,
        "retail_orders": [
            {
                "order_id": o.id,
                "order_number": o.order_number,
                "payment_method": o.payment_method,
                "payment_status": o.payment_status,
                "fulfilment_status": o.fulfilment_status,
                "currency_code": o.currency_code,
                "total_amount": str(o.total_amount),
                "shipping_address": o.shipping_address_json,
                "items": order_items_by_oid.get(o.id, []),
                "created_at": o.created_at.isoformat() if o.created_at else None,
            }
            for o in orders
        ],
        "product_reviews": [
            {
                "review_id": rv.id,
                "product_id": rv.product_id,
                "rating": rv.rating,
                "title": rv.title,
                "review_body": rv.review_body,
                "is_anonymous": bool(getattr(rv, "is_anonymous", False)),
                "is_verified_purchase": bool(rv.is_verified_purchase),
                "created_at": rv.created_at.isoformat() if rv.created_at else None,
            }
            for rv in reviews
        ],
        "seller_profile": (
            {
                "seller_profile_id": seller.id,
                "store_name": seller.store_name,
                "store_slug": seller.store_slug,
                "craft_specialty": seller.craft_specialty,
                "workshop_district": seller.workshop_district,
                "verification_path": seller.verification_path,
                "verification_status": seller.verification_status,
                "profile_status": seller.profile_status,
            }
            if seller is not None
            else None
        ),
        "recent_auth_activity": [
            {
                "event_type": log.auth_event_type,
                "role_code": log.role_code,
                "auth_method": log.auth_method,
                "created_at": log.created_at.isoformat() if log.created_at else None,
            }
            for log in login_logs
        ],
    }


def _execute_self_delete(
    *,
    payload: DeleteAccountRequest,
    request: Request,
    principal: AuthenticatedPrincipal,
    db: Session,
    settings: Settings,
) -> DeleteAccountResponse:
    user = db.scalar(select(User).where(User.id == principal.user_id))
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    if principal.is_active_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator accounts cannot be self-deleted. Revoke admin access via an authorized administrator.",
        )

    existing_roles = get_active_role_codes(db, user.id)
    clerk_secret = settings.clerk_secret_key.get_secret_value().strip()
    result = execute_user_deletion(
        db,
        user=user,
        actor_user_id=user.id,
        actor_role=existing_roles[0] if existing_roles else "CUSTOMER",
        reason=payload.reason or "Self-deleted by user",
        request=request,
        clerk_secret=clerk_secret,
        current_password=payload.current_password,
        allow_purge_if_clean=False,
        audit_action="USER_SELF_DELETED",
        self_delete_mode=True,
    )
    return DeleteAccountResponse(
        deleted=True,
        anonymized=result.anonymized,
        purged=result.purged,
        clerk_deleted=result.clerk_deleted,
        clerk_deleted_count=result.clerk_deleted_count,
        message=result.message,
    )


@router.post("/me/delete", response_model=DeleteAccountResponse)
def delete_my_account_post(
    payload: DeleteAccountRequest,
    request: Request,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DeleteAccountResponse:
    """Self-delete the authenticated user's account (POST endpoint for reliable JSON body)."""
    return _execute_self_delete(
        payload=payload,
        request=request,
        principal=principal,
        db=db,
        settings=settings,
    )


@router.delete("/me", response_model=DeleteAccountResponse)
def delete_my_account_rest(
    request: Request,
    payload: DeleteAccountRequest | None = Body(default=None),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DeleteAccountResponse:
    """REST DELETE alias for self-service account deletion."""
    return _execute_self_delete(
        payload=payload or DeleteAccountRequest(),
        request=request,
        principal=principal,
        db=db,
        settings=settings,
    )


@router.post(
    "/artisan-verification",
    response_model=ArtisanVerificationSubmitResponse,
    status_code=status.HTTP_201_CREATED,
)
def submit_artisan_verification(
    payload: ArtisanVerificationSubmitRequest,
    request: Request,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> ArtisanVerificationSubmitResponse:
    """Persist an authenticated artisan's GI or Standard verification application.

    - Standard (`NON_GI` / `STANDARD`) applications require an uploaded Artisan Card
      image/PDF (`artisan_card_scan_id` from `/api/v1/guardrails/documents/upload`) so
      administrators can inspect the physical card in `/admin`.
    - Applications stay staged in `seller_verification_applications` (`SUBMITTED`) with
      `SellerProfile.profile_status='DRAFT'` and `verification_status='SUBMITTED'`
      (excluded from public `/api/v1/artisans`) until an Admin approves them in `/admin`,
      which promotes the record straight into the live verified artisans table.
    """
    user = db.scalar(select(User).where(User.id == principal.user_id))
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    if "DIRECT_SELLER" not in principal.roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only registered Artisan accounts (DIRECT_SELLER) can submit artisan verification. Please register a separate Artisan account.",
        )

    normalized_path = "GI" if payload.verification_path == "GI" else "NON_GI"
    claimed_gi = (payload.claimed_gi_code or "").strip() or None
    card_scan_id = (payload.artisan_card_scan_id or "").strip() or None

    ver_issues = [
        *validate_safe_text("store_name", payload.store_name, required=True, min_len=2, max_len=160),
        *validate_safe_text("craft_specialty", payload.craft_specialty, required=True, min_len=2, max_len=160),
        *validate_safe_text("workshop_district", payload.workshop_district, required=True, min_len=2, max_len=120),
        *validate_safe_text("skill_description", payload.skill_description, required=False, min_len=1, max_len=1000),
        *validate_safe_text("claimed_gi_code", claimed_gi, required=False, min_len=1, max_len=64),
    ]
    ver_blocks = [i for i in ver_issues if i.severity == GuardrailOutcome.BLOCK]
    if ver_blocks:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=ver_blocks[0].message,
        )

    if normalized_path == "GI" and not claimed_gi:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="GI Certified track requires a GI Registration / Authorized User number.",
        )

    scan_row: FileSecurityScan | None = None
    if card_scan_id:
        scan_row = db.scalar(
            select(FileSecurityScan).where(FileSecurityScan.id == card_scan_id)
        )
        if scan_row is None or scan_row.uploader_user_id != user.id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Uploaded Artisan Card document was not found for your account. Please upload it again.",
            )
        if scan_row.scan_status == "INFECTED":
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Uploaded Artisan Card failed security scanning.",
            )
    elif normalized_path == "NON_GI":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Standard Artisan registration requires uploading your Artisan Card image for Admin verification.",
        )

    user.account_role = "ARTISAN"
    if payload.phone and payload.phone.strip():
        user.phone = payload.phone.strip()[:32]
        user.updated_at = utcnow()

    seller = db.scalar(select(SellerProfile).where(SellerProfile.user_id == user.id))
    if seller is None:
        seller = SellerProfile(
            id=new_uuid(),
            user_id=user.id,
            store_name=payload.store_name.strip(),
            store_slug=_slugify_store(payload.store_name.strip()),
            craft_specialty=payload.craft_specialty.strip(),
            workshop_district=payload.workshop_district.strip(),
            verification_path=normalized_path,
            profile_status="DRAFT",
            verification_status="SUBMITTED",
            claimed_gi_authorized_user_no=claimed_gi,
            bio=(payload.skill_description or "").strip()[:1000] or None,
        )
        db.add(seller)
        db.flush()
    else:
        seller.store_name = payload.store_name.strip()
        seller.craft_specialty = payload.craft_specialty.strip()
        seller.workshop_district = payload.workshop_district.strip()
        seller.verification_path = normalized_path
        seller.claimed_gi_authorized_user_no = claimed_gi
        if payload.skill_description and payload.skill_description.strip():
            seller.bio = payload.skill_description.strip()[:1000]
        if seller.verification_status != "APPROVED":
            seller.verification_status = "SUBMITTED"
            seller.profile_status = "DRAFT"

    app_number = f"HL-VER-{utcnow().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    application = SellerVerificationApplication(
        id=new_uuid(),
        seller_profile_id=seller.id,
        application_number=app_number,
        verification_path=normalized_path,
        application_status="SUBMITTED",
        claimed_gi_code=claimed_gi,
        claimed_craft_cluster=payload.workshop_district.strip(),
        submitted_metadata={
            "craft_specialty": payload.craft_specialty.strip(),
            "skill_description": (payload.skill_description or "").strip()[:1000],
            "artisan_card_scan_id": scan_row.id if scan_row else None,
            "artisan_card_filename": scan_row.original_filename if scan_row else None,
            "artisan_card_mime": scan_row.detected_mime_type if scan_row else None,
            "phone": (payload.phone or user.phone or "").strip(),
        },
    )
    db.add(application)
    db.flush()

    if scan_row is not None:
        existing_doc = db.scalar(
            select(SellerDocument).where(SellerDocument.storage_key == scan_row.storage_key)
        )
        if existing_doc is None:
            doc_type = "GI_AUTHORIZED_USER_CERT" if normalized_path == "GI" else "IDENTITY_PROOF"
            db.add(
                SellerDocument(
                    id=new_uuid(),
                    seller_profile_id=seller.id,
                    application_id=application.id,
                    document_type=doc_type,
                    storage_key=scan_row.storage_key,
                    original_filename=scan_row.original_filename,
                    detected_mime_type=scan_row.detected_mime_type,
                    file_size_bytes=scan_row.file_size_bytes,
                    sha256_hash=scan_row.sha256_hash,
                    scan_status=scan_row.scan_status if scan_row.scan_status in {"PENDING_SCAN", "CLEAN", "INFECTED", "SCAN_ERROR"} else "CLEAN",
                    verification_status="PENDING",
                    uploaded_by_user_id=user.id,
                )
            )
        else:
            existing_doc.application_id = application.id
            existing_doc.verification_status = "PENDING"

    record_audit_log(
        db,
        actor_user_id=user.id,
        actor_role="DIRECT_SELLER",
        action="ARTISAN_VERIFICATION_SUBMITTED",
        target_type="seller_verification_applications",
        target_id=application.id,
        correlation_id=getattr(request.state, "correlation_id", "") or str(uuid.uuid4()),
        new_values={
            "application_number": app_number,
            "verification_path": normalized_path,
            "workshop_district": payload.workshop_district.strip(),
            "artisan_card_scan_id": scan_row.id if scan_row else None,
        },
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )

    db.commit()
    db.refresh(seller)
    db.refresh(application)

    brief = _build_seller_brief(db, seller)
    assert brief is not None
    return ArtisanVerificationSubmitResponse(
        application_id=application.id,
        application_number=application.application_number,
        application_status=application.application_status,
        seller_profile=brief,
    )


@router.get("/addresses", response_model=list[UserAddressResponse])
def list_my_addresses(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> list[UserAddressResponse]:
    rows = db.scalars(
        select(UserAddress)
        .where(UserAddress.user_id == principal.user_id, UserAddress.is_active == True)  # noqa: E712
        .order_by(UserAddress.is_default.desc(), UserAddress.created_at.desc())
    ).all()
    return [
        UserAddressResponse(
            id=a.id,
            address_label=a.address_label,
            recipient_name=a.recipient_name,
            recipient_phone=a.recipient_phone,
            line1=a.line1,
            line2=a.line2,
            city=a.city,
            state_province=a.state_province,
            postal_code=a.postal_code,
            is_default=a.is_default,
            created_at=a.created_at,
        )
        for a in rows
    ]


@router.post("/addresses", response_model=UserAddressResponse, status_code=status.HTTP_201_CREATED)
def create_my_address(
    payload: UserAddressCreateRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> UserAddressResponse:
    addr_issues = [
        *validate_safe_text("recipient_name", payload.recipient_name, required=True, min_len=2, max_len=160),
        *validate_safe_text("line1", payload.line1, required=True, min_len=2, max_len=255),
        *validate_safe_text("line2", payload.line2, required=False, min_len=1, max_len=255),
        *validate_safe_text("city", payload.city, required=True, min_len=2, max_len=120),
        *validate_safe_text("state_province", payload.state_province, required=True, min_len=2, max_len=120),
    ]
    addr_blocks = [i for i in addr_issues if i.severity == GuardrailOutcome.BLOCK]
    if addr_blocks:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=addr_blocks[0].message,
        )
    existing = db.scalars(
        select(UserAddress).where(
            UserAddress.user_id == principal.user_id,
            UserAddress.is_active == True,  # noqa: E712
        )
    ).all()
    make_default = payload.is_default or len(existing) == 0
    if make_default:
        for row in existing:
            if row.is_default:
                row.is_default = False
        db.flush()

    addr = UserAddress(
        id=new_uuid(),
        user_id=principal.user_id,
        address_label=payload.address_label.strip().upper()[:50],
        recipient_name=payload.recipient_name.strip(),
        recipient_phone=payload.recipient_phone.strip(),
        line1=payload.line1.strip(),
        line2=(payload.line2 or "").strip() or None,
        city=payload.city.strip(),
        state_province=payload.state_province.strip(),
        postal_code=payload.postal_code.strip(),
        country_code="IN",
        is_default=make_default,
        is_active=True,
    )
    db.add(addr)
    db.commit()
    db.refresh(addr)
    return UserAddressResponse(
        id=addr.id,
        address_label=addr.address_label,
        recipient_name=addr.recipient_name,
        recipient_phone=addr.recipient_phone,
        line1=addr.line1,
        line2=addr.line2,
        city=addr.city,
        state_province=addr.state_province,
        postal_code=addr.postal_code,
        is_default=addr.is_default,
        created_at=addr.created_at,
    )


@router.delete("/addresses/{address_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_address(
    address_id: str,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> None:
    addr = db.scalar(
        select(UserAddress).where(
            UserAddress.id == address_id,
            UserAddress.user_id == principal.user_id,
            UserAddress.is_active == True,  # noqa: E712
        )
    )
    if addr is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Address not found.")
    addr.is_active = False
    addr.is_default = False
    db.commit()


@router.post("/admin-login", response_model=AdminPasswordLoginResponse)
def admin_password_login(
    payload: AdminPasswordLoginRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AdminPasswordLoginResponse:
    """Dedicated login strictly for DB-provisioned Admin accounts (zero self-registration)."""
    normalized_email = payload.email.strip().lower()
    client_ip = get_client_ip(request, trust_proxy=settings.trust_proxy_headers)
    allowed, retry_after = _admin_login_limiter.allow(f"admin-login:{client_ip}:{normalized_email}")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed admin sign-in attempts. Retry in {retry_after}s.",
        )

    _maybe_create_table(db, AdminCredential, settings)
    _maybe_create_table(db, AdminSecurityState, settings)

    cred = db.scalar(
        select(AdminCredential).where(
            AdminCredential.email == normalized_email,
            AdminCredential.is_active == True,  # noqa: E712
        )
    )
    if cred is None or not verify_admin_password(payload.password, cred.password_hash):
        record_audit_log(
            db,
            actor_user_id=None,
            actor_role="ANONYMOUS",
            action="ADMIN_LOGIN_FAILED",
            target_type="admin_credentials",
            target_id=normalized_email,
            correlation_id=getattr(request.state, "correlation_id", "") or str(uuid.uuid4()),
            new_values={"ip": client_ip},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid administrator email or password.",
        )

    user = db.scalar(select(User).where(User.id == cred.user_id))
    if user is None or user.account_status != "ACTIVE":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator account is not active.",
        )

    role_codes = sorted(
        set(
            db.scalars(
                select(PlatformRole.code)
                .join(
                    UserRoleAssignment,
                    UserRoleAssignment.platform_role_id == PlatformRole.id,
                )
                .where(
                    UserRoleAssignment.user_id == user.id,
                    UserRoleAssignment.assignment_status == "ACTIVE",
                    PlatformRole.is_active == True,  # noqa: E712
                )
            ).all()
        )
    )
    is_admin, admin_permissions = _load_admin_access(db, user.id, role_codes)
    if not is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges have been revoked for this account.",
        )

    sec_state = db.scalar(select(AdminSecurityState).where(AdminSecurityState.user_id == user.id))
    if sec_state is not None and sec_state.totp_enabled:
        if not (payload.totp_code or "").strip():
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="MFA_REQUIRED: Enter the 6-digit authenticator code for this administrator account.",
            )
        decrypted_secret = decrypt_totp_secret(sec_state.totp_secret, settings)
        if not verify_totp_code(decrypted_secret, payload.totp_code or ""):
            record_audit_log(
                db,
                actor_user_id=user.id,
                actor_role="ADMIN",
                action="ADMIN_LOGIN_MFA_FAILED",
                target_type="admin_security_state",
                target_id=sec_state.id,
                correlation_id=getattr(request.state, "correlation_id", "") or str(uuid.uuid4()),
                new_values={"ip": client_ip},
            )
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid 6-digit MFA code.",
            )

    token_version = int(sec_state.token_version) if sec_state is not None else 1
    cred.last_login_at = utcnow()
    user.last_login_at = utcnow()
    _record_auth_event(
        db,
        user=user,
        role_code="ADMIN",
        event_type="LOGIN",
        auth_method="admin_password",
        request=request,
    )
    record_audit_log(
        db,
        actor_user_id=user.id,
        actor_role="ADMIN",
        action="ADMIN_LOGIN_SUCCESS",
        target_type="admin_credentials",
        target_id=cred.id,
        correlation_id=getattr(request.state, "correlation_id", "") or str(uuid.uuid4()),
        new_values={"email": cred.email, "ip": client_ip, "mfa": bool(sec_state and sec_state.totp_enabled)},
    )
    db.commit()

    token, ttl = create_admin_session_token(
        user_id=user.id,
        email=cred.email,
        token_version=token_version,
        settings=settings,
    )
    return AdminPasswordLoginResponse(
        access_token=token,
        token_type="bearer",
        expires_in=ttl,
        user_id=user.id,
        email=cred.email,
        display_name=user.display_name or f"{user.first_name} {user.last_name or ''}".strip(),
        mfa_enabled=bool(sec_state and sec_state.totp_enabled),
        admin_permissions=admin_permissions,
    )


@router.post("/admin-logout")
def admin_logout(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Revoke the current Admin HS256 JWT `jti` immediately on sign-out."""
    if not principal.is_active_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only administrator sessions can be revoked here.",
        )
    if creds is not None:
        claims = verify_admin_session_token(creds.credentials, settings)
        if claims and claims.get("jti"):
            revoke_admin_jti(
                db,
                jti=str(claims["jti"]),
                user_id=principal.user_id,
                correlation_id=getattr(request.state, "correlation_id", "") or str(uuid.uuid4()),
                ip_address=get_client_ip(request, trust_proxy=settings.trust_proxy_headers),
            )
            db.commit()
    return {"logged_out": True}


def _get_or_create_admin_security_state(
    db: Session,
    user_id: str,
    settings: Settings,
) -> AdminSecurityState:
    _maybe_create_table(db, AdminSecurityState, settings)
    row = db.scalar(select(AdminSecurityState).where(AdminSecurityState.user_id == user_id))
    if row is None:
        row = AdminSecurityState(
            id=new_uuid(),
            user_id=user_id,
            totp_secret=None,
            totp_enabled=False,
            token_version=1,
        )
        db.add(row)
        db.flush()
    return row


@router.post("/admin-logout-all")
def admin_logout_all_sessions(
    request: Request,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Invalidate ALL active Admin JWT sessions across every browser/device immediately."""
    if not principal.is_active_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only administrator accounts can invalidate admin sessions.",
        )
    sec_state = _get_or_create_admin_security_state(db, principal.user_id, settings)
    sec_state.token_version = int(sec_state.token_version) + 1
    sec_state.updated_at = utcnow()
    record_audit_log(
        db,
        actor_user_id=principal.user_id,
        actor_role="ADMIN",
        action="ADMIN_LOGOUT_ALL_SESSIONS",
        target_type="admin_security_state",
        target_id=sec_state.id,
        correlation_id=getattr(request.state, "correlation_id", "") or str(uuid.uuid4()),
        new_values={"token_version": sec_state.token_version},
        ip_address=get_client_ip(request, trust_proxy=settings.trust_proxy_headers),
    )
    db.commit()
    return {"logged_out_all": True, "token_version": int(sec_state.token_version)}


@router.get("/admin-mfa/status", response_model=AdminMfaStatusResponse)
def admin_mfa_status(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AdminMfaStatusResponse:
    if not principal.is_active_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required.")
    sec_state = _get_or_create_admin_security_state(db, principal.user_id, settings)
    db.commit()
    return AdminMfaStatusResponse(
        mfa_enabled=bool(sec_state.totp_enabled),
        mfa_enabled_at=sec_state.mfa_enabled_at,
        token_version=int(sec_state.token_version),
    )


@router.post("/admin-mfa/setup", response_model=AdminMfaSetupResponse)
def admin_mfa_setup(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AdminMfaSetupResponse:
    if not principal.is_active_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required.")
    sec_state = _get_or_create_admin_security_state(db, principal.user_id, settings)
    if sec_state.totp_enabled:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="TOTP MFA is already enabled on this administrator account.",
        )
    secret = generate_totp_secret()
    sec_state.totp_secret = encrypt_totp_secret(secret, settings)
    sec_state.updated_at = utcnow()
    db.commit()

    otpauth_uri = build_totp_uri(email=principal.email, secret=secret)
    buf = io.BytesIO()
    segno.make(otpauth_uri, error="m").save(buf, kind="svg", scale=4, xmldecl=False)
    qr_svg = buf.getvalue().decode("utf-8")
    return AdminMfaSetupResponse(secret=secret, otpauth_uri=otpauth_uri, qr_svg=qr_svg)


@router.post("/admin-mfa/verify", response_model=AdminMfaStatusResponse)
def admin_mfa_verify(
    payload: AdminMfaVerifyRequest,
    request: Request,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AdminMfaStatusResponse:
    if not principal.is_active_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required.")
    sec_state = _get_or_create_admin_security_state(db, principal.user_id, settings)
    if not sec_state.totp_secret:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Call /admin-mfa/setup first to generate a TOTP enrollment secret.",
        )
    plain_secret = decrypt_totp_secret(sec_state.totp_secret, settings)
    if not verify_totp_code(plain_secret, payload.totp_code):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid 6-digit authenticator code. Please check your device time and retry.",
        )
    if not is_totp_secret_encrypted(sec_state.totp_secret):
        sec_state.totp_secret = encrypt_totp_secret(plain_secret, settings)
    sec_state.totp_enabled = True
    sec_state.mfa_enabled_at = utcnow()
    sec_state.updated_at = utcnow()
    record_audit_log(
        db,
        actor_user_id=principal.user_id,
        actor_role="ADMIN",
        action="ADMIN_MFA_ENABLED",
        target_type="admin_security_state",
        target_id=sec_state.id,
        correlation_id=getattr(request.state, "correlation_id", "") or str(uuid.uuid4()),
        ip_address=get_client_ip(request, trust_proxy=settings.trust_proxy_headers),
    )
    db.commit()
    return AdminMfaStatusResponse(
        mfa_enabled=True,
        mfa_enabled_at=sec_state.mfa_enabled_at,
        token_version=int(sec_state.token_version),
    )


@router.post("/admin-mfa/disable", response_model=AdminMfaStatusResponse)
def admin_mfa_disable(
    payload: AdminMfaDisableRequest,
    request: Request,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AdminMfaStatusResponse:
    if not principal.is_active_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required.")
    cred = db.scalar(select(AdminCredential).where(AdminCredential.user_id == principal.user_id))
    if cred is None or not verify_admin_password(payload.password, cred.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid password.")
    sec_state = _get_or_create_admin_security_state(db, principal.user_id, settings)
    plain_secret = decrypt_totp_secret(sec_state.totp_secret, settings)
    if not sec_state.totp_enabled or not verify_totp_code(plain_secret, payload.totp_code):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid MFA code.")
    sec_state.totp_enabled = False
    sec_state.totp_secret = None
    sec_state.mfa_enabled_at = None
    sec_state.updated_at = utcnow()
    record_audit_log(
        db,
        actor_user_id=principal.user_id,
        actor_role="ADMIN",
        action="ADMIN_MFA_DISABLED",
        target_type="admin_security_state",
        target_id=sec_state.id,
        correlation_id=getattr(request.state, "correlation_id", "") or str(uuid.uuid4()),
        ip_address=get_client_ip(request, trust_proxy=settings.trust_proxy_headers),
    )
    db.commit()
    return AdminMfaStatusResponse(
        mfa_enabled=False,
        mfa_enabled_at=None,
        token_version=int(sec_state.token_version),
    )


def _get_or_create_default_wishlist(db: Session, user_id: str, settings: Settings) -> Wishlist:
    _maybe_create_table(db, Wishlist, settings)
    _maybe_create_table(db, WishlistItem, settings)
    wl = db.scalar(select(Wishlist).where(Wishlist.user_id == user_id, Wishlist.is_default == True))  # noqa: E712
    if wl is None:
        wl = Wishlist(id=new_uuid(), user_id=user_id, name="Saved Crafts", is_default=True)
        db.add(wl)
        db.flush()
    return wl


def _resolve_wishlist_target(db: Session, raw_id: str) -> tuple[str, str | None, str | None] | None:
    cleaned = (raw_id or "").strip()
    if not cleaned:
        return None
    listing = db.scalar(select(SellerProductListing).where(SellerProductListing.id == cleaned))
    if listing is not None:
        return listing.product_id, listing.product_variant_id, listing.id
    product = db.scalar(
        select(Product).where((Product.id == cleaned) | (Product.slug == cleaned))
    )
    if product is not None:
        active_listing = db.scalar(
            select(SellerProductListing)
            .where(
                SellerProductListing.product_id == product.id,
                SellerProductListing.listing_status == "ACTIVE",
            )
            .limit(1)
        )
        return (
            product.id,
            active_listing.product_variant_id if active_listing else None,
            active_listing.id if active_listing else None,
        )
    return None


def _wishlist_ids_for_user(db: Session, wishlist_id: str) -> list[str]:
    rows = list(
        db.scalars(
            select(WishlistItem)
            .where(WishlistItem.wishlist_id == wishlist_id)
            .order_by(WishlistItem.created_at.desc())
        ).all()
    )
    return [row.seller_listing_id or row.product_id for row in rows]


@router.get("/me/wishlist", response_model=WishlistResponse)
def get_my_wishlist(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> WishlistResponse:
    wl = _get_or_create_default_wishlist(db, principal.user_id, settings)
    db.commit()
    return WishlistResponse(product_ids=_wishlist_ids_for_user(db, wl.id))


@router.put("/me/wishlist", response_model=WishlistResponse)
def sync_my_wishlist(
    payload: WishlistSyncRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> WishlistResponse:
    wl = _get_or_create_default_wishlist(db, principal.user_id, settings)
    existing_items = list(
        db.scalars(select(WishlistItem).where(WishlistItem.wishlist_id == wl.id)).all()
    )
    existing_by_pid = {it.product_id: it for it in existing_items}

    desired_pids: set[str] = set()
    for raw_id in payload.product_ids:
        target = _resolve_wishlist_target(db, raw_id)
        if target is None:
            continue
        pid, vid, lid = target
        desired_pids.add(pid)
        if pid not in existing_by_pid:
            item = WishlistItem(
                id=new_uuid(),
                wishlist_id=wl.id,
                product_id=pid,
                product_variant_id=vid,
                seller_listing_id=lid,
            )
            db.add(item)
            existing_by_pid[pid] = item
        elif lid and not existing_by_pid[pid].seller_listing_id:
            existing_by_pid[pid].seller_listing_id = lid

    for pid, item in existing_by_pid.items():
        if pid not in desired_pids:
            db.delete(item)
    db.commit()
    return WishlistResponse(product_ids=_wishlist_ids_for_user(db, wl.id))


@router.post("/me/wishlist/{item_id}", response_model=WishlistResponse)
def add_to_my_wishlist(
    item_id: str,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> WishlistResponse:
    wl = _get_or_create_default_wishlist(db, principal.user_id, settings)
    target = _resolve_wishlist_target(db, item_id)
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
    pid, vid, lid = target
    existing = db.scalar(
        select(WishlistItem).where(
            WishlistItem.wishlist_id == wl.id,
            WishlistItem.product_id == pid,
        )
    )
    if existing is None:
        db.add(
            WishlistItem(
                id=new_uuid(),
                wishlist_id=wl.id,
                product_id=pid,
                product_variant_id=vid,
                seller_listing_id=lid,
            )
        )
        db.commit()
    return WishlistResponse(product_ids=_wishlist_ids_for_user(db, wl.id))


@router.delete("/me/wishlist/{item_id}", response_model=WishlistResponse)
def remove_from_my_wishlist(
    item_id: str,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> WishlistResponse:
    wl = _get_or_create_default_wishlist(db, principal.user_id, settings)
    target = _resolve_wishlist_target(db, item_id)
    if target is not None:
        pid, _, _ = target
        existing = db.scalar(
            select(WishlistItem).where(
                WishlistItem.wishlist_id == wl.id,
                (WishlistItem.product_id == pid) | (WishlistItem.seller_listing_id == item_id),
            )
        )
    else:
        existing = db.scalar(
            select(WishlistItem).where(
                WishlistItem.wishlist_id == wl.id,
                WishlistItem.seller_listing_id == item_id,
            )
        )
    if existing is not None:
        db.delete(existing)
        db.commit()
    return WishlistResponse(product_ids=_wishlist_ids_for_user(db, wl.id))


_ALLOWED_GENDERS = {"", "Female", "Male", "Non-binary", "Prefer not to say"}
_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_UPI_HANDLE_RE = re.compile(r"^[a-zA-Z0-9._*-]{2,64}@[a-zA-Z0-9.-]{2,64}$")


def _mask_upi_handle(raw: str) -> str:
    cleaned = raw.strip()
    if not cleaned:
        return ""
    if re.search(r"\b\d{12,19}\b", cleaned):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Never submit card or bank account numbers as a UPI handle.",
        )
    if not _UPI_HANDLE_RE.match(cleaned):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Enter a valid UPI handle (for example, name@bank).",
        )
    local, bank = cleaned.split("@", 1)
    if "*" in local:
        return f"{local}@{bank.lower()}"
    visible = local[:2] if len(local) > 3 else local[:1]
    masked_local = f"{visible}{'*' * max(2, len(local) - len(visible))}"
    return f"{masked_local}@{bank.lower()}"


def _validate_dob_18_plus(raw_dob: str) -> str:
    cleaned = raw_dob.strip()
    if not cleaned:
        return ""
    try:
        dob_dt = date.fromisoformat(cleaned)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Date of birth must use YYYY-MM-DD format.",
        )
    today = date.today()
    age = today.year - dob_dt.year - ((today.month, today.day) < (dob_dt.month, dob_dt.day))
    if age < 18 or age > 120:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Under DPDP Act Sec. 9, HunarLink accounts require users to be 18 years or older.",
        )
    return dob_dt.isoformat()


@router.get("/me/preferences", response_model=UserPreferencesResponse)
def get_my_preferences(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UserPreferencesResponse:
    _maybe_create_table(db, UserPreference, settings)
    user = db.scalar(select(User).where(User.id == principal.user_id))
    pref = db.scalar(select(UserPreference).where(UserPreference.user_id == principal.user_id))
    return UserPreferencesResponse(
        first_name=user.first_name if user else None,
        last_name=user.last_name if user else None,
        phone=user.phone if user else None,
        gender=(pref.gender or "") if pref else "",
        dob=(pref.dob or "") if pref else "",
        preferred_payment=(pref.preferred_payment or "Razorpay UPI Checkout") if pref else "Razorpay UPI Checkout",
        preferred_upi=(pref.preferred_upi_masked or "") if pref else "",
        avatar_color=(pref.avatar_color or "#B4471F") if pref else "#B4471F",
        avatar_photo=(pref.avatar_photo_data or "") if pref else "",
        updated_at=pref.updated_at if pref else None,
    )


@router.put("/me/preferences", response_model=UserPreferencesResponse)
def update_my_preferences(
    payload: UserPreferencesUpdateRequest,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UserPreferencesResponse:
    _maybe_create_table(db, UserPreference, settings)
    user = db.scalar(select(User).where(User.id == principal.user_id))
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    # Validate all user-supplied fields before creating or mutating ORM rows
    next_first: str | None = None
    next_last: str | None = None
    if payload.first_name is not None:
        issues = validate_safe_text("first_name", payload.first_name, required=True, min_len=1, max_len=100)
        if any(i.severity == GuardrailOutcome.BLOCK for i in issues):
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=issues[0].message)
        next_first = payload.first_name.strip()[:100]
    if payload.last_name is not None:
        issues = validate_safe_text("last_name", payload.last_name, required=False, min_len=0, max_len=100)
        if any(i.severity == GuardrailOutcome.BLOCK for i in issues):
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=issues[0].message)
        next_last = payload.last_name.strip()[:100] or None

    next_gender: str | None = None
    if payload.gender is not None:
        g = payload.gender.strip()
        if g not in _ALLOWED_GENDERS:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid gender option.")
        next_gender = g or None

    next_dob: str | None = None
    if payload.dob is not None:
        next_dob = _validate_dob_18_plus(payload.dob) or None

    next_payment: str | None = None
    if payload.preferred_payment is not None:
        issues = validate_safe_text("preferred_payment", payload.preferred_payment, required=False, min_len=0, max_len=64)
        if any(i.severity == GuardrailOutcome.BLOCK for i in issues):
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=issues[0].message)
        next_payment = payload.preferred_payment.strip()[:64] or "Razorpay UPI Checkout"

    next_upi: str | None = None
    if payload.preferred_upi is not None:
        next_upi = _mask_upi_handle(payload.preferred_upi) or None

    next_color: str | None = None
    if payload.avatar_color is not None:
        c = payload.avatar_color.strip()
        if c and not _HEX_COLOR_RE.match(c):
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid avatar color.")
        next_color = c or "#B4471F"

    next_photo: str | None = None
    if payload.avatar_photo is not None:
        ap = payload.avatar_photo.strip()
        if ap and not (
            ap.startswith("data:image/jpeg;base64,")
            or ap.startswith("data:image/png;base64,")
            or ap.startswith("data:image/webp;base64,")
            or ap.startswith("https://")
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Avatar photo must be an HTTPS URL or JPEG/PNG/WebP data image.",
            )
        next_photo = ap or None

    pref = db.scalar(select(UserPreference).where(UserPreference.user_id == principal.user_id))
    if pref is None:
        pref = UserPreference(id=new_uuid(), user_id=principal.user_id)
        db.add(pref)

    if next_first is not None:
        user.first_name = next_first
    if payload.last_name is not None:
        user.last_name = next_last
    if next_first is not None or payload.last_name is not None:
        user.display_name = f"{user.first_name} {user.last_name or ''}".strip()[:160]
    if payload.phone is not None:
        user.phone = payload.phone.strip()[:32] or None

    if payload.gender is not None:
        pref.gender = next_gender
    if payload.dob is not None:
        pref.dob = next_dob
    if payload.preferred_payment is not None:
        pref.preferred_payment = next_payment
    if payload.preferred_upi is not None:
        pref.preferred_upi_masked = next_upi
    if payload.avatar_color is not None:
        pref.avatar_color = next_color
    if payload.avatar_photo is not None:
        pref.avatar_photo_data = next_photo

    user.updated_at = utcnow()
    pref.updated_at = utcnow()
    db.commit()
    db.refresh(pref)
    return UserPreferencesResponse(
        first_name=user.first_name,
        last_name=user.last_name,
        phone=user.phone,
        gender=pref.gender or "",
        dob=pref.dob or "",
        preferred_payment=pref.preferred_payment or "Razorpay UPI Checkout",
        preferred_upi=pref.preferred_upi_masked or "",
        avatar_color=pref.avatar_color or "#B4471F",
        avatar_photo=pref.avatar_photo_data or "",
        updated_at=pref.updated_at,
    )

