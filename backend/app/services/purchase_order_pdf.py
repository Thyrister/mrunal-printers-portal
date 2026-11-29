"""Purchase order PDF and draft email sent to a supplier.

Both are built from the purchase order as it is at the time of the request, so
an edited purchase order always yields the updated document. Rates and totals
are deliberately left out: the supplier only needs what to supply."""
import io
import os
from xml.sax.saxutils import escape

from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.services.invoice_pdf import BORDER, COMPANY, DARK, GREY, LIGHT_GREY, LOGO_PATH, _fmt


def po_reference(order) -> str:
    return f"MP-PO-{order.order_number:04d}"


def _qty(value) -> str:
    q = float(value or 0)
    return f"{q:,.0f}" if q == int(q) else f"{q:,.3f}".rstrip("0").rstrip(".")


def _gst_line(order) -> str:
    if "with_gst" in (order.billing_options or []):
        rate = float(order.tax_rate or 0)
        return f"With GST @ {rate:g}%"
    return "Without GST"


def _supplier_address(supplier) -> str:
    parts = [getattr(supplier, f, None) for f in ("address", "city", "state", "zip_code")] if supplier else []
    return ", ".join(p for p in parts if p) or "-"


def generate_purchase_order_pdf(order, supplier) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm,
                            topMargin=12 * mm, bottomMargin=12 * mm)
    w = doc.width
    with_gst = "with_gst" in (order.billing_options or [])

    title_s = ParagraphStyle("Title", fontName="Helvetica-Bold", fontSize=16, textColor=DARK, alignment=TA_CENTER, spaceAfter=6)
    subtitle_s = ParagraphStyle("Sub", fontName="Helvetica", fontSize=8, textColor=GREY, alignment=TA_CENTER, spaceAfter=4)
    doc_title_s = ParagraphStyle("DocT", fontName="Helvetica-Bold", fontSize=14, textColor=DARK, alignment=TA_CENTER, spaceAfter=4)
    h_s = ParagraphStyle("H", fontName="Helvetica-Bold", fontSize=9, textColor=DARK)
    n_s = ParagraphStyle("N", fontName="Helvetica", fontSize=8, textColor=DARK, leading=11)
    b_s = ParagraphStyle("B", fontName="Helvetica-Bold", fontSize=8, textColor=DARK, leading=11)
    n_r = ParagraphStyle("NR", parent=n_s, alignment=2)
    b_r = ParagraphStyle("BR", parent=b_s, alignment=2)
    foot_s = ParagraphStyle("F", fontName="Helvetica-Oblique", fontSize=7, textColor=GREY, alignment=TA_CENTER)

    elements = []
    if os.path.exists(LOGO_PATH):
        logo = Image(LOGO_PATH, width=40, height=40)
        logo.hAlign = "CENTER"
        elements.append(logo)
        elements.append(Spacer(1, 1 * mm))
    elements.append(Paragraph(COMPANY["name"], title_s))
    elements.append(Paragraph("Commercial Printing Solutions", subtitle_s))
    elements.append(Spacer(1, 1 * mm))
    elements.append(Paragraph("PURCHASE ORDER", doc_title_s))
    elements.append(Spacer(1, 3 * mm))

    buyer_lines = [
        Paragraph("<b>Ordered By:</b>", h_s),
        Paragraph(f"<b>{COMPANY['name']}</b>", b_s),
        Paragraph(COMPANY["address"], n_s),
        Paragraph(f"Mo: {COMPANY['phone']}", n_s),
        *([Paragraph(f"<b>GSTIN:</b> {COMPANY['gstin']}", n_s)] if with_gst else []),
        Paragraph(f"<b>UDYAM:</b> {COMPANY['udyam']}", n_s),
        Paragraph(f"<b>State:</b> {COMPANY['state']} (Code: {COMPANY['state_code']})", n_s),
        Paragraph(f"<b>Email:</b> {COMPANY['email']}", n_s),
    ]
    supplier_lines = [
        Paragraph("<b>Supplier:</b>", h_s),
        Paragraph(f"<b>{escape(supplier.name) if supplier else '-'}</b>", b_s),
    ]
    if supplier and supplier.company_name:
        supplier_lines.append(Paragraph(escape(supplier.company_name), n_s))
    supplier_lines.append(Paragraph(escape(_supplier_address(supplier)), n_s))
    if supplier and supplier.phone:
        supplier_lines.append(Paragraph(f"Phone: {escape(supplier.phone)}", n_s))
    if supplier and supplier.email:
        supplier_lines.append(Paragraph(f"Email: {escape(supplier.email)}", n_s))
    if with_gst and supplier and supplier.gst_number:
        supplier_lines.append(Paragraph(f"<b>GSTIN:</b> {escape(supplier.gst_number)}", n_s))

    boxes = Table([[buyer_lines, supplier_lines]], colWidths=[w * 0.5, w * 0.5])
    boxes.setStyle(TableStyle([
        ("BOX", (0, 0), (0, 0), 0.5, BORDER),
        ("BOX", (1, 0), (1, 0), 0.5, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    elements.append(boxes)
    elements.append(Spacer(1, 3 * mm))

    meta_left = [
        [Paragraph("<b>PO Reference:</b>", n_s), Paragraph(po_reference(order), n_s)],
        [Paragraph("<b>PO Number:</b>", n_s), Paragraph(escape(_fmt(order.po_number)), n_s)],
        [Paragraph("<b>Purchase Date:</b>", n_s), Paragraph(_fmt(order.order_date, "date"), n_s)],
    ]
    meta_right = [
        [Paragraph("<b>Billing:</b>", n_s), Paragraph(_gst_line(order), n_s)],
        [Paragraph("<b>Deliver By:</b>", n_s), Paragraph(_fmt(order.deliver_by_date, "date"), n_s)],
        [Paragraph("<b>Status:</b>", n_s), Paragraph(str(order.status).title(), n_s)],
    ]
    meta_l = Table(meta_left, colWidths=[w * 0.18, w * 0.32])
    meta_r = Table(meta_right, colWidths=[w * 0.18, w * 0.32])
    for t in (meta_l, meta_r):
        t.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 1),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
        ]))
    elements.append(Table([[meta_l, meta_r]], colWidths=[w * 0.5, w * 0.5]))
    elements.append(Spacer(1, 3 * mm))

    rows = [[
        Paragraph("<b>Sr.</b>", b_s),
        Paragraph("<b>Inventory Item</b>", b_s),
        Paragraph("<b>Description</b>", b_s),
        Paragraph("<b>Unit</b>", b_s),
        Paragraph("<b>Qty</b>", b_r),
    ]]
    for i, item in enumerate(order.items, start=1):
        rows.append([
            Paragraph(str(i), n_s),
            Paragraph(escape(item.product_name), n_s),
            Paragraph(escape(item.description or "-"), n_s),
            Paragraph(escape(item.unit or "-"), n_s),
            Paragraph(_qty(item.quantity), n_r),
        ])
    items_table = Table(rows, colWidths=[w * 0.07, w * 0.3, w * 0.4, w * 0.1, w * 0.13], repeatRows=1)
    items_table.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.25, BORDER),
        ("BACKGROUND", (0, 0), (-1, 0), LIGHT_GREY),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    elements.append(items_table)
    elements.append(Spacer(1, 4 * mm))

    if order.notes:
        elements.append(Paragraph("<b>Notes:</b>", h_s))
        elements.append(Paragraph(escape(order.notes).replace("\n", "<br/>"), n_s))
        elements.append(Spacer(1, 4 * mm))

    elements.append(Paragraph(
        "Please supply the above materials as per the quantities mentioned and share the invoice "
        "along with the delivery.", n_s,
    ))
    elements.append(Spacer(1, 10 * mm))
    sign = Table([["", Paragraph(f"<b>For {COMPANY['name']}</b><br/><br/><br/>Authorized Signatory", b_r)]],
                 colWidths=[w * 0.55, w * 0.45])
    elements.append(sign)
    elements.append(Spacer(1, 4 * mm))
    elements.append(Paragraph("This is a Computer Generated Purchase Order", foot_s))

    doc.build(elements)
    return buf.getvalue()


