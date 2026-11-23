"""Sales CRM & Pipeline Tracker (.xlsx) - works in Excel and Google Sheets.

Sheets: Start Here, Settings, Leads, Pipeline Dashboard, Monthly.
Usage: python crm_tracker.py [output.xlsx]
"""
import sys
from datetime import date, timedelta
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.chart import BarChart, Reference

NAVY, TINT, WHITE = "1F2A44", "EEF1F6", "FFFFFF"
HDR = PatternFill("solid", fgColor=NAVY)
BAND = PatternFill("solid", fgColor=TINT)
THIN = Side(style="thin", color="C9CFDB")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
STAGES = ["New Lead", "Contacted", "Meeting Booked", "Proposal Sent", "Negotiation", "Won", "Lost"]
PROB = [0.05, 0.10, 0.25, 0.50, 0.75, 1.0, 0.0]
SOURCES = ["Referral", "LinkedIn", "Website", "Cold Call", "Cold Email", "Event", "Social Media", "Other"]
ROWS = 500


def head(ws, row, labels, widths=None):
    for i, lbl in enumerate(labels, 1):
        c = ws.cell(row=row, column=i, value=lbl)
        c.font = Font(bold=True, color=WHITE)
        c.fill = HDR
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = BOX
        if widths:
            ws.column_dimensions[c.column_letter].width = widths[i - 1]
    ws.row_dimensions[row].height = 30


