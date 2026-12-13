"""Sales and purchase order workflows.

Functions here change the session but never commit: the router commits once
per request, so the order, its stock movements, the audit entry and any
notifications are saved together or not at all.
"""
import secrets
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError, NotFound
from app.domain import permissions, workflows
from app.domain.pricing import apply_purchase_totals, apply_sale_totals, coating_type_from_hsl, money, sheets_for
from app.domain.production import order_choice_fields, recompute_production_chain
from app.models.customer import Customer
from app.models.inventory import InventoryItem, StockMovementKind
from app.models.invoice import Invoice, InvoiceStatus
from app.models.order import (
    JobStatus,
    Order,
    OrderItem,
    OrderStatus,
    OrderType,
    PurchasePayment,
    amount_paid,
    balance_due,
)
from app.models.supplier import Supplier
from app.schemas.order import (
    OrderCreate,
    OrderUpdate,
    PurchasePaymentCreate,
    billing_error,
    has_printing,
    missing_sale_choices,
    purchase_billing_error,
)
from app.services import inventory, stock
from app.services.audit import Actor, log_audit
from app.services.locking import lock_order
from app.services.merge import three_way_merge
from app.services.notifications import notify_user
from app.services.numbering import next_order_number


PRODUCTION_CHOICES = ("surface_finishing", "punching", "pasting", "slitting", "hsl_coating")


def require_sale_choices(printing, surface_finishing, punching, pasting, job_description=None, slitting=None) -> None:
    """A sales order cannot be saved until Printing and every production choice
    that applies to its job description (Surface and Finishing, Punching,
    Pasting) has a selection (or "None of the above")."""
    missing = missing_sale_choices(
        printing, surface_finishing, punching, pasting, order_choice_fields(job_description), slitting
    )
    if missing:
        raise DomainError(f"Select an option, or \"None of the above\", for: {', '.join(missing)}.")


def require_billing(billing_options: list[str] | None, gst_rate: float | None, purchase: bool = False) -> float:
    """Validate an order's Billing choice and return the GST % to store
    (0 unless the order is billed With GST)."""
    err = (purchase_billing_error if purchase else billing_error)(billing_options, gst_rate)
    if err:
        raise DomainError(err)
    return float(gst_rate or 0) if "with_gst" in (billing_options or []) else 0.0


async def _require_party(db: AsyncSession, order_type: OrderType, customer_id: int | None, supplier_id: int | None) -> None:
    if order_type == OrderType.SALE:
        if not customer_id:
            raise DomainError("Select the customer for this sales order")
        if not await db.scalar(select(Customer.id).where(Customer.id == customer_id, Customer.is_active.is_(True))):
            raise NotFound("Customer not found")
    else:
        if not supplier_id:
            raise DomainError("Select the supplier for this purchase order")
        if not await db.scalar(select(Supplier.id).where(Supplier.id == supplier_id, Supplier.is_active.is_(True))):
            raise NotFound("Supplier not found")


async def _party_name(db: AsyncSession, customer_id: int | None) -> str | None:
    if not customer_id:
        return None
    return await db.scalar(select(Customer.name).where(Customer.id == customer_id))


async def build_order_items(db: AsyncSession, items_data: list, supplier_id: int | None = None) -> list[OrderItem]:
    """Resolve OrderItemCreate entries (inventory items) into OrderItem rows.

    With ``supplier_id`` (purchase orders) every material must be one that the
    supplier supplies."""
    supplied: set[int] | None = None
    supplier_name = ""
    if supplier_id is not None and items_data:
        supplier = (await db.execute(select(Supplier).where(Supplier.id == supplier_id))).scalar_one_or_none()
        if not supplier:
            raise DomainError("Supplier not found")
        supplied = {m.id for m in supplier.materials}
        supplier_name = supplier.name
    out: list[OrderItem] = []
    for item_data in items_data or []:
        material = (await db.execute(select(InventoryItem).where(InventoryItem.id == item_data.material_id))).scalar_one_or_none()
        if not material:
            raise DomainError(f"Inventory item ID {item_data.material_id} not found")
        if supplied is not None and material.id not in supplied:
            raise DomainError(
                f"{material.name} is not supplied by {supplier_name}. Link it to the supplier first or pick another material."
            )
        out.append(OrderItem(
            material_id=material.id,
            product_name=material.name,
            description=(item_data.description or "").strip() or None,
            unit=material.unit,
            quantity=item_data.quantity,
            unit_price=item_data.unit_price,
            line_total=money(Decimal(str(item_data.quantity)) * Decimal(str(item_data.unit_price))),
        ))
    return out


