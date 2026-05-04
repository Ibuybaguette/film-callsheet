from pathlib import Path
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, HRFlowable
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT


# ── Colours ──────────────────────────────────────────────────────────────────
BLACK = colors.HexColor("#0A0A0A")
WHITE = colors.white
DARK_GREY = colors.HexColor("#2C2C2C")
MID_GREY = colors.HexColor("#666666")
LIGHT_GREY = colors.HexColor("#F0F0F0")
ACCENT = colors.HexColor("#1A1A2E")      # deep navy — production header
ROW_ALT = colors.HexColor("#F7F7F7")
BORDER = colors.HexColor("#CCCCCC")

PAGE_W, PAGE_H = A4
MARGIN = 12 * mm


def _styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "cs_title", fontName="Helvetica-Bold", fontSize=18,
            textColor=WHITE, alignment=TA_LEFT, spaceAfter=1
        ),
        "subtitle": ParagraphStyle(
            "cs_subtitle", fontName="Helvetica", fontSize=8,
            textColor=colors.HexColor("#AAAACC"), alignment=TA_LEFT
        ),
        "section_header": ParagraphStyle(
            "cs_section", fontName="Helvetica-Bold", fontSize=8,
            textColor=WHITE, alignment=TA_LEFT
        ),
        "cell": ParagraphStyle(
            "cs_cell", fontName="Helvetica", fontSize=7.5,
            textColor=BLACK, alignment=TA_LEFT, leading=10
        ),
        "cell_bold": ParagraphStyle(
            "cs_cell_bold", fontName="Helvetica-Bold", fontSize=7.5,
            textColor=BLACK, alignment=TA_LEFT, leading=10
        ),
        "cell_center": ParagraphStyle(
            "cs_cell_c", fontName="Helvetica", fontSize=7.5,
            textColor=BLACK, alignment=TA_CENTER, leading=10
        ),
        "note": ParagraphStyle(
            "cs_note", fontName="Helvetica-Oblique", fontSize=7,
            textColor=MID_GREY, alignment=TA_LEFT, leading=9
        ),
        "rationale": ParagraphStyle(
            "cs_rat", fontName="Helvetica-Oblique", fontSize=7.5,
            textColor=MID_GREY, alignment=TA_LEFT, leading=10
        ),
    }


def _fraction_pages(pages: float) -> str:
    """Convert decimal pages to eighths notation, e.g. 1.625 → '1 5/8'"""
    whole = int(pages)
    eighths = round((pages - whole) * 8)
    fracs = {0: "", 1: "1/8", 2: "1/4", 3: "3/8", 4: "1/2", 5: "5/8", 6: "3/4", 7: "7/8"}
    frac_str = fracs.get(eighths, "")
    if whole and frac_str:
        return f"{whole} {frac_str}"
    return str(whole) if whole else frac_str or "1/8"


def _header_table(day: dict, project: dict, total_days: int, styles: dict):
    prod = project["production"]
    date_str = day.get("date", "")
    day_num = day["day_num"]
    crew_call = day.get("general_crew_call", "")
    wrap = day.get("estimated_wrap", "")

    title_para = Paragraph(prod.get("title", "PRODUCTION").upper(), styles["title"])
    day_para = Paragraph(
        f"<b>CALL SHEET — DAY {day_num} of {total_days}</b>", styles["subtitle"]
    )

    left_col = [title_para, day_para]

    right_lines = [
        f"<b>DATE:</b> {date_str}",
        f"<b>CREW CALL:</b> {crew_call}",
        f"<b>EST. WRAP:</b> {wrap}",
    ]
    right_para = Paragraph("<br/>".join(right_lines), styles["subtitle"])

    info_lines = [
        f"<b>Director:</b> {prod.get('director', '')}",
        f"<b>1st AD:</b> {prod.get('first_ad', '')}",
        f"<b>Producer:</b> {prod.get('producer', '')}",
        f"<b>Coordinator:</b> {prod.get('coordinator', '')}",
    ]
    info_para = Paragraph("   ".join(info_lines), styles["subtitle"])

    hospital = prod.get("hospital", "")
    hospital_para = Paragraph(f"<b>Nearest Hospital:</b> {hospital}", styles["subtitle"])

    notes_para = Paragraph(
        day.get("schedule_notes", ""), styles["subtitle"]
    ) if day.get("schedule_notes") else Spacer(1, 1)

    avail_w = PAGE_W - 2 * MARGIN
    col_w = avail_w / 2

    header_data = [
        [left_col, right_para],
        [info_para, ""],
        [hospital_para, notes_para],
    ]

    tbl = Table(header_data, colWidths=[col_w, col_w])
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), ACCENT),
        ("SPAN", (0, 1), (1, 1)),
        ("SPAN", (0, 2), (0, 2)),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    return tbl


