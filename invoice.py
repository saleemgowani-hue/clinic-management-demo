"""
invoice.py
Generates a professional PDF invoice/receipt for a clinic bill using reportlab.
Kept in its own module so app.py stays focused on UI/navigation.
"""

from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A5
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

# NOTE: reportlab's base-14 fonts don't reliably render the Rupee glyph (₹),
# so invoices use "Rs." to guarantee correct rendering on every system.


def build_invoice_pdf(clinic, patient, bill) -> bytes:
    """
    clinic: dict-like with name, city, address, phone
    patient: dict-like with name, patient_code, age, gender, mobile
    bill: dict-like with id, consultation_fee, medicine_fee, other_charges,
          discount, total, payment_mode, paid_on
    Returns raw PDF bytes.
    """
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A5,
        topMargin=14 * mm, bottomMargin=14 * mm, leftMargin=14 * mm, rightMargin=14 * mm,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("ClinicTitle", parent=styles["Title"], fontSize=16, spaceAfter=2)
    sub_style = ParagraphStyle("ClinicSub", parent=styles["Normal"], fontSize=9, textColor=colors.grey)
    h2_style = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=12, spaceBefore=10, spaceAfter=4)
    normal = styles["Normal"]

    story = []
    story.append(Paragraph(clinic.get("name", "Clinic"), title_style))
    addr_line = ", ".join(filter(None, [clinic.get("address"), clinic.get("city")]))
    story.append(Paragraph(addr_line or "&nbsp;", sub_style))
    if clinic.get("phone"):
        story.append(Paragraph(f"Phone: {clinic['phone']}", sub_style))
    story.append(Spacer(1, 10))

    story.append(Paragraph("PAYMENT RECEIPT / INVOICE", h2_style))
    meta_table = Table(
        [
            ["Invoice No.", f"INV-{bill['id']:06d}", "Date", bill.get("paid_on", "-")],
        ],
        colWidths=[65, 90, 45, 90],
    )
    meta_table.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("TEXTCOLOR", (0, 0), (0, 0), colors.grey),
        ("TEXTCOLOR", (2, 0), (2, 0), colors.grey),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    story.append(meta_table)
    story.append(Spacer(1, 8))

    story.append(Paragraph("Patient Details", h2_style))
    story.append(Paragraph(
        f"<b>Name:</b> {patient.get('name', '-')} &nbsp;&nbsp; "
        f"<b>Code:</b> {patient.get('patient_code', '-')}<br/>"
        f"<b>Age/Gender:</b> {patient.get('age', '-') or '-'} / {patient.get('gender', '-') or '-'} &nbsp;&nbsp; "
        f"<b>Mobile:</b> {patient.get('mobile', '-') or '-'}",
        normal,
    ))
    story.append(Spacer(1, 10))

    story.append(Paragraph("Charges", h2_style))
    rows = [["Description", "Amount (Rs.)"]]
    rows.append(["Consultation Fee", f"{bill.get('consultation_fee', 0):,.2f}"])
    rows.append(["Medicine Fee", f"{bill.get('medicine_fee', 0):,.2f}"])
    rows.append(["Other Charges", f"{bill.get('other_charges', 0):,.2f}"])
    rows.append(["Discount", f"- {bill.get('discount', 0):,.2f}"])
    rows.append(["TOTAL", f"{bill.get('total', 0):,.2f}"])

    charge_table = Table(rows, colWidths=[190, 90])
    charge_table.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0284c7")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("LINEBELOW", (0, 0), (-1, 0), 0.5, colors.grey),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("LINEABOVE", (0, -1), (-1, -1), 0.75, colors.black),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(charge_table)
    story.append(Spacer(1, 10))

    story.append(Paragraph(f"<b>Payment Mode:</b> {bill.get('payment_mode', '-')}", normal))
    story.append(Spacer(1, 20))
    story.append(Paragraph(
        "<i>This is a computer-generated receipt and does not require a signature.</i>",
        ParagraphStyle("Footer", parent=styles["Normal"], fontSize=8, textColor=colors.grey),
    ))

    doc.build(story)
    pdf_bytes = buffer.getvalue()
    buffer.close()
    return pdf_bytes
