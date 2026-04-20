"""Helpers to build Excel (.xlsx) and PDF exports for library reports."""
from io import BytesIO


def cell_str(v):
    if v is None:
        return ""
    if hasattr(v, "strftime"):
        try:
            if getattr(v, "hour", None) is not None:
                return v.strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            pass
        try:
            return v.strftime("%Y-%m-%d")
        except Exception:
            return str(v)
    return str(v)


def xlsx_multi_sheet(sheet_specs):
    """sheet_specs: list of dicts with keys title, headers (list), rows (list of list)."""
    from openpyxl import Workbook

    wb = Workbook()
    for i, spec in enumerate(sheet_specs):
        title = (spec.get("title") or "Sheet")[:31]
        headers = spec["headers"]
        rows = spec["rows"]
        if i == 0:
            ws = wb.active
            ws.title = title
        else:
            ws = wb.create_sheet(title=title)
        ws.append(headers)
        for row in rows:
            ws.append([cell_str(x) for x in row])
    bio = BytesIO()
    wb.save(bio)
    bio.seek(0)
    return bio


def pdf_table(title, headers, rows, subtitle=None, landscape=True):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape as rl_landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buf = BytesIO()
    page = rl_landscape(A4) if landscape else A4
    doc = SimpleDocTemplate(
        buf,
        pagesize=page,
        rightMargin=36,
        leftMargin=36,
        topMargin=48,
        bottomMargin=36,
    )
    styles = getSampleStyleSheet()
    story = []
    story.append(Paragraph(title, styles["Title"]))
    if subtitle:
        story.append(Paragraph(subtitle, styles["Normal"]))
    story.append(Spacer(1, 0.2 * inch))

    data = [headers] + [[cell_str(c) for c in r] for r in rows]
    if len(data) == 1:
        data.append(["(no data)"])

    t = Table(data, repeatRows=1)
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#001f5b")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 7),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    story.append(t)
    doc.build(story)
    buf.seek(0)
    return buf


def pdf_key_values(title, pairs, subtitle=None):
    """pairs: list of (key, value) for a simple summary PDF."""
    headers = ["Metric", "Value"]
    rows = [[k, cell_str(v)] for k, v in pairs]
    return pdf_table(title, headers, rows, subtitle=subtitle, landscape=False)


def pdf_report_sections(main_title, sections, subtitle=None):
    """
    One PDF with multiple titled tables.
    sections: list of dicts with keys title (str), headers (list), rows (list of list).
    """
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape as rl_landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buf = BytesIO()
    page = rl_landscape(A4)
    doc = SimpleDocTemplate(
        buf,
        pagesize=page,
        rightMargin=36,
        leftMargin=36,
        topMargin=48,
        bottomMargin=36,
    )
    styles = getSampleStyleSheet()
    story = []
    story.append(Paragraph(str(main_title), styles["Title"]))
    if subtitle:
        story.append(Paragraph(str(subtitle), styles["Normal"]))
    story.append(Spacer(1, 0.15 * inch))

    table_style = TableStyle(
        [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#001f5b")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 7),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]
    )

    for sec in sections:
        st = sec.get("title") or "Section"
        headers = sec.get("headers") or []
        rows = sec.get("rows") or []
        story.append(Spacer(1, 0.12 * inch))
        story.append(Paragraph(str(st), styles["Heading2"]))
        data = [headers] + [[cell_str(c) for c in r] for r in rows]
        if len(data) == 1:
            data.append(["(no data)"])
        t = Table(data, repeatRows=1)
        t.setStyle(table_style)
        story.append(t)

    doc.build(story)
    buf.seek(0)
    return buf