def _section_banner(text: str, styles: dict, avail_w: float):
    data = [[Paragraph(text.upper(), styles["section_header"])]]
    tbl = Table(data, colWidths=[avail_w])
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), DARK_GREY),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return tbl


def _scenes_table(day: dict, project: dict, styles: dict, avail_w: float):
    scene_order = day.get("scene_order") or day.get("scenes", [])
    scene_index = {str(s["num"]): s for s in project["scenes"]}
    cast_index = project["cast_index"]

    col_ws = [
        avail_w * 0.07,   # Sc#
        avail_w * 0.05,   # I/E
        avail_w * 0.16,   # Location
        avail_w * 0.32,   # Description
        avail_w * 0.05,   # D/N
        avail_w * 0.07,   # Pages
        avail_w * 0.14,   # Cast
        avail_w * 0.14,   # Notes
    ]

    header_row = [
        Paragraph("<b>Sc#</b>", styles["cell_bold"]),
        Paragraph("<b>I/E</b>", styles["cell_bold"]),
        Paragraph("<b>Location</b>", styles["cell_bold"]),
        Paragraph("<b>Description</b>", styles["cell_bold"]),
        Paragraph("<b>D/N</b>", styles["cell_bold"]),
        Paragraph("<b>Pgs</b>", styles["cell_bold"]),
        Paragraph("<b>Cast</b>", styles["cell_bold"]),
        Paragraph("<b>Notes</b>", styles["cell_bold"]),
    ]

    rows = [header_row]
    for i, sc_num in enumerate(scene_order):
        scene = scene_index.get(str(sc_num))
        if not scene:
            continue
        cast_names = ", ".join(
            cast_index.get(cid, {}).get("character", cid)
            for cid in scene.get("cast_ids", [])
        )
        bg = WHITE if i % 2 == 0 else ROW_ALT
        row = [
            Paragraph(str(scene["num"]), styles["cell_center"]),
            Paragraph(scene.get("int_ext", ""), styles["cell_center"]),
            Paragraph(scene.get("location", ""), styles["cell"]),
            Paragraph(scene.get("description", ""), styles["cell"]),
            Paragraph(scene.get("dn", ""), styles["cell_center"]),
            Paragraph(_fraction_pages(float(scene.get("pages", 0))), styles["cell_center"]),
            Paragraph(cast_names, styles["cell"]),
            Paragraph(scene.get("special", ""), styles["cell"]),
        ]
        rows.append((row, bg))

    # Build flat rows list with alternating colours tracked
    flat_rows = [rows[0]]
    row_colours = [("BACKGROUND", (0, 0), (-1, 0), LIGHT_GREY)]
    for idx, item in enumerate(rows[1:], start=1):
        row, bg = item
        flat_rows.append(row)
        row_colours.append(("BACKGROUND", (0, idx), (-1, idx), bg))

    total_pages = day.get("total_pages", 0)
    total_row = [
        Paragraph("", styles["cell"]),
        Paragraph("", styles["cell"]),
        Paragraph("", styles["cell"]),
        Paragraph("", styles["cell"]),
        Paragraph("", styles["cell"]),
        Paragraph(f"<b>{_fraction_pages(float(total_pages))}</b>", styles["cell_bold"]),
        Paragraph("", styles["cell"]),
        Paragraph("", styles["cell"]),
    ]
    flat_rows.append(total_row)
    row_colours.append(("BACKGROUND", (0, len(flat_rows) - 1), (-1, -1), LIGHT_GREY))

    tbl = Table(flat_rows, colWidths=col_ws, repeatRows=1)
    style_cmds = [
        ("GRID", (0, 0), (-1, -1), 0.3, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LINEBELOW", (0, 0), (-1, 0), 0.8, DARK_GREY),
        ("LINEABOVE", (0, len(flat_rows) - 1), (-1, -1), 0.8, DARK_GREY),
    ] + row_colours

    tbl.setStyle(TableStyle(style_cmds))
    return tbl


def _cast_table(day: dict, project: dict, styles: dict, avail_w: float):
    cast_index = project["cast_index"]
    cast_calls = day.get("cast_calls", [])

    col_ws = [
        avail_w * 0.22,  # Name
        avail_w * 0.22,  # Character
        avail_w * 0.12,  # Pickup
        avail_w * 0.12,  # Makeup
        avail_w * 0.12,  # On Set
        avail_w * 0.12,  # Wrap
        avail_w * 0.08,  # Phone
    ]
    # Adjust last col to fill
    col_ws[-1] = avail_w - sum(col_ws[:-1])

    header_row = [
        Paragraph("<b>Name</b>", styles["cell_bold"]),
        Paragraph("<b>Character</b>", styles["cell_bold"]),
        Paragraph("<b>Pickup</b>", styles["cell_bold"]),
        Paragraph("<b>Makeup Call</b>", styles["cell_bold"]),
        Paragraph("<b>On Set</b>", styles["cell_bold"]),
        Paragraph("<b>Wrap Est.</b>", styles["cell_bold"]),
        Paragraph("<b>Notes</b>", styles["cell_bold"]),
    ]

    flat_rows = [header_row]
    row_colours = [("BACKGROUND", (0, 0), (-1, 0), LIGHT_GREY)]

    for idx, cc in enumerate(cast_calls, start=1):
        actor = cast_index.get(cc["cast_id"], {})
        bg = WHITE if idx % 2 == 1 else ROW_ALT
        flat_rows.append([
            Paragraph(actor.get("name", cc["cast_id"]), styles["cell_bold"]),
            Paragraph(actor.get("character", ""), styles["cell"]),
            Paragraph(cc.get("pickup") or "—", styles["cell_center"]),
            Paragraph(cc.get("makeup_call", ""), styles["cell_center"]),
            Paragraph(cc.get("on_set", ""), styles["cell_center"]),
            Paragraph(cc.get("wrap", ""), styles["cell_center"]),
            Paragraph(cc.get("notes", ""), styles["cell"]),
        ])
        row_colours.append(("BACKGROUND", (0, idx), (-1, idx), bg))

    tbl = Table(flat_rows, colWidths=col_ws, repeatRows=1)
    tbl.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.3, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LINEBELOW", (0, 0), (-1, 0), 0.8, DARK_GREY),
        ("ALIGN", (2, 0), (5, -1), "CENTER"),
    ] + row_colours))
    return tbl