def order_out(order: Order, show_money: bool = True) -> dict[str, Any]:
    """The order as the API shows it. Without ``show_money`` every price, value, tax and
    payment is left out."""
    customer_name = order.customer.name if order.customer else order.party_name
    data = {
        "id": order.id,
        "order_number": order.order_number,
        "order_type": order.order_type,
        "customer_id": order.customer_id,
        "supplier_id": order.supplier_id,
        "customer_name": customer_name,
        "supplier_name": order.supplier.name if order.supplier else None,
        "order_date": order.order_date,
        "received_date": order.received_date,
        "deliver_by_date": order.deliver_by_date,
        "po_number": order.po_number,
        "job_name": order.job_name,
        "job_description": order.job_description,
        "job_size": order.job_size,
        "printing": order.printing,
        "printing_front": order.printing_front,
        "printing_back": order.printing_back,
        "surface_finishing": list(order.surface_finishing or []),
        "punching": list(order.punching or []),
        "pasting": list(order.pasting or []),
        "slitting": list(order.slitting or []),
        "hsl_coating": list(order.hsl_coating or []),
        "billing_options": list(order.billing_options or []),
        "paper_type": order.paper_type,
        "gsm": order.gsm,
        "ups": order.ups,
        "qty": order.qty,
        "sheet_quantity": order.sheet_quantity,
        "rate": float(order.rate) if order.rate is not None else None,
        "subtotal": float(order.subtotal),
        "tax_rate": float(order.tax_rate),
        "tax_amount": float(order.tax_amount),
        "total": float(order.total),
        "status": order.status,
        "notes": order.notes,
        "assigned_to": order.assigned_to,
        "assigned_to_name": order.assigned_user.full_name if order.assigned_user else None,
        "items": [
            {
                "id": i.id,
                "material_id": i.material_id,
                "product_name": i.product_name,
                "description": i.description,
                "unit": i.unit,
                "quantity": float(i.quantity),
                "unit_price": float(i.unit_price),
                "line_total": float(i.line_total),
            }
            for i in order.items
        ],
        "amount_paid": amount_paid(order),
        "balance_due": balance_due(order),
        "payments": [
            {
                "id": p.id,
                "amount": float(p.amount),
                "paid_on": p.paid_on,
                "method": p.method,
                "reference": p.reference,
                "notes": p.notes,
                "created_at": p.created_at,
            }
            for p in order.payments
        ],
        "created_at": order.created_at,
        "version": order.version,
        # Job Card lives on this exact same `orders` row once initialized.
        "print_job_id": order.id if order.job_number is not None else None,
        "print_job_number": order.job_number,
        "print_job_status": order.job_status,
        "current_stage": order.current_stage,
    }
    return data if show_money else _without_money(data)


MONEY_FIELDS = ("rate", "subtotal", "tax_rate", "tax_amount", "total", "amount_paid", "balance_due")


def _without_money(data: dict[str, Any]) -> dict[str, Any]:
    out = {**data, **{name: None for name in MONEY_FIELDS}, "payments": []}
    out["items"] = [{**i, "unit_price": None, "line_total": None} for i in data["items"]]
    return out


def _items_key_without_price(items: Any) -> Any:
    return sorted(
        (int(i.get("material_id") or 0), round(float(i.get("quantity") or 0), 6), (i.get("description") or "").strip())
        for i in (items or [])
    )


def _items_key(items: Any) -> Any:
    """Compare order lines by what the user edits, ignoring server-only keys."""
    return sorted(
        (int(i.get("material_id") or 0), round(float(i.get("quantity") or 0), 6), round(float(i.get("unit_price") or 0), 6),
         (i.get("description") or "").strip())
        for i in (items or [])
    )


