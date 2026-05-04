"""
EICAR Call Sheet PDF Generator
Matches the EICAR film school call sheet template format exactly.
"""
import json
from pathlib import Path
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm, cm
from reportlab.lib import colors
from reportlab.platypus import (
    BaseDocTemplate, PageTemplate, Frame, Table, TableStyle,
    Paragraph, Spacer, HRFlowable, PageBreak, KeepTogether
)
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.pdfgen import canvas as pdfcanvas


PAGE_W, PAGE_H = A4
ML = 15 * mm
MR = 15 * mm
MT = 12 * mm
MB = 12 * mm
AVAIL_W = PAGE_W - ML - MR

# ── Colours ──────────────────────────────────────────────────────────────────
C_BLACK    = colors.HexColor("#000000")
C_WHITE    = colors.white
C_GREY_H   = colors.HexColor("#D9D9D9")   # header row grey
C_GREY_L   = colors.HexColor("#F2F2F2")   # alternating row
C_DARK     = colors.HexColor("#1A1A1A")
C_LUNCH    = colors.HexColor("#BFBFBF")


def S(name, **kw):
    defaults = dict(fontName="Helvetica", fontSize=8, textColor=C_BLACK,
                    leading=10, spaceBefore=0, spaceAfter=0)
    defaults.update(kw)
    return ParagraphStyle(name, **defaults)


STYLES = {
    "film_title":  S("film_title",  fontName="Helvetica-Bold",  fontSize=22, leading=26),
    "director":    S("director",    fontName="Helvetica",        fontSize=10, leading=13),
    "eicar_name":  S("eicar_name",  fontName="Helvetica-Bold",  fontSize=11, leading=13),
    "eicar_sub":   S("eicar_sub",   fontName="Helvetica",        fontSize=7,  leading=9),
    "day_banner":  S("day_banner",  fontName="Helvetica-Bold",  fontSize=18, leading=22, alignment=TA_CENTER),
    "cell":        S("cell",        fontName="Helvetica",        fontSize=8,  leading=10),
    "cell_b":      S("cell_b",      fontName="Helvetica-Bold",  fontSize=8,  leading=10),
    "cell_sm":     S("cell_sm",     fontName="Helvetica",        fontSize=7,  leading=9),
    "cell_sm_b":   S("cell_sm_b",   fontName="Helvetica-Bold",  fontSize=7,  leading=9),
    "cell_c":      S("cell_c",      fontName="Helvetica",        fontSize=8,  leading=10, alignment=TA_CENTER),
    "cell_c_b":    S("cell_c_b",    fontName="Helvetica-Bold",  fontSize=8,  leading=10, alignment=TA_CENTER),
    "cell_r":      S("cell_r",      fontName="Helvetica",        fontSize=8,  leading=10, alignment=TA_RIGHT),
    "sect_hdr":    S("sect_hdr",    fontName="Helvetica-Bold",  fontSize=9,  leading=11),
    "note_text":   S("note_text",   fontName="Helvetica",        fontSize=7.5,leading=10),
    "note_bold":   S("note_bold",   fontName="Helvetica-Bold",  fontSize=7.5,leading=10),
    "please_note": S("please_note", fontName="Helvetica-Bold",  fontSize=8,  leading=10, alignment=TA_CENTER),
    "tiny":        S("tiny",        fontName="Helvetica",        fontSize=6.5,leading=8),
    "tiny_b":      S("tiny_b",      fontName="Helvetica-Bold",  fontSize=6.5,leading=8),
}


def P(text, style="cell", **kw):
    if isinstance(style, str):
        style = STYLES[style]
    return Paragraph(str(text), style)


def bordered(data, col_widths, style_extra=None, repeat_rows=0):
    base = [
        ("GRID",          (0,0), (-1,-1), 0.5, C_BLACK),
        ("VALIGN",        (0,0), (-1,-1), "TOP"),
        ("LEFTPADDING",   (0,0), (-1,-1), 4),
        ("RIGHTPADDING",  (0,0), (-1,-1), 4),
        ("TOPPADDING",    (0,0), (-1,-1), 3),
        ("BOTTOMPADDING", (0,0), (-1,-1), 3),
    ]
    if style_extra:
        base += style_extra
    t = Table(data, colWidths=col_widths, repeatRows=repeat_rows)
    t.setStyle(TableStyle(base))
    return t


