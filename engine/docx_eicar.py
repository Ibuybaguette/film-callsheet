"""
EICAR Call Sheet — DOCX Generator
Produces an editable Word document (.docx) matching the PDF call sheet layout.
Tables can be edited in Word: add/remove rows, change times, add crew members.
"""
from pathlib import Path
from datetime import datetime
from docx import Document
from docx.shared import Pt, Cm, RGBColor, Twips
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_ALIGN_VERTICAL
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
import copy

# ── Colours ──────────────────────────────────────────────────────────────────
BG_HEADER  = "D9D9D9"   # grey header rows
BG_ALT     = "F2F2F2"   # alternating light rows
BG_LUNCH   = "BFBFBF"   # lunch/break rows
BG_WHITE   = "FFFFFF"
BG_BANNER  = "1A1A2E"   # dark navy for day banner (text = white)
BG_DEPT    = "E8E8E8"   # dept sub-header inside crew section

FONT_BODY  = "Calibri"
PAGE_W_CM  = 18.0       # A4 minus 15mm × 2 margins


# ══════════════════════════════════════════════════════════════════════════════
#  LOW-LEVEL HELPERS
# ══════════════════════════════════════════════════════════════════════════════

def _set_cell_bg(cell, hex_color: str):
    tc   = cell._tc
    tcPr = tc.get_or_add_tcPr()
    shd  = OxmlElement("w:shd")
    shd.set(qn("w:val"),   "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"),  hex_color)
    tcPr.append(shd)


def _set_cell_border(cell, **edges):
    """edges: top/bottom/left/right/insideH/insideV = (size_pt, color_hex)"""
    tc   = cell._tc
    tcPr = tc.get_or_add_tcPr()
    tcBorders = OxmlElement("w:tcBorders")
    for edge, (sz, color) in edges.items():
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"),   "single")
        el.set(qn("w:sz"),    str(int(sz * 8)))   # eighths of a point
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), color)
        tcBorders.append(el)
    tcPr.append(tcBorders)


def _cell_para(cell, text: str, bold=False, italic=False,
               size=8, color="000000", align="left", wrap=True):
    """Write text into a cell paragraph with styling."""
    para = cell.paragraphs[0]
    para.alignment = {
        "left":   WD_ALIGN_PARAGRAPH.LEFT,
        "center": WD_ALIGN_PARAGRAPH.CENTER,
        "right":  WD_ALIGN_PARAGRAPH.RIGHT,
    }.get(align, WD_ALIGN_PARAGRAPH.LEFT)
    run = para.add_run(str(text) if text is not None else "")
    run.font.name  = FONT_BODY
    run.font.size  = Pt(size)
    run.font.bold  = bold
    run.font.italic = italic
    run.font.color.rgb = RGBColor.from_string(color)
    _set_cell_padding(cell, top=1, bottom=1, left=3, right=3)
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    return para


def _cell_para_white(cell, text, bold=False, size=8, align="left"):
    return _cell_para(cell, text, bold=bold, size=size, color="FFFFFF", align=align)


def _set_cell_padding(cell, top=2, bottom=2, left=4, right=4):
    tc   = cell._tc
    tcPr = tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:w"),    str(int(val * 20)))   # twentieths of a point
        el.set(qn("w:type"), "dxa")
        tcMar.append(el)
    tcPr.append(tcMar)


def _border_all(cell, sz=0.5, color="000000"):
    _set_cell_border(cell,
        top=(sz, color), bottom=(sz, color),
        left=(sz, color), right=(sz, color))


