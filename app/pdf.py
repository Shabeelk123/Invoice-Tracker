"""PDF report for one order (all lines, or only the ones still to arrive)."""
import io
from datetime import datetime, timezone
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

INK = colors.HexColor("#191919")
MUTED = colors.HexColor("#666666")
LINE = colors.HexColor("#d9dbe0")
HEAD_BG = colors.HexColor("#f1f3f6")
STATUS_COLOR = {  # darker shades than the on-screen fills so the text is readable on white paper
    "fulfilled": colors.HexColor("#0a7a1b"),
    "partial": colors.HexColor("#8a5a00"),
    "pending": colors.HexColor("#b3261e"),
    "excess": colors.HexColor("#1757ac"),
}
STATUS_LABEL = {"fulfilled": "Fulfilled", "partial": "Partial", "pending": "Pending", "excess": "Excess"}


def _p(text):
    """Escape user text so characters like < and & print literally instead of being read as markup."""
    return escape(str(text if text is not None else ""))


class _NumberedCanvas(canvas.Canvas):
    """Adds 'Page x of y' to every page."""
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._saved = []

    def showPage(self):
        self._saved.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._saved)
        for state in self._saved:
            self.__dict__.update(state)
            self.setFont("Helvetica", 8)
            self.setFillColor(MUTED)
            w, _ = self._pagesize
            self.drawRightString(w - 14 * mm, 8 * mm, f"Page {self._pageNumber} of {total}")
            super().showPage()
        super().save()


def build_order_pdf(order, items, only_pending=False):
    """order: dict-like (order_no, uploaded_at, orderer_name, file_name, note). items: dicts with status fields."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=landscape(A4), leftMargin=14 * mm, rightMargin=14 * mm, topMargin=14 * mm, bottomMargin=16 * mm,
        title=f"{order['order_no']} {'pending items' if only_pending else 'all lines'}", author="Order Receiving Tracker",
    )
    base = getSampleStyleSheet()["Normal"]
    body = ParagraphStyle("body", parent=base, fontName="Helvetica", fontSize=8.5, leading=10.5, textColor=INK)
    small = ParagraphStyle("small", parent=body, fontSize=8, textColor=MUTED)
    h1 = ParagraphStyle("h1", parent=body, fontName="Helvetica-Bold", fontSize=18, leading=22)
    h2 = ParagraphStyle("h2", parent=body, fontName="Helvetica-Bold", fontSize=11, leading=14, spaceBefore=8, spaceAfter=4)
    head = ParagraphStyle("head", parent=body, fontName="Helvetica-Bold", fontSize=8, textColor=MUTED)
    head_r = ParagraphStyle("head_r", parent=head, alignment=TA_RIGHT)
    num = ParagraphStyle("num", parent=body, alignment=TA_RIGHT)

    ordered = sum(l["ordered_qty"] for l in items)
    received = sum(min(l["received"], l["ordered_qty"]) for l in items)
    counts = {k: sum(1 for l in items if l["status"] == k) for k in STATUS_LABEL}
    uploaded = str(order["uploaded_at"])[:10]

    story = [
        Paragraph(_p(order["order_no"]) + (" · still to arrive" if only_pending else ""), h1),
        Paragraph(f"Uploaded {_p(uploaded)} by {_p(order['orderer_name'])} · {_p(order['file_name'])}", small),
        Spacer(1, 4),
        Paragraph(
            f"<b>{received:,}</b> of <b>{ordered:,}</b> units received "
            f"({round(received / ordered * 100) if ordered else 0}%) · "
            f"{counts['fulfilled']} fulfilled · {counts['partial']} partial · {counts['pending']} pending"
            + (f" · {counts['excess']} excess" if counts["excess"] else ""),
            body,
        ),
    ]
    if order.get("note"):
        note_box = Table([[Paragraph(_p(order["note"]).replace("\n", "<br/>"), body)]], colWidths=[269 * mm])
        note_box.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fff4d6")),
            ("LINEBEFORE", (0, 0), (0, -1), 3, colors.HexColor("#fbb315")),
            ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        story += [Paragraph("Order note", h2), note_box]

    story.append(Paragraph("Items still to arrive" if only_pending else "All items", h2))
    if not items:
        story.append(Paragraph("Nothing pending: every item has been received.", body))
    else:
        rows = [[Paragraph(t, head_r if t in ("ORDERED", "RECEIVED", "PENDING") else head)
                 for t in ("ITEM", "MODEL", "COLOR", "ORDERED", "RECEIVED", "PENDING", "LAST RECEIVED", "STATUS", "NOTE")]]
        for l in items:
            col = STATUS_COLOR[l["status"]]
            rows.append([
                Paragraph(f"<b>{_p(l['item'])}</b>", body), Paragraph(_p(l["model"]) or "-", body), Paragraph(_p(l["color"]) or "-", body),
                Paragraph(f"{l['ordered_qty']:,}", num), Paragraph(f"{l['received']:,}", num), Paragraph(f"<b>{l['pending']:,}</b>", num),
                Paragraph(_p(l["last_received"]) or "-", body),
                Paragraph(f'<font color="{col.hexval().replace("0x", "#")}"><b>{STATUS_LABEL[l["status"]]}</b></font>', body),
                Paragraph(_p(l["note"]).replace("\n", "<br/>"), small),
            ])
        widths = [62, 30, 24, 18, 18, 18, 26, 21, 52]  # mm, totals the 269 mm of printable width
        table = Table(rows, colWidths=[w * mm for w in widths], repeatRows=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), HEAD_BG),
            ("LINEBELOW", (0, 0), (-1, 0), 0.8, LINE),
            ("LINEBELOW", (0, 1), (-1, -1), 0.4, LINE),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(table)

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    story += [Spacer(1, 8), Paragraph(f"Generated {stamp}", small)]
    doc.build(story, canvasmaker=_NumberedCanvas)
    return buf.getvalue()