# ══════════════════════════════════════════════════════════════════════════════
#  PAGE 1 — Main call sheet info
# ══════════════════════════════════════════════════════════════════════════════

def _page1(day, prod, cast_index, loc_index, total_days):
    story = []
    W = AVAIL_W

    # ── Top header: EICAR logo block + Film title block ──────────────────────
    eicar_block = [
        P("EICAR.", "eicar_name"),
        Spacer(1, 1),
        P("THE INTERNATIONAL", "eicar_sub"),
        P("FILM & TELEVISION", "eicar_sub"),
        P("SCHOOL", "eicar_sub"),
    ]

    title_block = [
        P(prod.get("title", ""), "film_title"),
        Spacer(1, 2),
        P(f"Directed by {prod.get('director', '')}", "director"),
    ]

    # Combine into a 2-col top table (no border)
    top_data = [[[eicar_block], [title_block]]]
    top_tbl = Table(top_data, colWidths=[W * 0.35, W * 0.65])
    top_tbl.setStyle(TableStyle([
        ("VALIGN", (0,0), (-1,-1), "BOTTOM"),
        ("LEFTPADDING",   (0,0), (-1,-1), 0),
        ("RIGHTPADDING",  (0,0), (-1,-1), 0),
        ("TOPPADDING",    (0,0), (-1,-1), 0),
        ("BOTTOMPADDING", (0,0), (-1,-1), 0),
        ("ALIGN", (1,0), (1,0), "RIGHT"),
    ]))
    story.append(top_tbl)
    story.append(Spacer(1, 3 * mm))
    story.append(HRFlowable(width=W, thickness=1, color=C_BLACK))
    story.append(Spacer(1, 2 * mm))

    # ── Info row: PM/AD | Crew Call Time ─────────────────────────────────────
    pm_name   = prod.get("production_manager", "???")
    ad_name   = prod.get("first_ad", "?")
    crew_call = day.get("general_crew_call", "TBA")
    rts       = day.get("rts", "TBA")
    wrap      = day.get("estimated_wrap", "TBA")
    lunch     = day.get("lunch_break", "TBA")

    left_col = [
        [P(f"<b>Production Manager:</b> {pm_name}", "cell"), P(f"<b>Telephone #:</b> ???", "cell")],
        [P("", "cell"), P("", "cell")],
        [P(f"<b>1st Assistant Director:</b> {ad_name}", "cell"), P(f"<b>Telephone #:</b> ???", "cell")],
    ]

    # Build right-col call time text — handles single call or two crew groups
    crew_groups = day.get("crew_groups", [])
    if crew_groups:
        groups_text = ""
        for g in crew_groups:
            gmap = g.get("maps_link","")
            map_link = f' <a href="{gmap}" color="blue"><u>[map]</u></a>' if gmap else ""
            groups_text += (
                f"<b>{g.get('call_time','')} — {g.get('label','')}</b><br/>"
                f"<i>{g.get('location','')}</i>{map_link}<br/>"
            )
        transport = day.get("transport", {})
        transport_text = ""
        if transport:
            transport_text = (
                f"<br/><b>TRANSPORT:</b> {transport.get('trips',2)} trips from station to set "
                f"({transport.get('duration_mins',6)} min). "
                f"Trip 1: {transport.get('trip1_depart','')}→{transport.get('trip1_arrive','')}  "
                f"Trip 2: {transport.get('trip2_depart','')}→{transport.get('trip2_arrive','')}"
            )
        right_col_text = (
            f"<b>CREW CALL TIME :</b> See groups below<br/>"
            f"<i>See individual crew &amp; cast call times below</i><br/><br/>"
            + groups_text
            + transport_text
            + f"<br/><b>READY TO SHOOT (RTS):</b> {rts}"
            + f"   <b>LUNCH:</b> {lunch}"
            + f"   <b>WRAP EST.:</b> {wrap}"
        )
    else:
        right_col_text = (
            f"<b>CREW CALL TIME :</b> {crew_call}<br/>"
            f"<i>See individual crew &amp; cast call times below</i><br/><br/>"
            f"<b>SHOOTING HOURS :</b> {crew_call} to {wrap} (10 Hours)<br/>"
            f"<b>READY TO SHOOT (RTS):</b> {rts}<br/><br/>"
            f"<b>LUNCH BREAK:</b> {lunch}"
        )

    info_data = [
        [
            bordered(left_col,  [W * 0.30, W * 0.20]),
            Spacer(3 * mm, 1),
            P(right_col_text, "cell"),
        ]
    ]
    info_tbl = Table(info_data, colWidths=[W * 0.50, 3 * mm, W * 0.47])
    info_tbl.setStyle(TableStyle([
        ("VALIGN", (0,0), (-1,-1), "TOP"),
        ("LEFTPADDING",   (0,0), (-1,-1), 0),
        ("RIGHTPADDING",  (0,0), (-1,-1), 0),
        ("TOPPADDING",    (0,0), (-1,-1), 0),
        ("BOTTOMPADDING", (0,0), (-1,-1), 0),
        ("BOX", (2,0), (2,0), 0.5, C_BLACK),
        ("LEFTPADDING",  (2,0), (2,0), 5),
        ("RIGHTPADDING", (2,0), (2,0), 5),
        ("TOPPADDING",   (2,0), (2,0), 4),
        ("BOTTOMPADDING",(2,0), (2,0), 4),
    ]))
    story.append(info_tbl)
    story.append(Spacer(1, 2 * mm))

    # ── Shoot Day Banner ─────────────────────────────────────────────────────
    weekday   = day.get("weekday", "")
    date_str  = day.get("date", "")
    day_num   = day.get("day_num", 1)
    try:
        from datetime import datetime
        dt = datetime.strptime(date_str, "%Y-%m-%d")
        date_display = dt.strftime("%-d/%m/%Y") if hasattr(dt, 'strftime') else date_str
        # Windows-safe:
        date_display = dt.strftime("%d/%m/%Y").lstrip("0")
    except Exception:
        date_display = date_str

    banner_data = [[
        P(f"Shoot Day {day_num} (of {total_days})<br/>{weekday}, {date_display}", "day_banner")
    ]]
    banner = Table(banner_data, colWidths=[W])
    banner.setStyle(TableStyle([
        ("BOX",            (0,0), (-1,-1), 1.5, C_BLACK),
        ("LEFTPADDING",    (0,0), (-1,-1), 5),
        ("TOPPADDING",     (0,0), (-1,-1), 8),
        ("BOTTOMPADDING",  (0,0), (-1,-1), 8),
    ]))
    story.append(banner)
    story.append(Spacer(1, 2 * mm))

    # ── Sunrise / Sunset + Weather ───────────────────────────────────────────
    sunrise  = day.get("sunrise", "TBA")
    sunset   = day.get("sunset", "TBA")
    weather  = day.get("weather", "TBA")
    sun_data = [[
        [P(f"<b>SUNRISE</b>   :  {sunrise} AM", "cell"),
         P(f"<b>SUNSET</b>    :  {sunset} PM",  "cell")],
        P(f"WEATHER FORECAST:\n{weather}", "cell_r"),
    ]]
    sun_tbl = Table(sun_data, colWidths=[W * 0.50, W * 0.50])
    sun_tbl.setStyle(TableStyle([
        ("BOX",           (0,0), (-1,-1), 0.5, C_BLACK),
        ("LINEAFTER",     (0,0), (0,0),   0.5, C_BLACK),
        ("VALIGN",        (0,0), (-1,-1), "MIDDLE"),
        ("LEFTPADDING",   (0,0), (-1,-1), 5),
        ("RIGHTPADDING",  (0,0), (-1,-1), 5),
        ("TOPPADDING",    (0,0), (-1,-1), 3),
        ("BOTTOMPADDING", (0,0), (-1,-1), 3),
    ]))
    story.append(sun_tbl)
    story.append(Spacer(1, 2 * mm))

    # ── Location ─────────────────────────────────────────────────────────────
    loc_name  = day.get("location_primary", "")
    loc       = loc_index.get(loc_name, {})
    loc_addr  = loc.get("address", "TBA")
    loc_note  = day.get("location_note", "")
    loc_park  = loc.get("parking", "TBA")
    loc_maps  = loc.get("maps_link", "")
    maps_text = f'  <a href="{loc_maps}" color="blue"><u>Google Maps</u></a>' if loc_maps else ""

    loc_data = [[
        [P("<b>LOCATION ADDRESS :</b>", "cell"),
         P(loc_addr + maps_text, "cell_sm"),
         P(loc_note, "cell_sm")],
        [P(f"<b>Parking:</b> {loc_park}", "cell_sm")],
    ]]
    loc_tbl = Table(loc_data, colWidths=[W * 0.55, W * 0.45])
    loc_tbl.setStyle(TableStyle([
        ("BOX",           (0,0), (-1,-1), 0.5, C_BLACK),
        ("LINEAFTER",     (0,0), (0,0),   0.5, C_BLACK),
        ("VALIGN",        (0,0), (-1,-1), "TOP"),
        ("LEFTPADDING",   (0,0), (-1,-1), 5),
        ("RIGHTPADDING",  (0,0), (-1,-1), 5),
        ("TOPPADDING",    (0,0), (-1,-1), 4),
        ("BOTTOMPADDING", (0,0), (-1,-1), 4),
    ]))
    story.append(loc_tbl)
    story.append(Spacer(1, 2 * mm))

    # ── Scene Summary Table (Seq | D/N | INT/EXT | SET | ACTION | ROLE) ──────
    scenes_summary = day.get("scenes_summary", [])
    col_ws = [W*0.07, W*0.07, W*0.09, W*0.17, W*0.45, W*0.15]
    hdr = [
        P("Seq",    "cell_c_b"), P("D/N",    "cell_c_b"),
        P("INT/EXT","cell_c_b"), P("SET",    "cell_b"),
        P("ACTION", "cell_b"),   P("ROLE",   "cell_b"),
    ]
    rows = [hdr]
    row_styles = [("BACKGROUND", (0,0), (-1,0), C_GREY_H)]
    for i, sc in enumerate(scenes_summary):
        bg = C_WHITE if i % 2 == 0 else C_GREY_L
        rows.append([
            P(sc.get("seq",""),     "cell_c"),
            P(sc.get("dn",""),      "cell_c"),
            P(sc.get("int_ext",""), "cell_c"),
            P(sc.get("set",""),     "cell"),
            P(sc.get("action",""),  "cell_sm"),
            P(sc.get("roles",""),   "cell"),
        ])
        row_styles.append(("BACKGROUND", (0, i+1), (-1, i+1), bg))

    scene_tbl = bordered(rows, col_ws, row_styles, repeat_rows=1)
    story.append(scene_tbl)
    story.append(Spacer(1, 2 * mm))

    # ── Cast Call Times Table ─────────────────────────────────────────────────
    cast_calls   = day.get("cast_calls", [])
    has_meetup   = any(cc.get("meeting_point") for cc in cast_calls)
    if has_meetup:
        col_ws2 = [W*0.17, W*0.05, W*0.13, W*0.10, W*0.18, W*0.10, W*0.10, W*0.17]
        hdr2 = [
            P("CAST",         "cell_b"),   P("N°",  "cell_c_b"),
            P("ROLE",         "cell_b"),   P("SEQ", "cell_b"),
            P("MEET AT",      "cell_b"),   P("HMC", "cell_c_b"),
            P("RTS",          "cell_c_b"), P("CONTACT","cell_b"),
        ]
    else:
        col_ws2 = [W*0.22, W*0.07, W*0.15, W*0.13, W*0.12, W*0.12, W*0.19]
        hdr2 = [
            P("CAST",    "cell_b"), P("N°",    "cell_c_b"),
            P("ROLE",    "cell_b"), P("SEQ",   "cell_b"),
            P("HMC",     "cell_c_b"), P("RTS", "cell_c_b"),
            P("CONTACT", "cell_b"),
        ]
    cast_rows = [hdr2]
    cast_styles = [("BACKGROUND", (0,0), (-1,0), C_GREY_H)]
    for i, cc in enumerate(cast_calls):
        actor = cast_index.get(cc["cast_id"], {})
        bg = C_WHITE if i % 2 == 0 else C_GREY_L
        if has_meetup:
            cast_rows.append([
                P(actor.get("name",""),      "cell_b"),
                P(str(actor.get("num","")),  "cell_c"),
                P(actor.get("character",""), "cell"),
                P(cc.get("scenes",""),       "cell_sm"),
                P(cc.get("meeting_point",""),"cell_sm"),
                P(cc.get("makeup_call",""),  "cell_c"),
                P(cc.get("on_set",""),       "cell_c"),
                P(actor.get("phone",""),     "cell_sm"),
            ])
        else:
            cast_rows.append([
                P(actor.get("name",""),      "cell_b"),
                P(str(actor.get("num","")),  "cell_c"),
                P(actor.get("character",""), "cell"),
                P(cc.get("scenes",""),       "cell_sm"),
                P(cc.get("makeup_call",""),  "cell_c"),
                P(cc.get("on_set",""),       "cell_c"),
                P(actor.get("phone",""),     "cell_sm"),
            ])
        cast_styles.append(("BACKGROUND", (0, i+1), (-1, i+1), bg))

    cast_tbl = bordered(cast_rows, col_ws2, cast_styles, repeat_rows=1)
    story.append(cast_tbl)
    story.append(Spacer(1, 2 * mm))

    # ── General notes hint ───────────────────────────────────────────────────
    story.append(P("<i>See Page 2 for Department Notes   |   Page 3 for Order of Shooting   |   Page 4 for Full Crew List</i>", "tiny"))

    return story


