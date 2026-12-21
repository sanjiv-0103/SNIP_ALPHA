import csv
import html
import io


def make_csv(rows):
    output=io.StringIO()
    writer=csv.writer(output)
    writer.writerow([
        "link_id",
        "slug",
        "title",
        "destination_url",
        "created_at",
        "click_count",
    ])
    for row in rows:
        writer.writerow([
            row.link_id,
            row.slug,
            row.title or "",
            row.destination_url,
            row.created_at.isoformat() if row.created_at else "",
            row.click_count,
        ])
    return output.getvalue().encode("utf-8")


def make_pdf(rows,start_date,end_date):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4,landscape
    from reportlab.lib.styles import ParagraphStyle,getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        LongTable,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        TableStyle,
    )

    output=io.BytesIO()
    styles=getSampleStyleSheet()
    body_style=ParagraphStyle(
        "ReportCell",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=7,
        leading=9,
    )

    def cell(value):
        text=str(value or "")
        text=text.encode("latin-1","replace").decode("latin-1")
        return Paragraph(html.escape(text),body_style)

    page_width,page_height=landscape(A4)
    document=SimpleDocTemplate(
        output,
        pagesize=(page_width,page_height),
        rightMargin=9*mm,
        leftMargin=9*mm,
        topMargin=10*mm,
        bottomMargin=10*mm,
        title="Snip click report",
    )
    headings=["Link ID","Short code","Link name","Destination URL","Created","Clicks"]
    data=[[cell(value) for value in headings]]
    for row in rows:
        data.append([
            cell(row.link_id),
            cell(row.slug),
            cell(row.title),
            cell(row.destination_url),
            cell(row.created_at.isoformat() if row.created_at else ""),
            cell(row.click_count),
        ])

    table=LongTable(
        data,
        colWidths=[18*mm,30*mm,43*mm,112*mm,42*mm,18*mm],
        repeatRows=1,
        hAlign="LEFT",
    )
    table.setStyle(TableStyle([
        ("BACKGROUND",(0,0),(-1,0),colors.HexColor("#4936c8")),
        ("TEXTCOLOR",(0,0),(-1,0),colors.white),
        ("GRID",(0,0),(-1,-1),0.25,colors.HexColor("#dce0e9")),
        ("VALIGN",(0,0),(-1,-1),"TOP"),
        ("ROWBACKGROUNDS",(0,1),(-1,-1),[
            colors.white,
            colors.HexColor("#f6f7fb"),
        ]),
        ("LEFTPADDING",(0,0),(-1,-1),4),
        ("RIGHTPADDING",(0,0),(-1,-1),4),
        ("TOPPADDING",(0,0),(-1,-1),4),
        ("BOTTOMPADDING",(0,0),(-1,-1),4),
    ]))
    document.build([
        Paragraph("Snip click report",styles["Title"]),
        Paragraph(
            f"Workspace links · {start_date.isoformat()} to {end_date.isoformat()}",
            styles["Normal"],
        ),
        Spacer(1,8*mm),
        table,
    ])
    return output.getvalue()


def render_report(file_format,rows,start_date,end_date):
    if file_format=="pdf":
        return make_pdf(rows,start_date,end_date)
    return make_csv(rows)