def _crew_table(project: dict, styles: dict, avail_w: float):
    crew = project["crew"]
    departments = {}
    for member in crew:
        dept = member["department"]
        departments.setdefault(dept, []).append(member)

    elements = []
    col_ws = [avail_w * 0.35, avail_w * 0.30, avail_w * 0.15, avail_w * 0.20]

    for dept_name, members in sorted(departments.items()):
        dept_banner = Table(
            [[Paragraph(dept_name.upper(), ParagraphStyle(
                "dept", fontName="Helvetica-Bold", fontSize=7,
                textColor=DARK_GREY
            ))]],
            colWidths=[avail_w]
        )
        dept_banner.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#E8E8E8")),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ]))
        elements.append(dept_banner)

        dept_rows = []
        for i, m in enumerate(members):
            bg = WHITE if i % 2 == 0 else ROW_ALT
            offset = m.get("call_offset_mins", 0)
            call_note = f"{'+' if offset > 0 else ''}{offset}min" if offset != 0 else ""
            dept_rows.append((
                [
                    Paragraph(m["name"], styles["cell_bold"]),
                    Paragraph(m["role"], styles["cell"]),
                    Paragraph(call_note, styles["cell_center"]),
                    Paragraph(m.get("phone", ""), styles["cell"]),
                ],
                bg
            ))

        flat = [r for r, _ in dept_rows]
        bgs = [("BACKGROUND", (0, i), (-1, i), bg) for i, (_, bg) in enumerate(dept_rows)]

        dept_tbl = Table(flat, colWidths=col_ws)
        dept_tbl.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.3, BORDER),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ] + bgs))
        elements.append(dept_tbl)

    return elements


def _locations_table(day: dict, project: dict, styles: dict, avail_w: float):
    loc_index = project["location_index"]
    primary_name = day.get("location_primary", "")
    move_name = day.get("company_move")

    locs_to_show = [primary_name]
    if move_name:
        locs_to_show.append(move_name)

    rows = []
    for loc_name in locs_to_show:
        loc = loc_index.get(loc_name)
        if not loc:
            continue
        label = "SET" if loc_name == primary_name else "COMPANY MOVE"
        rows.append([
            Paragraph(f"<b>{label}:</b> {loc_name.upper()}", styles["cell_bold"]),
            Paragraph(f"<b>Address:</b> {loc.get('address', '')}   "
                      f"<b>Parking:</b> {loc.get('parking', '')}   "
                      f"<b>Basecamp:</b> {loc.get('basecamp', '')}",
                      styles["cell"]),
        ])
        if loc.get("notes"):
            rows.append([
                Paragraph("", styles["cell"]),
                Paragraph(loc["notes"], styles["note"]),
            ])

    if not rows:
        return None

    tbl = Table(rows, colWidths=[avail_w * 0.20, avail_w * 0.80])
    tbl.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.3, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("BACKGROUND", (0, 0), (0, -1), LIGHT_GREY),
    ]))
    return tbl