# ══════════════════════════════════════════════════════════════════════════════
#  PAGE 2 — Department Notes
# ══════════════════════════════════════════════════════════════════════════════

def _page2(day, prod):
    story = [PageBreak()]
    W = AVAIL_W
    dept_notes = day.get("dept_notes", {})

    story.append(P("<b>DEPARTMENT NOTES:</b>", "sect_hdr"))
    story.append(Spacer(1, 2 * mm))

    for dept, note_val in dept_notes.items():
        # note_val can be a plain string OR a dict {"crew": [...], "notes": "..."}
        if isinstance(note_val, dict):
            crew_list  = note_val.get("crew", [])
            extra_note = note_val.get("notes", "")
        else:
            crew_list  = []
            extra_note = str(note_val)

        # Determine header call/rts from first crew member time, or default
        first_times = [m.get("time","") for m in crew_list if m.get("time","")]
        unique_times = sorted(set(first_times))
        call_display = " / ".join(unique_times) if unique_times else "08:00"

        dept_rows = [
            [P(f"<b>{dept}</b>", "cell_b"),
             P(f"CALL : {call_display}", "cell_b"),
             P(f"RTS: {day.get('rts','09:00')}", "cell_b")]
        ]

        # If structured, add one row per crew member with name / role / time / location
        if crew_list:
            for m in crew_list:
                dept_rows.append([
                    P(f"  {m.get('name','')} — <i>{m.get('role','')}</i>", "cell_sm"),
                    P(f"<b>{m.get('time','')}</b>", "cell_c_b"),
                    P(m.get("location",""), "cell_sm"),
                ])

        # Extra notes row
        if extra_note:
            dept_rows.append([P(extra_note, "note_text"), "", ""])

        col_ws = [W * 0.56, W * 0.22, W * 0.22]
        dept_tbl = Table(dept_rows, colWidths=col_ws)
        style_cmds = [
            ("BOX",           (0,0),  (-1,-1), 0.5, C_BLACK),
            ("LINEBELOW",     (0,0),  (-1,0),  0.5, C_BLACK),
            ("BACKGROUND",    (0,0),  (-1,0),  C_GREY_H),
            ("VALIGN",        (0,0),  (-1,-1), "MIDDLE"),
            ("LEFTPADDING",   (0,0),  (-1,-1), 5),
            ("RIGHTPADDING",  (0,0),  (-1,-1), 5),
            ("TOPPADDING",    (0,0),  (-1,-1), 2),
            ("BOTTOMPADDING", (0,0),  (-1,-1), 2),
        ]
        # Span the last row (extra notes) across all cols
        if extra_note:
            last = len(dept_rows) - 1
            style_cmds.append(("SPAN", (0, last), (-1, last)))
            style_cmds.append(("BACKGROUND", (0, last), (-1, last), colors.HexColor("#FAFAFA")))
        # Light line between crew rows
        if crew_list:
            for r in range(1, len(crew_list)):
                style_cmds.append(("LINEBELOW", (0,r), (-1,r), 0.2, colors.HexColor("#CCCCCC")))
            # alternate shading for crew rows
            for i, _ in enumerate(crew_list):
                bg = C_WHITE if i % 2 == 0 else C_GREY_L
                style_cmds.append(("BACKGROUND", (0, i+1), (-1, i+1), bg))

        dept_tbl.setStyle(TableStyle(style_cmds))
        story.append(dept_tbl)
        story.append(Spacer(1, 2 * mm))

    # General notes
    story.append(Spacer(1, 3 * mm))
    general_notes = prod.get("general_notes", [])
    story.append(P("<b>PLEASE NOTE:</b>", "please_note"))
    for note in general_notes:
        story.append(P(note, "note_text"))
    return story


