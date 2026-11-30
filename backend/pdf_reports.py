"""Downloadable, print-ready PDFs for the AutoGuard service workflow (reportlab).

Three different documents, one per audience/moment:
  owner_alert        -> sent to the vehicle owner when a fault needing prompt service is detected
  owner_confirmation -> sent to the vehicle owner once they accept / schedule an appointment
  center_jobcard     -> sent to the service centre with vehicle, owner, fault and requirement details

All builders take the same context dict produced by service_workflow.build_context().
"""
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.enums import TA_RIGHT
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (BaseDocTemplate, Frame, KeepTogether, PageTemplate, Paragraph,
                                Spacer, Table, TableStyle)
from xml.sax.saxutils import escape

BRAND = colors.HexColor("#1d4ed8")
BRAND_DARK = colors.HexColor("#0f172a")
INK = colors.HexColor("#1e293b")
MUTED = colors.HexColor("#64748b")
LINE = colors.HexColor("#e2e8f0")
SOFT = colors.HexColor("#f1f5f9")
RED = colors.HexColor("#b91c1c")
RED_BG = colors.HexColor("#fee2e2")
AMBER = colors.HexColor("#b45309")
AMBER_BG = colors.HexColor("#fef3c7")
GREEN = colors.HexColor("#15803d")
GREEN_BG = colors.HexColor("#dcfce7")
BLUE_BG = colors.HexColor("#dbeafe")

PAGE_W, PAGE_H = A4
MARGIN = 16 * mm
CONTENT_W = PAGE_W - 2 * MARGIN

_REPLACE = {"\u2265": ">=", "\u2264": "<=", "\u2248": "~", "\u00b7": " - ", "\u2022": "-", "\u2192": "->",
            "\u2713": "OK", "\u26a0": "!", "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
            "\u2013": "-", "\u2014": "-", "\u2026": "..."}


def safe(value):
    """Escape for reportlab Paragraph and keep to characters the built-in Helvetica font can draw."""
    text = "" if value is None else str(value)
    for k, v in _REPLACE.items():
        text = text.replace(k, v)
    text = text.encode("cp1252", "replace").decode("cp1252")
    return escape(text)


def _styles():
    base = ParagraphStyle("base", fontName="Helvetica", fontSize=9.2, leading=13, textColor=INK)
    return {
        "base": base,
        "small": ParagraphStyle("small", parent=base, fontSize=8, leading=11, textColor=MUTED),
        "title": ParagraphStyle("title", parent=base, fontName="Helvetica-Bold", fontSize=20, leading=24,
                                textColor=BRAND_DARK),
        "sub": ParagraphStyle("sub", parent=base, fontSize=9.5, textColor=MUTED, leading=13),
        "h": ParagraphStyle("h", parent=base, fontName="Helvetica-Bold", fontSize=10.5, leading=14,
                            textColor=BRAND, spaceBefore=12, spaceAfter=4),
        "label": ParagraphStyle("label", parent=base, fontName="Helvetica-Bold", fontSize=7.4, leading=10,
                                textColor=MUTED),
        "value": ParagraphStyle("value", parent=base, fontSize=9.4, leading=12.5),
        "th": ParagraphStyle("th", parent=base, fontName="Helvetica-Bold", fontSize=8, textColor=colors.white),
        "td": ParagraphStyle("td", parent=base, fontSize=8.8, leading=11.5),
        "tdr": ParagraphStyle("tdr", parent=base, fontSize=8.8, leading=11.5, alignment=TA_RIGHT),
        "bullet": ParagraphStyle("bullet", parent=base, leftIndent=11, bulletIndent=0, spaceAfter=2),
        "callout": ParagraphStyle("callout", parent=base, fontSize=9, leading=13),
        "big": ParagraphStyle("big", parent=base, fontName="Helvetica-Bold", fontSize=14, leading=18,
                              textColor=BRAND_DARK),
    }


class _NumberedCanvas(rl_canvas.Canvas):
    """Two-pass canvas so the footer can say 'Page x of y'."""

    def __init__(self, *args, footer_text="", **kwargs):
        super().__init__(*args, **kwargs)
        self._saved = []
        self._footer_text = footer_text

    def showPage(self):
        self._saved.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._saved)
        for state in self._saved:
            self.__dict__.update(state)
            self._draw_footer(total)
            super().showPage()
        super().save()

    def _draw_footer(self, total):
        self.setStrokeColor(LINE)
        self.setLineWidth(0.6)
        self.line(MARGIN, 15 * mm, PAGE_W - MARGIN, 15 * mm)
        self.setFont("Helvetica", 7)
        self.setFillColor(MUTED)
        self.drawString(MARGIN, 10.5 * mm, self._footer_text[:150])
        self.drawRightString(PAGE_W - MARGIN, 10.5 * mm, f"Page {self._pageNumber} of {total}")