def _next_day_preview(next_day: dict | None, project: dict, styles: dict, avail_w: float):
    if not next_day:
        return Paragraph("WRAP — Last shooting day.", styles["note"])

    scene_index = {str(s["num"]): s for s in project["scenes"]}
    scene_descs = []
    for sc_num in (next_day.get("scene_order") or next_day.get("scenes", []))[:5]:
        sc = scene_index.get(str(sc_num))
        if sc:
            scene_descs.append(f"Sc.{sc['num']} {sc['int_ext']}/{sc['dn']} — {sc['description'][:40]}")

    text = (
        f"<b>TOMORROW — Day {next_day['day_num']} ({next_day.get('date', '')}):</b>  "
        f"Crew call {next_day.get('general_crew_call', '')} | "
        f"Location: {next_day.get('location_primary', '')} | "
        f"{_fraction_pages(float(next_day.get('total_pages', 0)))} pages<br/>"
        + " &nbsp;&nbsp; ".join(scene_descs)
    )
    return Paragraph(text, styles["rationale"])


def render_day(day: dict, project: dict, schedule: dict, output_path: Path):
    """Render a single day's call sheet as a PDF at output_path."""
    shooting_days = schedule.get("shooting_days", [])
    total_days = len(shooting_days)
    day_num = day["day_num"]
    next_day = next((d for d in shooting_days if d["day_num"] == day_num + 1), None)

    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=MARGIN,
        bottomMargin=MARGIN,
    )

    styles = _styles()
    avail_w = PAGE_W - 2 * MARGIN
    story = []

    # ── Header ──────────────────────────────────────────────────────────────
    story.append(_header_table(day, project, total_days, styles))
    story.append(Spacer(1, 4 * mm))

    # ── Scenes ──────────────────────────────────────────────────────────────
    story.append(_section_banner("Today's Scenes", styles, avail_w))
    story.append(_scenes_table(day, project, styles, avail_w))
    story.append(Spacer(1, 3 * mm))

    # ── Cast ────────────────────────────────────────────────────────────────
    if day.get("cast_calls"):
        story.append(_section_banner("Cast Call Times", styles, avail_w))
        story.append(_cast_table(day, project, styles, avail_w))
        story.append(Spacer(1, 3 * mm))

    # ── Crew ────────────────────────────────────────────────────────────────
    story.append(_section_banner("Crew", styles, avail_w))
    crew_elements = _crew_table(project, styles, avail_w)
    story.extend(crew_elements)
    story.append(Spacer(1, 3 * mm))

    # ── Locations ───────────────────────────────────────────────────────────
    loc_tbl = _locations_table(day, project, styles, avail_w)
    if loc_tbl:
        story.append(_section_banner("Locations", styles, avail_w))
        story.append(loc_tbl)
        story.append(Spacer(1, 3 * mm))

    # ── Weather note ────────────────────────────────────────────────────────
    if day.get("weather_sensitive"):
        story.append(Paragraph(
            "! WEATHER SENSITIVE — exterior scenes may be moved indoors at 1AD's discretion.",
            ParagraphStyle("warn", fontName="Helvetica-Bold", fontSize=7.5,
                           textColor=colors.HexColor("#AA4400"))
        ))
        story.append(Spacer(1, 2 * mm))

    # ── Next Day Preview ────────────────────────────────────────────────────
    story.append(HRFlowable(width=avail_w, thickness=0.5, color=BORDER))
    story.append(Spacer(1, 1 * mm))
    story.append(_next_day_preview(next_day, project, styles, avail_w))

    # ── Scheduling rationale (small, bottom) ────────────────────────────────
    rationale = schedule.get("scheduling_rationale", "")
    if rationale:
        story.append(Spacer(1, 2 * mm))
        story.append(Paragraph(f"<i>Scheduling note: {rationale}</i>", styles["rationale"]))

    doc.build(story)


def render_all_days(schedule: dict, project: dict, project_dir: Path) -> list[Path]:
    """Render PDFs for every shooting day. Returns list of created PDF paths."""
    output_dir = project_dir / "output"
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for day in schedule.get("shooting_days", []):
        day_num = day["day_num"]
        date_str = day.get("date", f"day{day_num:02d}")
        filename = f"day_{day_num:02d}_{date_str}.pdf"
        out_path = output_dir / filename
        render_day(day, project, schedule, out_path)
        paths.append(out_path)
    return paths
