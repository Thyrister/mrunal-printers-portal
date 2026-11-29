"""Cost-Calculator PDF (Quotation) using reportlab."""
import io
import os
from datetime import datetime
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.colors import HexColor, white
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT

LOGO_PATH = os.path.join(os.path.dirname(__file__), "logo.png")

DARK = HexColor("#1a1a1a")
GREY = HexColor("#555555")
LIGHT_GREY = HexColor("#f0f0f0")
BORDER = HexColor("#333333")

COMPANY_NAME = "Mrunal Printers"
COMPANY_ADDR = "Plot No - B-36/1, NICE, MIDC, Satpur, Nashik 422007, Maharashtra, India"
COMPANY_PHONE = "7720078350 / 8459009972"
COMPANY_GSTIN = "27AAMFM8199C1ZS"


def _money(v):
    try:
        return f"Rs.{float(v or 0):,.2f}"
    except Exception:
        return "-"


def _num(v, d=2):
    try:
        return f"{float(v or 0):,.{d}f}"
    except Exception:
        return "-"


def generate_cost_pdf(record) -> bytes:
    """`record` is a CostCalculation ORM object."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=12 * mm, rightMargin=12 * mm,
        topMargin=12 * mm, bottomMargin=12 * mm,
    )
    h_style = ParagraphStyle("h", fontName="Helvetica-Bold", fontSize=16, textColor=DARK, alignment=TA_CENTER)
    sub = ParagraphStyle("sub", fontName="Helvetica", fontSize=9, textColor=GREY, alignment=TA_CENTER)
    sec = ParagraphStyle("sec", fontName="Helvetica-Bold", fontSize=11, textColor=DARK, spaceBefore=8, spaceAfter=4)
    nor = ParagraphStyle("nor", fontName="Helvetica", fontSize=9, textColor=DARK)

    story = []

    # Header
    if os.path.exists(LOGO_PATH):
        try:
            story.append(Image(LOGO_PATH, width=30 * mm, height=30 * mm, hAlign="CENTER"))
        except Exception:
            pass
    story.append(Paragraph(COMPANY_NAME, h_style))
    story.append(Paragraph(COMPANY_ADDR, sub))
    story.append(Paragraph(f"Phone: {COMPANY_PHONE} &nbsp;&nbsp; GSTIN: {COMPANY_GSTIN}", sub))
    story.append(Spacer(1, 6))
    story.append(Paragraph("COST QUOTATION", ParagraphStyle("title", parent=h_style, fontSize=13)))
    story.append(Spacer(1, 6))

    # Meta
    meta = [
        ["Carton Name:", record.carton_name, "Date:", datetime.utcnow().strftime("%d/%m/%Y")],
        ["No. of Cartons:", _num(record.no_of_cartons, 0), "Quotation #:", f"CQ-{record.id:05d}"],
    ]
    t = Table(meta, colWidths=[35 * mm, 60 * mm, 30 * mm, 50 * mm])
    t.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, -1), "Helvetica", 9),
        ("FONT", (0, 0), (0, -1), "Helvetica-Bold", 9),
        ("FONT", (2, 0), (2, -1), "Helvetica-Bold", 9),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(t)
    story.append(Spacer(1, 8))

    # Inputs
    story.append(Paragraph("Inputs", sec))
    inputs = [
        ["No. of Colours", str(record.no_of_colours), "GSM of Duplex", _num(record.gsm_of_duplex)],
        ["Sheet Length (in)", _num(record.sheet_length), "Sheet Width (in)", _num(record.sheet_width)],
        ["Fitting / Sheet", str(record.fitting_per_sheet), "Wastage %", _num(record.wastage_pct)],
        ["Cost of Duplex (Rs/Kg)", _money(record.cost_of_duplex), "Plate Cost / Col", _money(record.plate_cost)],
        ["Printing /Col/1000", _money(record.printing_cost_per_col_per_1000), "Lam. L x W", f"{_num(record.lam_film_length)} x {_num(record.lam_film_width)}"],
        ["Lamination Cost", _num(record.lam_cost, 4), "Punching/1000", _money(record.punching_cost_per_1000)],
        ["Pasting/1000", _money(record.pasting_cost_per_1000), "E-Flute / Sheet", _money(record.e_flute_per_sheet)],
        ["Margin %", _num(record.margin_pct), "Packing & Forwarding", _money(record.packing_forwarding)],
        ["Punch Cost", _money(record.punch_cost), "Transport", _money(record.transport)],
    ]
    t = Table(inputs, colWidths=[40 * mm, 45 * mm, 40 * mm, 45 * mm])
    t.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
        ("FONT", (0, 0), (-1, -1), "Helvetica", 8.5),
        ("FONT", (0, 0), (0, -1), "Helvetica-Bold", 8.5),
        ("FONT", (2, 0), (2, -1), "Helvetica-Bold", 8.5),
        ("BACKGROUND", (0, 0), (0, -1), LIGHT_GREY),
        ("BACKGROUND", (2, 0), (2, -1), LIGHT_GREY),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(t)

    r = record.results or {}

    # Computed totals
    story.append(Paragraph("Computed Costs", sec))
    rows = [
        ["Total Sheets", _num(r.get("total_sheets"))],
        ["Print Cycles", _num(r.get("print_cycles"), 4)],
        ["Total Gross", _num(r.get("total_gross"), 4)],
        ["Weight / Gross (Kg)", _num(r.get("weight_per_gross"), 4)],
        ["Total Weight (Kg)", _num(r.get("total_weight"))],
        ["Total Duplex Cost", _money(r.get("total_duplex_cost"))],
        ["Total Plate Cost", _money(r.get("total_plate_cost"))],
        ["Total Printing Cost", _money(r.get("total_printing_cost"))],
        ["Lamination Cost", _money(r.get("lamination_cost"))],
        ["Punching Cost", _money(r.get("punching_cost"))],
        ["Pasting Cost", _money(r.get("pasting_cost"))],
        ["E-Flute Cost", _money(r.get("e_flute_cost"))],
        ["Total Material Cost", _money(r.get("total_material_cost"))],
        ["Total Labour Cost", _money(r.get("total_labour_cost"))],
        ["Total Manufacturing Cost", _money(r.get("total_mfg_cost"))],
        ["Margin (Rs.)", _money(r.get("margin_rs"))],
        ["Cost per Carton", _money(r.get("cost_per_carton"))],
        ["Grand Total", _money(r.get("grand_total"))],
    ]
    t = Table(rows, colWidths=[80 * mm, 90 * mm])
    t.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
        ("FONT", (0, 0), (-1, -1), "Helvetica", 9),
        ("FONT", (0, 0), (0, -1), "Helvetica-Bold", 9),
        ("BACKGROUND", (0, 0), (0, -1), LIGHT_GREY),
        ("BACKGROUND", (0, -2), (-1, -1), HexColor("#fff8e1")),
        ("FONT", (0, -2), (-1, -1), "Helvetica-Bold", 10),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(t)

    # Cost summary breakdown w/ GST
    summary = (r.get("summary") or {})
    if summary:
        story.append(Paragraph("Cost Summary (per Sheet / per Box / GST)", sec))
        head = ["Component", "Total Cost", "Per Sheet", "Per Box", "GST"]
        body = [head]

        def addrow(label, key, gst_visible=True):
            d = summary.get(key) or {}
            body.append([
                label,
                _money(d.get("total")),
                _num(d.get("per_sheet"), 4),
                _num(d.get("per_box"), 4),
                _num(d.get("gst"), 4) if gst_visible and "gst" in d else "-",
            ])

        addrow("Duplex (12% GST)", "duplex")
        addrow("Plate (18% GST)", "plate")
        addrow("Printing (18% GST)", "printing")
        addrow("Labour (Punch+Paste+E-Flute)", "labour", gst_visible=False)
        addrow("Raw Material Subtotal", "raw_material_subtotal")
        # Transport is per_sheet/per_box only
        tr = summary.get("transport") or {}
        body.append(["Transport", "-", _num(tr.get("per_sheet"), 4), _num(tr.get("per_box"), 4), "-"])
        addrow("Subtotal", "subtotal", gst_visible=False)
        m = summary.get("margin_15") or {}
        body.append(["Margin (15%)", "-", _num(m.get("per_sheet"), 4), _num(m.get("per_box"), 4), "-"])
        g = summary.get("grand") or {}
        body.append(["Grand Total", "-", _num(g.get("per_sheet"), 4), _num(g.get("per_box"), 4), "-"])

        t = Table(body, colWidths=[55 * mm, 35 * mm, 28 * mm, 28 * mm, 22 * mm])
        t.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
            ("BACKGROUND", (0, 0), (-1, 0), DARK),
            ("TEXTCOLOR", (0, 0), (-1, 0), white),
            ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 9),
            ("FONT", (0, 1), (-1, -1), "Helvetica", 8.5),
            ("FONT", (0, -1), (-1, -1), "Helvetica-Bold", 9),
            ("BACKGROUND", (0, -1), (-1, -1), HexColor("#fff8e1")),
            ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        story.append(t)

    # Box section (display only)
    story.append(Paragraph("Outer Box (display only — not added to per-carton cost)", sec))
    box_rows = [
        ["Box Qty (Cartons / 1200)", _num(r.get("box_qty"), 4)],
        ["Box Rate", _money(record.box_rate)],
        ["Box Total", _money(r.get("box_total"))],
        ["Transport", _money(record.transport)],
        ["Box + Transport Grand Total", _money(r.get("box_grand_total"))],
    ]
    t = Table(box_rows, colWidths=[80 * mm, 90 * mm])
    t.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
        ("FONT", (0, 0), (-1, -1), "Helvetica", 9),
        ("FONT", (0, 0), (0, -1), "Helvetica-Bold", 9),
        ("BACKGROUND", (0, 0), (0, -1), LIGHT_GREY),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(t)

    if record.notes:
        story.append(Paragraph("Notes", sec))
        story.append(Paragraph(record.notes.replace("\n", "<br/>"), nor))

    story.append(Spacer(1, 14))
    story.append(Paragraph(
        "<i>This is a system-generated cost quotation. Subject to revision based on final specifications.</i>",
        ParagraphStyle("foot", fontName="Helvetica-Oblique", fontSize=8, textColor=GREY, alignment=TA_CENTER),
    ))

    doc.build(story)
    return buf.getvalue()