def build(path):
    wb = Workbook()

    # Start Here
    s = wb.active
    s.title = "Start Here"
    s.sheet_view.showGridLines = False
    s.column_dimensions["B"].width = 100
    s["B2"] = "Sales CRM & Pipeline Tracker"
    s["B2"].font = Font(size=20, bold=True, color=NAVY)
    lines = [
        "How to use",
        "1. Settings tab: set your currency symbol and monthly revenue target. Edit stages/sources if you like.",
        "2. Leads tab: add one row per deal. Pick Stage and Source from the dropdowns.",
        "   Probability, Weighted Value, Days Open and Follow-up Status calculate automatically.",
        "3. Follow-ups that are overdue turn red; ones due today turn amber.",
        "4. Pipeline Dashboard: live totals, win rate, weighted forecast and a stage chart.",
        "5. Monthly tab: revenue won per month against your target.",
        "",
        "Tips",
        "• Update the Next Follow-up date every time you touch a deal; it keeps nothing from slipping.",
        "• Delete the sample rows (marked 'SAMPLE') before you start.",
        "• Google Sheets: File > Import > Upload this file. All formulas and dropdowns carry over.",
    ]
    for i, t in enumerate(lines, 4):
        s.cell(row=i, column=2, value=t).font = Font(bold=t in ("How to use", "Tips"), size=11,
                                                     color=NAVY if t in ("How to use", "Tips") else "333333")

    # Settings
    st = wb.create_sheet("Settings")
    st.column_dimensions["A"].width = 28
    st.column_dimensions["B"].width = 18
    st.column_dimensions["D"].width = 20
    st.column_dimensions["E"].width = 14
    st.column_dimensions["G"].width = 18
    st["A1"], st["B1"] = "Currency symbol", "$"
    st["A2"], st["B2"] = "Monthly revenue target", 20000
    for cell in ("A1", "A2"):
        st[cell].font = Font(bold=True)
    for cell in ("B1", "B2"):
        st[cell].fill = BAND
        st[cell].border = BOX
    st["D4"], st["E4"], st["G4"] = "Stage", "Win probability", "Lead source"
    for cell in ("D4", "E4", "G4"):
        st[cell].font = Font(bold=True, color=WHITE)
        st[cell].fill = HDR
    for i, (stg, p) in enumerate(zip(STAGES, PROB), 5):
        st.cell(row=i, column=4, value=stg).border = BOX
        pc = st.cell(row=i, column=5, value=p)
        pc.number_format = "0%"
        pc.border = BOX
        pc.fill = BAND
    for i, src in enumerate(SOURCES, 5):
        st.cell(row=i, column=7, value=src).border = BOX
    stage_rng = "Settings!$D$5:$D$11"
    prob_rng = "Settings!$E$5:$E$11"

    # Leads
    ld = wb.create_sheet("Leads")
    cols = ["Date Added", "Contact Name", "Company", "Email", "Phone", "Source", "Stage", "Deal Value",
            "Probability", "Weighted Value", "Last Contact", "Next Follow-up", "Follow-up Status",
            "Days Open", "Close Date", "Notes"]
    widths = [12, 20, 22, 26, 15, 14, 16, 13, 11, 14, 13, 14, 15, 10, 12, 40]
    head(ld, 1, cols, widths)
    ld.freeze_panes = "C2"
    ld.auto_filter.ref = f"A1:P{ROWS + 1}"
    today = date.today()
    samples = [
        ("Aisha Rahman", "Brightline Logistics", "Referral", "Proposal Sent", 8500, -2),
        ("Daniel Tan", "Kopi & Co", "LinkedIn", "Meeting Booked", 3200, 0),
        ("Priya Nair", "Nova Dental", "Website", "Won", 5400, None),
        ("Marcus Lee", "Peak Fitness", "Cold Email", "Contacted", 1800, 3),
        ("Sofia Garcia", "GreenLeaf Foods", "Event", "Negotiation", 12000, 1),
        ("Tom Becker", "Urban Print", "Cold Call", "Lost", 2500, None),
    ]
    for r in range(2, ROWS + 2):
        if r - 2 < len(samples):
            name, co, src, stg, val, fu = samples[r - 2]
            ld.cell(row=r, column=1, value=today - timedelta(days=10 + 4 * (r - 2)))
            ld.cell(row=r, column=2, value=name)
            ld.cell(row=r, column=3, value=co)
            ld.cell(row=r, column=4, value=name.split()[0].lower() + "@example.com")
            ld.cell(row=r, column=6, value=src)
            ld.cell(row=r, column=7, value=stg)
            ld.cell(row=r, column=8, value=val)
            ld.cell(row=r, column=11, value=today - timedelta(days=2))
            if fu is not None:
                ld.cell(row=r, column=12, value=today + timedelta(days=fu))
            if stg in ("Won", "Lost"):
                ld.cell(row=r, column=15, value=today - timedelta(days=1))
            ld.cell(row=r, column=16, value="SAMPLE - delete me")
        ld.cell(row=r, column=9, value=f'=IF(G{r}="","",IFERROR(INDEX({prob_rng},MATCH(G{r},{stage_rng},0)),""))')
        ld.cell(row=r, column=10, value=f'=IF(OR(H{r}="",I{r}=""),"",H{r}*I{r})')
        ld.cell(row=r, column=13, value=(
            f'=IF(OR(G{r}="Won",G{r}="Lost"),"Closed",IF(L{r}="","",'
            f'IF(L{r}<TODAY(),"OVERDUE",IF(L{r}=TODAY(),"Due today","Scheduled"))))'))
        ld.cell(row=r, column=14, value=f'=IF(A{r}="","",IF(O{r}<>"",O{r},TODAY())-A{r})')
        for col in (1, 11, 12, 15):
            ld.cell(row=r, column=col).number_format = "dd-mmm-yy"
        for col in (8, 10):
            ld.cell(row=r, column=col).number_format = "#,##0"
        ld.cell(row=r, column=9).number_format = "0%"
        for col in range(1, 17):
            ld.cell(row=r, column=col).border = BOX
    dv_stage = DataValidation(type="list", formula1=f"={stage_rng}", allow_blank=True)
    dv_src = DataValidation(type="list", formula1="=Settings!$G$5:$G$12", allow_blank=True)
    ld.add_data_validation(dv_stage)
    ld.add_data_validation(dv_src)
    dv_stage.add(f"G2:G{ROWS + 1}")
    dv_src.add(f"F2:F{ROWS + 1}")
    rng = f"M2:M{ROWS + 1}"
    ld.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=['"OVERDUE"'],
                                  fill=PatternFill("solid", fgColor="F8D7DA"), font=Font(bold=True, color="9B1C1C")))
    ld.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=['"Due today"'],
                                  fill=PatternFill("solid", fgColor="FFF3CD"), font=Font(bold=True, color="8A6100")))
    ld.conditional_formatting.add(f"A2:P{ROWS + 1}", FormulaRule(formula=['$G2="Won"'],
                                  fill=PatternFill("solid", fgColor="E3F4E8")))
    ld.conditional_formatting.add(f"A2:P{ROWS + 1}", FormulaRule(formula=['$G2="Lost"'],
                                  font=Font(color="8A8F99")))

    # Dashboard
    db = wb.create_sheet("Pipeline Dashboard", 1)
    db.sheet_view.showGridLines = False
    db.column_dimensions["A"].width = 2
    for col, wdt in zip("BCDEFG", [20, 12, 16, 18, 4, 22]):
        db.column_dimensions[col].width = wdt
    db["B2"] = "Pipeline Dashboard"
    db["B2"].font = Font(size=20, bold=True, color=NAVY)
    L = f"Leads!$G$2:$G${ROWS + 1}"
    V = f"Leads!$H$2:$H${ROWS + 1}"
    WV = f"Leads!$J$2:$J${ROWS + 1}"
    M = f"Leads!$M$2:$M${ROWS + 1}"
    cur = 'Settings!$B$1&" "&'
    kpis = [
        ("Open deals", f'=COUNTA({L})-COUNTIF({L},"Won")-COUNTIF({L},"Lost")', None),
        ("Open pipeline value", f'={cur}TEXT(SUM({V})-SUMIF({L},"Won",{V})-SUMIF({L},"Lost",{V}),"#,##0")', None),
        ("Weighted forecast", f'={cur}TEXT(SUM({WV})-SUMIF({L},"Won",{WV}),"#,##0")', None),
        ("Revenue won", f'={cur}TEXT(SUMIF({L},"Won",{V}),"#,##0")', None),
        ("Win rate", f'=IFERROR(COUNTIF({L},"Won")/(COUNTIF({L},"Won")+COUNTIF({L},"Lost")),0)', "0%"),
        ("Overdue follow-ups", f'=COUNTIF({M},"OVERDUE")', None),
        ("Due today", f'=COUNTIF({M},"Due today")', None),
    ]
    for i, (lbl, f, fmt) in enumerate(kpis, 4):
        a = db.cell(row=i, column=7 if False else 2, value=lbl)
        a.font = Font(bold=True, color=NAVY)
        a.fill = BAND
        a.border = BOX
        b = db.merge_cells(start_row=i, start_column=3, end_row=i, end_column=4)
        v = db.cell(row=i, column=3, value=f)
        v.font = Font(size=13, bold=True)
        v.alignment = Alignment(horizontal="right")
        v.border = BOX
        if fmt:
            v.number_format = fmt
        db.row_dimensions[i].height = 22
    db["B13"], db["C13"], db["D13"], db["E13"] = "Stage", "Deals", "Value", "Weighted"
    for cell in ("B13", "C13", "D13", "E13"):
        db[cell].font = Font(bold=True, color=WHITE)
        db[cell].fill = HDR
    for i in range(7):
        r = 14 + i
        db.cell(row=r, column=2, value=f"=Settings!D{5 + i}").border = BOX
        db.cell(row=r, column=3, value=f"=COUNTIF({L},B{r})").border = BOX
        d = db.cell(row=r, column=4, value=f"=SUMIF({L},B{r},{V})")
        e = db.cell(row=r, column=5, value=f"=SUMIF({L},B{r},{WV})")
        for c in (d, e):
            c.number_format = "#,##0"
            c.border = BOX
    ch = BarChart()
    ch.type = "bar"
    ch.title = "Pipeline value by stage"
    ch.style = 10
    ch.legend = None
    ch.add_data(Reference(db, min_col=4, min_row=13, max_row=20), titles_from_data=True)
    ch.set_categories(Reference(db, min_col=2, min_row=14, max_row=20))
    ch.y_axis.majorGridlines = None
    ch.height, ch.width = 8, 14
    db.add_chart(ch, "G4")

    # Monthly
    mo = wb.create_sheet("Monthly")
    head(mo, 1, ["Month", "Deals Won", "Revenue Won", "Target", "% of Target"], [14, 12, 16, 14, 13])
    year = today.year
    for i in range(12):
        r = i + 2
        mo.cell(row=r, column=1, value=date(year, i + 1, 1)).number_format = "mmm yyyy"
        start, end = f"A{r}", f"EOMONTH(A{r},0)"
        mo.cell(row=r, column=2, value=(f'=COUNTIFS(Leads!$G$2:$G${ROWS + 1},"Won",Leads!$O$2:$O${ROWS + 1},">="&{start},'
                                        f'Leads!$O$2:$O${ROWS + 1},"<="&{end})'))
        mo.cell(row=r, column=3, value=(f'=SUMIFS(Leads!$H$2:$H${ROWS + 1},Leads!$G$2:$G${ROWS + 1},"Won",'
                                        f'Leads!$O$2:$O${ROWS + 1},">="&{start},Leads!$O$2:$O${ROWS + 1},"<="&{end})'))
        mo.cell(row=r, column=4, value="=Settings!$B$2")
        mo.cell(row=r, column=5, value=f"=IFERROR(C{r}/D{r},0)").number_format = "0%"
        for c in (3, 4):
            mo.cell(row=r, column=c).number_format = "#,##0"
        for c in range(1, 6):
            mo.cell(row=r, column=c).border = BOX
    mo.conditional_formatting.add("E2:E13", CellIsRule(operator="greaterThanOrEqual", formula=["1"],
                                  fill=PatternFill("solid", fgColor="E3F4E8")))
    mc = BarChart()
    mc.title = "Revenue won vs target"
    mc.add_data(Reference(mo, min_col=3, max_col=4, min_row=1, max_row=13), titles_from_data=True)
    mc.set_categories(Reference(mo, min_col=1, min_row=2, max_row=13))
    mc.height, mc.width = 8, 18
    mo.add_chart(mc, "G2")

    wb.save(path)


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "sales-crm-tracker.xlsx"
    build(out)
    print(out)
