from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from slowapi import Limiter
from slowapi.util import get_remote_address
from app.database import get_db
from app.models.user import User
from app.config import settings
from app.schemas.user import LoginRequest, MeOut, RefreshRequest, Token, UserCreate, UserOut, UserUpdate
from app.services.auth import verify_password, hash_password, create_access_token, create_refresh_token, decode_token
from app.services.audit import log_audit
from app.api.deps import get_current_user, require_roles
from app.domain import permissions

router = APIRouter(prefix="/auth", tags=["Authentication"])
# Roles that can be limited to production stages (admins always see everything).
STAGE_ROLES = ("manager", "operator")
limiter = Limiter(key_func=get_remote_address, storage_uri=settings.RATE_LIMIT_STORAGE_URI)


@router.post("/login", response_model=Token)
@limiter.limit("30/minute")
async def login(request: Request, data: LoginRequest, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.email == data.email))
    user = result.scalar_one_or_none()
    if not user or not verify_password(data.password, user.hashed_password):
        # Log failed attempt (best effort) — always record the entered email
        # so admins can see WHO attempted, rather than "Anonymous".
        try:
            await log_audit(
                db, "auth", user.id if user else 0, "LOGIN_FAILED",
                user=user if user else None,
                user_id=user.id if user else None,
                user_email=data.email,
                request=request,
                entity_name=data.email,
                description=f"Failed login attempt for {data.email}",
            )
            await db.commit()
        except Exception:
            await db.rollback()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    if not user.is_active:
        # Record the attempt on a deactivated account.
        try:
            await log_audit(
                db, "auth", user.id, "LOGIN_FAILED",
                user=user, request=request,
                entity_name=user.email,
                description=f"Login blocked — account deactivated: {user.email}",
            )
            await db.commit()
        except Exception:
            await db.rollback()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Your account has been deactivated. Please contact your administrator.")
    await log_audit(
        db, "auth", user.id, "LOGIN",
        user=user, request=request,
        entity_name=user.email,
        description=f"User {user.email} logged in",
    )
    await db.commit()
    return Token(
        access_token=create_access_token(user.id),
        refresh_token=create_refresh_token(user.id),
    )


@router.post("/logout")
async def logout(request: Request, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    await log_audit(
        db, "auth", user.id, "LOGOUT",
        user=user, request=request,
        entity_name=user.email,
        description=f"User {user.email} logged out",
    )
    await db.commit()
    return {"detail": "Logged out"}


@router.post("/refresh", response_model=Token)
@limiter.limit("10/minute")
async def refresh_token(request: Request, data: RefreshRequest, db: AsyncSession = Depends(get_db)):
    payload = decode_token(data.refresh_token)
    if not payload or payload.get("type") != "refresh":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")
    user_id = int(payload.get("sub"))
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return Token(
        access_token=create_access_token(user.id),
        refresh_token=create_refresh_token(user.id),
    )


@router.get("/me", response_model=MeOut)
async def get_me(user: User = Depends(get_current_user)):
    """The signed-in user with what they may do, which the app uses to show or hide screens."""
    return MeOut.model_validate({**UserOut.model_validate(user).model_dump(), "permissions": sorted(permissions.granted(user))})


@router.post("/users", response_model=UserOut)
async def create_user(
    data: UserCreate,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_roles("super_admin", "admin")),
):
    if data.role == "super_admin":
        raise HTTPException(status_code=403, detail="Cannot create a super_admin user")
    existing = (await db.execute(select(User).where(User.email == data.email))).scalar_one_or_none()
    if existing:
        detail = "Email already registered" if existing.is_active else \
            "This email belongs to a deactivated user. Reactivate them instead"
        raise HTTPException(status_code=400, detail=detail)
    user = User(
        email=data.email,
        hashed_password=hash_password(data.password),
        full_name=data.full_name,
        role=data.role,
        production_stages=data.production_stages if data.role in STAGE_ROLES else [],
    )
    db.add(user)
    await db.flush()
    await log_audit(
        db, "users", user.id, "CREATE",
        user=admin,
        entity_name=user.email,
        new_values={"email": user.email, "full_name": user.full_name, "role": user.role,
                    "production_stages": user.production_stages},
        description=f"Created user {user.email} ({user.role})",
    )
    await db.commit()
    await db.refresh(user)
    return user


