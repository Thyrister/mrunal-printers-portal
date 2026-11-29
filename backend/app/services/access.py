"""Loads what a role may do and keeps the admin's changes."""
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain import access
from app.models.user import RolePermission, User


async def overrides_for(db: AsyncSession, role: str) -> dict[str, bool]:
    rows = await db.execute(select(RolePermission.permission, RolePermission.allowed).where(RolePermission.role == role))
    return {perm: allowed for perm, allowed in rows.all()}


async def granted_for(db: AsyncSession, role: str) -> frozenset[str]:
    if role in access.ADMIN_ROLES:
        return access.KEYS
    return access.effective(role, await overrides_for(db, role))


async def attach(db: AsyncSession, user: User) -> User:
    """Remember the user's permissions for the rest of the request."""
    user.granted = await granted_for(db, user.role)  # type: ignore[attr-defined]
    return user


async def matrix(db: AsyncSession) -> dict[str, list[str]]:
    """Effective permissions of every role, for the admin screen."""
    out = {"admin": sorted(access.KEYS)}
    for role in access.EDITABLE_ROLES:
        out[role] = sorted(await granted_for(db, role))
    return out


async def set_role(db: AsyncSession, role: str, wanted: set[str], admin: User) -> tuple[frozenset[str], frozenset[str]]:
    """Store ``wanted`` as the role's permissions. Returns (before, after)."""
    before = await granted_for(db, role)
    wanted = access.normalise(wanted)
    await db.execute(delete(RolePermission).where(RolePermission.role == role))
    for key in sorted(access.KEYS):
        # Only store what differs from the defaults, so the table stays small and
        # a permission added later starts from its default.
        if (key in wanted) != (key in access.DEFAULTS.get(role, frozenset())):
            db.add(RolePermission(role=role, permission=key, allowed=key in wanted, updated_by=admin.id))
    await db.flush()
    return before, await granted_for(db, role)


async def reset_role(db: AsyncSession, role: str) -> None:
    await db.execute(delete(RolePermission).where(RolePermission.role == role))
