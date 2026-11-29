"""Google Form order intake.

Customers fill in a shared Google Form. The admin searches by phone number on the
New Order page, which fills the order from the latest submission. Artwork files
from that submission are copied into the order's attachments when it is saved.

Permissions: the New Order page is limited to super_admin, admin and manager.
"""
import base64
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.attachments import ALLOWED_MIME_TYPES, MAX_FILE_SIZE, _attachment_dir, _serialize
from app.api.deps import require_roles
from app.config import settings
from app.database import get_db
from app.models.customer import Customer
from app.models.order import Order
from app.models.order_attachment import OrderAttachment
from app.models.user import User
from app.services.audit import log_audit
from app.services.google_forms import (
    GoogleFormsError,
    fetch_artwork,
    lookup_submissions,
    normalize_phone,
)

router = APIRouter(prefix="/google-forms", tags=["Google Forms"])

MAX_ARTWORK_FILES = 5
ORDER_ROLES = ("super_admin", "admin", "manager")


def _positive_int(value) -> int | None:
    """A whole number above zero, or None. The sheet may hold blanks or text."""
    try:
        number = int(round(float(value)))
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _clean_submission(row: dict) -> dict:
    """The bridge's submission with Paper GSM always present as a whole number or null,
    so a form without that question (or an old script deployment) still works."""
    return {**row, "gsm": _positive_int(row.get("gsm"))}


class ArtworkImport(BaseModel):
    order_id: int
    file_ids: list[str] = Field(..., min_length=1, max_length=MAX_ARTWORK_FILES)


@router.get("/lookup")
async def lookup_order_form(
    phone: str = Query(..., min_length=10, max_length=30),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_roles(*ORDER_ROLES)),
):
    digits = normalize_phone(phone)
    if len(digits) != 10:
        raise HTTPException(status_code=400, detail="Enter a 10-digit phone number")

    try:
        bridge = await lookup_submissions(digits)
    except GoogleFormsError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)

    # Match an existing customer by the last 10 digits of their stored phone.
    customer_row = (
        await db.execute(
            select(Customer.id, Customer.name, Customer.company_name)
            .where(
                Customer.is_active == True,  # noqa: E712
                func.right(func.regexp_replace(Customer.phone, r"\D", "", "g"), 10) == digits,
            )
            .order_by(Customer.id)
            .limit(1)
        )
    ).first()

    return {
        "phone": digits,
        "customer": (
            {"id": customer_row.id, "name": customer_row.name, "company_name": customer_row.company_name}
            if customer_row
            else None
        ),
        "submissions": [_clean_submission(s) for s in bridge.get("submissions", []) if isinstance(s, dict)],
    }


@router.post("/import-artwork", status_code=201)
async def import_artwork(
    data: ArtworkImport,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_roles(*ORDER_ROLES)),
):
    """Copy artwork files from a Google Form submission onto an order as attachments.

    Every file is fetched and checked before anything is written, so a bad file
    leaves the order unchanged.
    """
    order = (await db.execute(select(Order).where(Order.id == data.order_id))).scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    fetched: list[tuple[str, str, bytes]] = []
    for file_id in dict.fromkeys(data.file_ids):  # drop repeats, keep order
        try:
            bundle = await fetch_artwork(file_id)
        except GoogleFormsError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.message)

        name = str(bundle.get("name") or file_id)
        mime = str(bundle.get("mime") or "")
        if mime not in ALLOWED_MIME_TYPES:
            raise HTTPException(status_code=400, detail=f"'{name}' is not a PDF or image ({mime or 'unknown type'})")
        try:
            contents = base64.b64decode(bundle.get("data") or "", validate=True)
        except ValueError:
            raise HTTPException(status_code=502, detail=f"Google Form bridge sent invalid data for '{name}'")
        if not contents:
            raise HTTPException(status_code=400, detail=f"'{name}' is empty")
        if len(contents) > MAX_FILE_SIZE:
            raise HTTPException(status_code=413, detail=f"'{name}' exceeds {MAX_FILE_SIZE // (1024 * 1024)} MB")
        fetched.append((name, mime, contents))

    created: list[OrderAttachment] = []
    for name, mime, contents in fetched:
        file_type, ext = ALLOWED_MIME_TYPES[mime]
        stored_name = f"{uuid.uuid4().hex}{ext}"
        target_path = _attachment_dir(order.id) / stored_name
        target_path.write_bytes(contents)

        att = OrderAttachment(
            order_id=order.id,
            filename=stored_name,
            original_filename=name[:500],
            file_path=str(target_path.relative_to(Path(settings.UPLOAD_DIR))),
            file_type=file_type,
            mime_type=mime,
            size_bytes=len(contents),
            uploaded_by=user.id,
        )
        db.add(att)
        await db.flush()
        await log_audit(
            db, "order_attachments", att.id, "CREATE",
            user=user, request=request,
            entity_name=f"Order #{order.order_number} attachment: {name}",
            new_values={"order_id": order.id, "filename": name, "size_bytes": len(contents), "source": "google_form"},
            description=f"Imported artwork '{name}' from Google Form to Order #{order.order_number}",
        )
        created.append(att)

    await db.commit()
    for att in created:
        await db.refresh(att)
    return [_serialize(att, user.full_name) for att in created]