# ══════════════════════════════════════════════════════════════════════════════
#  PAGE 3 — Order of Shooting
# ══════════════════════════════════════════════════════════════════════════════

def _page3(day):
    story = [PageBreak()]
    W = AVAIL_W
    shots = day.get("shots", [])

    story.append(P("<b>ORDER OF SHOOTING (shots)</b>", "sect_hdr"))
    story.append(Spacer(1, 2 * mm))

    # Columns: Shot n° | Start | Dur | End | I/E | Frame | Set | Action | Cast
    col_ws = [W*0.08, W*0.06, W*0.05, W*0.06, W*0.06, W*0.14, W*0.11, W*0.30, W*0.14]
    hdr = [
        P("Shot n°",  "cell_c_b"),
        P("Start",    "cell_c_b"),
        P("Dur.",     "cell_c_b"),
        P("End",      "cell_c_b"),
        P("I/E",      "cell_c_b"),
        P("FRAME",    "cell_b"),
        P("SET",      "cell_b"),
        P("DETAILED ACTION OF THE SHOT", "cell_b"),
        P("Cast",     "cell_b"),
    ]
    rows = [hdr]
    row_styles = [("BACKGROUND", (0,0), (-1,0), C_GREY_H)]

    shot_idx = 0
    for shot in shots:
        s_num = shot.get("shot_num", "")
        is_break = shot.get("frame_type", "") in ("LUNCH BREAK", "SET-UP", "BUFFER")

        if is_break:
            label = shot.get("frame_type","")
            t     = shot.get("time","")
            end_t = shot.get("end_time","")
            dur   = shot.get("duration_mins","")
            row   = [
                P(t, "cell_c"),
                P(t, "cell_c"),
                P(f"{dur}'" if dur else "", "cell_c"),
                P(end_t, "cell_c"),
                P("", "cell"),
                P(f"<b>{label}</b>", "cell_c_b"),
                P("", "cell"), P("", "cell"), P("", "cell"),
            ]
            row_styles.append(("BACKGROUND", (0, len(rows)), (-1, len(rows)), C_LUNCH))
            row_styles.append(("SPAN", (5, len(rows)), (8, len(rows))))
        else:
            bg    = C_WHITE if shot_idx % 2 == 0 else C_GREY_L
            t     = shot.get("time","")
            end_t = shot.get("end_time","")
            dur   = shot.get("duration_mins","")
            row   = [
                P(s_num,                              "cell_c_b"),
                P(t,                                  "cell_c"),
                P(f"{dur}'" if dur else "",           "cell_c"),
                P(end_t,                              "cell_c"),
                P(shot.get("int_ext",""),             "cell_c"),
                P(shot.get("frame_type",""),          "cell_sm"),
                P(shot.get("set",""),                 "cell_sm"),
                P(shot.get("action",""),              "cell_sm"),
                P(shot.get("cast",""),                "cell_sm"),
            ]
            row_styles.append(("BACKGROUND", (0, len(rows)), (-1, len(rows)), bg))
            shot_idx += 1

        rows.append(row)

    shots_tbl = bordered(rows, col_ws, row_styles, repeat_rows=1)
    story.append(shots_tbl)
    return story