def _add_hyperlink(paragraph, url: str, text: str):
    """Add a clickable hyperlink to a paragraph."""
    part = paragraph.part
    r_id = part.relate_to(url, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink", is_external=True)
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), r_id)
    new_run = OxmlElement("w:r")
    rPr = OxmlElement("w:rPr")
    rStyle = OxmlElement("w:rStyle")
    rStyle.set(qn("w:val"), "Hyperlink")
    rPr.append(rStyle)
    color_el = OxmlElement("w:color")
    color_el.set(qn("w:val"), "0563C1")
    rPr.append(color_el)
    u = OxmlElement("w:u")
    u.set(qn("w:val"), "single")
    rPr.append(u)
    new_run.append(rPr)
    t = OxmlElement("w:t")
    t.text = text
    new_run.append(t)
    hyperlink.append(new_run)
    paragraph._p.append(hyperlink)


def _set_col_widths(table, widths_cm):
    for i, row in enumerate(table.rows):
        for j, cell in enumerate(row.cells):
            if j < len(widths_cm):
                cell.width = Cm(widths_cm[j])


def _add_para(doc, text="", bold=False, italic=False, size=9,
              align="left", space_before=0, space_after=2):
    p = doc.add_paragraph()
    p.alignment = {
        "left": WD_ALIGN_PARAGRAPH.LEFT,
        "center": WD_ALIGN_PARAGRAPH.CENTER,
        "right": WD_ALIGN_PARAGRAPH.RIGHT,
    }.get(align, WD_ALIGN_PARAGRAPH.LEFT)
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after  = Pt(space_after)
    if text:
        run = p.add_run(text)
        run.font.name   = FONT_BODY
        run.font.size   = Pt(size)
        run.font.bold   = bold
        run.font.italic = italic
    return p


def _row_bg(table, row_idx, hex_color):
    for cell in table.rows[row_idx].cells:
        _set_cell_bg(cell, hex_color)


def _all_borders(table, sz=0.5, color="000000"):
    for row in table.rows:
        for cell in row.cells:
            _border_all(cell, sz, color)


# ══════════════════════════════════════════════════════════════════════════════
#  PAGE 1 — Main Call Sheet
# ══════════════════════════════════════════════════════════════════════════════