def _header_painter(doc_label):
    def paint(canv, doc):
        canv.saveState()
        canv.setFillColor(BRAND_DARK)
        canv.rect(0, PAGE_H - 22 * mm, PAGE_W, 22 * mm, stroke=0, fill=1)
        canv.setFillColor(BRAND)
        canv.rect(0, PAGE_H - 22 * mm, 6 * mm, 22 * mm, stroke=0, fill=1)
        canv.setFillColor(colors.white)
        canv.setFont("Helvetica-Bold", 15)
        canv.drawString(MARGIN, PAGE_H - 13.5 * mm, "AutoGuard")
        canv.setFont("Helvetica", 7.5)
        canv.setFillColor(colors.HexColor("#93c5fd"))
        canv.drawString(MARGIN, PAGE_H - 18 * mm, "INTELLIGENCE PLATFORM")
        canv.setFillColor(colors.white)
        canv.setFont("Helvetica-Bold", 9)
        canv.drawRightString(PAGE_W - MARGIN, PAGE_H - 13.5 * mm, doc_label.upper())
        canv.restoreState()
    return paint


# ---------------------------------------------------------------- building blocks

def _hex(color):
    return "#" + color.hexval()[2:]


def _title_block(st, title, subtitle, pill_text, pill_fg, pill_bg):
    pill = Table([[Paragraph(f'<font color="{_hex(pill_fg)}"><b>{safe(pill_text)}</b></font>', st["small"])]])
    pill.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), pill_bg), ("LEFTPADDING", (0, 0), (-1, -1), 9),
                              ("RIGHTPADDING", (0, 0), (-1, -1), 9), ("TOPPADDING", (0, 0), (-1, -1), 4),
                              ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    left = [Paragraph(safe(title), st["title"]), Spacer(1, 2), Paragraph(safe(subtitle), st["sub"])]
    t = Table([[left, pill]], colWidths=[CONTENT_W - 52 * mm, 52 * mm])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (0, 0), "TOP"), ("VALIGN", (1, 0), (1, 0), "TOP"),
                           ("ALIGN", (1, 0), (1, 0), "RIGHT"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    return t


def _section(st, text):
    return [Paragraph(safe(text).upper(), st["h"]), _rule()]


def _rule():
    t = Table([[""]], colWidths=[CONTENT_W], rowHeights=[1.2])
    t.setStyle(TableStyle([("LINEABOVE", (0, 0), (-1, 0), 0.8, LINE)]))
    return t


def _kv(st, pairs, cols=2):
    """Grid of label/value cells (`cols` pairs per row)."""
    rows, row = [], []
    for label, value in pairs:
        cell = [Paragraph(safe(label).upper(), st["label"]), Paragraph(safe(value) or "-", st["value"])]
        row.append(cell)
        if len(row) == cols:
            rows.append(row)
            row = []
    if row:
        row += [""] * (cols - len(row))
        rows.append(row)
    t = Table(rows, colWidths=[CONTENT_W / cols] * cols)
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOX", (0, 0), (-1, -1), 0.6, LINE),
                           ("INNERGRID", (0, 0), (-1, -1), 0.4, LINE), ("BACKGROUND", (0, 0), (-1, -1), SOFT),
                           ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                           ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    return t


def _table(st, header, rows, widths, flag_col=None):
    data = [[Paragraph(safe(h), st["th"]) for h in header]]
    for r in rows:
        data.append([c if not isinstance(c, str) else Paragraph(safe(c), st["td"]) for c in r])
    t = Table(data, colWidths=widths, repeatRows=1)
    style = [("BACKGROUND", (0, 0), (-1, 0), BRAND_DARK), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
             ("BOX", (0, 0), (-1, -1), 0.6, LINE), ("INNERGRID", (0, 0), (-1, -1), 0.4, LINE),
             ("LEFTPADDING", (0, 0), (-1, -1), 7), ("RIGHTPADDING", (0, 0), (-1, -1), 7),
             ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
             ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, SOFT])]
    t.setStyle(TableStyle(style))
    return t