@router.get("/users", response_model=list[UserOut])
async def list_users(db: AsyncSession = Depends(get_db), user: User = Depends(require_roles("super_admin", "admin"))):
    result = await db.execute(select(User).order_by(User.id))
    return result.scalars().all()


async def _managed_user(db: AsyncSession, user_id: int, admin: User, action: str = "deactivate") -> User:
    target = await db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    if target.role == "super_admin":
        raise HTTPException(status_code=403, detail=f"Super Admin cannot be {'edited' if action == 'edit' else 'deactivated'}")
    if target.id == admin.id and action != "edit":
        raise HTTPException(status_code=400, detail="Cannot deactivate yourself")
    return target


@router.put("/users/{user_id}", response_model=UserOut)
async def update_user(
    user_id: int,
    data: UserUpdate,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_roles("super_admin", "admin")),
):
    """Change a user's name, role or production stages. A user without the "see every
    job card" permission sees only the job cards waiting on one of their stages."""
    target = await _managed_user(db, user_id, admin, action="edit")
    if target.id == admin.id and data.role is not None and data.role != target.role:
        raise HTTPException(status_code=400, detail="You cannot change your own role")
    old = {"full_name": target.full_name, "role": target.role, "production_stages": list(target.production_stages)}
    if data.full_name is not None:
        target.full_name = data.full_name
    if data.role is not None:
        target.role = data.role
    if target.role not in STAGE_ROLES:
        target.production_stages = []
    elif data.production_stages is not None:
        target.production_stages = data.production_stages
    new = {"full_name": target.full_name, "role": target.role, "production_stages": list(target.production_stages)}
    if new != old:
        await log_audit(
            db, "users", target.id, "UPDATE", user=admin, entity_name=target.email,
            old_values=old, new_values=new, description=f"Updated user {target.email}",
        )
        await db.commit()
        await db.refresh(target)
    return target


@router.delete("/users/{user_id}")
async def deactivate_user(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_roles("super_admin", "admin")),
):
    """Deactivate a user. The row stays so orders, invoices and the audit log keep who did what."""
    target = await _managed_user(db, user_id, admin)
    if target.is_active:
        target.is_active = False
        await log_audit(
            db, "users", target.id, "UPDATE", user=admin, entity_name=target.email,
            old_values={"is_active": True}, new_values={"is_active": False},
            description=f"Deactivated user {target.email}",
        )
        await db.commit()
    return {"detail": "User deactivated"}


@router.post("/users/{user_id}/activate", response_model=UserOut)
async def activate_user(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_roles("super_admin", "admin")),
):
    target = await _managed_user(db, user_id, admin)
    if not target.is_active:
        target.is_active = True
        await log_audit(
            db, "users", target.id, "UPDATE", user=admin, entity_name=target.email,
            old_values={"is_active": False}, new_values={"is_active": True},
            description=f"Reactivated user {target.email}",
        )
        await db.commit()
        await db.refresh(target)
    return target


@router.post("/change-password")
async def change_password(
    data: dict,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    current_password = data.get("current_password", "")
    new_password = data.get("new_password", "")
    if not current_password or not new_password:
        raise HTTPException(status_code=400, detail="Both current and new password are required")
    if len(new_password) < 8:
        raise HTTPException(status_code=400, detail="New password must be at least 8 characters")
    if not verify_password(current_password, user.hashed_password):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    user.hashed_password = hash_password(new_password)
    await log_audit(
        db, "users", user.id, "UPDATE",
        user=user, request=request,
        entity_name=user.email,
        description="Changed own password",
    )
    await db.commit()
    return {"detail": "Password changed successfully"}
