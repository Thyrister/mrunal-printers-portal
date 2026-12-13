"""Google Form order intake.

Customers fill in a shared Google Form. The admin searches by phone number, name or company name on the
New Order page, which fills the order from the latest submission. Artwork files
from that submission are copied into the order's attachments when it is saved.

Permissions: the New Order page is limited to super_admin, admin and manager.
"""
import asyncio
import base64
import re
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.attachments import ALLOWED_MIME_TYPES, MAX_FILE_SIZE, _serialize
from app.api.deps import require_permission
from app.database import get_db
from app.models.customer import Customer
from app.models.order import Order
from app.models.order_attachment import OrderAttachment
from app.models.user import User
from app.services.audit import log_audit
from app.services.storage import get_storage
from app.services.google_forms import (
    GoogleFormsError,
    fetch_artwork,
    lookup_submissions,
    lookup_submissions_by_name,
    normalize_phone,
)

router = APIRouter(prefix="/google-forms", tags=["Google Forms"])

MAX_ARTWORK_FILES = 5
MAX_NAME_MATCHES = 10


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


def _customer_json(row) -> dict:
    return {"id": row.id, "name": row.name, "company_name": row.company_name, "phone": row.phone}


def _last10(value: str | None) -> str:
    return normalize_phone(value or "")


@router.get("/lookup")
async def lookup_order_form(
    q: str | None = Query(None, min_length=2, max_length=100, description="Phone number, name or company name"),
    phone: str | None = Query(None, min_length=10, max_length=30, description="Same as q; kept for older clients"),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_permission("orders.manage")),
):
    """Find order-form submissions by phone number, or by customer / company name."""
    text = (q or phone or "").strip()
    if len(text) < 2:
        raise HTTPException(status_code=400, detail="Enter a phone number, name or company name")

    digits = normalize_phone(text)
    # Only digits and the usual phone punctuation: a phone number. Anything else is a name.
    by_phone = bool(re.fullmatch(r"[\d\s+\-()]+", text)) and len(digits) >= 10

    customers_found: list = []
    submissions: list[dict] = []
    hint: str | None = None

    if by_phone:
        try:
            bridge = await lookup_submissions(digits)
        except GoogleFormsError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.message)
        submissions = [s for s in bridge.get("submissions", []) if isinstance(s, dict)]
        # Match an existing customer by the last 10 digits of their stored phone.
        customers_found = (
            await db.execute(
                select(Customer.id, Customer.name, Customer.company_name, Customer.phone)
                .where(
                    Customer.is_active == True,  # noqa: E712
                    func.right(func.regexp_replace(Customer.phone, r"\D", "", "g"), 10) == digits,
                )
                .order_by(Customer.id)
                .limit(1)
            )
        ).all()
    else:
        term = f"%{text}%"
        customers_found = (
            await db.execute(
                select(Customer.id, Customer.name, Customer.company_name, Customer.phone)
                .where(
                    Customer.is_active == True,  # noqa: E712
                    or_(Customer.name.ilike(term), Customer.company_name.ilike(term)),
                )
                .order_by(Customer.name)
                .limit(MAX_NAME_MATCHES)
            )
        ).all()

        async def by_customer_phone(number: str) -> list[dict]:
            try:
                got = await lookup_submissions(number)
            except GoogleFormsError:
                return []
            return [s for s in got.get("submissions", []) if isinstance(s, dict)]

        phones = list(dict.fromkeys(p for p in (_last10(c.phone) for c in customers_found) if len(p) == 10))
        results = await asyncio.gather(
            *[by_customer_phone(p) for p in phones],
            _name_search(text),
        )
        *phone_results, (name_rows, hint) = results
        seen: set[int] = set()
        for rows in [*phone_results, name_rows]:
            for row in rows:
                key = row.get("row")
                if key in seen:
                    continue
                seen.add(key)
                submissions.append(row)
        if not submissions and hint:
            raise HTTPException(status_code=502, detail=hint)

    # Tie each submission to the customer with the same phone, when there is one.
    sheet_phones = {p for p in (_last10(str(s.get("phone") or "")) for s in submissions) if len(p) == 10}
    known = {}
    if sheet_phones:
        rows = (
            await db.execute(
                select(Customer.id, Customer.name, Customer.company_name, Customer.phone)
                .where(
                    Customer.is_active == True,  # noqa: E712
                    func.right(func.regexp_replace(Customer.phone, r"\D", "", "g"), 10).in_(sheet_phones),
                )
                .order_by(Customer.id.desc())
            )
        ).all()
        known = {_last10(r.phone): r for r in rows}
    cleaned = []
    for s in submissions:
        match = known.get(_last10(str(s.get("phone") or "")))
        cleaned.append({
            **_clean_submission(s),
            "customer_id": match.id if match else None,
            "customer_name": match.name if match else None,
        })
    cleaned.sort(key=lambda s: (s.get("submitted_at") or "", s.get("row") or 0), reverse=True)

    return {
        "query": text,
        "phone": digits if by_phone else None,
        # The single customer this search points at, when it is unambiguous.
        "customer": _customer_json(customers_found[0]) if len(customers_found) == 1 else None,
        "customers": [_customer_json(c) for c in customers_found],
        "submissions": cleaned,
    }


async def _name_search(text: str) -> tuple[list[dict], str | None]:
    """Submissions whose name or company contains the text, straight from the sheet.
    Returns (rows, problem); an old bridge script or an outage is a problem, not a crash,
    because customers on file can still be matched through their phone numbers."""
    try:
        bridge = await lookup_submissions_by_name(text)
    except GoogleFormsError as exc:
        return [], f"{exc.message}. Name search needs the updated Google Form bridge script (Code.gs)."
    return [s for s in bridge.get("submissions", []) if isinstance(s, dict)], None


@router.post("/import-artwork", status_code=201)
async def import_artwork(
    data: ArtworkImport,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_permission("orders.manage")),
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
        key = f"orders/{order.id}/{stored_name}"
        await get_storage().save(key, contents)

        att = OrderAttachment(
            order_id=order.id,
            filename=stored_name,
            original_filename=name[:500],
            file_path=key,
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
