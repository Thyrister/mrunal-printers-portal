import io
from app.domain.production import active_sections, coating_needs_thinner, final_ready_qty_label, ready_qty_label
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.colors import HexColor
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER


BLUE = HexColor('#003580')
DARK = HexColor('#1a1a1a')
GREY = HexColor('#555555')
LIGHT_GREY = HexColor('#f5f5f5')
WHITE = HexColor('#ffffff')
BORDER = HexColor('#cccccc')


def _v(val, fmt=None):
    """Format a value — return dash if empty/None."""
    if val is None or val == '' or val == 0:
        return '-'
    if fmt == 'date' and hasattr(val, 'strftime'):
        return val.strftime('%d/%m/%Y')
    if fmt == 'int':
        return f'{val:,}'
    return str(val)


def _display_choices(values: list | None, label_map: dict[str, str] | None = None) -> str:
    items = values or []
    if not items:
        return '—'
    mapped = []
    for x in items:
        if x == 'none':
            mapped.append('None of the above')
        elif label_map and x in label_map:
            mapped.append(label_map[x])
        else:
            mapped.append(str(x))
    return ', '.join(mapped) or '—'


def generate_job_card_pdf(job) -> bytes:
    """Render a Job Card PDF directly from a unified `Order` entry."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=15 * mm, rightMargin=15 * mm,
        topMargin=12 * mm, bottomMargin=12 * mm,
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle('JobTitle', parent=styles['Title'], fontSize=16, textColor=BLUE, spaceAfter=2, alignment=TA_CENTER)
    subtitle_style = ParagraphStyle('Sub', parent=styles['Normal'], fontSize=8, textColor=GREY, alignment=TA_CENTER, spaceAfter=6)
    section_style = ParagraphStyle('Section', parent=styles['Heading3'], fontSize=11, textColor=WHITE, backColor=BLUE,
                                   spaceBefore=8, spaceAfter=2, leftIndent=0, borderPadding=(4, 6, 4, 6), fontName='Helvetica-Bold')
    label_style = ParagraphStyle('Label', parent=styles['Normal'], fontSize=8, textColor=GREY, fontName='Helvetica-Bold')
    value_style = ParagraphStyle('Value', parent=styles['Normal'], fontSize=9, textColor=DARK)
    note_style = ParagraphStyle('Note', parent=styles['Normal'], fontSize=9, textColor=DARK, leading=12)
    footer_style = ParagraphStyle('Footer', parent=styles['Normal'], fontSize=7, textColor=GREY, alignment=TA_CENTER)

    elements = []

    elements.append(Paragraph('MRUNAL PRINTERS', title_style))
    elements.append(Paragraph('Commercial Printing Solutions', subtitle_style))
    elements.append(Spacer(1, 2 * mm))

    def section_header(title):
        elements.append(Spacer(1, 2 * mm))
        t = Table([[Paragraph(title, section_style)]], colWidths=[doc.width])
        t.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), BLUE),
            ('TOPPADDING', (0, 0), (-1, -1), 3),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
        ]))
        elements.append(t)
        elements.append(Spacer(1, 1.5 * mm))

    def kv_row(data_pairs, col_widths=None):
        row = []
        for label, value in data_pairs:
            row.append(Paragraph(label, label_style))
            row.append(Paragraph(str(value), value_style))
        cw = col_widths or [doc.width / (len(data_pairs) * 2)] * (len(data_pairs) * 2)
        t = Table([row], colWidths=cw)
        t.setStyle(TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 2),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
            ('LINEBELOW', (0, 0), (-1, -1), 0.5, BORDER),
        ]))
        elements.append(t)

    job_date = getattr(job, 'job_date', None) or getattr(job, 'date', None) or getattr(job, 'order_date', None)
    party = (getattr(job, 'customer', None) and job.customer.name) or getattr(job, 'party_name', None)
    qty = getattr(job, 'qty', None) if hasattr(job, 'qty') else getattr(job, 'quantity', None)
    delivery = getattr(job, 'deliver_by_date', None) if hasattr(job, 'deliver_by_date') else getattr(job, 'delivery_date', None)
    job_size = getattr(job, 'job_size', None) if hasattr(job, 'job_size') else getattr(job, 'card_size', None)
    ups = getattr(job, 'ups', None) if hasattr(job, 'ups') else getattr(job, 'cards_per_sheet', None)
    notes = getattr(job, 'notes', None) if hasattr(job, 'notes') else getattr(job, 'instructions', None)

    # ── JOB CARD HEADER ──
    section_header('JOB CARD')
    w = doc.width
    kv_row([('Job No.', _v(job.job_number)), ('Date', _v(job_date, 'date'))], [w * 0.12, w * 0.38, w * 0.12, w * 0.38])

    # ── INFORMATION ──
    section_header('INFORMATION')
    kv_row([('Party Name', _v(party))], [w * 0.18, w * 0.82])
    kv_row([('Job Name', _v(job.job_name))], [w * 0.18, w * 0.82])
    kv_row([('Job Description', _v(getattr(job, 'job_description', None)))], [w * 0.18, w * 0.82])
    kv_row([('QTY', _v(qty, 'int')), ('Delivery Date', _v(delivery, 'date'))],
           [w * 0.12, w * 0.38, w * 0.18, w * 0.32])

    # ── CUTTING ──
    section_header('CUTTING')
    kv_row([('Paper Type', _v(job.paper_type)), ('Printing Size', _v(job.printing_size))],
           [w * 0.15, w * 0.35, w * 0.17, w * 0.33])
    kv_row([
        ('Job Size', _v(getattr(job, 'full_size', None) or job_size)),
        ('Sheet Qty', _v(getattr(job, 'sheet_quantity', None), 'int')),
        ('Wastage Allowance', _v(getattr(job, 'wastage_allowance', None), 'int')),
    ], [w * 0.12, w * 0.2, w * 0.12, w * 0.2, w * 0.2, w * 0.16])

    # ── PRINTING ──
    section_header('PRINTING')
    kv_row([
        ('Front', _v(getattr(job, 'printing_front', None), 'int')),
        ('Back', _v(getattr(job, 'printing_back', None), 'int')),
        ('Net QTY', _v(getattr(job, 'printing_net_qty', None), 'int')),
        ('Wastage', _v(getattr(job, 'printing_wastage', None), 'int')),
    ], [w * 0.08, w * 0.17, w * 0.08, w * 0.17, w * 0.1, w * 0.17, w * 0.1, w * 0.13])
    kv_row([
        ('Printing', _v(job.printing)),
        ('CTP Plate', _v(job.ctp_plate_type)),
        ('Plate QTY', _v(job.plate_quantity, 'int')),
        ('Job Size', _v(job_size)),
    ], [w * 0.1, w * 0.15, w * 0.1, w * 0.15, w * 0.1, w * 0.15, w * 0.1, w * 0.15])
    finish_labels = {"uv_drip": "UV/Drip", "lamination": "Lamination", "aqua": "Aqua", "ogr": "OGR (Food Grade)"}
    kv_row([('Surface and Finishing', _display_choices(job.surface_finishing, finish_labels))], [w * 0.22, w * 0.78])
    for label, chosen in (
        ("Punching", job.punching),
        ("Pasting", job.pasting),
        ("Slitting", job.slitting),
        ("HSL Coating", job.hsl_coating),
    ):
        if chosen:
            kv_row([(label, _display_choices(chosen))], [w * 0.22, w * 0.78])

    # INK row
    ink_data = [
        ('C', _v(getattr(job, 'ink_c', None))), ('SP', _v(getattr(job, 'ink_sp1', None))),
        ('M', _v(getattr(job, 'ink_m', None))), ('SP', _v(getattr(job, 'ink_sp2', None))),
        ('Y', _v(getattr(job, 'ink_y', None))), ('SP', _v(getattr(job, 'ink_sp3', None))),
        ('K', _v(getattr(job, 'ink_k', None))), ('SP', _v(getattr(job, 'ink_sp4', None))),
    ]
    ink_header = [Paragraph('INK CONSUMPTION in Kg:', label_style)]
    ink_cells = [Paragraph(f'{lbl}: {val}', value_style) for lbl, val in ink_data]
    ink_row = ink_header + ink_cells
    cw_ink = [w * 0.2] + [w * 0.1] * 8
    t = Table([ink_row], colWidths=cw_ink)
    t.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 2),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
        ('LINEBELOW', (0, 0), (-1, -1), 0.5, BORDER),
    ]))
    elements.append(t)

    active = active_sections(job)
    chosen_finishes = [x for x in (job.surface_finishing or []) if x != 'none']

    def surface_section(key, title, extra_rows):
        if key not in active:
            return
        section_header(title)
        kv_row([
            ('QTY', _v(getattr(job, f'{key}_qty', None), 'int')),
            ('Wastage', _v(getattr(job, f'{key}_wastage', None), 'int')),
            ('Net QTY', _v(getattr(job, f'{key}_net_qty', None), 'int')),
        ])
        for row in extra_rows:
            kv_row(row)
        if 'ogr' in chosen_finishes:
            kv_row([('OGR CONSUMPTION in Ltr', _v(getattr(job, 'food_grade', None)))], [w * 0.3, w * 0.7])

    surface_section('uv', 'UV / DRIP', [[
        ('Gloss UV CONSUMPTION in Ltr', _v(getattr(job, 'gloss_uv', None))),
        ('Matt UV CONSUMPTION in Ltr', _v(getattr(job, 'matt_uv', None))),
        ('Drip CONSUMPTION in Ltr', _v(getattr(job, 'drip', None))),
    ]])
    surface_section('lamination', 'LAMINATION', [[
        ('Film CONSUMPTION in Kg', _v(getattr(job, 'uv_film', None))),
        ('Gum CONSUMPTION in Kg', _v(getattr(job, 'uv_gum', None))),
    ]])
    surface_section('aqua', 'AQUA', [[('Chemical CONSUMPTION in Ltr', _v(getattr(job, 'aqua', None)))]])

    # ── PUNCHING ──
    if 'punching' in active:
        section_header('PUNCHING')
        kv_row([
            ('QTY', _v(getattr(job, 'punching_qty', None), 'int')),
            ('Wastage', _v(getattr(job, 'punching_wastage', None), 'int')),
            ('Net QTY', _v(getattr(job, 'punching_net_qty', None), 'int')),
        ])
        if job.punching:
            kv_row([('Punching', _display_choices(job.punching))], [w * 0.15, w * 0.85])

    # ── PASTING ──
    if 'pasting' in active:
        section_header('PASTING')
        kv_row([
            ('QTY', _v(getattr(job, 'pasting_qty', None), 'int')),
            ('Wastage', _v(getattr(job, 'pasting_wastage', None), 'int')),
            ('Net QTY', _v(getattr(job, 'pasting_net_qty', None), 'int')),
        ])
        if job.pasting:
            kv_row([('Pasting', _display_choices(job.pasting))], [w * 0.15, w * 0.85])

    # ── SLITTING ──
    if 'slitting' in active:
        section_header('SLITTING')
        kv_row([
            ('QTY', _v(getattr(job, 'slitting_qty', None), 'int')),
            ('Wastage', _v(getattr(job, 'slitting_wastage', None), 'int')),
            ('Net QTY', _v(getattr(job, 'slitting_net_qty', None), 'int')),
        ])
        if job.slitting:
            kv_row([('Slitting', _display_choices(job.slitting))], [w * 0.15, w * 0.85])

    # ── COATING ──
    if 'coating' in active:
        section_header('COATING')
        kv_row([
            ('QTY', _v(getattr(job, 'coating_qty', None), 'int')),
            ('Wastage', _v(getattr(job, 'coating_wastage', None), 'int')),
            ('Net QTY', _v(getattr(job, 'coating_net_qty', None), 'int')),
        ])
        if coating_needs_thinner(getattr(job, 'hsl_coating', None)):
            kv_row([
                ('Coating', _v(getattr(job, 'coating_type', None))),
                ('Thinner CONSUMPTION in Ltr', _v(getattr(job, 'thinner', None))),
            ])
        else:
            # Water based coating: just the coating type, no thinner.
            kv_row([('Coating', _v(getattr(job, 'coating_type', None)))], [doc.width * 0.15, doc.width * 0.85])

    # ── CUTTING (Final) ──
    if 'final_cutting' in active:
        section_header('CUTTING (Final)')
        job_description = getattr(job, 'job_description', None)
        kv_row([
            ('Wastage', _v(getattr(job, 'final_cutting_wastage', None), 'int')),
            (final_ready_qty_label(job_description), _v(getattr(job, 'final_qty', None), 'int')),
        ], [w * 0.15, w * 0.35, w * 0.22, w * 0.28])
        kv_row([
            (ready_qty_label(job_description), _v(getattr(job, 'ready_qty', None), 'int')),
            ('Formula', f"{_v(getattr(job, 'final_qty', None), 'int')} sheets x {_v(ups, 'int')} UPS"),
        ], [w * 0.15, w * 0.35, w * 0.15, w * 0.35])

    # ── PACKING ──
    section_header('TYPE OF PACKING')
    kv_row([
        ('QTY', _v(getattr(job, 'packing_qty', None), 'int')),
        ('Bundles', _v(getattr(job, 'packing_bundles', None))),
        ('Boxes', _v(getattr(job, 'packing_boxes', None))),
    ])

    # ── TRANSPORT ──
    section_header('TRANSPORT')
    kv_row([
        ('Transporter', _v(getattr(job, 'transporter', None))),
        ('Tempo', _v(getattr(job, 'tempo', None))),
    ], [w * 0.15, w * 0.35, w * 0.15, w * 0.35])
    addr = _v(getattr(job, 'transport_address', None))
    if addr != '-':
        kv_row([('Address', addr)], [w * 0.15, w * 0.85])

    # ── INSTRUCTIONS ──
    instructions = _v(notes)
    if instructions != '-':
        section_header('INSTRUCTIONS')
        elements.append(Spacer(1, 1 * mm))
        elements.append(Paragraph(instructions, note_style))

    elements.append(Spacer(1, 6 * mm))
    elements.append(Paragraph('Generated by Mrunal Printers Management Portal', footer_style))

    doc.build(elements)
    return buf.getvalue()