def _page1(doc, day, prod, cast_index, loc_index, total_days):
    # ── EICAR header + film title ────────────────────────────────────────────
    tbl = doc.add_table(rows=1, cols=2)
    tbl.style = "Table Grid"
    _set_col_widths(tbl, [PAGE_W_CM * 0.35, PAGE_W_CM * 0.65])
    left = tbl.rows[0].cells[0]
    right = tbl.rows[0].cells[1]
    for cell in (left, right):
        _set_cell_bg(cell, BG_WHITE)
        _set_cell_border(cell, top=(0,"FFFFFF"), bottom=(0,"FFFFFF"),
                         left=(0,"FFFFFF"), right=(0,"FFFFFF"))

    lp = left.paragraphs[0]
    r = lp.add_run("EICAR.")
    r.font.name = FONT_BODY; r.font.size = Pt(14); r.font.bold = True
    left.add_paragraph("THE INTERNATIONAL FILM & TELEVISION SCHOOL").runs[0].font.size = Pt(7)

    rp = right.paragraphs[0]
    rp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r2 = rp.add_run(prod.get("title", "").upper())
    r2.font.name = FONT_BODY; r2.font.size = Pt(18); r2.font.bold = True; r2.font.color.rgb = RGBColor(0,0,0)
    rp2 = right.add_paragraph()
    rp2.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r3 = rp2.add_run(f"Directed by {prod.get('director','')}")
    r3.font.name = FONT_BODY; r3.font.size = Pt(10)

    doc.add_paragraph()

    # ── PM/AD info + Crew call info ──────────────────────────────────────────
    pm   = prod.get("production_manager","???")
    ad   = prod.get("first_ad","?")
    rts  = day.get("rts","TBA")
    wrap = day.get("estimated_wrap","TBA")
    lunch = day.get("lunch_break","TBA")
    crew_call = day.get("general_crew_call","TBA")
    crew_groups = day.get("crew_groups",[])

    info_tbl = doc.add_table(rows=3, cols=3)
    info_tbl.style = "Table Grid"
    ws = [PAGE_W_CM * 0.32, PAGE_W_CM * 0.18, PAGE_W_CM * 0.50]
    _set_col_widths(info_tbl, ws)
    _all_borders(info_tbl)

    _cell_para(info_tbl.cell(0,0), f"Production Manager: {pm}", bold=True, size=8)
    _cell_para(info_tbl.cell(0,1), "Telephone #: ???", size=7)
    _cell_para(info_tbl.cell(1,0), "", size=8)
    _cell_para(info_tbl.cell(1,1), "", size=8)
    _cell_para(info_tbl.cell(2,0), f"1st Assistant Director: {ad}", bold=True, size=8)
    _cell_para(info_tbl.cell(2,1), "Telephone #: ???", size=7)

    # Right column — crew call info (spans all 3 rows)
    right_cell = info_tbl.cell(0,2)
    info_tbl.cell(0,2).merge(info_tbl.cell(2,2))
    right_cell.vertical_alignment = WD_ALIGN_VERTICAL.TOP
    _set_cell_padding(right_cell, top=4, bottom=4, left=5, right=5)

    rcp = right_cell.paragraphs[0]
    if crew_groups:
        r_run = rcp.add_run("CREW CALL TIME : See groups below\n")
        r_run.font.bold = True; r_run.font.size = Pt(8)
        for g in crew_groups:
            gp = right_cell.add_paragraph()
            grun = gp.add_run(f"{g.get('call_time','')} — {g.get('label','')}  ")
            grun.font.bold = True; grun.font.size = Pt(7.5)
            loc_run = gp.add_run(g.get("location",""))
            loc_run.font.italic = True; loc_run.font.size = Pt(7)
            maps = g.get("maps_link","")
            if maps:
                gp.add_run("  ")
                _add_hyperlink(gp, maps, "[map]")
        transport = day.get("transport",{})
        if transport:
            tp = right_cell.add_paragraph()
            tr = tp.add_run(
                f"TRANSPORT: {transport.get('trips',2)} trips, {transport.get('duration_mins',9)} min. "
                f"Trip 1: {transport.get('trip1_depart','')}→{transport.get('trip1_arrive','')}  "
                f"Trip 2: {transport.get('trip2_depart','')}→{transport.get('trip2_arrive','')}"
            )
            tr.font.size = Pt(7)
        rts_p = right_cell.add_paragraph()
        rts_p.add_run(f"RTS: {rts}   LUNCH: {lunch}   WRAP EST.: {wrap}").font.size = Pt(7.5)
    else:
        r_run = rcp.add_run(f"CREW CALL TIME : {crew_call}")
        r_run.font.bold = True; r_run.font.size = Pt(8)
        lines = [
            f"SHOOTING HOURS: {crew_call} to {wrap} (10h)",
            f"READY TO SHOOT (RTS): {rts}",
            f"LUNCH BREAK: {lunch}",
        ]
        for line in lines:
            lp2 = right_cell.add_paragraph()
            lp2.add_run(line).font.size = Pt(8)

    doc.add_paragraph()

    # ── Shoot day banner ─────────────────────────────────────────────────────
    day_num   = day.get("day_num",1)
    weekday   = day.get("weekday","")
    date_str  = day.get("date","")
    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d")
        date_display = dt.strftime("%d/%m/%Y").lstrip("0")
    except Exception:
        date_display = date_str

    banner_tbl = doc.add_table(rows=1, cols=1)
    banner_tbl.style = "Table Grid"
    _set_col_widths(banner_tbl, [PAGE_W_CM])
    banner_cell = banner_tbl.cell(0,0)
    _set_cell_bg(banner_cell, BG_BANNER)
    _set_cell_padding(banner_cell, top=6, bottom=6, left=5, right=5)
    bp = banner_cell.paragraphs[0]
    bp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    br = bp.add_run(f"Shoot Day {day_num} (of {total_days})  —  {weekday}, {date_display}")
    br.font.name = FONT_BODY; br.font.size = Pt(16); br.font.bold = True
    br.font.color.rgb = RGBColor(255,255,255)
    _border_all(banner_cell, sz=1.5)

    doc.add_paragraph()

    # ── Sunrise / Sunset + Weather ───────────────────────────────────────────
    sun_tbl = doc.add_table(rows=1, cols=2)
    sun_tbl.style = "Table Grid"
    _set_col_widths(sun_tbl, [PAGE_W_CM*0.5, PAGE_W_CM*0.5])
    _all_borders(sun_tbl)
    sc_left  = sun_tbl.cell(0,0)
    sc_right = sun_tbl.cell(0,1)
    _cell_para(sc_left, f"SUNRISE  :  {day.get('sunrise','')} AM", bold=True, size=8)
    sc_left.add_paragraph().add_run(f"SUNSET    :  {day.get('sunset','')} PM").font.size = Pt(8)
    wp = sc_right.paragraphs[0]
    wp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    wp.add_run(f"WEATHER FORECAST:\n{day.get('weather','')}").font.size = Pt(8)

    doc.add_paragraph()

    # ── Location ─────────────────────────────────────────────────────────────
    loc_name = day.get("location_primary","")
    loc      = loc_index.get(loc_name, {})
    loc_addr = loc.get("address","TBA")
    loc_maps = loc.get("maps_link","")
    loc_park = loc.get("parking","TBA")
    loc_note = day.get("location_note","")

    loc_tbl = doc.add_table(rows=2, cols=2)
    loc_tbl.style = "Table Grid"
    _set_col_widths(loc_tbl, [PAGE_W_CM*0.55, PAGE_W_CM*0.45])
    _all_borders(loc_tbl)
    _cell_para(loc_tbl.cell(0,0), "LOCATION ADDRESS :", bold=True, size=8)
    addr_cell = loc_tbl.cell(1,0)
    _cell_para(addr_cell, loc_addr, size=8)
    if loc_maps:
        addr_para = addr_cell.add_paragraph()
        _add_hyperlink(addr_para, loc_maps, "Google Maps")
    if loc_note:
        addr_cell.add_paragraph().add_run(loc_note).font.size = Pt(7)
    _cell_para(loc_tbl.cell(0,1), "", size=8)
    _cell_para(loc_tbl.cell(1,1), f"Parking: {loc_park}", size=7)

    doc.add_paragraph()

    # ── Scene Summary Table ──────────────────────────────────────────────────
    scenes_summary = day.get("scenes_summary",[])
    sc_hdrs = ["Seq","D/N","INT/EXT","SET","ACTION","ROLE"]
    sc_ws   = [PAGE_W_CM*w for w in [0.07,0.07,0.09,0.17,0.45,0.15]]
    sc_tbl  = doc.add_table(rows=1+len(scenes_summary), cols=6)
    sc_tbl.style = "Table Grid"
    _set_col_widths(sc_tbl, sc_ws)
    _all_borders(sc_tbl)
    for j,h in enumerate(sc_hdrs):
        _cell_para(sc_tbl.cell(0,j), h, bold=True, size=8, align="center")
        _set_cell_bg(sc_tbl.cell(0,j), BG_HEADER)
    for i,sc in enumerate(scenes_summary):
        bg = BG_WHITE if i%2==0 else BG_ALT
        row_cells = sc_tbl.rows[i+1].cells
        vals = [sc.get("seq",""), sc.get("dn",""), sc.get("int_ext",""),
                sc.get("set",""), sc.get("action",""), sc.get("roles","")]
        for j,v in enumerate(vals):
            _cell_para(row_cells[j], v, size=7.5,
                       align="center" if j<3 else "left")
            _set_cell_bg(row_cells[j], bg)

    doc.add_paragraph()

    # ── Cast Call Times Table ────────────────────────────────────────────────
    cast_calls   = day.get("cast_calls",[])
    has_meetup   = any(cc.get("meeting_point") for cc in cast_calls)
    if has_meetup:
        c_hdrs = ["CAST","N°","ROLE","SEQ","MEET AT","HMC","RTS","CONTACT"]
        c_ws   = [PAGE_W_CM*w for w in [0.17,0.05,0.13,0.10,0.18,0.10,0.10,0.17]]
    else:
        c_hdrs = ["CAST","N°","ROLE","SEQ","HMC","RTS","CONTACT"]
        c_ws   = [PAGE_W_CM*w for w in [0.22,0.07,0.15,0.13,0.12,0.12,0.19]]

    c_tbl = doc.add_table(rows=1+len(cast_calls), cols=len(c_hdrs))
    c_tbl.style = "Table Grid"
    _set_col_widths(c_tbl, c_ws)
    _all_borders(c_tbl)
    for j,h in enumerate(c_hdrs):
        _cell_para(c_tbl.cell(0,j), h, bold=True, size=8, align="center")
        _set_cell_bg(c_tbl.cell(0,j), BG_HEADER)
    for i,cc in enumerate(cast_calls):
        actor = cast_index.get(cc["cast_id"],{})
        bg = BG_WHITE if i%2==0 else BG_ALT
        if has_meetup:
            vals = [actor.get("name",""), str(actor.get("num","")),
                    actor.get("character",""), cc.get("scenes",""),
                    cc.get("meeting_point",""), cc.get("makeup_call",""),
                    cc.get("on_set",""), actor.get("phone","")]
        else:
            vals = [actor.get("name",""), str(actor.get("num","")),
                    actor.get("character",""), cc.get("scenes",""),
                    cc.get("makeup_call",""), cc.get("on_set",""),
                    actor.get("phone","")]
        for j,v in enumerate(vals):
            _cell_para(c_tbl.rows[i+1].cells[j], v, size=7.5,
                       bold=(j==0),
                       align="center" if j in (1,4,5) else "left")
            _set_cell_bg(c_tbl.rows[i+1].cells[j], bg)


