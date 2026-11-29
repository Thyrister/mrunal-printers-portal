"""GST Invoice PDF generator using reportlab — matches InvoiceGenerator template."""
import io
import math
import os
from xml.sax.saxutils import escape
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from decimal import Decimal

from reportlab.lib.colors import HexColor, white
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_RIGHT

from app.domain.invoicing import invoice_totals, line_amount
from app.domain.pricing import money

LOGO_PATH = os.path.join(os.path.dirname(__file__), "logo.png")


# ── Company constants (Mrunal Printers) ──
COMPANY = {
    "name": "Mrunal Printers",
    "address": "Plot No - B-36/1, NICE, MIDC, Satpur, Nashik 422007, Maharashtra, India",
    "phone": "7720078350 / 8459009972",
    "udyam": "UDYAM-MH-23-0160488 (Micro)",
    "gstin": "27AAMFM8199C1ZS",
    "pan": "AAMFM8199C",
    "state": "Maharashtra",
    "state_code": "27",
    "email": "mrunalprinters@gmail.com",
    "bank_name": "IndusInd Bank",
    "bank_account": "257720078350",
    "bank_account_holder": "Mrunal Printers",
    "bank_ifsc": "INDB0000142",
    "bank_branch": "College Road, Near Bhosala Military School",
}

DARK = HexColor("#1a1a1a")
GREY = HexColor("#555555")
LIGHT_GREY = HexColor("#f0f0f0")
BORDER = HexColor("#333333")
WHITE = white


def _fmt(val, fmt=None):
    if val is None or val == "":
        return "-"
    if fmt == "date" and hasattr(val, "strftime"):
        return val.strftime("%d/%m/%Y")
    if fmt == "money":
        return f"Rs.{float(val):,.2f}"
    if fmt == "int":
        return f"{int(val):,}"
    return str(val)