# ══════════════════════════════════════════════════════════════════════════════
#  PAGE 4 — Full Crew List
# ══════════════════════════════════════════════════════════════════════════════

def _page4(crew_list, day):
    story = [PageBreak()]
    W = AVAIL_W
    crew_call = day.get("general_crew_call", "08:00")
    rts       = day.get("rts", "09:00")

    # Build name→calltime from ALL groups.
    # A group with empty "members" means "everyone else" → becomes the default.
    crew_groups  = day.get("crew_groups", [])
    name_to_call = {}
    default_call = crew_call
    for g in crew_groups:
        gt      = g.get("call_time", crew_call)
        members = g.get("members", [])
        if members:
            for nm in members:
                name_to_call[nm] = gt
        else:
            default_call = gt

    # Print group call info at top of page
    if crew_groups:
        for g in crew_groups:
            story.append(P(
                f"<b>{g.get('call_time','')} — {g.get('label','')}</b>   "
                f"<i>{g.get('location','')}</i>",
                "note_text"
            ))
        story.append(Spacer(1, 2*mm))

    story.append(Spacer(1, 4 * mm))

    # Main header row — now 5 cols: Role | Name | Email | Call | RTS
    CW = [W*0.20, W*0.27, W*0.24, W*0.145, W*0.145]
    hdr_data = [["", "", P("EMAIL", "cell_c_b"), P("CALL TIME", "cell_c_b"), P("RTS", "cell_c_b")]]
    hdr_tbl = Table(hdr_data, colWidths=CW)
    hdr_tbl.setStyle(TableStyle([
        ("BOX",          (2,0), (4,0), 0.5, C_BLACK),
        ("LINEAFTER",    (2,0), (3,0), 0.5, C_BLACK),
        ("LINEAFTER",    (3,0), (3,0), 0.5, C_BLACK),
        ("LEFTPADDING",  (0,0), (-1,-1), 4),
        ("TOPPADDING",   (0,0), (-1,-1), 3),
        ("BOTTOMPADDING",(0,0), (-1,-1), 3),
    ]))
    story.append(hdr_tbl)

    departments = {}
    for m in crew_list:
        dept = m.get("department","Other")
        departments.setdefault(dept, []).append(m)

    dept_order = [
        "Production", "Direction", "Camera", "Electricians", "GRIPs",
        "Sound", "Art", "Costume/HMU"
    ]
    for dept in dept_order + [d for d in departments if d not in dept_order]:
        members = departments.get(dept)
        if not members:
            continue

        dept_hdr = [[P(f"<b>{dept.upper()}</b>", "cell_b"), "", "", "", ""]]
        dept_hdr_tbl = Table(dept_hdr, colWidths=CW)
        dept_hdr_tbl.setStyle(TableStyle([
            ("SPAN",          (0,0), (-1,0)),
            ("BACKGROUND",    (0,0), (-1,0), C_GREY_H),
            ("BOX",           (0,0), (-1,0), 0.5, C_BLACK),
            ("LEFTPADDING",   (0,0), (-1,-1), 5),
            ("TOPPADDING",    (0,0), (-1,-1), 2),
            ("BOTTOMPADDING", (0,0), (-1,-1), 2),
        ]))
        story.append(dept_hdr_tbl)

        rows = []
        for m in members:
            name   = m.get("name","")
            role   = m.get("role","")
            email  = m.get("email","")
            offset = m.get("call_offset_mins", 0)
            base_call = name_to_call.get(name, default_call)
            try:
                h, mn = map(int, base_call.split(":"))
                total = h * 60 + mn + offset
                call_t = f"{total//60:02d}:{total%60:02d}"
                h2, mn2 = map(int, rts.split(":"))
                total2 = h2 * 60 + mn2 + offset
                rts_t = f"{total2//60:02d}:{total2%60:02d}"
            except Exception:
                call_t = base_call
                rts_t  = rts
            rows.append([
                P(role,   "cell_sm"),
                P(name,   "cell_sm_b"),
                P(email,  "tiny"),
                P(call_t, "cell_c"),
                P(rts_t,  "cell_c"),
            ])

        dept_tbl = Table(rows, colWidths=CW)
        dept_tbl.setStyle(TableStyle([
            ("BOX",           (0,0), (-1,-1), 0.5, C_BLACK),
            ("LINEAFTER",     (0,0), (0,-1),  0.5, C_BLACK),
            ("LINEAFTER",     (1,0), (1,-1),  0.5, C_BLACK),
            ("LINEAFTER",     (2,0), (2,-1),  0.5, C_BLACK),
            ("LINEAFTER",     (3,0), (3,-1),  0.5, C_BLACK),
            ("LINEBEFORE",    (0,0), (0,-1),  0.5, C_BLACK),
            ("LINEBELOW",     (0,0), (-1,-2), 0.3, colors.HexColor("#BBBBBB")),
            ("VALIGN",        (0,0), (-1,-1), "MIDDLE"),
            ("LEFTPADDING",   (0,0), (-1,-1), 5),
            ("RIGHTPADDING",  (0,0), (-1,-1), 5),
            ("TOPPADDING",    (0,0), (-1,-1), 2),
            ("BOTTOMPADDING", (0,0), (-1,-1), 2),
            ("ALIGN",         (3,0), (4,-1),  "CENTER"),
        ]))
        story.append(dept_tbl)

    return story


