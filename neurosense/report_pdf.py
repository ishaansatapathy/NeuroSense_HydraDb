"""
Therapist progress report as a PDF (plan task 31).

build_report() takes plain data and returns PDF bytes, so it never touches the database or the web layer and can
be tested on its own. All user-supplied text is escaped (reportlab parses markup) and reduced to characters the
built-in PDF fonts can draw: names in other scripts print as '?' rather than as broken boxes or a crash. The
report is English only.
"""
from __future__ import annotations

import io
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from PIL import Image as PILImage
from reportlab.graphics.charts.lineplots import LinePlot
from reportlab.graphics.shapes import Drawing, Line, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

MAX_TABLE_ROWS = 40
MAX_CHART_POINTS = 30
FEW_SESSIONS = 5
INK, MUTED, MATCH_BLUE, STRAIN_ORANGE = "#1f2937", "#6b7280", "#2563eb", "#c2410c"
DISCLAIMER = (
    "This report was produced by a research prototype. Scan labels and exercise plans are software output, not a "
    "diagnosis and not a clinical record. Review them with the patient's care team before acting on them."
)
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def safe(value: Any, limit: int = 300) -> str:
    """Text safe to place in a Paragraph: no control characters, only glyphs the PDF fonts have, markup escaped."""
    text = "" if value is None else str(value)
    text = _CONTROL.sub("", text)[:limit]
    text = text.encode("cp1252", errors="replace").decode("cp1252")
    return escape(text)


def _pct(value: Any) -> str:
    try:
        return f"{float(value):.0f}%"
    except (TypeError, ValueError):
        return "-"


def _day(iso: Any) -> str:
    return str(iso)[:10] if iso else "-"


