# Draws the engine health assessment PDF from the data it is given. It reads nothing from the database and runs no model.
# Pure function: data in, PDF bytes out. Built with ReportLab, a Python library for PDF layout.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# `io` provides the in-memory file the PDF is written into.
import io
# `datetime` reads the stored timestamps.
from datetime import datetime
# `escape` makes text safe inside ReportLab's paragraph markup.
from xml.sax.saxutils import escape

# ReportLab graphics: the line chart, and the drawing surface with its text element.
from reportlab.graphics.charts.lineplots import LinePlot
# Drawing is the canvas for a chart; String draws a text label onto it.
from reportlab.graphics.shapes import Drawing, String
# Colours, the A4 page size, paragraph styles, and the millimetre unit.
from reportlab.lib import colors
# A4 is the standard page size used for the report.
from reportlab.lib.pagesizes import A4
# ParagraphStyle defines a text style; getSampleStyleSheet gives the standard starting styles.
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
# mm converts millimetres into the PDF's internal points.
from reportlab.lib.units import mm
# Page elements: horizontal line, keep-together block, paragraph, document, empty space, table, and table style.
from reportlab.platypus import (HRFlowable, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle)

# The sentence used when no sensor stands out, and the sentence naming who wrote the explanation text.
from ..ai.explanation import NO_SIGNIFICANT_FACTOR, wording_source
# The fixed disclaimer sentence, shown once at the end of the report.
from ..domain.recommendations import DISCLAIMER
# Writes "1 cycle" or "42 cycles", and rounds whole numbers as the page does.
from ..wording import plural, whole

# The colour palette of the report, written as hexadecimal colour codes.
NAVY = colors.HexColor("#0b1f33")
# Slate grey for captions and secondary text.
SLATE = colors.HexColor("#475569")
# Light grey for lines and borders.
LIGHT = colors.HexColor("#e2e8f0")
# Blue for the trend line.
BLUE = colors.HexColor("#1d4ed8")
# Pale amber background for the "newer data not assessed" notice.
AMBER_BG = colors.HexColor("#fffbeb")
# The colour of the risk word, by risk level.
RISK_COLORS = {"Low": "#16a34a", "Medium": "#d97706", "High": "#ea580c", "Critical": "#dc2626"}


# Makes text safe for the PDF: replaces symbols the built-in font cannot draw, and escapes markup characters.
def _text(value) -> str:
    """Escape for ReportLab and keep to characters the built-in Helvetica font can draw."""
    # Turn any value into text; None becomes an empty text.
    s = str(value if value is not None else "")
    # Replace each symbol the Helvetica font cannot draw with a plain-text equivalent.
    for src, dst in (("σ", "sigma"), ("≈", "~"), ("→", "->"), ("≥", ">="), ("≤", "<="), ("…", "..."), ("−", "-")):
        # Replace each special symbol with its plain-text form.
        s = s.replace(src, dst)
    # encode/decode through Windows-1252 keeps only the characters that font supports; `<` and `&` are then escaped.
    return escape(s.encode("cp1252", "replace").decode("cp1252"))


# Converts an ISO timestamp into a readable date for the report, for example "02 Dec 2026 13:25 UTC".
def _stamp(value: str | None) -> str:
    # No timestamp: a dash.
    if not value:
        # No timestamp: show a dash.
        return "-"
    # strftime formats the date; %b is the short month name.
    return datetime.fromisoformat(value).strftime("%d %b %Y %H:%M UTC")


# The paragraph styles used throughout the report (font, size, colour and spacing).
def _styles() -> dict[str, ParagraphStyle]:
    # ReportLab's standard style sheet, used as the starting point for each style.
    base = getSampleStyleSheet()
    # Build the named styles.
    return {
        # The big report title.
        "title": ParagraphStyle("title", parent=base["Title"], fontName="Helvetica-Bold", fontSize=20,
                                textColor=NAVY, alignment=0, spaceAfter=0),
        # The smaller subtitle under the title.
        "sub": ParagraphStyle("sub", parent=base["Normal"], fontSize=9, textColor=SLATE),
        # "h" is the small capitalised heading used for each section.
        "h": ParagraphStyle("h", parent=base["Heading3"], fontName="Helvetica-Bold", fontSize=9, textColor=NAVY,
                            spaceBefore=12, spaceAfter=4),
        # The normal body text.
        "body": ParagraphStyle("body", parent=base["Normal"], fontSize=9, leading=13, textColor=colors.HexColor("#1e293b")),
        # The text inside tables.
        "cell": ParagraphStyle("cell", parent=base["Normal"], fontSize=8, leading=10.5),
        # Small grey print, used for the disclaimer and the notes.
        "small": ParagraphStyle("small", parent=base["Normal"], fontSize=7, leading=9.5, textColor=SLATE),
        # The small grey labels of the engine facts.
        "label": ParagraphStyle("label", parent=base["Normal"], fontSize=7, textColor=SLATE),
        # The bold values of the engine facts.
        "value": ParagraphStyle("value", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=9),
    }