# ══════════════════════════════════════════════════════════════════════════════
#  PAGE 5 — EICAR Staff + Location + Emergency Contacts
# ══════════════════════════════════════════════════════════════════════════════

def _page5(prod):
    story = [PageBreak()]
    W = AVAIL_W

    # EICAR Staff
    eicar_staff = prod.get("eicar_staff", [])
    staff_hdr = [[P("EICAR STAFF", "cell_c_b"), "", "", ""]]
    staff_rows = [staff_hdr[0]] + [
        [P(m.get("role",""), "cell"),
         P(m.get("name",""), "cell_b"),
         P(m.get("email",""), "cell_sm"),
         P("", "cell")]
        for m in eicar_staff
    ]
    staff_styles = [
        ("SPAN",       (0,0), (-1,0)),
        ("BACKGROUND", (0,0), (-1,0), C_GREY_H),
        ("ALIGN",      (0,0), (-1,0), "CENTER"),
    ]
    story.append(bordered(staff_rows, [W*0.22, W*0.22, W*0.36, W*0.20], staff_styles))
    story.append(Spacer(1, 4 * mm))

    # Map & Directions
    story.append(P("<b>MAP &amp; DIRECTIONS TO THE LOCATION</b>", "sect_hdr"))
    story.append(Spacer(1, 1 * mm))
    loc_addr = prod.get("location_address", "")
    story.append(P(f"Complete address: {loc_addr}", "note_text"))
    story.append(Spacer(1, 2 * mm))
    story.append(P("<b>NEAREST RER/METRO/TRAM/BUS</b>", "note_bold"))
    story.append(Spacer(1, 3 * mm))

    # Hospital
    hospital = prod.get("hospital", "")
    story.append(P(f"<b>Nearest Hospital:</b> {hospital}", "note_text"))
    story.append(Spacer(1, 3 * mm))

    # Emergency
    ec = prod.get("emergency_contacts", {})
    story.append(P("<b>Emergency contact:</b>", "note_bold"))
    story.append(Spacer(1, 1 * mm))
    for key, val in ec.items():
        label = key.replace("_", " ").title()
        story.append(P(f"  •  {label}: {val}", "note_text"))

    return story


