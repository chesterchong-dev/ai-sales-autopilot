"""Amazon KDP low-content book interior: "Sales Call Log & Daily Planner".

8.5 x 11 in, no bleed, 120 pages (KDP paperback minimum is 24).
Margins: 0.6 in inside (KDP needs >= 0.375 in for 24-150 pages), 0.5 in outside.
Usage: python kdp_sales_logbook.py [output.pdf]
"""
import sys
from reportlab.lib.pagesizes import inch
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import HexColor

FONT_DIR = "/usr/share/fonts/truetype/dejavu/"
pdfmetrics.registerFont(TTFont("Sans", FONT_DIR + "DejaVuSans.ttf"))
pdfmetrics.registerFont(TTFont("Sans-Bold", FONT_DIR + "DejaVuSans-Bold.ttf"))

W, H = 8.5 * inch, 11 * inch
INSIDE, OUTSIDE, TOP, BOTTOM = 0.6 * inch, 0.5 * inch, 0.55 * inch, 0.55 * inch
INK = HexColor("#1F2A44")
LINE = HexColor("#9AA3B5")
TINT = HexColor("#EEF1F6")
TOTAL_PAGES = 120


def frame(page_no):
    """Left/right x bounds; odd pages are right-hand pages (inside margin on the left)."""
    if page_no % 2 == 1:
        return INSIDE, W - OUTSIDE
    return OUTSIDE, W - INSIDE


def header(c, x0, x1, title, y=None):
    y = y or H - TOP
    c.setFillColor(INK)
    c.setFont("Sans-Bold", 15)
    c.drawString(x0, y - 15, title)
    c.setFont("Sans", 9)
    c.drawRightString(x1, y - 13, "Date: ____ / ____ / ________")
    c.setStrokeColor(INK)
    c.setLineWidth(1.2)
    c.line(x0, y - 22, x1, y - 22)
    return y - 34


def boxed_label(c, x, y, w, h, label):
    c.setStrokeColor(LINE)
    c.setLineWidth(0.6)
    c.setFillColor(TINT)
    c.rect(x, y - 14, w, 14, stroke=0, fill=1)
    c.setFillColor(INK)
    c.setFont("Sans-Bold", 8)
    c.drawString(x + 5, y - 10, label.upper())
    c.rect(x, y - h, w, h, stroke=1, fill=0)


def ruled(c, x, y_top, w, y_bottom, step=18):
    c.setStrokeColor(LINE)
    c.setLineWidth(0.4)
    y = y_top - step
    while y > y_bottom + 4:
        c.line(x + 6, y, x + w - 6, y)
        y -= step


def checklist(c, x, y_top, w, y_bottom, step=18):
    c.setStrokeColor(LINE)
    c.setLineWidth(0.5)
    y = y_top - step
    while y > y_bottom + 4:
        c.rect(x + 7, y + 2, 8, 8)
        c.setLineWidth(0.4)
        c.line(x + 20, y, x + w - 6, y)
        y -= step


def title_page(c):
    c.setFillColor(INK)
    c.setFont("Sans-Bold", 34)
    c.drawCentredString(W / 2, H * 0.62, "SALES CALL LOG")
    c.setFont("Sans", 18)
    c.drawCentredString(W / 2, H * 0.62 - 34, "& Daily Planner")
    c.setStrokeColor(INK)
    c.line(W / 2 - 90, H * 0.62 - 54, W / 2 + 90, H * 0.62 - 54)
    c.setFont("Sans", 11)
    c.drawCentredString(W / 2, H * 0.62 - 78, "Track calls, follow-ups, deals and daily targets")
    c.setFont("Sans", 11)
    for i, lbl in enumerate(["This book belongs to", "Company", "Phone / Email", "Start date"]):
        y = H * 0.36 - i * 34
        c.drawString(W / 2 - 170, y, lbl + ":")
        c.setStrokeColor(LINE)
        c.line(W / 2 - 40, y - 2, W / 2 + 170, y - 2)


def goals_page(c, n):
    x0, x1 = frame(n)
    w = x1 - x0
    y = header(c, x0, x1, "My Sales Goals")
    rows = [("Monthly revenue target", 60), ("Quarterly target", 60), ("Why this matters to me", 120),
            ("Key accounts to win", 150), ("Skills to improve", 120)]
    for label, h in rows:
        boxed_label(c, x0, y, w, h, label)
        ruled(c, x0, y - 14, w, y - h)
        y -= h + 12


