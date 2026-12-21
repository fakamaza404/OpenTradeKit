"""PDF export for structured trade documents (optional ReportLab dependency)."""

from pathlib import Path
from xml.sax.saxutils import escape

from .trade_documents import TradeDocument


def export_trade_document_pdf(
    document: TradeDocument,
    file_path: str | Path,
    *,
    font_path: str | Path | None = None,
) -> None:
    """Export a trade document as a printable PDF.

    Supply a licensed TrueType font path for scripts beyond ReportLab's
    built-in Helvetica character set. Font embedding rights remain the
    caller's responsibility.
    """
    if not isinstance(document, TradeDocument):
        raise ValueError("document must be a TradeDocument")
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    except ImportError as exc:
        raise ImportError(
            "PDF support requires reportlab. Install it with "
            'python -m pip install "opentradekit[pdf]".'
        ) from exc

    font_name = "Helvetica"
    bold_font_name = "Helvetica-Bold"
    if font_path is not None:
        path = Path(font_path)
        if not path.is_file():
            raise ValueError(f"font file does not exist: {path}")
        pdfmetrics.registerFont(TTFont("OpenTradeKitCustom", str(path)))
        font_name = bold_font_name = "OpenTradeKitCustom"

    titles = {
        "commercial_invoice": "COMMERCIAL INVOICE",
        "proforma_invoice": "PROFORMA INVOICE",
        "packing_list": "PACKING LIST",
    }
    title = titles[document.document_type]
    page_size = landscape(A4) if document.document_type == "packing_list" else A4
    page_width, _ = page_size
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="OTKTitle", parent=styles["Title"], fontName=bold_font_name,
        fontSize=17, leading=21, textColor=colors.HexColor("#244062"),
        alignment=1, spaceAfter=7 * mm,
    ))
    styles.add(ParagraphStyle(
        name="OTKBody", parent=styles["BodyText"], fontName=font_name,
        fontSize=8, leading=11,
    ))
    styles.add(ParagraphStyle(
        name="OTKSmall", parent=styles["BodyText"], fontName=font_name,
        fontSize=7, leading=9,
    ))
    styles.add(ParagraphStyle(
        name="OTKHeader", parent=styles["BodyText"], fontName=bold_font_name,
        fontSize=7, leading=9, textColor=colors.white,
    ))

    def p(value, style="OTKBody"):
        text = escape("" if value is None else str(value)).replace("\n", "<br/>")
        return Paragraph(text, styles[style])

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont(font_name, 7)
        canvas.setFillColor(colors.HexColor("#666666"))
        canvas.drawString(13 * mm, 8 * mm, f"{document.document_number} | {document.issue_date.isoformat()}")
        canvas.drawRightString(page_width - 13 * mm, 8 * mm, f"Page {doc.page}")
        canvas.restoreState()

    pdf = SimpleDocTemplate(
        str(file_path), pagesize=page_size,
        leftMargin=13*mm, rightMargin=13*mm,
        topMargin=13*mm, bottomMargin=16*mm,
        title=f"{title} {document.document_number}", author="OpenTradeKit",
    )
    story = [Paragraph(title, styles["OTKTitle"])]
    meta = [
        [p("Document number"), p(document.document_number), p("Issue date"), p(document.issue_date.isoformat())],
        [p("Seller"), p(document.seller.name), p("Buyer"), p(document.buyer.name)],
        [p("Seller address"), p(document.seller.address), p("Buyer address"), p(document.buyer.address)],
        [p("Seller country / tax ID"), p(f"{document.seller.country} / {document.seller.tax_id or '—'}"),
         p("Buyer country / tax ID"), p(f"{document.buyer.country} / {document.buyer.tax_id or '—'}")],
        [p("Currency"), p(document.currency), p("Shipment reference"), p(document.shipment_reference or "—")],
        [p("Incoterm"), p(document.incoterm_code or "—"), p("Named place"), p(document.named_place or "—")],
    ]
    if document.payment_terms or document.notes:
        meta.append([p("Payment terms"), p(document.payment_terms or "—"),
                     p("Notes"), p(document.notes or "—")])
    detail = Table(meta, colWidths=[32*mm, 53*mm, 32*mm, page_width-143*mm])
    detail.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (0,-1), colors.HexColor("#EAF0F6")),
        ("BACKGROUND", (2,0), (2,-1), colors.HexColor("#EAF0F6")),
        ("GRID", (0,0), (-1,-1), .35, colors.HexColor("#C7D2DE")),
        ("VALIGN", (0,0), (-1,-1), "TOP"),
        ("LEFTPADDING", (0,0), (-1,-1), 5),
        ("RIGHTPADDING", (0,0), (-1,-1), 5),
        ("TOPPADDING", (0,0), (-1,-1), 4),
        ("BOTTOMPADDING", (0,0), (-1,-1), 4),
    ]))
    story.extend([detail, Spacer(1, 6*mm)])

    if document.document_type == "packing_list":
        headers = ["No.", "Description", "Quantity", "Unit", "Packages", "Net kg", "Gross kg", "HS code", "Origin"]
        rows = [[p(x, "OTKHeader") for x in headers]]
        for i, item in enumerate(document.items, 1):
            rows.append([p(i, "OTKSmall"), p(item.description, "OTKSmall"),
                p(item.quantity, "OTKSmall"), p(item.unit, "OTKSmall"),
                p(item.packages if item.packages is not None else "—", "OTKSmall"),
                p(item.net_weight_kg if item.net_weight_kg is not None else "—", "OTKSmall"),
                p(item.gross_weight_kg if item.gross_weight_kg is not None else "—", "OTKSmall"),
                p(item.hs_code or "—", "OTKSmall"), p(item.country_of_origin or "—", "OTKSmall")])
            widths = [9*mm, 63*mm, 19*mm, 14*mm, 17*mm, 22*mm, 22*mm, 20*mm, 24*mm]
    else:
        headers = ["No.", "Description", "Quantity", "Unit", "Unit price", "Line total", "HS code", "Origin"]
        rows = [[p(x, "OTKHeader") for x in headers]]
        for i, item in enumerate(document.items, 1):
            rows.append([p(i, "OTKSmall"), p(item.description, "OTKSmall"),
                p(item.quantity, "OTKSmall"), p(item.unit, "OTKSmall"),
                p(f"{item.unit_price} {document.currency}", "OTKSmall"),
                p(f"{item.line_total} {document.currency}", "OTKSmall"),
                p(item.hs_code or "—", "OTKSmall"), p(item.country_of_origin or "—", "OTKSmall")])
            widths = [9*mm, 52*mm, 18*mm, 13*mm, 29*mm, 29*mm, 20*mm, 24*mm]

    lines = Table(rows, colWidths=widths, repeatRows=1)
    lines.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#244062")),
        ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, colors.HexColor("#F3F6F9")]),
        ("GRID", (0,0), (-1,-1), .35, colors.HexColor("#C7D2DE")),
        ("VALIGN", (0,0), (-1,-1), "TOP"),
        ("LEFTPADDING", (0,0), (-1,-1), 4),
        ("RIGHTPADDING", (0,0), (-1,-1), 4),
        ("TOPPADDING", (0,0), (-1,-1), 5),
        ("BOTTOMPADDING", (0,0), (-1,-1), 5),
    ]))
    story.extend([lines, Spacer(1, 5*mm)])

    if document.document_type == "packing_list":
        totals = [
            ("Total quantity", document.total_quantity),
            ("Total packages", document.total_packages if document.total_packages is not None else "Not fully provided"),
            ("Net weight (kg)", document.total_net_weight_kg if document.total_net_weight_kg is not None else "Not fully provided"),
            ("Gross weight (kg)", document.total_gross_weight_kg if document.total_gross_weight_kg is not None else "Not fully provided"),
        ]
    else:
        totals = [("Total quantity", document.total_quantity),
                  ("Invoice total", f"{document.total_amount} {document.currency}")]
    total_table = Table([[p(k), p(v)] for k,v in totals], colWidths=[48*mm, 65*mm], hAlign="RIGHT")
    total_table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (0,-1), colors.HexColor("#EAF0F6")),
        ("GRID", (0,0), (-1,-1), .35, colors.HexColor("#C7D2DE")),
        ("ALIGN", (1,0), (1,-1), "RIGHT"),
        ("VALIGN", (0,0), (-1,-1), "TOP"),
    ]))
    story.extend([total_table, Spacer(1, 7*mm),
        p("Prepared from supplied transaction data. Verify all details and applicable documentary requirements before use.", "OTKSmall")])
    pdf.build(story, onFirstPage=footer, onLaterPages=footer)