async def _audit(db: AsyncSession, actor: Actor, order: Order, description: str, **new_values: Any) -> None:
    await log_audit(
        db, "orders", order.id, "UPDATE", actor=actor,
        entity_name=f"Order #{order.order_number}",
        new_values=new_values or None,
        description=description,
    )


async def _notify_assignee(db: AsyncSession, order: Order, title: str, message: str, type: str, link: str = "/orders") -> None:
    if order.assigned_to:
        await notify_user(db, order.assigned_to, title, message, type=type, link=link)


def _can_price(actor: Actor) -> bool:
    return permissions.has(actor.user, "financials.manage")


async def create_order(db: AsyncSession, actor: Actor, data: OrderCreate) -> Order:
    is_purchase = data.order_type == OrderType.PURCHASE
    can_price = _can_price(actor)
    if not can_price:
        # Pricing and billing are for people who may edit financials; an admin fills them in later.
        data = data.model_copy(update={
            "rate": None, "tax_rate": 0, "billing_options": [],
            "items": [i.model_copy(update={"unit_price": 0}) for i in data.items],
        })
    if data.enquiry and is_purchase:
        raise DomainError("Only sales orders can be saved as an enquiry")
    if not is_purchase:
        applicable = order_choice_fields(data.job_description)
        for field in PRODUCTION_CHOICES:
            if field not in applicable:  # not part of this job's route
                setattr(data, field, [])
        require_sale_choices(
            data.printing, data.surface_finishing, data.punching, data.pasting, data.job_description, data.slitting
        )
    await _require_party(db, data.order_type, data.customer_id, data.supplier_id)
    tax_rate = require_billing(data.billing_options, data.tax_rate, purchase=is_purchase) if can_price else 0.0
    items = await build_order_items(db, data.items, data.supplier_id if is_purchase else None)

    order = Order(
        order_number=await next_order_number(db),
        order_type=data.order_type,
        customer_id=data.customer_id,
        supplier_id=data.supplier_id,
        party_name=await _party_name(db, data.customer_id),
        order_date=data.order_date,
        received_date=data.received_date,
        deliver_by_date=data.deliver_by_date,
        po_number=data.po_number,
        job_name=data.job_name,
        job_description=data.job_description,
        job_size=data.job_size,
        full_size=data.job_size,
        printing=data.printing,
        printing_front=data.printing_front if has_printing(data.printing) else None,
        printing_back=data.printing_back if has_printing(data.printing) else None,
        surface_finishing=data.surface_finishing,
        punching=data.punching,
        pasting=data.pasting,
        slitting=data.slitting,
        hsl_coating=data.hsl_coating,
        billing_options=data.billing_options,
        coating_type=coating_type_from_hsl(data.hsl_coating),
        paper_type=data.paper_type,
        gsm=data.gsm,
        ups=data.ups,
        qty=data.qty,
        sheet_quantity=sheets_for(data.qty, data.ups) or data.sheet_quantity,
        rate=data.rate,
        tax_rate=tax_rate,
        status=OrderStatus.ENQUIRY if data.enquiry else OrderStatus.DRAFT,
        notes=data.notes,
        assigned_to=data.assigned_to,
        created_by=actor.user.id,
    )
    order.items = items
    if is_purchase and items:
        apply_purchase_totals(order, (i.line_total for i in items))
    else:
        apply_sale_totals(order)
    db.add(order)
    await db.flush()

    await log_audit(
        db, "orders", order.id, "CREATE", actor=actor,
        entity_name=f"Order #{order.order_number}",
        new_values={"order_number": order.order_number, "order_type": data.order_type,
                    "customer_id": data.customer_id, "total": float(order.total)},
        description=(f"Created Enquiry #{order.order_number}" if data.enquiry
                     else f"Created Order #{order.order_number} ({data.order_type})"),
    )
    if data.assigned_to:
        await notify_user(db, data.assigned_to, "Order Assigned",
                          f"Order #{order.order_number} ({data.order_type}) has been assigned to you.",
                          type="info", link=f"/orders/{order.id}/edit")
    return order