# ══════════════════════════════════════════════════════════════════════════════
#  PAGE 2 — Department Notes
# ══════════════════════════════════════════════════════════════════════════════

def _page2(doc, day, prod):
    doc.add_page_break()
    _add_para(doc, "DEPARTMENT NOTES:", bold=True, size=11, space_after=4)

    dept_notes = day.get("dept_notes",{})
    rts = day.get("rts","09:00")

    for dept_name, note_val in dept_notes.items():
        if isinstance(note_val, dict):
            crew_list  = note_val.get("crew",[])
            extra_note = note_val.get("notes","")
        else:
            crew_list  = []
            extra_note = str(note_val)

        times = sorted({m.get("time","") for m in crew_list if m.get("time","")})
        call_display = " / ".join(times) if times else "08:00"

        n_rows = 1 + len(crew_list) + (1 if extra_note else 0)
        tbl = doc.add_table(rows=n_rows, cols=3)
        tbl.style = "Table Grid"
        ws = [PAGE_W_CM*0.56, PAGE_W_CM*0.22, PAGE_W_CM*0.22]
        _set_col_widths(tbl, ws)
        _all_borders(tbl)

        # Header row
        _cell_para(tbl.cell(0,0), dept_name, bold=True, size=8)
        _cell_para(tbl.cell(0,1), f"CALL : {call_display}", bold=True, size=8, align="center")
        _cell_para(tbl.cell(0,2), f"RTS: {rts}", bold=True, size=8, align="center")
        for j in range(3):
            _set_cell_bg(tbl.cell(0,j), BG_HEADER)

        # Crew rows
        for i, m in enumerate(crew_list):
            r = i + 1
            bg = BG_WHITE if i%2==0 else BG_ALT
            name_text = f"{m.get('name','')}  —  {m.get('role','')}"
            _cell_para(tbl.cell(r,0), name_text, size=7.5)
            _cell_para(tbl.cell(r,1), m.get("time",""), bold=True, size=7.5, align="center")
            _cell_para(tbl.cell(r,2), m.get("location",""), size=7)
            for j in range(3):
                _set_cell_bg(tbl.cell(r,j), bg)

        # Extra notes row (spans all columns)
        if extra_note:
            note_row = len(crew_list) + 1
            note_cell = tbl.cell(note_row, 0)
            note_cell.merge(tbl.cell(note_row, 2))
            _cell_para(note_cell, extra_note, size=7.5, italic=True)
            _set_cell_bg(note_cell, "FAFAFA")

        doc.add_paragraph()

    # General notes
    _add_para(doc, "PLEASE NOTE:", bold=True, size=9, align="center", space_before=4)
    for note in prod.get("general_notes",[]):
        _add_para(doc, note, size=7.5, space_after=1)