def _bullets(st, items):
    return [Paragraph(safe(i), st["bullet"], bulletText="-") for i in items]


def _callout(st, html_text, fg, bg):
    t = Table([[Paragraph(html_text, st["callout"])]], colWidths=[CONTENT_W])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), bg), ("LINEBEFORE", (0, 0), (0, -1), 3, fg),
                           ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                           ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
    return t


def _readings_table(st, ctx):
    rows = []
    for item in ctx["fault"]["telemetry"]:
        status = "OUTSIDE LIMIT" if item["flagged"] else "Normal"
        color = _hex(RED) if item["flagged"] else _hex(GREEN)
        rows.append([item["label"], Paragraph(safe(f'{item["value"]} {item["unit"]}'.strip()), st["td"]),
                     item["threshold_text"], Paragraph(f'<font color="{color}"><b>{status}</b></font>', st["td"])])
    return _table(st, ["Parameter", "Latest reading", "Alert threshold", "Status"], rows,
                  [CONTENT_W * 0.32, CONTENT_W * 0.22, CONTENT_W * 0.26, CONTENT_W * 0.20])


def _vehicle_pairs(ctx):
    v = ctx["vehicle"]
    return [("Registration no.", v["registration_number"]), ("Fleet ID", v["vehicle_id"]),
            ("Vehicle", f'{v["year"]} {v["make"]} {v["model"]}'), ("Fuel / drive", v["fuel_type"]),
            ("VIN", v.get("vin") or "Not provided"), ("Odometer", f'{v["odometer_km"]:,} km'),
            ("City", v["city"]), ("Overall health score", f'{ctx["request"]["health"]}%')]


def _footer(ctx, label):
    return (f'{label}  |  Ref {ctx["request"]["request_id"]}  |  Generated {ctx["generated_at"]}  |  '
            f'{ctx["brand"]["data_note"]}')


def _render(story, doc_label, footer_text, title):
    buf = BytesIO()
    doc = BaseDocTemplate(buf, pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN, topMargin=30 * mm,
                          bottomMargin=20 * mm, title=title, author="AutoGuard", subject=doc_label)
    frame = Frame(MARGIN, 20 * mm, CONTENT_W, PAGE_H - 50 * mm, id="body", leftPadding=0, rightPadding=0,
                  topPadding=0, bottomPadding=0)
    doc.addPageTemplates([PageTemplate(id="p", frames=[frame], onPage=_header_painter(doc_label))])
    doc.build(story, canvasmaker=lambda *a, **k: _NumberedCanvas(*a, footer_text=footer_text, **k))
    return buf.getvalue()


# ---------------------------------------------------------------- documents

def build_owner_alert(ctx):
    st = _styles()
    r, req = ctx["request"], ctx["requirements"]
    story = [_title_block(st, "Vehicle Service Alert",
                          f'{ctx["vehicle"]["registration_number"]}  -  {ctx["vehicle"]["make"]} {ctx["vehicle"]["model"]}'
                          f'  -  Ref {r["request_id"]}',
                          "IMMEDIATE SERVICE RECOMMENDED", RED, RED_BG)]
    story.append(Spacer(1, 8))
    story.append(_callout(
        st, f'<b>Hello {safe(ctx["owner"]["name"])},</b> AutoGuard monitoring found readings on your vehicle '
            f'that need prompt attention. We recommend a service inspection as soon as possible and have '
            f'proposed an appointment below.', RED, RED_BG))
    story += _section(st, "Your vehicle")
    story.append(_kv(st, _vehicle_pairs(ctx)))

    story += _section(st, "What we detected")
    story += _bullets(st, [f["owner_text"] for f in ctx["fault"]["findings"]] or ["Unusual sensor pattern detected."])
    story.append(Spacer(1, 6))
    story.append(_readings_table(st, ctx))

    story += _section(st, "Recommended service")
    story.append(_kv(st, [("Inspection type", " + ".join(req["service_types"])),
                          ("Estimated time at the centre", req["labour_text"])]))

    story += _section(st, "Proposed appointment")
    c = ctx["center_proposed"]
    story.append(_kv(st, [("Date and time", ctx["fmt"]["proposed_slot"]), ("Service centre", c["name"]),
                          ("Zone", c.get("location", "")), ("Respond before", ctx["fmt"]["expires_at"])]))
    story.append(Spacer(1, 6))
    steps = [
        "Open the link in your email and choose Accept, pick a different time, or decline.",
        "We then send your details and an approximate requirement list to the service centre.",
        "You receive a confirmation email with a printable appointment summary.",
    ]
    story += _bullets(st, steps)
    if ctx.get("respond_url"):
        story.append(Spacer(1, 4))
        story.append(Paragraph(f'Respond online: <link href="{safe(ctx["respond_url"])}" color="{_hex(BRAND)}">'
                               f'{safe(ctx["respond_url"])}</link>', st["small"]))
    story.append(Spacer(1, 8))
    story.append(_callout(
        st, "<b>Safety first:</b> if you see a warning light, smoke, a burning smell, or the vehicle loses power, "
            "pull over safely and contact your service centre or roadside assistance instead of waiting for the "
            "appointment.", AMBER, AMBER_BG))
    story.append(Spacer(1, 6))
    story.append(Paragraph("These are monitoring indicators, not a confirmed mechanical diagnosis. "
                           "A technician will confirm the cause after inspection.", st["small"]))
    return _render(story, "Owner service alert", _footer(ctx, "Owner service alert"),
                   f'AutoGuard service alert {r["request_id"]}')