def _merge_update(order: Order, data: OrderUpdate, can_price: bool = True) -> OrderUpdate:
    incoming = data.model_dump(exclude_unset=True, exclude={"base"})
    items_key = _items_key
    if not can_price:
        # Prices, tax and billing stay as they are. Edited lines keep their material's current price.
        for name in ("rate", "tax_rate", "billing_options"):
            incoming.pop(name, None)
        if incoming.get("items") is not None:
            prices: dict[Any, float] = {}
            for existing in order.items:
                prices.setdefault(existing.material_id, float(existing.unit_price))
            incoming["items"] = [{**i, "unit_price": prices.get(i["material_id"], 0)} for i in incoming["items"]]
        items_key = _items_key_without_price
    applied = three_way_merge(incoming, data.base, order_out(order), normalizers={"items": items_key})
    return OrderUpdate.model_validate(applied)


async def update_order(db: AsyncSession, actor: Actor, order_id: int, data: OrderUpdate) -> Order:
    order = await lock_order(db, order_id)
    if order.order_type == OrderType.PURCHASE:
        if order.status != OrderStatus.DRAFT:
            raise DomainError("Only draft purchase orders can be edited")
    elif order.status in (OrderStatus.COMPLETED, OrderStatus.CANCELLED) or order.job_status in (JobStatus.DELIVERED, JobStatus.CANCELLED):
        raise DomainError("Completed or cancelled orders cannot be edited")

    can_price = _can_price(actor)
    data = _merge_update(order, data, can_price)
    fields = data.model_fields_set
    old_job_size = order.job_size
    if data.customer_id is not None or data.supplier_id is not None:
        await _require_party(db, order.order_type, data.customer_id or order.customer_id,
                             data.supplier_id or order.supplier_id)

    for name in ("po_number", "job_description", "paper_type", "received_date", "deliver_by_date",
                 "notes", "assigned_to", "printing_front", "printing_back", "gsm", "ups", "qty", "rate"):
        if name in fields:
            setattr(order, name, getattr(data, name))
    for name in ("job_name", "printing", "surface_finishing", "punching", "pasting", "slitting", "order_date", "supplier_id"):
        if getattr(data, name) is not None:
            setattr(order, name, getattr(data, name))
    if "job_size" in fields:
        order.job_size = data.job_size
        if not order.full_size or order.full_size == old_job_size:
            order.full_size = data.job_size
    if not has_printing(order.printing):
        order.printing_front = None
        order.printing_back = None
    if data.hsl_coating is not None:
        order.hsl_coating = data.hsl_coating
        derived = coating_type_from_hsl(data.hsl_coating)
        if derived is not None or not order.coating_type:
            order.coating_type = derived
    if order.order_type == OrderType.SALE:
        applicable = order_choice_fields(order.job_description)
        for field in PRODUCTION_CHOICES:
            if field not in applicable and getattr(order, field):
                setattr(order, field, [])
        require_sale_choices(
            order.printing, order.surface_finishing, order.punching, order.pasting, order.job_description,
            order.slitting,
        )
    if "sheet_quantity" in fields and data.sheet_quantity is not None:
        order.sheet_quantity = data.sheet_quantity
    if data.customer_id is not None:
        order.customer_id = data.customer_id
        order.party_name = await _party_name(db, data.customer_id) or order.party_name

    if can_price:
        billing = data.billing_options if data.billing_options is not None else list(order.billing_options or [])
        tax_rate = data.tax_rate if data.tax_rate is not None else float(order.tax_rate)
        order.tax_rate = require_billing(billing, tax_rate, purchase=order.order_type == OrderType.PURCHASE)
        order.billing_options = billing

    if data.items is not None and order.status in (OrderStatus.DRAFT, OrderStatus.ENQUIRY):
        for item in list(order.items):
            await db.delete(item)
        supplier_id = order.supplier_id if order.order_type == OrderType.PURCHASE else None
        order.items = await build_order_items(db, data.items, supplier_id)

    if order.order_type == OrderType.PURCHASE:
        apply_purchase_totals(order, (i.line_total for i in order.items))
    else:
        apply_sale_totals(order)
    if order.job_number is not None:
        recompute_production_chain(order)

    await db.flush()
    await log_audit(
        db, "orders", order.id, "UPDATE", actor=actor,
        entity_name=f"Order #{order.order_number}",
        new_values=data.model_dump(exclude_unset=True, mode="json"),
        description=f"Updated Order #{order.order_number}",
    )
    return order