# ══════════════════════════════════════════════════════════════════════════════
#  PAGE 3 — Order of Shooting
# ══════════════════════════════════════════════════════════════════════════════

def _page3(doc, day):
    doc.add_page_break()
    _add_para(doc, "ORDER OF SHOOTING (shots)", bold=True, size=11, space_after=4)

    shots  = day.get("shots",[])
    hdrs   = ["Shot n°","Start","Dur.","End","I/E","FRAME","SET","DETAILED ACTION OF THE SHOT","Cast"]
    col_ws = [PAGE_W_CM*w for w in [0.08,0.06,0.05,0.06,0.06,0.14,0.11,0.30,0.14]]

    tbl = doc.add_table(rows=1+len(shots), cols=9)
    tbl.style = "Table Grid"
    _set_col_widths(tbl, col_ws)
    _all_borders(tbl)

    for j,h in enumerate(hdrs):
        _cell_para(tbl.cell(0,j), h, bold=True, size=7.5, align="center")
        _set_cell_bg(tbl.cell(0,j), BG_HEADER)

    shot_idx = 0
    for i, shot in enumerate(shots):
        r = i + 1
        is_break = shot.get("frame_type","") in ("LUNCH BREAK","SET-UP","BUFFER")
        dur = shot.get("duration_mins","")
        if is_break:
            bg = BG_LUNCH
            label = shot.get("frame_type","")
            vals = [shot.get("time",""), shot.get("time",""),
                    f"{dur}'" if dur else "", shot.get("end_time",""),
                    "", label, "", "", ""]
            for j in range(9):
                cell = tbl.cell(r,j)
                _cell_para(cell, vals[j], bold=(j==5), size=7.5, align="center")
                _set_cell_bg(cell, bg)
            # Merge label columns
            tbl.cell(r,5).merge(tbl.cell(r,8))
        else:
            bg = BG_WHITE if shot_idx%2==0 else BG_ALT
            vals = [
                shot.get("shot_num",""),
                shot.get("time",""),
                f"{dur}'" if dur else "",
                shot.get("end_time",""),
                shot.get("int_ext",""),
                shot.get("frame_type",""),
                shot.get("set",""),
                shot.get("action",""),
                shot.get("cast",""),
            ]
            for j,v in enumerate(vals):
                cell = tbl.cell(r,j)
                _cell_para(cell, v, bold=(j==0), size=7,
                           align="center" if j in (0,1,2,3,4) else "left")
                _set_cell_bg(cell, bg)
            shot_idx += 1