def purchase_order_email(order, supplier) -> dict:
    """Subject and body of an email to the supplier with the purchase order details."""
    ref = po_reference(order)
    greeting = f"Dear {supplier.name}," if supplier else "Dear Sir/Madam,"
    lines = [
        greeting,
        "",
        f"Please find below our purchase order {ref} from {COMPANY['name']}.",
        "",
        f"PO Reference : {ref}",
    ]
    if order.po_number:
        lines.append(f"PO Number    : {order.po_number}")
    lines.append(f"Purchase Date: {_fmt(order.order_date, 'date')}")
    if order.deliver_by_date:
        lines.append(f"Deliver By   : {_fmt(order.deliver_by_date, 'date')}")
    lines.append(f"Billing      : {_gst_line(order)}")
    lines += ["", "Items:"]
    for i, item in enumerate(order.items, start=1):
        desc = f" - {item.description}" if item.description else ""
        lines.append(f"  {i}. {item.product_name}{desc}: {_qty(item.quantity)} {item.unit or ''}".rstrip())
    if order.notes:
        lines += ["", f"Notes: {order.notes}"]
    lines += [
        "",
        "Kindly confirm the order and the expected delivery date, and share the invoice along with the delivery.",
        "",
        "Delivery address:",
        f"{COMPANY['name']}, {COMPANY['address']}",
    ]
    if "with_gst" in (order.billing_options or []):
        lines.append(f"GSTIN: {COMPANY['gstin']}")
    lines += [
        "",
        "Thanks and regards,",
        COMPANY["name"],
        f"Mo: {COMPANY['phone']}",
        COMPANY["email"],
    ]
    return {
        "to": (supplier.email if supplier else None) or "",
        "subject": f"Purchase Order {ref} - {COMPANY['name']}",
        "body": "\n".join(lines),
    }