def _number_to_words_indian(num: int) -> str:
    if num == 0:
        return "Zero"
    ones = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine"]
    tens = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]
    teens = ["Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen",
             "Sixteen", "Seventeen", "Eighteen", "Nineteen"]

    def _lt1000(n):
        if n == 0:
            return ""
        if n < 10:
            return ones[n]
        if n < 20:
            return teens[n - 10]
        if n < 100:
            return tens[n // 10] + (" " + ones[n % 10] if n % 10 else "")
        return ones[n // 100] + " Hundred" + (" and " + _lt1000(n % 100) if n % 100 else "")

    parts = []
    crore = num // 10000000
    lakh = (num % 10000000) // 100000
    thousand = (num % 100000) // 1000
    remainder = num % 1000
    if crore:
        parts.append(_lt1000(crore) + " Crore")
    if lakh:
        parts.append(_lt1000(lakh) + " Lakh")
    if thousand:
        parts.append(_lt1000(thousand) + " Thousand")
    if remainder:
        parts.append(_lt1000(remainder))
    return " ".join(parts)


def sale_line_description(order) -> list[str]:
    """Lines describing a sales order on its bill: job name, job description,
    then the paper / size details."""
    lines = []
    if order.job_name:
        lines.append(f"Job Name: {order.job_name}")
    if order.job_description:
        lines.append(f"Job Description: {order.job_description}")
    spec = []
    if order.paper_type:
        spec.append(order.paper_type)
    if order.gsm:
        spec.append(f"{order.gsm} GSM")
    if order.job_size:
        spec.append(f"Size: {order.job_size}")
    if spec or not lines:
        lines.append(" | ".join(spec) if spec else "Printing Order")
    return lines


def _description_markup(text: str) -> str:
    """Paragraph markup for a line-item description: escaped, one line per
    newline, with the "Label:" of each line in bold."""
    out = []
    for line in str(text or "").splitlines() or [""]:
        label, sep, rest = line.partition(": ")
        if sep and label in ("Job Name", "Job Description"):
            out.append(f"<b>{escape(label)}:</b> {escape(rest)}")
        else:
            out.append(escape(line))
    return "<br/>".join(out)


def _fmt_qty(qty: object) -> str:
    value = Decimal(str(qty or 0))
    return f"{value:,.0f}" if value == value.to_integral_value() else f"{value.normalize():,f}"


def _esc(value: object, default: str = "-") -> str:
    text = "" if value is None else str(value)
    return escape(text) if text else default


def generate_invoice_pdf(data: dict) -> bytes:
    """Render an invoice from its data (an issued invoice's frozen copy or a draft).

    data["with_gst"] picks a Tax Invoice (GSTINs, GST rows, bank details) or a
    plain invoice. data["proforma"] marks a draft that has no number yet, and
    data["cancelled"] stamps a cancelled invoice."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm,
                            topMargin=12 * mm, bottomMargin=12 * mm)
    w = doc.width

    # Styles (same as generate_invoice_pdf)
    title_s = ParagraphStyle("Title", fontName="Helvetica-Bold", fontSize=16, textColor=DARK, alignment=TA_CENTER, spaceAfter=6)
    subtitle_s = ParagraphStyle("Sub", fontName="Helvetica", fontSize=8, textColor=GREY, alignment=TA_CENTER, spaceAfter=4)
    inv_title_s = ParagraphStyle("InvT", fontName="Helvetica-Bold", fontSize=14, textColor=DARK, alignment=TA_CENTER, spaceAfter=4)
    h_s = ParagraphStyle("H", fontName="Helvetica-Bold", fontSize=9, textColor=DARK)
    n_s = ParagraphStyle("N", fontName="Helvetica", fontSize=8, textColor=DARK, leading=11)
    n_r = ParagraphStyle("NR", fontName="Helvetica", fontSize=8, textColor=DARK, alignment=TA_RIGHT, leading=11)
    b_s = ParagraphStyle("B", fontName="Helvetica-Bold", fontSize=8, textColor=DARK, leading=11)
    b_r = ParagraphStyle("BR", fontName="Helvetica-Bold", fontSize=8, textColor=DARK, alignment=TA_RIGHT, leading=11)
    sm_s = ParagraphStyle("SM", fontName="Helvetica", fontSize=7, textColor=GREY, leading=9)
    sm_b = ParagraphStyle("SMB", fontName="Helvetica-Bold", fontSize=7, textColor=GREY, leading=9)
    foot_s = ParagraphStyle("F", fontName="Helvetica-Oblique", fontSize=7, textColor=GREY, alignment=TA_CENTER)
    decl_s = ParagraphStyle("Decl", fontName="Helvetica", fontSize=7, textColor=GREY, leading=9)

    elements = []
    seller = data.get("seller", {})
    buyer = data.get("buyer", {})
    meta = data.get("meta", {})
    items = data.get("items", [])
    with_gst = bool(data.get("with_gst", True))
    totals = invoice_totals(((i.get("qty", 0), i.get("rate", 0)) for i in items), data.get("tax_rate", 0), with_gst)
    tax_rate = float(totals.tax_rate)
    notes = (data.get("notes") or "").strip()

    # ── HEADER ──
    if os.path.exists(LOGO_PATH):
        logo = Image(LOGO_PATH, width=40, height=40)
        logo.hAlign = "CENTER"
        elements.append(logo)
        elements.append(Spacer(1, 1 * mm))
    elements.append(Paragraph(_esc(seller.get("name") or COMPANY["name"]), title_s))
    elements.append(Paragraph("Commercial Printing Solutions", subtitle_s))
    elements.append(Spacer(1, 1 * mm))
    title = "TAX INVOICE" if with_gst else "INVOICE"
    if data.get("proforma"):
        title = f"PROFORMA {title} (NOT ISSUED)"
    if data.get("cancelled"):
        title = f"{title} - CANCELLED"
    elements.append(Paragraph(title, inv_title_s))
    elements.append(Spacer(1, 3 * mm))

    def s_(key: str) -> str:
        return _esc(seller.get(key) or COMPANY.get(key))

    # ── SELLER / BUYER BOXES ──
    seller_lines = [
        Paragraph("<b>Sold By:</b>", h_s),
        Paragraph(f"<b>{s_('name')}</b>", b_s),
        Paragraph(s_("address"), n_s),
        Paragraph(f"Mo: {s_('phone')}", n_s),
        *([Paragraph(f"<b>GSTIN:</b> {s_('gstin')}", n_s)] if with_gst else []),
        *([Paragraph(f"<b>UDYAM:</b> {_esc(seller['udyam'])}", n_s)] if seller.get("udyam") else []),
        Paragraph(f"<b>State:</b> {s_('state')} (Code: {s_('state_code')})", n_s),
        Paragraph(f"<b>Email:</b> {s_('email')}", n_s),
    ]

    buyer_lines = [
        Paragraph("<b>Bill To:</b>", h_s),
        Paragraph(f"<b>{_esc(buyer.get('name'))}</b>", b_s),
        Paragraph(_esc(buyer.get("address")), n_s),
    ]
    if buyer.get("phone"):
        buyer_lines.append(Paragraph(f"Phone: {_esc(buyer['phone'])}", n_s))
    if buyer.get("email"):
        buyer_lines.append(Paragraph(f"Email: {_esc(buyer['email'])}", n_s))
    if with_gst and buyer.get("gstin"):
        buyer_lines.append(Paragraph(f"<b>GSTIN:</b> {_esc(buyer['gstin'])}", n_s))
    if buyer.get("state"):
        buyer_lines.append(Paragraph(f"<b>State:</b> {_esc(buyer['state'])}", n_s))

    box_data = [[seller_lines, buyer_lines]]
    box_table = Table(box_data, colWidths=[w * 0.5, w * 0.5])
    box_table.setStyle(TableStyle([
        ("BOX", (0, 0), (0, 0), 0.5, BORDER),
        ("BOX", (1, 0), (1, 0), 0.5, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    elements.append(box_table)
    elements.append(Spacer(1, 3 * mm))

    # ── INVOICE METADATA ──
    meta_left = [
        [Paragraph("<b>Invoice No.:</b>", n_s), Paragraph(_esc(meta.get("invoice_number")), n_s)],
        [Paragraph("<b>Invoice Date:</b>", n_s), Paragraph(_esc(meta.get("invoice_date")), n_s)],
        [Paragraph("<b>PO Number:</b>", n_s), Paragraph(_esc(meta.get("po_number")), n_s)],
    ]
    meta_right = [
        [Paragraph("<b>Order Received:</b>", n_s), Paragraph(_esc(meta.get("received_date")), n_s)],
        [Paragraph("<b>To Deliver By:</b>", n_s), Paragraph(_esc(meta.get("deliver_by_date")), n_s)],
        [Paragraph("<b>Order #:</b>", n_s), Paragraph(_esc(meta.get("order_number")), n_s)],
    ]

    meta_l = Table(meta_left, colWidths=[w * 0.18, w * 0.32])
    meta_r = Table(meta_right, colWidths=[w * 0.18, w * 0.32])
    for t in (meta_l, meta_r):
        t.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 1),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
        ]))
    meta_wrap = Table([[meta_l, meta_r]], colWidths=[w * 0.5, w * 0.5])
    elements.append(meta_wrap)
    elements.append(Spacer(1, 3 * mm))

    # ── LINE ITEMS TABLE ──
    col_w = [w * 0.06, w * 0.38, w * 0.1, w * 0.12, w * 0.15, w * 0.19]
    header_row = [
        Paragraph("<b>Sr.</b>", b_s),
        Paragraph("<b>Description of Goods</b>", b_s),
        Paragraph("<b>HSN</b>", b_s),
        Paragraph("<b>Qty</b>", b_r),
        Paragraph("<b>Rate</b>", b_r),
        Paragraph("<b>Amount</b>", b_r),
    ]
    table_data = [header_row]
    for i, item in enumerate(items):
        amt = line_amount(item.get("qty", 0), item.get("rate", 0))
        table_data.append([
            Paragraph(str(i + 1), n_s),
            Paragraph(_description_markup(item.get("description", "")), n_s),
            Paragraph(_esc(item.get("hsn"), ""), n_s),
            Paragraph(_fmt_qty(item.get("qty", 0)), n_r),
            Paragraph(f"Rs.{float(item.get('rate', 0)):,.2f}", n_r),
            Paragraph(f"Rs.{amt:,.2f}", n_r),
        ])

    table_data.append([
        "", "", "", "", Paragraph("<b>Subtotal</b>", b_r), Paragraph(f"<b>Rs.{totals.subtotal:,.2f}</b>", b_r),
    ])

    tax_amount = totals.tax_amount
    seller_state_code = seller.get("state_code") or COMPANY["state_code"]
    buyer_state_code = buyer.get("state_code", "")
    is_intra_state = seller_state_code == buyer_state_code and buyer_state_code != ""

    if tax_rate > 0 and tax_amount > 0:
        if is_intra_state:
            half_rate = f"{tax_rate / 2:g}"
            cgst = money(tax_amount / 2)
            table_data.append([
                "", "", "", "", Paragraph(f"CGST @ {half_rate}%", n_r), Paragraph(f"Rs.{cgst:,.2f}", n_r),
            ])
            table_data.append([
                "", "", "", "", Paragraph(f"SGST @ {half_rate}%", n_r), Paragraph(f"Rs.{tax_amount - cgst:,.2f}", n_r),
            ])
        else:
            table_data.append([
                "", "", "", "", Paragraph(f"IGST @ {tax_rate:g}%", n_r), Paragraph(f"Rs.{tax_amount:,.2f}", n_r),
            ])

    grand_total = totals.total
    table_data.append([
        "", "", "", "", Paragraph("<b>Grand Total</b>", b_r), Paragraph(f"<b>Rs.{grand_total:,.2f}</b>", b_r),
    ])

    if not with_gst:
        # HSN codes belong to GST bills only.
        table_data = [row[:2] + row[3:] for row in table_data]
        col_w = [w * 0.06, w * 0.48, w * 0.12, w * 0.15, w * 0.19]
    items_table = Table(table_data, colWidths=col_w)
    style_cmds = [
        ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
        ("INNERGRID", (0, 0), (-1, 0), 0.5, BORDER),
        ("LINEBELOW", (0, 0), (-1, 0), 0.5, BORDER),
        ("BACKGROUND", (0, 0), (-1, 0), LIGHT_GREY),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]
    for i in range(1, len(table_data)):
        style_cmds.append(("LINEBELOW", (0, i), (-1, i), 0.25, HexColor("#cccccc")))
    style_cmds.append(("BACKGROUND", (0, len(table_data) - 1), (-1, len(table_data) - 1), LIGHT_GREY))
    items_table.setStyle(TableStyle(style_cmds))
    elements.append(items_table)
    elements.append(Spacer(1, 3 * mm))

    # ── AMOUNT IN WORDS ──
    words = _number_to_words_indian(math.floor(grand_total))
    words_row = Table(
        [[Paragraph(f"<b>Amount in Words:</b> {words} Rupees Only", n_s)]],
        colWidths=[w],
    )
    words_row.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
    ]))
    elements.append(words_row)
    elements.append(Spacer(1, 3 * mm))

    if notes:
        notes_row = Table([[Paragraph(f"<b>Notes:</b> {_esc(notes)}".replace("\n", "<br/>"), n_s)]], colWidths=[w])
        notes_row.setStyle(TableStyle([
            ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ]))
        elements.append(notes_row)
        elements.append(Spacer(1, 3 * mm))

    # ── DECLARATION & BANK DETAILS ──
    decl_content = [
        Paragraph("<b>Declaration:</b>", sm_b),
        Paragraph(
            "We declare that this invoice shows the actual price of the goods "
            "described and that all particulars are true and correct.",
            decl_s,
        ),
    ]
    bank_content = [
        Paragraph("<b>Bank Details:</b>", sm_b),
        Paragraph(f"<b>Bank:</b> {COMPANY['bank_name']}", sm_s),
        Paragraph(f"<b>A/c No:</b> {COMPANY['bank_account']}", sm_s),
        Paragraph(f"<b>A/c Holder:</b> {COMPANY['bank_account_holder']}", sm_s),
        Paragraph(f"<b>IFSC:</b> {COMPANY['bank_ifsc']}", sm_s),
        Paragraph(f"<b>Branch:</b> {COMPANY['bank_branch']}", sm_s),
        Paragraph(f"<b>PAN:</b> {COMPANY['pan']}", sm_s),
    ]

    if with_gst:
        decl_table = Table([[decl_content, bank_content]], colWidths=[w * 0.5, w * 0.5])
        box_cmds = [("BOX", (0, 0), (0, 0), 0.5, BORDER), ("BOX", (1, 0), (1, 0), 0.5, BORDER)]
    else:
        # No bank details on a bill without GST.
        decl_table = Table([[decl_content]], colWidths=[w])
        box_cmds = [("BOX", (0, 0), (0, 0), 0.5, BORDER)]
    decl_table.setStyle(TableStyle(box_cmds + [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    elements.append(decl_table)
    elements.append(Spacer(1, 3 * mm))

    # ── TERMS & CONDITIONS ──
    terms = [
        "1. Payment is due within 30 days from the date of invoice unless otherwise agreed in writing.",
        "2. All printing services shall be rendered in accordance with the scope of work agreed upon between the parties.",
        "3. Any delay in payment beyond the due date may attract an interest charge of 18% per annum.",
        "4. All disputes are subject to the jurisdiction of courts in Nashik, Maharashtra only.",
        "5. Goods once sold will not be taken back or exchanged.",
        "6. The client is responsible for providing accurate artwork and specifications required for printing.",
        "7. Mrunal Printers reserves the right to modify or cancel any order with prior notice to the client.",
        "8. Color variations of up to 10% from the proof are considered acceptable in offset printing.",
    ]
    terms_content = [Paragraph("<b>Terms and Conditions:</b>", sm_b)]
    for t in terms:
        terms_content.append(Paragraph(t, decl_s))

    terms_table = Table([[terms_content]], colWidths=[w])
    terms_table.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
    ]))
    elements.append(terms_table)
    elements.append(Spacer(1, 4 * mm))

    # ── FOOTER / SIGNATURE ──
    footer_data = [[
        Paragraph("<i>This is a Computer Generated Invoice</i>", foot_s),
        [
            Paragraph(f"<b>For {s_('name')}</b>", ParagraphStyle("Sig", fontName="Helvetica-Bold", fontSize=9, textColor=DARK, alignment=TA_RIGHT)),
            Spacer(1, 12 * mm),
            Paragraph("Authorized Signatory", ParagraphStyle("SigL", fontName="Helvetica", fontSize=7, textColor=GREY, alignment=TA_RIGHT)),
        ],
    ]]
    footer_table = Table(footer_data, colWidths=[w * 0.5, w * 0.5])
    footer_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (0, 0), "BOTTOM"),
        ("VALIGN", (1, 0), (1, 0), "TOP"),
        ("LINEABOVE", (0, 0), (-1, 0), 0.5, BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(footer_table)

    doc.build(elements)
    return buf.getvalue()