# ══════════════════════════════════════════════════════════════════════════════
#  PAGE 4 — Full Crew List
# ══════════════════════════════════════════════════════════════════════════════

def _page4(doc, crew_list, day):
    doc.add_page_break()

    crew_groups = day.get("crew_groups",[])
    crew_call   = day.get("general_crew_call","08:00")
    rts         = day.get("rts","09:00")

    # Build name→calltime map
    name_to_call = {}
    default_call = crew_call
    for g in crew_groups:
        gt      = g.get("call_time", crew_call)
        members = g.get("members",[])
        if members:
            for nm in members:
                name_to_call[nm] = gt
        else:
            default_call = gt

    # Print group summary
    if crew_groups:
        for g in crew_groups:
            p = _add_para(doc, size=8, space_after=1)
            run = p.add_run(f"{g.get('call_time','')} — {g.get('label','')}   ")
            run.font.bold = True
            loc_run = p.add_run(g.get("location",""))
            loc_run.font.italic = True
        doc.add_paragraph()

    # Column header — 5 cols: Role | Name | Email | Call | RTS
    ws = [PAGE_W_CM*0.20, PAGE_W_CM*0.27, PAGE_W_CM*0.24, PAGE_W_CM*0.145, PAGE_W_CM*0.145]
    hdr_tbl = doc.add_table(rows=1, cols=5)
    hdr_tbl.style = "Table Grid"
    _set_col_widths(hdr_tbl, ws)
    _cell_para(hdr_tbl.cell(0,0), "", size=8)
    _cell_para(hdr_tbl.cell(0,1), "", size=8)
    _cell_para(hdr_tbl.cell(0,2), "EMAIL",     bold=True, size=8, align="center")
    _cell_para(hdr_tbl.cell(0,3), "CALL TIME", bold=True, size=8, align="center")
    _cell_para(hdr_tbl.cell(0,4), "RTS",       bold=True, size=8, align="center")
    for j in (2,3,4):
        _border_all(hdr_tbl.cell(0,j))

    # Group crew by department
    departments = {}
    for m in crew_list:
        dept = m.get("department","Other")
        departments.setdefault(dept, []).append(m)

    dept_order = ["Production","Direction","Camera","Electricians","GRIPs",
                  "Sound","Art","Costume/HMU"]
    for dept in dept_order + [d for d in departments if d not in dept_order]:
        members = departments.get(dept)
        if not members:
            continue

        # Dept header row (spans all 5 cols)
        dh_tbl = doc.add_table(rows=1, cols=5)
        dh_tbl.style = "Table Grid"
        _set_col_widths(dh_tbl, ws)
        dh_cell = dh_tbl.cell(0,0)
        dh_cell.merge(dh_tbl.cell(0,4))
        _cell_para(dh_cell, dept.upper(), bold=True, size=8)
        _set_cell_bg(dh_cell, BG_HEADER)
        _border_all(dh_cell)

        # Crew member rows
        crew_tbl = doc.add_table(rows=len(members), cols=5)
        crew_tbl.style = "Table Grid"
        _set_col_widths(crew_tbl, ws)
        _all_borders(crew_tbl)

        for i, m in enumerate(members):
            name   = m.get("name","")
            role   = m.get("role","")
            email  = m.get("email","")
            offset = m.get("call_offset_mins",0)
            base   = name_to_call.get(name, default_call)
            try:
                h, mn = map(int, base.split(":"))
                total = h*60 + mn + offset
                call_t = f"{total//60:02d}:{total%60:02d}"
                h2,mn2 = map(int, rts.split(":"))
                total2 = h2*60 + mn2 + offset
                rts_t  = f"{total2//60:02d}:{total2%60:02d}"
            except Exception:
                call_t = base
                rts_t  = rts

            row = crew_tbl.rows[i]
            _cell_para(row.cells[0], role,   size=7)
            _cell_para(row.cells[1], name,   bold=True, size=7)
            _cell_para(row.cells[2], email,  size=6)
            _cell_para(row.cells[3], call_t, size=7.5, align="center")
            _cell_para(row.cells[4], rts_t,  size=7.5, align="center")
            bg = BG_WHITE if i%2==0 else BG_ALT
            for cell in row.cells:
                _set_cell_bg(cell, bg)