# ══════════════════════════════════════════════════════════════════════════════
#  MAIN RENDER FUNCTION
# ══════════════════════════════════════════════════════════════════════════════

def render_eicar_day(day: dict, project: dict, schedule: dict, output_path: Path):
    """Render a single day's EICAR call sheet (5 pages) to output_path."""
    prod       = project["production"]
    cast_index = project["cast_index"]
    loc_index  = project["location_index"]
    crew_list  = project["crew"]
    total_days = len(schedule.get("shooting_days", []))

    frame = Frame(ML, MB, AVAIL_W, PAGE_H - MT - MB, id="main",
                  leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
    template = PageTemplate(id="main", frames=[frame])
    doc = BaseDocTemplate(str(output_path), pagesize=A4,
                          leftMargin=ML, rightMargin=MR,
                          topMargin=MT, bottomMargin=MB)
    doc.addPageTemplates([template])

    story = []
    story += _page1(day, prod, cast_index, loc_index, total_days)
    story += _page2(day, prod)
    story += _page3(day)
    story += _page4(crew_list, day)
    story += _page5(prod)

    doc.build(story)


def render_all_eicar(schedule: dict, project: dict, project_dir: Path) -> list:
    """Render EICAR call sheet PDFs for every shooting day."""
    output_dir = project_dir / "output"
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for day in schedule.get("shooting_days", []):
        day_num  = day["day_num"]
        date_str = day.get("date", f"day{day_num:02d}")
        fname    = f"CALLSHEET_Day{day_num:02d}_{date_str}.pdf"
        out_path = output_dir / fname
        render_eicar_day(day, project, schedule, out_path)
        paths.append(out_path)
    return paths
