"""Order attachments API — upload PDF/image files for orders.

Permissions:
- List/Download (GET): orders.view, or access to the job card on that order
- Upload (POST):       orders.manage
- Update/Replace (PUT), Delete (DELETE): orders.manage and records.cancel
"""
import uuid
import mimetypes
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.user import User
from app.models.order import Order
from app.models.order_attachment import OrderAttachment
from app.api.deps import get_current_user, require_permission
from app.domain import permissions
from app.services.audit import log_audit
from app.services.storage import get_storage

router = APIRouter(prefix="/orders/{order_id}/attachments", tags=["Order Attachments"])

ALLOWED_MIME_TYPES = {
    "application/pdf": ("pdf", ".pdf"),
    "image/jpeg": ("image", ".jpg"),
    "image/png": ("image", ".png"),
    "image/webp": ("image", ".webp"),
    "image/gif": ("image", ".gif"),
}
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB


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


async def _readable_order(db: AsyncSession, order_id: int, user: User) -> Order:
    order = await _get_order_or_404(db, order_id)
    if not permissions.has(user, "orders.view") and not (
        order.job_number is not None and permissions.can_view_job(user, order)
    ):
        raise HTTPException(status_code=403, detail="You do not have permission to view this order")
    return order


async def _save_upload(file: UploadFile, order_id: int) -> tuple[str, str, int, str, str]:
    """Validate + save an upload. Returns (stored_filename, storage_key, size, file_type, mime)."""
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
    key = f"orders/{order_id}/{stored_name}"
    await get_storage().save(key, contents)
    return stored_name, key, len(contents), file_type, mime


@router.get("")
async def list_attachments(
    order_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await _readable_order(db, order_id, user)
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
    user: User = Depends(require_permission("orders.manage")),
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
    await _readable_order(db, order_id, user)
    result = await db.execute(
        select(OrderAttachment).where(
            OrderAttachment.id == attachment_id,
            OrderAttachment.order_id == order_id,
        )
    )
    att = result.scalar_one_or_none()
    if not att:
        raise HTTPException(status_code=404, detail="Attachment not found")

    return await get_storage().download(att.file_path, att.mime_type, att.original_filename)


@router.put("/{attachment_id}")
async def replace_attachment(
    order_id: int,
    attachment_id: int,
    request: Request,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_permission("orders.manage", "records.cancel")),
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

    old_key = att.file_path
    stored, rel_path, size, ftype, mime = await _save_upload(file, order_id)
    att.filename = stored
    att.original_filename = file.filename or stored
    att.file_path = rel_path
    att.file_type = ftype
    att.mime_type = mime
    att.size_bytes = size
    att.uploaded_by = user.id
    att.uploaded_at = datetime.now(timezone.utc)

    await log_audit(
        db, "order_attachments", att.id, "UPDATE",
        user=user, request=request,
        entity_name=f"Order #{order_id} attachment: {att.original_filename}",
        old_values=old_values,
        new_values={"original_filename": att.original_filename, "size_bytes": size},
        description=f"Replaced attachment on Order #{order_id}",
    )
    await db.commit()
    await get_storage().delete(old_key)
    await db.refresh(att)
    return _serialize(att, user.full_name)


@router.delete("/{attachment_id}", status_code=204)
async def delete_attachment(
    order_id: int,
    attachment_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_permission("orders.manage", "records.cancel")),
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

    await log_audit(
        db, "order_attachments", att.id, "DELETE",
        user=user, request=request,
        entity_name=f"Order #{order_id} attachment: {att.original_filename}",
        old_values={"original_filename": att.original_filename, "size_bytes": att.size_bytes},
        description=f"Deleted attachment '{att.original_filename}' from Order #{order_id}",
    )
    key = att.file_path
    await db.delete(att)
    await db.commit()
    await get_storage().delete(key)
    return None