# ══════════════════════════════════════════════════════════════════════════════
#  PAGE 5 — EICAR Staff + Location + Emergency
# ══════════════════════════════════════════════════════════════════════════════

def _page5(doc, prod):
    doc.add_page_break()

    eicar_staff = prod.get("eicar_staff",[])
    ws = [PAGE_W_CM*0.22, PAGE_W_CM*0.22, PAGE_W_CM*0.36, PAGE_W_CM*0.20]
    staff_tbl = doc.add_table(rows=1+len(eicar_staff), cols=4)
    staff_tbl.style = "Table Grid"
    _set_col_widths(staff_tbl, ws)
    _all_borders(staff_tbl)

    # Header spanning all cols
    hc = staff_tbl.cell(0,0)
    hc.merge(staff_tbl.cell(0,3))
    _cell_para(hc, "EICAR STAFF", bold=True, size=9, align="center")
    _set_cell_bg(hc, BG_HEADER)

    for i, m in enumerate(eicar_staff):
        row = staff_tbl.rows[i+1]
        _cell_para(row.cells[0], m.get("role",""), size=7.5)
        _cell_para(row.cells[1], m.get("name",""), bold=True, size=7.5)
        ep = row.cells[2].paragraphs[0]
        email = m.get("email","")
        if email:
            _add_hyperlink(ep, f"mailto:{email}", email)
        _cell_para(row.cells[3], "", size=7.5)

    doc.add_paragraph()
    _add_para(doc, "MAP & DIRECTIONS TO THE LOCATION", bold=True, size=10)
    _add_para(doc, f"Complete address: {prod.get('location_address','')}", size=8)
    doc.add_paragraph()
    _add_para(doc, "NEAREST RER/METRO/TRAM/BUS", bold=True, size=8)
    doc.add_paragraph()
    _add_para(doc, f"Nearest Hospital: {prod.get('hospital','')}", size=8)
    doc.add_paragraph()
    _add_para(doc, "Emergency contact:", bold=True, size=8)
    for key, val in prod.get("emergency_contacts",{}).items():
        label = key.replace("_"," ").title()
        _add_para(doc, f"  •  {label}: {val}", size=8, space_after=1)


