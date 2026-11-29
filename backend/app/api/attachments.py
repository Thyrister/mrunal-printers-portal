"""Order attachments API — upload PDF/image files for orders.

Permissions:
- Upload (POST):       any authenticated user
- List/Download (GET): any authenticated user
- Update/Replace (PUT): admin / super_admin only
- Delete (DELETE):     admin / super_admin only
"""
import os
import uuid
import mimetypes
from datetime import datetime
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Request, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.config import settings
from app.models.user import User
from app.models.order import Order
from app.models.order_attachment import OrderAttachment
from app.api.deps import get_current_user, require_roles
from app.services.audit import log_audit

router = APIRouter(prefix="/orders/{order_id}/attachments", tags=["Order Attachments"])

ALLOWED_MIME_TYPES = {
    "application/pdf": ("pdf", ".pdf"),
    "image/jpeg": ("image", ".jpg"),
    "image/png": ("image", ".png"),
    "image/webp": ("image", ".webp"),
    "image/gif": ("image", ".gif"),
}
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB


def _attachment_dir(order_id: int) -> Path:
    base = Path(settings.UPLOAD_DIR) / "orders" / str(order_id)
    base.mkdir(parents=True, exist_ok=True)
    return base


def _serialize(att: OrderAttachment, uploader_name: str | None = None) -> dict:
    return {
        "id": att.id,
        "order_id": att.order_id,
        "filename": att.filename,
        "original_filename": att.original_filename,
        "file_type": att.file_type,
        "mime_type": att.mime_type,
        "size_bytes": att.size_bytes,
        "uploaded_by": att.uploaded_by,
        "uploaded_by_name": uploader_name,
        "uploaded_at": att.uploaded_at,
        "download_url": f"/api/orders/{att.order_id}/attachments/{att.id}/download",
    }


async def _get_order_or_404(db: AsyncSession, order_id: int) -> Order:
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    return order


async def _save_upload(file: UploadFile, order_id: int) -> tuple[str, str, int, str, str]:
    """Validate + save an upload. Returns (stored_filename, file_path, size, file_type, mime)."""
    mime = file.content_type or mimetypes.guess_type(file.filename or "")[0] or ""
    if mime not in ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type: {mime}. Allowed: PDF, JPEG, PNG, WebP, GIF.",
        )
    file_type, ext = ALLOWED_MIME_TYPES[mime]

    contents = await file.read()
    if len(contents) > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail=f"File exceeds {MAX_FILE_SIZE // (1024*1024)} MB limit")
    if len(contents) == 0:
        raise HTTPException(status_code=400, detail="Empty file")

    stored_name = f"{uuid.uuid4().hex}{ext}"
    target_dir = _attachment_dir(order_id)
    target_path = target_dir / stored_name
    target_path.write_bytes(contents)

    rel_path = str(target_path.relative_to(Path(settings.UPLOAD_DIR)))
    return stored_name, rel_path, len(contents), file_type, mime