SALE_ISSUE, SALE_RETURN = StockMovementKind.SALE_ISSUE, StockMovementKind.SALE_RETURN
PO_RECEIPT, PO_REVERSAL = StockMovementKind.PO_RECEIPT, StockMovementKind.PO_REVERSAL


def _move(actor: Actor, order: Order, kind: StockMovementKind) -> dict[str, Any]:
    return {"kind": kind, "order_id": order.id, "user_id": actor.user.id, "note": f"Order #{order.order_number}"}


async def convert_enquiry(db: AsyncSession, actor: Actor, order_id: int) -> Order:
    """Take an enquiry forward as a new order (a draft), which is then confirmed as usual."""
    order = await lock_order(db, order_id)
    if order.status != OrderStatus.ENQUIRY:
        raise DomainError("Only an enquiry can be converted to an order")
    workflows.ensure_order_transition(order.order_type, order.status, OrderStatus.DRAFT)
    order.status = OrderStatus.DRAFT
    await _audit(db, actor, order, f"Converted Enquiry #{order.order_number} to an order", status="draft")
    return order


async def confirm_order(db: AsyncSession, actor: Actor, order_id: int) -> Order:
    order = await lock_order(db, order_id)
    if order.status == OrderStatus.ENQUIRY:
        raise DomainError("Convert the enquiry to an order before confirming it")
    if order.status != OrderStatus.DRAFT:
        raise DomainError("Only draft orders can be confirmed")
    is_purchase = order.order_type == OrderType.PURCHASE
    target = OrderStatus.PLACED if is_purchase else OrderStatus.CONFIRMED
    workflows.ensure_order_transition(order.order_type, order.status, target)
    if not is_purchase:
        for item in order.items:
            if item.material_id:
                await stock.move_stock(db, item.material_id, -Decimal(str(item.quantity)), **_move(actor, order, SALE_ISSUE))
    order.status = target
    label = "placed" if is_purchase else "confirmed"
    await _audit(db, actor, order, f"{label.title()} Order #{order.order_number}", status=label)
    await _notify_assignee(db, order, f"Order {label.title()}", f"Order #{order.order_number} has been {label}.", "success")
    return order


async def receive_purchase_order(db: AsyncSession, actor: Actor, order_id: int) -> Order:
    order = await lock_order(db, order_id)
    if order.order_type != OrderType.PURCHASE:
        raise DomainError("Only purchase orders can be received")
    if order.status != OrderStatus.PLACED:
        raise DomainError("Only placed purchase orders can be marked as received")
    for item in order.items:
        if item.material_id:
            await stock.move_stock(db, item.material_id, Decimal(str(item.quantity)), **_move(actor, order, PO_RECEIPT))
    order.status = OrderStatus.RECEIVED
    if not order.received_date:
        order.received_date = datetime.now(timezone.utc)
    await _audit(db, actor, order, f"Received Order #{order.order_number} (stock updated)", status="received")
    await _notify_assignee(db, order, "Order Received",
                           f"Order #{order.order_number} has been received and stock updated.", "success")
    return order


async def complete_order(db: AsyncSession, actor: Actor, order_id: int) -> Order:
    order = await lock_order(db, order_id)
    if order.order_type == OrderType.PURCHASE:
        if order.status != OrderStatus.RECEIVED:
            raise DomainError("Only received purchase orders can be completed")
        if balance_due(order) > 0:
            raise DomainError(f"Record the full payment first. Balance due: Rs.{balance_due(order):,.2f}")
    elif order.status != OrderStatus.CONFIRMED:
        raise DomainError("Only confirmed orders can be completed")
    order.status = OrderStatus.COMPLETED
    label = "Completed and paid" if order.order_type == OrderType.PURCHASE else "Completed"
    await _audit(db, actor, order, f"{label} Order #{order.order_number}", status="completed")
    await _notify_assignee(db, order, "Order Completed", f"Order #{order.order_number} has been marked as completed.", "success")
    return order


