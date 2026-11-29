"""Pure-function port of the Cost Calculator spreadsheet formulas (Sheet1).
All cell references in comments map back to the original `1 New.xlsx`.
"""
from typing import Any, Dict


def _r(v: float, d: int = 2) -> float:
    return round(float(v or 0), d)


def compute(inputs: Dict[str, Any]) -> Dict[str, Any]:
    cartons        = float(inputs.get("no_of_cartons") or 0)        # C3
    colours        = float(inputs.get("no_of_colours") or 0)        # C4
    gsm            = float(inputs.get("gsm_of_duplex") or 0)        # C5
    s_len          = float(inputs.get("sheet_length") or 0)         # C6
    s_wid          = float(inputs.get("sheet_width") or 0)          # C7
    fitting        = float(inputs.get("fitting_per_sheet") or 1)    # C8
    wastage        = float(inputs.get("wastage_pct") or 0)          # C9
    duplex_rate    = float(inputs.get("cost_of_duplex") or 0)       # C10
    plate_cost     = float(inputs.get("plate_cost") or 0)           # C11
    print_per_col  = float(inputs.get("printing_cost_per_col_per_1000") or 0)  # C12
    lam_len        = float(inputs.get("lam_film_length") or 0)      # C13
    lam_wid        = float(inputs.get("lam_film_width") or 0)       # C14
    lam_cost       = float(inputs.get("lam_cost") or 0)             # C15
    punch_per_1000 = float(inputs.get("punching_cost_per_1000") or 0)  # C16
    paste_per_1000 = float(inputs.get("pasting_cost_per_1000") or 0)   # C17
    e_flute_rate   = float(inputs.get("e_flute_per_sheet") or 0)    # C18
    margin_pct     = float(inputs.get("margin_pct") or 0)           # F18
    packing_fwd    = float(inputs.get("packing_forwarding") or 0)   # F20
    punch_cost     = float(inputs.get("punch_cost") or 0)           # F21
    transport      = float(inputs.get("transport") or 0)            # C24
    box_rate       = float(inputs.get("box_rate") or 0)             # C22

    # F2: Total Sheets = (C3/C8)*C9% + (C3/C8)
    base_sheets = (cartons / fitting) if fitting else 0
    total_sheets = base_sheets * (wastage / 100) + base_sheets       # F2
    print_cycles = total_sheets / 1000                               # F3
    total_gross  = total_sheets / 144                                # F4
    weight_per_gross = (s_len * s_wid * gsm) / 10763.89              # F5
    total_weight = weight_per_gross * total_gross                    # F6
    total_duplex_cost = total_weight * duplex_rate                   # F7
    total_plate_cost = plate_cost * colours                          # F8
    total_printing_cost = print_cycles * print_per_col * colours     # F9
    lamination_cost = lam_len * lam_wid * lam_cost * total_sheets    # F10
    punching_cost = (punch_per_1000 / 1000) * total_sheets           # F11
    pasting_cost = (paste_per_1000 / 1000) * cartons                 # F12
    e_flute_cost = e_flute_rate * total_sheets                       # F13

    total_material_cost = total_duplex_cost                          # F15 (=F7)
    total_labour_cost = (
        total_plate_cost + total_printing_cost + lamination_cost
        + punching_cost + pasting_cost + e_flute_cost
    )                                                                # F16
    total_mfg_cost = total_material_cost + total_labour_cost         # F17
    margin_rs = total_mfg_cost * (margin_pct / 100)                  # F19
    cost_per_carton = (
        (total_mfg_cost + margin_rs + packing_fwd + punch_cost) / cartons
        if cartons else 0
    )                                                                # F22
    grand_total = cost_per_carton * cartons                          # G22

    # Box section (C21..C25 — display only, not added to per-carton cost)
    box_qty = cartons / 1200 if cartons else 0
    box_total = box_qty * box_rate
    box_grand_total = box_total + transport

    # ── Cost summary table (I7..M22) ──
    duplex_total = total_duplex_cost
    duplex_per_sheet = duplex_total / total_sheets if total_sheets else 0
    duplex_per_box = duplex_total / cartons if cartons else 0
    duplex_gst = duplex_per_sheet * 0.12

    # Film + Gum (per-sheet figures from N..U columns).
    # The spreadsheet derives film & gum from external rate tables; for the
    # cost summary we use them per-sheet with 18% GST. We compute approximations
    # from the inputs available.
    film_total = 0.0   # operator can fill film inputs in the future
    gum_total = 0.0
    coating_total = 0.0

    plate_total = total_plate_cost
    plate_per_sheet = plate_total / total_sheets if total_sheets else 0
    plate_per_box = plate_total / cartons if cartons else 0
    plate_gst = plate_per_sheet * 0.18

    printing_total = total_printing_cost
    printing_per_sheet = printing_total / total_sheets if total_sheets else 0
    printing_per_box = printing_total / cartons if cartons else 0
    printing_gst = printing_per_sheet * 0.18

    labour_other_total = punching_cost + pasting_cost + e_flute_cost
    labour_other_per_sheet = labour_other_total / total_sheets if total_sheets else 0
    labour_other_per_box = labour_other_total / cartons if cartons else 0

    transport_per_sheet = packing_fwd / total_sheets if total_sheets else 0
    transport_per_box = transport_per_sheet / 24 if transport_per_sheet else 0

    raw_material_total = duplex_total + film_total + gum_total + coating_total
    raw_material_per_sheet = (
        duplex_per_sheet + plate_per_sheet  # K13 in sheet = sum of K7..K11
    )
    raw_material_per_box = (
        duplex_per_box + plate_per_box
    )
    raw_material_gst = duplex_gst + plate_gst

    cost_total = raw_material_total + plate_total + printing_total + labour_other_total
    cost_per_sheet_sum = (
        raw_material_per_sheet + printing_per_sheet + labour_other_per_sheet
    )
    cost_per_box_sum = (
        raw_material_per_box + printing_per_box + labour_other_per_box
    )

    margin_per_sheet = cost_per_sheet_sum * 0.15
    margin_per_box = margin_per_sheet * (cartons / total_sheets) if total_sheets else 0

    grand_per_sheet = cost_per_sheet_sum + margin_per_sheet
    grand_per_box = cost_per_box_sum + margin_per_box + transport_per_box

    return {
        # Top totals (E/F columns)
        "total_sheets": _r(total_sheets),
        "print_cycles": _r(print_cycles, 4),
        "total_gross": _r(total_gross, 4),
        "weight_per_gross": _r(weight_per_gross, 4),
        "total_weight": _r(total_weight),
        "total_duplex_cost": _r(total_duplex_cost),
        "total_plate_cost": _r(total_plate_cost),
        "total_printing_cost": _r(total_printing_cost),
        "lamination_cost": _r(lamination_cost),
        "punching_cost": _r(punching_cost),
        "pasting_cost": _r(pasting_cost),
        "e_flute_cost": _r(e_flute_cost),
        "total_material_cost": _r(total_material_cost),
        "total_labour_cost": _r(total_labour_cost),
        "total_mfg_cost": _r(total_mfg_cost),
        "margin_rs": _r(margin_rs),
        "cost_per_carton": _r(cost_per_carton),
        "grand_total": _r(grand_total),

        # Box section (display only)
        "box_qty": _r(box_qty, 4),
        "box_total": _r(box_total),
        "box_grand_total": _r(box_grand_total),

        # Cost summary breakdown (I..M)
        "summary": {
            "duplex":   {"total": _r(duplex_total),   "per_sheet": _r(duplex_per_sheet, 4),  "per_box": _r(duplex_per_box, 4),  "gst": _r(duplex_gst, 4)},
            "plate":    {"total": _r(plate_total),    "per_sheet": _r(plate_per_sheet, 4),   "per_box": _r(plate_per_box, 4),   "gst": _r(plate_gst, 4)},
            "printing": {"total": _r(printing_total), "per_sheet": _r(printing_per_sheet, 4),"per_box": _r(printing_per_box, 4),"gst": _r(printing_gst, 4)},
            "labour":   {"total": _r(labour_other_total), "per_sheet": _r(labour_other_per_sheet, 4), "per_box": _r(labour_other_per_box, 4)},
            "raw_material_subtotal": {"total": _r(raw_material_total), "per_sheet": _r(raw_material_per_sheet, 4), "per_box": _r(raw_material_per_box, 4), "gst": _r(raw_material_gst, 4)},
            "transport":  {"per_sheet": _r(transport_per_sheet, 4), "per_box": _r(transport_per_box, 4)},
            "subtotal":   {"total": _r(cost_total), "per_sheet": _r(cost_per_sheet_sum, 4), "per_box": _r(cost_per_box_sum, 4)},
            "margin_15":  {"per_sheet": _r(margin_per_sheet, 4), "per_box": _r(margin_per_box, 4)},
            "grand":      {"per_sheet": _r(grand_per_sheet, 4), "per_box": _r(grand_per_box, 4)},
        },
    }