def _ratio(value: Any) -> float:
    """A 0-1 value; anything missing, non-numeric, NaN or out of range is clamped rather than printed as 'nan%'."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return 0.0
    return min(max(v, 0.0), 1.0) if v == v else 0.0


def _count(value: Any) -> int:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return 0
    return int(v) if v == v and abs(v) != float("inf") else 0


def _clean_summaries(raw: Any) -> list[dict[str, Any]]:
    return [
        {
            "started_at": s.get("started_at"), "difficulty": s.get("difficulty") or "-",
            "avg_match": _ratio(s.get("avg_match")), "avg_frustration": _ratio(s.get("avg_frustration")),
            "score": _count(s.get("score")), "exercises_completed": _count(s.get("exercises_completed")),
        }
        for s in (raw or []) if isinstance(s, dict)
    ]


def _styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    body = ParagraphStyle("body", parent=base["BodyText"], fontName="Helvetica", fontSize=9.5, leading=13, textColor=colors.HexColor(INK))
    return {
        "title": ParagraphStyle("title", parent=body, fontName="Helvetica-Bold", fontSize=20, leading=24, spaceAfter=2),
        "sub": ParagraphStyle("sub", parent=body, fontSize=9, textColor=colors.HexColor(MUTED), spaceAfter=8),
        "h": ParagraphStyle("h", parent=body, fontName="Helvetica-Bold", fontSize=12.5, leading=16, spaceBefore=12, spaceAfter=5),
        "body": body,
        "small": ParagraphStyle("small", parent=body, fontSize=8, leading=10.5, textColor=colors.HexColor(MUTED)),
        "cell": ParagraphStyle("cell", parent=body, fontSize=8.5, leading=11),
        "head": ParagraphStyle("head", parent=body, fontName="Helvetica-Bold", fontSize=8.5, leading=11, textColor=colors.white),
    }


def _kv_table(rows: list[tuple[str, Any]], st: dict[str, ParagraphStyle], widths: tuple[float, float] = (38 * mm, 130 * mm)) -> Table:
    data = [[Paragraph(f"<b>{safe(k)}</b>", st["cell"]), Paragraph(safe(v) or "-", st["cell"])] for k, v in rows]
    t = Table(data, colWidths=list(widths))
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#e5e7eb")),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return t


def _scan_thumbnail(path: Path | None) -> Image | None:
    """Re-encoded as a small JPEG so odd modes (RGBA, 16-bit) can never break the PDF."""
    if path is None or not path.is_file():
        return None
    try:
        with PILImage.open(path) as im:
            im = im.convert("RGB")
            im.thumbnail((700, 700))
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=85)
        buf.seek(0)
        w, h = im.size
        scale = min(46 * mm / w, 46 * mm / h)
        return Image(buf, width=w * scale, height=h * scale)
    except Exception:
        return None


def _chart(points: list[dict[str, Any]]) -> Drawing:
    H = 54 * mm
    pts = points[-MAX_CHART_POINTS:]
    first = len(points) - len(pts) + 1
    d = Drawing(168 * mm, H)
    lp = LinePlot()
    lp.x, lp.y, lp.width, lp.height = 28, 24, 168 * mm - 44, H - 46
    lp.data = [
        [(first + i, round(p["avg_match"] * 100, 1)) for i, p in enumerate(pts)],
        [(first + i, round(p["avg_frustration"] * 100, 1)) for i, p in enumerate(pts)],
    ]
    lp.lines[0].strokeColor, lp.lines[0].strokeWidth = colors.HexColor(MATCH_BLUE), 1.8
    lp.lines[1].strokeColor, lp.lines[1].strokeWidth, lp.lines[1].strokeDashArray = colors.HexColor(STRAIN_ORANGE), 1.5, [4, 2]
    lp.yValueAxis.valueMin, lp.yValueAxis.valueMax, lp.yValueAxis.valueStep = 0, 100, 20
    lp.xValueAxis.valueMin, lp.xValueAxis.valueMax = first, max(first + 1, first + len(pts) - 1)
    lp.xValueAxis.valueStep = max(1, len(pts) // 10)
    for axis in (lp.xValueAxis, lp.yValueAxis):
        axis.labels.fontSize = 7.5
        axis.labels.fontName = "Helvetica"
    lp.yValueAxis.gridStrokeColor = colors.HexColor("#e5e7eb")
    lp.yValueAxis.visibleGrid = True
    d.add(lp)
    d.add(String(28, H - 12, "Pose match and strain per session (%)", fontName="Helvetica-Bold", fontSize=8.5, fillColor=colors.HexColor(INK)))
    d.add(String(28, 4, "session number", fontName="Helvetica", fontSize=7.5, fillColor=colors.HexColor(MUTED)))
    legend_x = 168 * mm - 175
    d.add(Line(legend_x, H - 9, legend_x + 16, H - 9, strokeColor=colors.HexColor(MATCH_BLUE), strokeWidth=1.8))
    d.add(String(legend_x + 20, H - 12, "match", fontName="Helvetica", fontSize=7.5))
    d.add(Line(legend_x + 54, H - 9, legend_x + 70, H - 9, strokeColor=colors.HexColor(STRAIN_ORANGE), strokeWidth=1.5, strokeDashArray=[4, 2]))
    d.add(String(legend_x + 74, H - 12, "strain", fontName="Helvetica", fontSize=7.5))
    return d


def _progress_text(points: list[dict[str, Any]]) -> str:
    n = len(points)
    match = [p["avg_match"] * 100 for p in points]
    strain = [p["avg_frustration"] * 100 for p in points]
    lines = [f"{n} completed session{'s' if n != 1 else ''}. Average pose match {sum(match) / n:.0f}% (best {max(match):.0f}%), "
             f"average strain {sum(strain) / n:.0f}%."]
    if n >= 2:
        delta = match[-1] - match[0]
        lines.append(f"Pose match went from {match[0]:.0f}% in the first session to {match[-1]:.0f}% in the latest "
                     f"({'+' if delta >= 0 else ''}{delta:.0f} points).")
        if n < FEW_SESSIONS:
            lines.append("With so few sessions this is an indication, not a trend.")
    return " ".join(lines)


def build_report(data: dict[str, Any]) -> bytes:
    """
    data keys: patient_id, profile (dict), scan (dict | None), scan_image (Path | None), summaries (list from
    Store.session_summaries), last_plan (dict | None: plan_label, next_difficulty, logged_at), generated_at (datetime).
    """
    st = _styles()
    generated = data.get("generated_at") or datetime.now(timezone.utc)
    profile = data.get("profile") or {}
    scan = data.get("scan")
    summaries = _clean_summaries(data.get("summaries"))
    plan = data.get("last_plan")

    story: list[Any] = [
        Paragraph("Rehabilitation progress report", st["title"]),
        Paragraph(f"Generated {generated:%Y-%m-%d %H:%M} UTC &nbsp;&middot;&nbsp; Patient ID: {safe(data.get('patient_id'), 64)}", st["sub"]),
    ]
    box = Table([[Paragraph(safe(DISCLAIMER, 500), st["small"])]], colWidths=[168 * mm])
    box.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fef3c7")), ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#f59e0b")),
        ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story += [box, Paragraph("Patient", st["h"])]
    story.append(_kv_table([
        ("Name", profile.get("name")), ("Age", profile.get("age") or ""), ("Affected side", profile.get("affected_side")),
        ("Condition", profile.get("condition")), ("Therapist", profile.get("therapist")),
    ], st))
    if profile.get("notes"):
        story += [Spacer(1, 4), Paragraph(f"<b>Notes:</b> {safe(profile['notes'], 2000)}", st["cell"])]

    story.append(Paragraph("Latest brain scan", st["h"]))
    if scan:
        cls = scan.get("classification") or {}
        conf = cls.get("confidence", scan.get("confidence"))
        rows = [
            ("Date", _day(scan.get("uploaded_at"))),
            ("Software label", f"{cls.get('prediction') or scan.get('predicted_class') or '-'} (confidence {_pct(conf * 100 if isinstance(conf, (int, float)) else None)})"),
            ("Brain region (typical for the stroke type, not located on the scan)", (scan.get("brain_region") or {}).get("region", "-")),
        ]
        if cls.get("rejected"):
            rows.append(("Status", "The image was not analysed: " + str(scan.get("warning", "it did not look like a head CT slice"))))
        elif isinstance(conf, (int, float)) and conf < 0.7:
            rows.append(("Note", "Low confidence. Treat this label as unreliable."))
        thumb = _scan_thumbnail(data.get("scan_image"))
        table = _kv_table(rows, st, (30 * mm, 70 * mm) if thumb is not None else (38 * mm, 130 * mm))
        if thumb is not None:
            layout = Table([[table, thumb]], colWidths=[110 * mm, 58 * mm])
            layout.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
            story.append(layout)
        else:
            story.append(table)
    else:
        story.append(Paragraph("No scan uploaded yet.", st["body"]))

    story.append(Paragraph("Current exercise plan", st["h"]))
    if plan:
        story.append(_kv_table([
            ("Plan", plan.get("plan_label") or plan.get("plan_id")), ("Suggested next difficulty", plan.get("next_difficulty")),
            ("Recorded", _day(plan.get("logged_at"))),
        ], st))
    else:
        story.append(Paragraph("No plan has been recorded yet.", st["body"]))

    progress: list[Any] = [Paragraph("Progress", st["h"])]
    if not summaries:
        progress.append(Paragraph("No completed sessions yet.", st["body"]))
    else:
        progress.append(Paragraph(safe(_progress_text(summaries), 600), st["body"]))
        if len(summaries) >= 2:
            progress += [Spacer(1, 4), _chart(summaries)]
        else:
            progress.append(Paragraph("A chart needs at least two sessions.", st["small"]))
    story.append(KeepTogether(progress))  # heading, summary and chart stay on one page
    if summaries:
        recent = summaries[-MAX_TABLE_ROWS:][::-1]
        head = [Paragraph(h, st["head"]) for h in ("Date", "Difficulty", "Exercises", "Score", "Pose match", "Strain")]
        rows = [head] + [[
            Paragraph(_day(s["started_at"]), st["cell"]), Paragraph(safe(s["difficulty"], 20), st["cell"]),
            Paragraph(str(s["exercises_completed"]), st["cell"]), Paragraph(str(s["score"]), st["cell"]),
            Paragraph(_pct(s["avg_match"] * 100), st["cell"]), Paragraph(_pct(s["avg_frustration"] * 100), st["cell"]),
        ] for s in recent]
        table = Table(rows, colWidths=[28 * mm, 28 * mm, 28 * mm, 24 * mm, 30 * mm, 30 * mm], repeatRows=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(INK)),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f3f4f6")]),
            ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#e5e7eb")), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]))
        story += [Paragraph("Sessions" + (f" (latest {MAX_TABLE_ROWS} of {len(summaries)})" if len(summaries) > MAX_TABLE_ROWS else ""), st["h"]), table]

    story += [Spacer(1, 10), KeepTogether([Paragraph(
        "Strain is a webcam-based estimate of facial effort. It is not a medical measurement. Pose match compares "
        "the patient's hand or arm to a target pose and depends on camera angle and lighting.", st["small"])])]

    buf = io.BytesIO()

    def footer(canvas, doc) -> None:
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(colors.HexColor(MUTED))
        canvas.drawString(18 * mm, 10 * mm, "RehabTwin research prototype. Not a diagnosis.")
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(
        buf, pagesize=A4, leftMargin=21 * mm, rightMargin=21 * mm, topMargin=18 * mm, bottomMargin=18 * mm,
        title="Rehabilitation progress report", author="RehabTwin", subject="Patient progress",
    )
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