# The standard look of a table: alignment, font size, thin lines, and a shaded header row.
def _table_style(header: bool = True) -> TableStyle:
    # Commands applied to all cells: top alignment, font size 8, a thin line under each row, and padding.
    cmds = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("LINEBELOW", (0, 0), (-1, -1), 0.25, LIGHT), ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]
    # The header row gets a light background and bold, slate text.
    if header:
        # Add the header-row commands to the list.
        cmds += [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1f5f9")),
                 ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("TEXTCOLOR", (0, 0), (-1, 0), SLATE)]
    # Return the finished table style.
    return TableStyle(cmds)


# Draws the Health Score line chart. Returns None when there are fewer than two assessments.
def _history_chart(history: list[dict]) -> Drawing | None:
    """Health Score over time, oldest to newest. Needs at least two analyses."""
    # Pairs of (position, Health Score), oldest first; history[:20] keeps the 20 newest.
    points = [(i, a["health_score"]) for i, a in enumerate(reversed(history[:20]))]
    # A line needs at least two points.
    if len(points) < 2:
        # Too few assessments to draw a line.
        return None
    # The drawing area, 170 mm wide and 52 mm high.
    d = Drawing(170 * mm, 52 * mm)
    # The chart object that will draw the line.
    plot = LinePlot()
    # Position and size of the plot inside the drawing area, in points.
    plot.x, plot.y, plot.width, plot.height = 28, 18, 440, 100
    # The data: one series of (position, Health Score) pairs.
    plot.data = [points]
    # The line colour and thickness.
    plot.lines[0].strokeColor, plot.lines[0].strokeWidth = BLUE, 1.5
    # The vertical axis runs from 0 to 100 in steps of 25.
    plot.yValueAxis.valueMin, plot.yValueAxis.valueMax, plot.yValueAxis.valueStep = 0, 100, 25
    # The horizontal axis runs from the first to the last assessment.
    plot.xValueAxis.valueMin, plot.xValueAxis.valueMax = 0, len(points) - 1
    # About six labels along the horizontal axis.
    plot.xValueAxis.valueStep = max(1, (len(points) - 1) // 6)
    # Make the axis labels small.
    for axis in (plot.xValueAxis, plot.yValueAxis):
        # Set the label size on this axis.
        axis.labels.fontSize = 7
    # Add the plot to the drawing area.
    d.add(plot)
    # The caption above the chart.
    d.add(String(28, 128, "Health Score over recent analyses (oldest to newest)", fontName="Helvetica", fontSize=8, fillColor=SLATE))
    # Return the finished drawing.
    return d


# Writes the footer (the product line and the page number) at the bottom of every page.
def _footer(canvas, doc):
    # saveState and restoreState keep the drawing settings from leaking into the page content.
    canvas.saveState()
    # Small grey Helvetica for the footer.
    canvas.setFont("Helvetica", 7)
    # Set the footer text colour to slate grey.
    canvas.setFillColor(SLATE)
    # Left-hand footer text, 18 mm from the margin.
    canvas.drawString(18 * mm, 10 * mm, "AeroGuard · Engine Health Assessment · decision-support only")
    # Right-hand page number, aligned to the right margin.
    canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")
    # Put the drawing settings back as they were.
    canvas.restoreState()


# Says which batch the assessment's data came from, or that it predates batch tracking.
def _data_basis(analysis: dict) -> str:
    # The batch id the assessment used, or None for older records.
    batch = analysis.get("batch_id")
    # Name the batch when there is one; otherwise say the data predates batch tracking.
    return f"Data up to batch {batch}" if batch else "Data recorded before batch tracking"


# Describes when the newest data was received, or that it predates batch tracking.
def _latest_received(latest_data: dict | None) -> str:
    # No receipt on record: say so.
    if not latest_data:
        # No receipt on record: say that the data predates batch tracking.
        return "Before batch tracking"
    # Show the receipt time and the batch it came in.
    return f"{_stamp(latest_data['received_at'])} (batch {latest_data['batch_id']})"


# Builds the whole PDF and returns its bytes. `data` holds everything the report shows.
def build_engine_report(data: dict) -> bytes:
    """`data` keys: engine, analysis, latest_data, assessment, history, maintenance, generated_by, generated_at."""
    # The paragraph styles, the engine, and its assessment.
    st = _styles()
    # Read the engine and the assessment from the data.
    engine, a = data["engine"], data["analysis"]
    # The in-memory file the PDF is written into.
    buf = io.BytesIO()
    # The page setup: A4, margins of 18, 16 and 18 mm, and the document title shown by PDF viewers.
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                            bottomMargin=18 * mm, title=f"AeroGuard report {engine['id']}", author="AeroGuard")
    # The top of the report: the product name, the report title, and a separating line.
    story: list = [Paragraph("AeroGuard", st["title"]), Paragraph("Engine Health Assessment Report", st["sub"]),
                   Spacer(1, 3), HRFlowable(width="100%", thickness=0.8, color=LIGHT, spaceAfter=8)]

    # The engine facts as pairs of (label, value).
    info = [("Engine", engine["id"]), ("Engine type", engine["engine_type"]),
            ("Dataset", f"{engine['subset']} · {plural(engine['operating_conditions'], 'operating condition')}"),
            ("Cycle assessed", a["cycle"]), ("Assessed on", _stamp(a["created_at"])),
            ("Assessment based on", _data_basis(a)), ("Latest data received", _latest_received(data["latest_data"])),
            ("Trigger", a["trigger"]),
            ("Generated on", _stamp(data["generated_at"])), ("Generated by", data["generated_by"])]
    # Each pair becomes two paragraphs: the label in upper case, and the value in bold.
    cells = [[Paragraph(_text(k).upper(), st["label"]), Paragraph(_text(v), st["value"])] for k, v in info]
    # Arrange the pairs two per row: label, value, label, value.
    grid = [[cells[i][0], cells[i][1], cells[i + 1][0], cells[i + 1][1]] for i in range(0, len(cells), 2)]
    # Add the facts grid to the story with fixed column widths.
    story.append(Table(grid, colWidths=[34 * mm, 52 * mm, 30 * mm, 56 * mm],
                       style=[("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    # When newer data has not been assessed yet, show an amber notice box.
    if data["assessment"] == "outdated":
        # The notice text, with the batch that holds the newer data.
        notice = Table([[Paragraph(_text(
            f"Newer data was received in batch {data['latest_data']['batch_id']} after this assessment, and it has "
            "not been assessed successfully yet. The results below describe the engine as of "
            f"{_data_basis(a).lower()}, not the newest data."), st["body"])]], colWidths=[172 * mm])
        # A light amber background, a thin border, and padding.
        notice.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), AMBER_BG), ("BOX", (0, 0), (-1, -1), 0.5, LIGHT),
                                    ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
        # Add a little space, then the notice, to the story.
        story += [Spacer(1, 4), notice]

    # The health summary: three boxes (score, RUL, risk) and the summary text.
    story.append(Paragraph("HEALTH SUMMARY", st["h"]))
    # The colour of the risk word.
    risk_color = colors.HexColor(RISK_COLORS[a["risk"]])
    # Two rows: the values (score, RUL, risk word) and their captions.
    boxes = Table([[f"{whole(a['health_score'])} / 100", plural(whole(a["rul"]), "cycle"), a["risk"].upper()],
                   ["Health Score", "Estimated RUL", "Risk classification"]], colWidths=[57 * mm] * 3)
    # Style the boxes: big bold values, small grey captions, the risk word in its colour, and borders around each box.
    boxes.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, 0), 16),
        ("FONTSIZE", (0, 1), (-1, 1), 7), ("TEXTCOLOR", (0, 1), (-1, 1), SLATE),
        ("TEXTCOLOR", (2, 0), (2, 0), risk_color), ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("BOX", (0, 0), (0, -1), 0.5, LIGHT), ("BOX", (1, 0), (1, -1), 0.5, LIGHT), ("BOX", (2, 0), (2, -1), 0.5, LIGHT),
        ("TOPPADDING", (0, 0), (-1, 0), 9), ("BOTTOMPADDING", (0, 1), (-1, 1), 7)]))
    # Add the three boxes to the story.
    story.append(boxes)
    # A little space, then the summary paragraph.
    story.append(Spacer(1, 5))
    # The summary paragraph of the assessment.
    story.append(Paragraph(_text(a["summary"]), st["body"]))

    # The recommendation section.
    story.append(Paragraph("MAINTENANCE RECOMMENDATION", st["h"]))
    # The recommendation paragraph of the assessment.
    story.append(Paragraph(_text(a["recommendation"]), st["body"]))

    # The key-factor table, or the sentence that no sensor passed the threshold.
    story.append(Paragraph("AI KEY FACTORS", st["h"]))
    # When there are factors, build the table.
    if a["factors"]:
        # Header row, then one row per factor.
        rows = [["#", "Sensor", "Trend", "RUL effect", "Explanation"]]
        # Add one row for each factor.
        for f in a["factors"]:
            # One row: the rank, the sensor name in bold, and its symbol.
            rows.append([f["rank"], Paragraph(f"<b>{_text(f['name'])}</b><br/>{_text(f['symbol'])}", st["cell"]),
                         Paragraph(f"{_text(f['label'])}<br/>{_text(f['change'])}", st["cell"]),
                         f"{f['rulImpact']:+.1f} cycles", Paragraph(_text(f["explanation"]), st["cell"])])
        # Add the table with fixed column widths and the standard table style.
        story.append(Table(rows, colWidths=[7 * mm, 38 * mm, 36 * mm, 20 * mm, 73 * mm], style=_table_style()))
    # No factors: show the standard sentence instead of a table.
    else:
        # No factors: show the standard sentence instead of a table.
        story.append(Paragraph(_text(NO_SIGNIFICANT_FACTOR), st["body"]))
    # A little space before the note.
    story.append(Spacer(1, 3))
    # Who wrote the explanation, and what "sigma" means.
    story.append(Paragraph(f"{wording_source(a['explanation_source'])} Trends are in standard deviations (sigma) from "
                           "the normal level for the engine's operating condition.", st["small"]))

    # The trend chart, only when there is a history to draw.
    chart = _history_chart(data["history"])
    # Keep the heading and the chart on the same page.
    if chart is not None:
        # KeepTogether keeps the heading and the chart on the same page.
        story.append(KeepTogether([Paragraph("HEALTH TREND", st["h"]), chart]))

    # The last ten assessments as a table.
    story.append(Paragraph("ANALYSIS HISTORY", st["h"]))
    # Header row for the history table.
    rows = [["Date and time", "Health", "RUL", "Risk", "Trigger"]]
    # Add one row for each of the ten newest assessments.
    for h in data["history"][:10]:
        # One row for this assessment: date, health score, RUL, risk and trigger.
        rows.append([_stamp(h["created_at"]), f"{whole(h['health_score'])}/100", plural(whole(h["rul"]), "cycle"), h["risk"],
                     h["trigger"]])
    # Add the table to the story.
    story.append(Table(rows, colWidths=[48 * mm, 22 * mm, 28 * mm, 24 * mm, 52 * mm], style=_table_style()))

    # The last ten maintenance records, or a sentence when there are none.
    story.append(Paragraph("MAINTENANCE HISTORY", st["h"]))
    # When there are records, build the table.
    if data["maintenance"]:
        # Header row for the maintenance table.
        rows = [["Date", "Action", "Performed by", "Notes"]]
        # Add one row for each of the ten newest records.
        for m in data["maintenance"][:10]:
            # One row for this maintenance record: date, action, performer and notes.
            rows.append([m["performed_on"], Paragraph(_text(m["action"]), st["cell"]), Paragraph(_text(m["performed_by_name"]), st["cell"]),
                         Paragraph(_text(m["notes"] or "-"), st["cell"])])
        # Add the table to the story.
        story.append(Table(rows, colWidths=[24 * mm, 50 * mm, 38 * mm, 62 * mm], style=_table_style()))
    # No maintenance records: show a sentence instead of a table.
    else:
        # No records: say so in a sentence.
        story.append(Paragraph("No maintenance actions have been recorded for this engine.", st["body"]))

    # The closing line and the disclaimer, shown once at the end.
    story += [Spacer(1, 12), HRFlowable(width="100%", thickness=0.5, color=LIGHT), Spacer(1, 4),
              Paragraph(_text(DISCLAIMER), st["small"])]
    # Lay out the pages. The same footer function is used on the first and on the later pages.
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    # Return the finished PDF as bytes.
    return buf.getvalue()