def daily_page(c, n):
    x0, x1 = frame(n)
    w = x1 - x0
    y = header(c, x0, x1, "Daily Sales Planner")
    # target strip
    cols = ["Calls", "Emails", "Meetings", "Proposals", "Closed"]
    cw = w / len(cols)
    for i, lbl in enumerate(cols):
        boxed_label(c, x0 + i * cw, y, cw - 4 if i < len(cols) - 1 else cw, 46, lbl)
        c.setFont("Sans", 7.5)
        c.setFillColor(LINE)
        c.drawString(x0 + i * cw + 6, y - 40, "Goal ____   Done ____")
    y -= 58
    half = (w - 10) / 2
    boxed_label(c, x0, y, half, 190, "Top 3 priorities")
    checklist(c, x0, y - 14, half, y - 190, 22)
    boxed_label(c, x0 + half + 10, y, half, 190, "Follow-ups due today")
    checklist(c, x0 + half + 10, y - 14, half, y - 190, 22)
    y -= 202
    # call table
    boxed_label(c, x0, y, w, y - BOTTOM - 120, "Call log")
    cols = [("Time", 0.10), ("Contact / Company", 0.34), ("Outcome", 0.32), ("Next step", 0.24)]
    cx = x0
    c.setFont("Sans-Bold", 7.5)
    c.setFillColor(INK)
    for lbl, frac in cols:
        c.drawString(cx + 5, y - 27, lbl)
        cx += w * frac
    table_bottom = BOTTOM + 120
    ruled(c, x0, y - 30, w, table_bottom, 19)
    cx = x0
    c.setStrokeColor(LINE)
    for _, frac in cols[:-1]:
        cx += w * frac
        c.line(cx, y - 14, cx, table_bottom)
    y = table_bottom - 8
    boxed_label(c, x0, y, w, y - BOTTOM, "Wins & lessons")
    ruled(c, x0, y - 14, w, BOTTOM)


def weekly_page(c, n):
    x0, x1 = frame(n)
    w = x1 - x0
    y = header(c, x0, x1, "Weekly Review")
    half = (w - 10) / 2
    stats = ["Total calls", "Meetings booked", "Deals closed", "Revenue won"]
    sw = w / 4
    for i, s in enumerate(stats):
        boxed_label(c, x0 + i * sw, y, sw - 4 if i < 3 else sw, 46, s)
    y -= 58
    for label in ["What worked", "What didn't"]:
        pass
    boxed_label(c, x0, y, half, 170, "What worked")
    ruled(c, x0, y - 14, half, y - 170)
    boxed_label(c, x0 + half + 10, y, half, 170, "What to change")
    ruled(c, x0 + half + 10, y - 14, half, y - 170)
    y -= 182
    boxed_label(c, x0, y, w, 200, "Pipeline: hottest deals")
    cols = [("Prospect", 0.32), ("Stage", 0.18), ("Value", 0.16), ("Next action", 0.34)]
    cx = x0
    c.setFont("Sans-Bold", 7.5)
    c.setFillColor(INK)
    for lbl, frac in cols:
        c.drawString(cx + 5, y - 27, lbl)
        cx += w * frac
    ruled(c, x0, y - 30, w, y - 200, 19)
    y -= 212
    boxed_label(c, x0, y, w, y - BOTTOM, "Focus for next week")
    checklist(c, x0, y - 14, w, BOTTOM, 22)


def contacts_page(c, n):
    x0, x1 = frame(n)
    w = x1 - x0
    y = header(c, x0, x1, "Prospect Contacts")
    block = (y - BOTTOM) / 5
    for i in range(5):
        top = y - i * block
        boxed_label(c, x0, top, w, block - 8, f"Prospect {i + 1}")
        c.setFont("Sans", 8)
        c.setFillColor(INK)
        fields = [("Name", "Company"), ("Phone", "Email"), ("Need / pain", "Budget"), ("Notes", "")]
        for r, (a, b) in enumerate(fields):
            yy = top - 30 - r * 19
            c.drawString(x0 + 6, yy, a + ":")
            c.setStrokeColor(LINE)
            if b:
                c.line(x0 + 70, yy - 2, x0 + w / 2 - 10, yy - 2)
                c.drawString(x0 + w / 2, yy, b + ":")
                c.line(x0 + w / 2 + 60, yy - 2, x1 - 6, yy - 2)
            else:
                c.line(x0 + 70, yy - 2, x1 - 6, yy - 2)


def build(path):
    c = canvas.Canvas(path, pagesize=(W, H))
    c.setTitle("Sales Call Log & Daily Planner")
    c.setAuthor("")
    pages = [title_page, None, goals_page]  # None = blank back of title page
    body = []
    # 12 weeks: 5 daily pages + 1 weekly review each = 72 pages
    for _ in range(12):
        body += [daily_page] * 5 + [weekly_page]
    pages += body
    while len(pages) < TOTAL_PAGES:
        pages.append(contacts_page)
    for n, fn in enumerate(pages, start=1):
        if fn is title_page:
            fn(c)
        elif fn is not None:
            fn(c, n)
        if n > 2:
            x0, x1 = frame(n)
            c.setFont("Sans", 7)
            c.setFillColor(LINE)
            (c.drawRightString if n % 2 else c.drawString)(x1 if n % 2 else x0, BOTTOM - 18, str(n))
        c.showPage()
    c.save()
    return len(pages)


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "sales-call-log-interior.pdf"
    print(out, build(out), "pages")
