from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.database import get_db
from app.models.settings import Setting, DropdownOption
from app.schemas.dashboard import SettingOut, SettingUpdate, DropdownOptionCreate, DropdownOptionUpdate, DropdownOptionOut
from app.api.deps import get_current_user, require_roles
from app.models.user import User

router = APIRouter(prefix="/settings", tags=["Settings"])


@router.get("", response_model=list[SettingOut])
async def list_settings(db: AsyncSession = Depends(get_db), user: User = Depends(require_roles("super_admin", "admin"))):
    result = await db.execute(select(Setting).order_by(Setting.key))
    return result.scalars().all()


@router.get("/{key}", response_model=SettingOut)
async def get_setting(key: str, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    result = await db.execute(select(Setting).where(Setting.key == key))
    setting = result.scalar_one_or_none()
    if not setting:
        raise HTTPException(status_code=404, detail="Setting not found")
    return setting


@router.put("/{key}", response_model=SettingOut)
async def update_setting(key: str, data: SettingUpdate, db: AsyncSession = Depends(get_db), user: User = Depends(require_roles("super_admin", "admin"))):
    result = await db.execute(select(Setting).where(Setting.key == key))
    setting = result.scalar_one_or_none()
    if not setting:
        setting = Setting(key=key, value=data.value, updated_by=user.id)
        db.add(setting)
    else:
        setting.value = data.value
        setting.updated_by = user.id
    await db.commit()
    await db.refresh(setting)
    return setting


@router.get("/dropdowns/{category}", response_model=list[DropdownOptionOut])
async def list_dropdown_options(category: str, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    result = await db.execute(
        select(DropdownOption)
        .where(DropdownOption.category == category, DropdownOption.is_active == True)
        .order_by(DropdownOption.sort_order)
    )
    return result.scalars().all()


@router.post("/dropdowns", response_model=DropdownOptionOut, status_code=201)
async def create_dropdown_option(data: DropdownOptionCreate, db: AsyncSession = Depends(get_db), user: User = Depends(require_roles("super_admin", "admin"))):
    fields = data.model_dump()
    fields["value"] = fields["value"] or fields["label"]
    fields["sort_order"] = fields["sort_order"] or 0
    option = DropdownOption(**fields)
    db.add(option)
    await db.commit()
    await db.refresh(option)
    return option


@router.put("/dropdowns/{option_id}", response_model=DropdownOptionOut)
async def update_dropdown_option(option_id: int, data: DropdownOptionUpdate, db: AsyncSession = Depends(get_db), user: User = Depends(require_roles("super_admin", "admin"))):
    result = await db.execute(select(DropdownOption).where(DropdownOption.id == option_id))
    option = result.scalar_one_or_none()
    if not option:
        raise HTTPException(status_code=404, detail="Option not found")
    changes = data.model_dump(exclude_unset=True)
    if changes.get("label") is None:
        changes.pop("label", None)
    if not changes.get("value"):
        # Blank means "keep the stored value": orders already saved hold it, so a
        # renamed label must not change it.
        changes.pop("value", None)
    if "sort_order" in changes:
        changes["sort_order"] = changes["sort_order"] or 0
    if "is_active" in changes and changes["is_active"] is None:
        del changes["is_active"]
    for key, value in changes.items():
        setattr(option, key, value)
    if not option.value:
        option.value = option.label  # a blank Value means "same as the label"
    await db.commit()
    await db.refresh(option)
    return option


@router.delete("/dropdowns/{option_id}", status_code=204)
async def delete_dropdown_option(option_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(require_roles("super_admin", "admin"))):
    result = await db.execute(select(DropdownOption).where(DropdownOption.id == option_id))
    option = result.scalar_one_or_none()
    if not option:
        raise HTTPException(status_code=404, detail="Option not found")
    option.is_active = False
    await db.commit()