# ══════════════════════════════════════════════════════════════════════════════
#  MAIN RENDER FUNCTIONS
# ══════════════════════════════════════════════════════════════════════════════

def render_eicar_day_docx(day: dict, project: dict, schedule: dict, output_path: Path):
    """Render a single day's editable DOCX call sheet."""
    prod        = project["production"]
    cast_index  = project["cast_index"]
    loc_index   = project["location_index"]
    crew_list   = project["crew"]
    total_days  = len(schedule.get("shooting_days",[]))

    doc = Document()

    # A4 page setup
    section = doc.sections[0]
    section.page_height = Cm(29.7)
    section.page_width  = Cm(21.0)
    section.left_margin   = Cm(1.5)
    section.right_margin  = Cm(1.5)
    section.top_margin    = Cm(1.2)
    section.bottom_margin = Cm(1.2)

    # Default paragraph spacing
    doc.styles["Normal"].paragraph_format.space_after  = Pt(2)
    doc.styles["Normal"].paragraph_format.space_before = Pt(0)
    doc.styles["Normal"].font.name = FONT_BODY
    doc.styles["Normal"].font.size = Pt(8)

    _page1(doc, day, prod, cast_index, loc_index, total_days)
    _page2(doc, day, prod)
    _page3(doc, day)
    _page4(doc, crew_list, day)
    _page5(doc, prod)

    doc.save(str(output_path))


def render_all_eicar_docx(schedule: dict, project: dict, project_dir: Path) -> list:
    """Render DOCX call sheets for every shooting day."""
    output_dir = project_dir / "output"
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for day in schedule.get("shooting_days",[]):
        day_num  = day["day_num"]
        date_str = day.get("date", f"day{day_num:02d}")
        fname    = f"CALLSHEET_Day{day_num:02d}_{date_str}.docx"
        out_path = output_dir / fname
        render_eicar_day_docx(day, project, schedule, out_path)
        paths.append(out_path)
    return paths