@router.get("")
async def list_attachments(
    order_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await _get_order_or_404(db, order_id)
    result = await db.execute(
        select(OrderAttachment).where(OrderAttachment.order_id == order_id).order_by(OrderAttachment.uploaded_at.desc())
    )
    items = result.scalars().all()
    # Lookup uploader names
    user_ids = [a.uploaded_by for a in items if a.uploaded_by]
    name_map: dict[int, str] = {}
    if user_ids:
        u_result = await db.execute(select(User).where(User.id.in_(user_ids)))
        for u in u_result.scalars().all():
            name_map[u.id] = u.full_name
    return [_serialize(a, name_map.get(a.uploaded_by) if a.uploaded_by else None) for a in items]


@router.post("", status_code=201)
async def upload_attachment(
    order_id: int,
    request: Request,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await _get_order_or_404(db, order_id)
    stored, rel_path, size, ftype, mime = await _save_upload(file, order_id)

    att = OrderAttachment(
        order_id=order_id,
        filename=stored,
        original_filename=file.filename or stored,
        file_path=rel_path,
        file_type=ftype,
        mime_type=mime,
        size_bytes=size,
        uploaded_by=user.id,
    )
    db.add(att)
    await db.flush()
    await log_audit(
        db, "order_attachments", att.id, "CREATE",
        user=user, request=request,
        entity_name=f"Order #{order_id} attachment: {att.original_filename}",
        new_values={"order_id": order_id, "filename": att.original_filename, "size_bytes": size},
        description=f"Uploaded attachment '{att.original_filename}' to Order #{order_id}",
    )
    await db.commit()
    await db.refresh(att)
    return _serialize(att, user.full_name)


@router.get("/{attachment_id}/download")
async def download_attachment(
    order_id: int,
    attachment_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(OrderAttachment).where(
            OrderAttachment.id == attachment_id,
            OrderAttachment.order_id == order_id,
        )
    )
    att = result.scalar_one_or_none()
    if not att:
        raise HTTPException(status_code=404, detail="Attachment not found")

    abs_path = Path(settings.UPLOAD_DIR) / att.file_path
    if not abs_path.exists():
        raise HTTPException(status_code=404, detail="File missing on disk")
    return FileResponse(
        path=str(abs_path),
        media_type=att.mime_type,
        filename=att.original_filename,
    )


@router.put("/{attachment_id}")
async def replace_attachment(
    order_id: int,
    attachment_id: int,
    request: Request,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_roles("super_admin", "admin")),
):
    """Replace the file content of an existing attachment. Admin/Super Admin only."""
    result = await db.execute(
        select(OrderAttachment).where(
            OrderAttachment.id == attachment_id,
            OrderAttachment.order_id == order_id,
        )
    )
    att = result.scalar_one_or_none()
    if not att:
        raise HTTPException(status_code=404, detail="Attachment not found")

    old_values = {"original_filename": att.original_filename, "size_bytes": att.size_bytes}

    # Delete old file
    old_abs = Path(settings.UPLOAD_DIR) / att.file_path
    try:
        if old_abs.exists():
            old_abs.unlink()
    except OSError:
        pass

    stored, rel_path, size, ftype, mime = await _save_upload(file, order_id)
    att.filename = stored
    att.original_filename = file.filename or stored
    att.file_path = rel_path
    att.file_type = ftype
    att.mime_type = mime
    att.size_bytes = size
    att.uploaded_by = user.id
    att.uploaded_at = datetime.utcnow()

    await log_audit(
        db, "order_attachments", att.id, "UPDATE",
        user=user, request=request,
        entity_name=f"Order #{order_id} attachment: {att.original_filename}",
        old_values=old_values,
        new_values={"original_filename": att.original_filename, "size_bytes": size},
        description=f"Replaced attachment on Order #{order_id}",
    )
    await db.commit()
    await db.refresh(att)
    return _serialize(att, user.full_name)


@router.delete("/{attachment_id}", status_code=204)
async def delete_attachment(
    order_id: int,
    attachment_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_roles("super_admin", "admin")),
):
    """Delete an attachment. Admin/Super Admin only."""
    result = await db.execute(
        select(OrderAttachment).where(
            OrderAttachment.id == attachment_id,
            OrderAttachment.order_id == order_id,
        )
    )
    att = result.scalar_one_or_none()
    if not att:
        raise HTTPException(status_code=404, detail="Attachment not found")

    abs_path = Path(settings.UPLOAD_DIR) / att.file_path
    try:
        if abs_path.exists():
            abs_path.unlink()
    except OSError:
        pass

    await log_audit(
        db, "order_attachments", att.id, "DELETE",
        user=user, request=request,
        entity_name=f"Order #{order_id} attachment: {att.original_filename}",
        old_values={"original_filename": att.original_filename, "size_bytes": att.size_bytes},
        description=f"Deleted attachment '{att.original_filename}' from Order #{order_id}",
    )
    await db.delete(att)
    await db.commit()
    return None
