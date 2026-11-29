"""Admin screen for what each role may do (Settings -> Access Control)."""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_roles
from app.database import get_db
from app.domain import access
from app.models.user import User
from app.services import access as access_service
from app.services.audit import log_audit

router = APIRouter(prefix="/access", tags=["Access Control"])

ROLE_LABELS = {"admin": "Admin", "manager": "Manager", "operator": "Operator"}
_admin_only = require_roles("super_admin", "admin")


class RolePermissionsUpdate(BaseModel):
    permissions: list[str] = Field(default_factory=list)


def _role(role: str) -> str:
    if role in access.ADMIN_ROLES:
        raise HTTPException(status_code=400, detail="Admin permissions are fixed: admins can always do everything")
    if role not in access.EDITABLE_ROLES:
        raise HTTPException(status_code=404, detail="Unknown role")
    return role


async def _snapshot(db: AsyncSession) -> dict:
    granted = await access_service.matrix(db)
    return {
        "permissions": [p.__dict__ for p in access.PERMISSIONS],
        "implies": access.IMPLIES,
        "roles": [
            {
                "role": role,
                "label": ROLE_LABELS[role],
                "editable": role in access.EDITABLE_ROLES,
                "granted": granted[role],
                "defaults": sorted(access.DEFAULTS.get(role, frozenset())) if role in access.EDITABLE_ROLES else sorted(access.KEYS),
            }
            for role in ("admin", *access.EDITABLE_ROLES)
        ],
    }


@router.get("")
async def get_access(db: AsyncSession = Depends(get_db), admin: User = Depends(_admin_only)):
    return await _snapshot(db)


@router.put("/{role}")
async def set_role_permissions(
    role: str,
    data: RolePermissionsUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(_admin_only),
):
    role = _role(role)
    unknown = sorted(set(data.permissions) - access.KEYS)
    if unknown:
        raise HTTPException(status_code=422, detail=f"Unknown permission: {', '.join(unknown)}")
    before, after = await access_service.set_role(db, role, set(data.permissions), admin)
    if before != after:
        await log_audit(
            db, "role_permissions", 0, "UPDATE", user=admin, request=request, entity_name=f"{ROLE_LABELS[role]} role",
            old_values={"permissions": sorted(before)}, new_values={"permissions": sorted(after)},
            description=(
                f"Changed {ROLE_LABELS[role]} permissions: "
                f"+{', '.join(sorted(after - before)) or 'none'} / -{', '.join(sorted(before - after)) or 'none'}"
            ),
        )
    await db.commit()
    return await _snapshot(db)


@router.post("/{role}/reset")
async def reset_role_permissions(
    role: str, request: Request, db: AsyncSession = Depends(get_db), admin: User = Depends(_admin_only),
):
    role = _role(role)
    before = await access_service.granted_for(db, role)
    await access_service.reset_role(db, role)
    after = await access_service.granted_for(db, role)
    if before != after:
        await log_audit(
            db, "role_permissions", 0, "UPDATE", user=admin, request=request, entity_name=f"{ROLE_LABELS[role]} role",
            old_values={"permissions": sorted(before)}, new_values={"permissions": sorted(after)},
            description=f"Reset {ROLE_LABELS[role]} permissions to the defaults",
        )
    await db.commit()
    return await _snapshot(db)