def build_owner_confirmation(ctx):
    st = _styles()
    r, req = ctx["request"], ctx["requirements"]
    center = ctx["center_final"]
    rescheduled = r["status"] == "Scheduled"
    story = [_title_block(st, "Service Appointment Confirmation",
                          f'{ctx["vehicle"]["registration_number"]}  -  {ctx["vehicle"]["make"]} {ctx["vehicle"]["model"]}'
                          f'  -  Ref {r["request_id"]}',
                          "APPOINTMENT SCHEDULED", GREEN, GREEN_BG)]
    story.append(Spacer(1, 8))
    big = Table([[[Paragraph("DATE AND TIME", st["label"]), Paragraph(safe(ctx["fmt"]["final_slot"]), st["big"])],
                  [Paragraph("SERVICE CENTRE", st["label"]), Paragraph(safe(center["name"]), st["big"]),
                   Paragraph(safe(center.get("location", "")), st["sub"])]]],
                colWidths=[CONTENT_W * 0.45, CONTENT_W * 0.55])
    big.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), BLUE_BG), ("BOX", (0, 0), (-1, -1), 0.8, BRAND),
                             ("LEFTPADDING", (0, 0), (-1, -1), 12), ("TOPPADDING", (0, 0), (-1, -1), 10),
                             ("BOTTOMPADDING", (0, 0), (-1, -1), 10), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story.append(big)
    story.append(Spacer(1, 6))
    story.append(Paragraph(
        f'Hello {safe(ctx["owner"]["name"])}, your appointment has been '
        f'{"scheduled for the time you chose" if rescheduled else "confirmed as proposed"}. '
        f'The service centre has been sent your vehicle details, the detected indicators and an approximate '
        f'requirement list. They will contact you if the slot needs to change.', st["base"]))

    story += _section(st, "Your vehicle")
    story.append(_kv(st, _vehicle_pairs(ctx)))
    story += _section(st, "Service planned")
    story.append(_kv(st, [("Inspection type", " + ".join(req["service_types"])),
                          ("Estimated time at the centre", req["labour_text"]),
                          ("Service centre contact", center.get("phone") or center.get("email") or "Via AutoGuard"),
                          ("Your contact on file", ctx["owner"]["phone"] or ctx["owner"]["email"])]))
    if r.get("owner_note"):
        story += _section(st, "Your note to the service centre")
        story.append(Paragraph(safe(r["owner_note"]), st["base"]))
    story += _section(st, "Before you go")
    story += _bullets(st, [
        "Bring your registration certificate (RC), insurance copy and all keys.",
        "Note any warning lights, noises or smells and when they happen - tell the technician.",
        "Arrive 10 minutes early; the estimate above is indicative and may change after inspection.",
        "Remove valuables and personal items from the vehicle.",
    ])
    story.append(Spacer(1, 8))
    story.append(Paragraph("Need to change the time? Contact the service centre directly."
                           "  This summary is indicative; final scope and cost are confirmed by the "
                           "service centre after inspection.", st["small"]))
    return _render(story, "Appointment confirmation", _footer(ctx, "Appointment confirmation"),
                   f'AutoGuard appointment {r["request_id"]}')