async def cancel_order(db: AsyncSession, actor: Actor, order_id: int) -> Order:
    order = await lock_order(db, order_id)
    if order.status in (OrderStatus.COMPLETED, OrderStatus.CANCELLED):
        raise DomainError(f"A {order.status} order cannot be cancelled")
    if order.payments:
        raise DomainError("Payments are recorded on this purchase order, so it cannot be cancelled")
    live_invoice = await db.scalar(select(Invoice.invoice_number).where(
        Invoice.order_id == order.id, Invoice.status == InvoiceStatus.ISSUED.value))
    if live_invoice:
        raise DomainError(f"Invoice {live_invoice} is issued for this order. Cancel the invoice first")

    if order.status == OrderStatus.CONFIRMED:
        for item in order.items:
            if item.material_id:
                await stock.move_stock(db, item.material_id, Decimal(str(item.quantity)), **_move(actor, order, SALE_RETURN))
    elif order.status == OrderStatus.RECEIVED:
        for item in order.items:
            if item.material_id:
                await stock.move_stock(db, item.material_id, -Decimal(str(item.quantity)), **_move(actor, order, PO_REVERSAL))

    if order.job_number is not None and order.job_status in (JobStatus.CREATED, JobStatus.IN_PRODUCTION):
        await inventory.return_from_job(db, actor, order)
        order.job_status = JobStatus.CANCELLED

    order.status = OrderStatus.CANCELLED
    await _audit(db, actor, order, f"Cancelled Order #{order.order_number}", status="cancelled")
    await _notify_assignee(db, order, "Order Cancelled", f"Order #{order.order_number} has been cancelled.", "warning")
    return order


async def mint_share_token(db: AsyncSession, order_id: int) -> Order:
    order = await lock_order(db, order_id)
    if not order.share_token:
        order.share_token = secrets.token_urlsafe(24)
    return order


async def lock_purchase_order(db: AsyncSession, order_id: int) -> Order:
    order = await lock_order(db, order_id)
    if order.order_type != OrderType.PURCHASE:
        raise DomainError("This is only available for purchase orders")
    return order


async def record_payment(db: AsyncSession, actor: Actor, order_id: int, data: PurchasePaymentCreate) -> Order:
    """Record a (full or part) payment made to the supplier for a received purchase order."""
    order = await lock_purchase_order(db, order_id)
    if order.status != OrderStatus.RECEIVED:
        raise DomainError("Payments can be recorded once the purchase order is received")
    due = Decimal(str(balance_due(order)))
    if due <= 0:
        raise DomainError("This purchase order is already fully paid")
    amount = money(data.amount)
    if amount > due:
        raise DomainError(f"Amount is more than the balance due (Rs.{due:,.2f})")

    order.payments.append(PurchasePayment(
        amount=amount,
        paid_on=data.paid_on,
        method=data.method,
        reference=(data.reference or "").strip() or None,
        notes=(data.notes or "").strip() or None,
        created_by=actor.user.id,
    ))
    await db.flush()
    await _audit(
        db, actor, order, f"Recorded payment of Rs.{amount:,.2f} on Purchase Order #{order.order_number}",
        payment=float(amount), amount_paid=amount_paid(order), balance_due=balance_due(order),
    )
    return order


async def delete_payment(db: AsyncSession, actor: Actor, order_id: int, payment_id: int) -> Order:
    """Remove a wrongly recorded payment. Not allowed once the order is completed."""
    order = await lock_purchase_order(db, order_id)
    if order.status != OrderStatus.RECEIVED:
        raise DomainError("Payments can only be changed while the order is received and not yet completed")
    payment = next((p for p in order.payments if p.id == payment_id), None)
    if not payment:
        raise NotFound("Payment not found")
    amount = float(payment.amount)
    order.payments.remove(payment)
    await db.flush()
    await _audit(
        db, actor, order, f"Removed payment of Rs.{amount:,.2f} from Purchase Order #{order.order_number}",
        removed_payment=amount, amount_paid=amount_paid(order),
    )
    return order
