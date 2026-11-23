"""AI Sales Prompt Pack PDF (A4). Usage: python prompt_pack.py [output.pdf]"""
import sys
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.colors import HexColor
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (BaseDocTemplate, Frame, PageTemplate, Paragraph, Spacer, PageBreak,
                                Table, TableStyle, KeepTogether, NextPageTemplate)
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.fonts import addMapping
from prompts_data import CATEGORIES, CONTEXT_BLOCK

D = "/usr/share/fonts/truetype/dejavu/"
pdfmetrics.registerFont(TTFont("Sans", D + "DejaVuSans.ttf"))
pdfmetrics.registerFont(TTFont("Sans-Bold", D + "DejaVuSans-Bold.ttf"))
pdfmetrics.registerFont(TTFont("Mono", D + "DejaVuSansMono.ttf"))
addMapping("Sans", 0, 0, "Sans")
addMapping("Sans", 1, 0, "Sans-Bold")

INK, ACCENT, TINT, MUTED = HexColor("#1F2A44"), HexColor("#2F6FED"), HexColor("#F1F4FA"), HexColor("#6B7385")
W, H = A4
title = ParagraphStyle("t", fontName="Sans-Bold", fontSize=30, leading=36, textColor=INK)
h1 = ParagraphStyle("h1", fontName="Sans-Bold", fontSize=20, leading=26, textColor=INK, spaceAfter=4)
h2 = ParagraphStyle("h2", fontName="Sans-Bold", fontSize=11, leading=15, textColor=INK)
body = ParagraphStyle("b", fontName="Sans", fontSize=10, leading=15, textColor=HexColor("#333333"), spaceAfter=6)
small = ParagraphStyle("s", parent=body, fontSize=8.5, textColor=MUTED)
prompt = ParagraphStyle("p", fontName="Mono", fontSize=8.6, leading=12.5, textColor=HexColor("#222222"))


def bracket(text):
    import re
    return re.sub(r"(\[[^\]]+\])", r'<font color="#2F6FED"><b>\1</b></font>', text)


def card(n, name, text):
    t = Table([[Paragraph(f'<font color="#2F6FED">#{n:03d}</font>  {name}', h2)],
               [Paragraph(bracket(text), prompt)]], colWidths=[W - 40 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 1), (-1, 1), TINT),
        ("LINEBEFORE", (0, 0), (0, -1), 2.5, ACCENT),
        ("LEFTPADDING", (0, 0), (-1, -1), 9), ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 1), (-1, 1), 9),
    ]))
    return KeepTogether([t, Spacer(1, 7)])


def on_page(c, doc):
    if doc.page == 1:
        c.setFillColor(INK)
        c.rect(0, 0, W, H, stroke=0, fill=1)
        return
    c.setFont("Sans", 8)
    c.setFillColor(MUTED)
    c.drawString(20 * mm, 12 * mm, "AI Sales Prompt Pack")
    c.drawRightString(W - 20 * mm, 12 * mm, str(doc.page))


def build(path):
    doc = BaseDocTemplate(path, pagesize=A4, title="AI Sales Prompt Pack", author="",
                          leftMargin=20 * mm, rightMargin=20 * mm, topMargin=20 * mm, bottomMargin=20 * mm)
    fr = Frame(20 * mm, 20 * mm, W - 40 * mm, H - 40 * mm, id="f")
    doc.addPageTemplates([PageTemplate("all", [fr], onPage=on_page)])
    total = sum(len(p) for _, p in CATEGORIES)
    white = ParagraphStyle("w", parent=title, textColor=HexColor("#FFFFFF"))
    whites = ParagraphStyle("ws", parent=body, fontSize=13, leading=20, textColor=HexColor("#C9D3EA"))
    s = [Spacer(1, 70 * mm), Paragraph("AI SALES<br/>PROMPT PACK", ParagraphStyle("big", parent=white, fontSize=40, leading=46)),
         Spacer(1, 8 * mm),
         Paragraph(f"{total} copy-paste prompts for ChatGPT, Claude &amp; Gemini to find leads, "
                   "book meetings, handle objections and close more deals.", whites),
         Spacer(1, 6 * mm),
         Paragraph("10 categories · works for B2B, B2C, agencies, freelancers &amp; small business", whites),
         PageBreak()]

    s += [Paragraph("How to use this pack", h1), Spacer(1, 4),
          Paragraph("<b>1. Paste the Context Block first.</b> Start every new chat by pasting the block below "
                    "with your details filled in. The AI then tailors every prompt to your business.", body),
          Table([[Paragraph(bracket(CONTEXT_BLOCK), prompt)]], colWidths=[W - 40 * mm],
                style=[("BACKGROUND", (0, 0), (-1, -1), TINT), ("LINEBEFORE", (0, 0), (0, -1), 2.5, ACCENT),
                       ("LEFTPADDING", (0, 0), (-1, -1), 9), ("TOPPADDING", (0, 0), (-1, -1), 8),
                       ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]),
          Spacer(1, 8),
          Paragraph("<b>2. Replace everything in <font color='#2F6FED'>[BRACKETS]</font>.</b> The more specific you "
                    "are, the better the output.", body),
          Paragraph("<b>3. Iterate.</b> Follow up with: <i>“Make it shorter”</i>, <i>“More casual”</i>, "
                    "<i>“Give me 5 more options”</i>, <i>“Rewrite for a CEO”</i>, <i>“Translate to Bahasa Malaysia / Chinese”</i>.", body),
          Paragraph("<b>4. Always check facts.</b> AI can invent numbers or claims. Use only real results "
                    "and never send anything you have not read.", body),
          Spacer(1, 10), Paragraph("Contents", h1)]
    n = 1
    rows = []
    for i, (cat, prompts) in enumerate(CATEGORIES, 1):
        rows.append([Paragraph(f"{i:02d}", h2), Paragraph(cat, body),
                     Paragraph(f"#{n:03d}–#{n + len(prompts) - 1:03d}", small)])
        n += len(prompts)
    s.append(Table(rows, colWidths=[14 * mm, 110 * mm, 40 * mm],
                   style=[("LINEBELOW", (0, 0), (-1, -1), 0.4, HexColor("#DDE2EC")),
                          ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    s.append(PageBreak())

    n = 1
    for i, (cat, prompts) in enumerate(CATEGORIES, 1):
        s += [Paragraph(f'<font color="#2F6FED">{i:02d}</font>  {cat}', h1), Spacer(1, 6)]
        for name, text in prompts:
            s.append(card(n, name, text))
            n += 1
        s.append(PageBreak())

    s += [Paragraph("Bonus: power follow-up phrases", h1), Spacer(1, 4)]
    for p in ["Ask me 5 questions about my business before you write anything.",
              "Critique this as a sceptical [JOB TITLE] would, then rewrite it.",
              "Give me 3 versions: safe, bold and very bold.",
              "Cut it to half the length without losing the key point.",
              "Turn this into a table / checklist / script.",
              "What am I missing? What would a top 1% salesperson do differently?"]:
        s.append(Paragraph("• " + bracket(p), body))
    s += [Spacer(1, 14), Paragraph("Licence", h2),
          Paragraph("Personal and single-business use. You may use the outputs commercially. "
                    "You may not resell or redistribute this pack.", small)]
    doc.build(s)
    return total


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "ai-sales-prompt-pack.pdf"
    print(out, build(out), "prompts")