def build_center_jobcard(ctx):
    st = _styles()
    r, req = ctx["request"], ctx["requirements"]
    center = ctx["center_final"]
    story = [_title_block(st, "Service Request / Job Card",
                          f'{ctx["vehicle"]["registration_number"]}  -  {ctx["vehicle"]["make"]} {ctx["vehicle"]["model"]}'
                          f'  -  Ref {r["request_id"]}',
                          f'PRIORITY: {ctx["priority_label"].upper()}', RED, RED_BG)]
    story += _section(st, "Request summary")
    story.append(_kv(st, [
        ("Requested slot", ctx["fmt"]["final_slot"]), ("Service centre", center["name"]),
        ("Owner response", "Accepted the proposed slot" if r["status"] == "Accepted" else "Chose a different slot"),
        ("Primary service", req["service_types"][0] if req["service_types"] else "General Diagnostic Inspection"),
        ("Risk assessment", f'{r["risk_level"]} (health {r["health"]}%)'),
        ("Fault detected at", ctx["fmt"]["detected_at"]),
    ]))
    story += _section(st, "Vehicle")
    story.append(_kv(st, _vehicle_pairs(ctx)))
    story += _section(st, "Owner contact")
    story.append(_kv(st, [("Name", ctx["owner"]["name"]), ("Phone", ctx["owner"]["phone"] or "Not provided"),
                          ("Email", ctx["owner"]["email"]),
                          ("Owner note", r.get("owner_note") or "None")]))

    story += _section(st, "Fault indicators at time of alert")
    story.append(_readings_table(st, ctx))
    story.append(Spacer(1, 5))
    story.append(Paragraph(
        f'Anomaly model: <b>{safe(ctx["fault"]["ml_status"])}</b> (score {safe(ctx["fault"]["anomaly_score"])}). '
        f'Readings above are monitoring evidence, not a confirmed fault; suggested checks follow.', st["base"]))
    story.append(Spacer(1, 3))
    story += _bullets(st, ctx["fault"]["recommendations"] or ["General diagnostic inspection recommended."])

    block = _section(st, "Approximate requirements (indicative - confirm on inspection)")
    block.append(_table(st, ["Item", "Details"], [
        ["Services", " + ".join(req["service_types"])],
        ["Estimated labour / bay time", req["labour_text"]],
        ["Bay / lift", req["bay"]],
        ["Parts to keep ready", "; ".join(req["parts"])],
        ["Tools and equipment", "; ".join(req["tools"])],
        ["Technician skills", "; ".join(req["skills"])],
    ], [CONTENT_W * 0.28, CONTENT_W * 0.72]))
    if req.get("notes"):
        block.append(Spacer(1, 4))
        block += _bullets(st, req["notes"])
    story.append(KeepTogether(block))

    story += _section(st, "Action requested")
    story += _bullets(st, [
        "Reserve a bay and technician for the slot above, or contact the owner on the number provided to rearrange.",
        "Inspect the listed systems and record observations and parts replaced.",
        "Submit the outcome via AutoGuard > Repair & Feedback so quality trends can be tracked.",
    ])
    story.append(Spacer(1, 10))
    sign = Table([["Technician", "Date / time in", "Date / time out", "Job status"],
                  ["\n\n", "", "", ""]], colWidths=[CONTENT_W / 4] * 4, rowHeights=[16, 34])
    sign.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.6, LINE), ("INNERGRID", (0, 0), (-1, -1), 0.4, LINE),
                              ("BACKGROUND", (0, 0), (-1, 0), SOFT), ("FONTSIZE", (0, 0), (-1, 0), 8),
                              ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                              ("TEXTCOLOR", (0, 0), (-1, 0), MUTED)]))
    story.append(KeepTogether([sign]))
    return _render(story, "Service-centre job card", _footer(ctx, "Job card"),
                   f'AutoGuard job card {r["request_id"]}')


BUILDERS = {
    "owner_alert": build_owner_alert,
    "owner_confirmation": build_owner_confirmation,
    "center_jobcard": build_center_jobcard,
}

FILENAMES = {
    "owner_alert": "AutoGuard_Service_Alert_{reg}.pdf",
    "owner_confirmation": "AutoGuard_Appointment_Confirmation_{reg}.pdf",
    "center_jobcard": "AutoGuard_Job_Card_{reg}_{rid}.pdf",
}


def build_pdf(kind, ctx):
    if kind not in BUILDERS:
        raise ValueError(f"Unknown PDF kind: {kind}")
    return BUILDERS[kind](ctx)


def pdf_filename(kind, ctx):
    return FILENAMES[kind].format(reg=ctx["vehicle"]["registration_number"], rid=ctx["request"]["request_id"])
