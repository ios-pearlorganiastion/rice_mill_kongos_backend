import os
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import inch
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, KeepTogether, HRFlowable
)
from reportlab.pdfgen import canvas

class NumberedCanvas(canvas.Canvas):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_page_decorations(num_pages)
            super().showPage()
        super().save()

    def draw_page_decorations(self, page_count):
        self.saveState()
        self.setFont("Helvetica-Bold", 8)
        self.setFillColor(colors.HexColor("#475569"))
        
        # Header (pages > 1)
        if self._pageNumber > 1:
            self.drawString(36, 808, "Kongos Rice Mill CRM | Tier 2 Process & Workflow Architecture Specification")
            self.drawRightString(559, 808, "November 2026")
            self.setStrokeColor(colors.HexColor("#CBD5E1"))
            self.setLineWidth(0.6)
            self.line(36, 802, 559, 802)

        # Footer (all pages)
        self.setStrokeColor(colors.HexColor("#CBD5E1"))
        self.setLineWidth(0.6)
        self.line(36, 34, 559, 34)
        
        self.setFont("Helvetica", 7.5)
        self.drawString(36, 23, "CONFIDENTIAL & PROPRIETARY — KONGOS RICE MILL CRM SYSTEM")
        page_text = f"Page {self._pageNumber} of {page_count}"
        self.drawRightString(559, 23, page_text)
        self.restoreState()


def create_tier2_pdf(output_path: str):
    doc = SimpleDocTemplate(
        output_path,
        pagesize=A4,
        leftMargin=36,
        rightMargin=36,
        topMargin=40,
        bottomMargin=42
    )

    styles = getSampleStyleSheet()
    
    # Palette
    c_primary = colors.HexColor("#0F172A")    # Slate 900
    c_navy = colors.HexColor("#1E3A8A")       # Blue 900
    c_teal = colors.HexColor("#0D9488")       # Teal 600
    c_amber = colors.HexColor("#D97706")      # Amber 600
    c_red = colors.HexColor("#DC2626")        # Red 600
    c_green = colors.HexColor("#16A34A")      # Green 600
    c_border = colors.HexColor("#CBD5E1")     # Slate 300
    c_bg_light = colors.HexColor("#F8FAFC")   # Slate 50
    c_card_bg = colors.HexColor("#F1F5F9")    # Slate 100

    title_style = ParagraphStyle(
        'DocTitle',
        parent=styles['Heading1'],
        fontName='Helvetica-Bold',
        fontSize=18,
        leading=22,
        textColor=c_navy,
        spaceAfter=2
    )

    subtitle_style = ParagraphStyle(
        'DocSubtitle',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=10,
        leading=14,
        textColor=c_teal,
        spaceAfter=6
    )

    meta_style = ParagraphStyle(
        'DocMeta',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8,
        leading=11,
        textColor=colors.HexColor("#475569")
    )

    h1_style = ParagraphStyle(
        'Heading1_Custom',
        parent=styles['Heading2'],
        fontName='Helvetica-Bold',
        fontSize=11.5,
        leading=15,
        textColor=c_navy,
        spaceBefore=8,
        spaceAfter=4,
        keepWithNext=True
    )

    body_style = ParagraphStyle(
        'Body_Custom',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8,
        leading=11.5,
        textColor=c_primary,
        spaceAfter=4
    )

    callout_style = ParagraphStyle(
        'CalloutText',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=7.8,
        leading=11,
        textColor=colors.HexColor("#1E293B")
    )

    tbl_hdr = ParagraphStyle(
        'TableHdr',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=7.8,
        leading=10,
        textColor=colors.white
    )

    tbl_cell = ParagraphStyle(
        'TableCell',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=7.5,
        leading=10,
        textColor=c_primary
    )

    tbl_cell_bold = ParagraphStyle(
        'TableCellBold',
        parent=tbl_cell,
        fontName='Helvetica-Bold'
    )

    tbl_cell_code = ParagraphStyle(
        'TableCellCode',
        parent=tbl_cell,
        fontName='Courier',
        fontSize=7,
        leading=9
    )

    story = []

    # =========================================================================
    # PAGE 1: TITLE, EXECUTIVE RULES & PHYSICAL ARRIVAL (TIER 1 RECAP)
    # =========================================================================
    story.append(Paragraph("Tier 2 Process & Inward Workflow Architecture", title_style))
    story.append(Paragraph("Material Receiving, Weighment & Invoicing System | Kongos Rice Mill CRM", subtitle_style))
    
    meta_text = (
        "<b>Document Version:</b> 2.0 (Post-Client Confirmation) &nbsp;|&nbsp; "
        "<b>Date:</b> November 2026 &nbsp;|&nbsp; "
        "<b>Platforms:</b> FastAPI Backend, PostgreSQL DB, React/Mobile CRM"
    )
    story.append(Paragraph(meta_text, meta_style))
    story.append(Spacer(1, 4))
    story.append(HRFlowable(width="100%", thickness=1.2, color=c_navy, spaceAfter=6))

    story.append(Paragraph("1. Executive Summary & Confirmed Business Rules", h1_style))
    story.append(Paragraph(
        "This specification documents the complete operational lifecycle for raw material inward (Paddy) "
        "at Kongos Rice Mill. The design seamlessly integrates physical truck arrival with two commercial paths: "
        "<b>Government Tender</b> and <b>Private Vendor Procurement</b>. "
        "All controls incorporate the five core client rules confirmed in November 2026:",
        body_style
    ))
    story.append(Spacer(1, 2))

    rules_data = [
        [
            Paragraph("Parameter", tbl_hdr),
            Paragraph("Client Decision", tbl_hdr),
            Paragraph("Operational Impact & System Behavior", tbl_hdr)
        ],
        [
            Paragraph("<b>1. Weight & Price Units</b>", tbl_cell),
            Paragraph("<font color='#0D9488'><b>Strictly KG & Rs./kg</b></font>", tbl_cell_bold),
            Paragraph("All weighments (Gross, Tare, Net, Bata) are stored strictly in <b>kilograms (kg)</b>. Rates are strictly <b>Rs. per kg</b>. Eliminates quintal conversion ambiguity.", tbl_cell)
        ],
        [
            Paragraph("<b>2. Labor Rate Authority</b>", tbl_cell),
            Paragraph("<font color='#1E3A8A'><b>Owner, Supervisor & Accounts</b></font>", tbl_cell_bold),
            Paragraph("All three roles can configure and adjust the internal bag handling rates (High-Let Rate & Low-Let Rate). Supervisor enters bag counts on the field during godown unloading.", tbl_cell)
        ],
        [
            Paragraph("<b>3. Shortage / Excess Alert</b>", tbl_cell),
            Paragraph("<font color='#DC2626'><b>Visual Alert (Mandatory)</b></font>", tbl_cell_bold),
            Paragraph("For Govt Tender, if <code>Net Weight &lt; Challan Quantity</code>, an active Red Shortage Warning is displayed. If <code>Net Weight &gt; Challan</code>, a Yellow Excess Banner is triggered.", tbl_cell)
        ],
        [
            Paragraph("<b>4. Bata Katauti Calculation</b>", tbl_cell),
            Paragraph("<font color='#D97706'><b>Manual Inspector Entry</b></font>", tbl_cell_bold),
            Paragraph("No rigid automated moisture-to-bata formula. The Quality Inspector inspects grain moisture% and product ratio%, then manually enters <b>Bata 1 (kg)</b> and <b>Bata 2 (kg)</b> deductions.", tbl_cell)
        ],
        [
            Paragraph("<b>5. Invoice Adjustments</b>", tbl_cell),
            Paragraph("<font color='#16A34A'><b>Full Accounts Edit Access</b></font>", tbl_cell_bold),
            Paragraph("Invoices are not rigid or auto-locked. The <b>Accounts</b> role retains full override access to adjust weights, bag counts, labor rates, bata deductions, and payable totals before final payout.", tbl_cell)
        ]
    ]

    t_rules = Table(rules_data, colWidths=[105, 120, 298])
    t_rules.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), c_navy),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('GRID', (0, 0), (-1, -1), 0.5, c_border),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, c_bg_light]),
        ('TOPPADDING', (0, 0), (-1, -1), 3.5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3.5),
    ]))
    story.append(t_rules)
    story.append(Spacer(1, 6))

    story.append(Paragraph("2. Physical Arrival & Tier 1 Pre-Requisites (Already in Code)", h1_style))
    story.append(Paragraph(
        "Before Tier 2 operations take place, the truck undergoes three baseline entry milestones already "
        "operational in the codebase (<code>app/staff/inward_workflow_router.py</code>):",
        body_style
    ))
    story.append(Spacer(1, 2))

    tier1_steps = [
        [
            Paragraph("Step #", tbl_hdr),
            Paragraph("Physical Location & Action", tbl_hdr),
            Paragraph("Actor / Role", tbl_hdr),
            Paragraph("Data Captured & System Status", tbl_hdr)
        ],
        [
            Paragraph("<b>Step 1</b>", tbl_cell_bold),
            Paragraph("<b>Weighbridge Inward Registration</b><br/>Truck stops on weighbridge outside mill.", tbl_cell),
            Paragraph("Weighbridge Operator", tbl_cell),
            Paragraph("• Vehicle No, Driver Name & Mobile<br/>• Procurement Channel (Govt Tender vs Private)<br/>• <b>Tier 1 Gross Weight (kg)</b><br/>• Status: <code>REGISTERED</code>", tbl_cell)
        ],
        [
            Paragraph("<b>Step 2</b>", tbl_cell_bold),
            Paragraph("<b>Gate Guard Inward Verification</b><br/>Physical inspection at mill gate.", tbl_cell),
            Paragraph("Gate Guard", tbl_cell),
            Paragraph("• Validates token against registered vehicle<br/>• Verifies transporter & physical arrival<br/>• Status: <code>GATE_ENTRY_COMPLETED</code>", tbl_cell)
        ],
        [
            Paragraph("<b>Step 3</b>", tbl_cell_bold),
            Paragraph("<b>Supervisor Mandi Note</b><br/>Mandi source documentation.", tbl_cell),
            Paragraph("Mill Supervisor", tbl_cell),
            Paragraph("• Records Mandi Name & sourcing origin<br/>• Verifies material class (Paddy)<br/>• Status: <code>SUPERVISOR_UPDATED</code>", tbl_cell)
        ]
    ]

    t_tier1 = Table(tier1_steps, colWidths=[45, 145, 105, 228])
    t_tier1.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), c_teal),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('GRID', (0, 0), (-1, -1), 0.5, c_border),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, c_bg_light]),
        ('TOPPADDING', (0, 0), (-1, -1), 3.5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3.5),
    ]))
    story.append(t_tier1)
    story.append(Spacer(1, 6))

    callout_box = [
        [Paragraph(
            "<b>Key Workflow Transition Point:</b> Once the Supervisor submits the Mandi Note "
            "(<code>SUPERVISOR_UPDATED</code>), the truck is physically inside the mill premises. "
            "At this exact juncture, <b>Tier 2 Processing commences</b> based on the truck's procurement channel.",
            callout_style
        )]
    ]
    t_callout = Table(callout_box, colWidths=[523])
    t_callout.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), c_card_bg),
        ('BOX', (0, 0), (-1, -1), 1, c_teal),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ('RIGHTPADDING', (0, 0), (-1, -1), 8),
    ]))
    story.append(t_callout)

    # =========================================================================
    # PAGE 2: FLOW 4A - GOVERNMENT TENDER COMPLETE FLOW & WORKED EXAMPLE
    # =========================================================================
    story.append(PageBreak())

    story.append(Paragraph("3. Flow 4A: Government Tender (Tier 2 Detailed Workflow)", h1_style))
    story.append(Paragraph(
        "For Government Tender paddy, there is no quality deduction (no Bata) applied at the mill weighbridge, "
        "as procurement is conducted under formal tender allocation. The core requirements are godown unloading labor, "
        "empty truck weighment, shortage verification against the official challan, and billing.",
        body_style
    ))
    story.append(Spacer(1, 4))

    govt_steps = [
        [
            Paragraph("Stage & Step", tbl_hdr),
            Paragraph("Physical & System Operation", tbl_hdr),
            Paragraph("Role Involved", tbl_hdr),
            Paragraph("Formulas & Output Produced", tbl_hdr)
        ],
        [
            Paragraph("<b>Stage 1</b><br/>Godown Unloading", tbl_cell_bold),
            Paragraph("Truck drives to designated godown. Supervisor supervises internal unloading (no external vendor).", tbl_cell),
            Paragraph("Godown Supervisor", tbl_cell),
            Paragraph("Supervisor counts & enters:<br/>• <b>High-Let Bags</b> (e.g. 150)<br/>• <b>Low-Let Bags</b> (e.g. 50)", tbl_cell)
        ],
        [
            Paragraph("<b>Stage 2</b><br/>Invoice 1 Generation", tbl_cell_bold),
            Paragraph("System pulls internal bag handling rates and computes total labor cost.", tbl_cell),
            Paragraph("System / Accounts", tbl_cell),
            Paragraph("<b>Labor Amount</b> = (High-Let Bags × High-Let Rate) + (Low-Let Bags × Low-Let Rate)<br/><b>Invoice 1 (Labor Invoice)</b> prepared.", tbl_cell)
        ],
        [
            Paragraph("<b>Stage 3</b><br/>Tier 2 Weighing", tbl_cell_bold),
            Paragraph("Unloaded (empty) truck returns to weighbridge to record Tare Weight.", tbl_cell),
            Paragraph("Weighbridge Operator", tbl_cell),
            Paragraph("Captures: <b>Tier 2 Tare Weight (kg)</b>.<br/>Generates Tare Slip.<br/>Status: <code>TARE_WEIGHED</code>", tbl_cell)
        ],
        [
            Paragraph("<b>Stage 4</b><br/>Net Weight & Shortage Alert", tbl_cell_bold),
            Paragraph("Net weight is computed and cross-checked against Challan Quantity from Step 1.", tbl_cell),
            Paragraph("System Automated", tbl_cell),
            Paragraph("<b>Net Weight</b> = Tier 1 Gross - Tier 2 Tare.<br/>"
                      "• If Net &lt; Challan: <font color='#DC2626'><b>RED SHORTAGE ALERT</b></font><br/>"
                      "• If Net &gt; Challan: <font color='#D97706'><b>YELLOW EXCESS ALERT</b></font><br/>"
                      "• If Equal: <font color='#16A34A'><b>GREEN MATCH BADGE</b></font>", tbl_cell)
        ],
        [
            Paragraph("<b>Stage 5</b><br/>Invoice 2 Generation", tbl_cell_bold),
            Paragraph("Material cost invoice is prepared based on actual received net weight and tender price.", tbl_cell),
            Paragraph("Accounts / Supervisor", tbl_cell),
            Paragraph("<b>Total Cost</b> = Net Weight (kg) × Tender Price (Rs./kg).<br/><b>Invoice 2 (Material Cost Invoice)</b> created.", tbl_cell)
        ],
        [
            Paragraph("<b>Stage 6</b><br/>Accounts Settlement", tbl_cell_bold),
            Paragraph("Accounts reviews both invoices, edits any discrepancy if required, and finalizes.", tbl_cell),
            Paragraph("Accounts Executive", tbl_cell),
            Paragraph("Full editing allowed on all parameters.<br/>Status: <code>INWARD_COMPLETED</code>", tbl_cell)
        ]
    ]

    t_govt = Table(govt_steps, colWidths=[80, 160, 95, 188])
    t_govt.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), c_navy),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('GRID', (0, 0), (-1, -1), 0.5, c_border),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, c_bg_light]),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    story.append(t_govt)
    story.append(Spacer(1, 10))

    # Worked Example Box - Govt
    ex_govt = [
        [Paragraph("<b>Government Tender Worked Example (Illustrative Real-World Figures):</b>", tbl_cell_bold)],
        [Paragraph(
            "• <b>Challan Declared Quantity:</b> 30,500 kg &nbsp;|&nbsp; <b>Tender Price:</b> Rs. 22.00 per kg<br/>"
            "• <b>Tier 1 Gross Weight (Loaded):</b> 42,000 kg &nbsp;|&nbsp; <b>Tier 2 Tare Weight (Empty):</b> 12,000 kg<br/>"
            "• <b>Actual Net Weight Received:</b> 42,000 kg - 12,000 kg = <b>30,000 kg</b><br/>"
            "• <font color='#DC2626'><b>SHORTAGE ALERT TRIGGERED:</b></font> 30,000 kg (Actual) vs 30,500 kg (Challan) = <b>Shortage of 500 kg (-1.64%)</b><br/>"
            "• <b>Godown Unloading Labor:</b> 150 High-Let @ Rs. 15 + 50 Low-Let @ Rs. 5 = Rs. 2,250 + Rs. 250 = <b>Rs. 2,500 (Invoice 1)</b><br/>"
            "• <b>Material Cost Payable:</b> 30,000 kg × Rs. 22.00/kg = <b>Rs. 6,60,000 (Invoice 2)</b>",
            callout_style
        )]
    ]
    t_ex_govt = Table(ex_govt, colWidths=[523])
    t_ex_govt.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor("#FEF2F2")),
        ('BOX', (0, 0), (-1, -1), 1, c_red),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ('RIGHTPADDING', (0, 0), (-1, -1), 8),
    ]))
    story.append(t_ex_govt)

    # =========================================================================
    # PAGE 3: FLOW 4B - PRIVATE VENDOR COMPLETE FLOW & WORKED EXAMPLE
    # =========================================================================
    story.append(PageBreak())

    story.append(Paragraph("4. Flow 4B: Private Vendor (Tier 2 Detailed Workflow)", h1_style))
    story.append(Paragraph(
        "Private vendor procurement incorporates two independent Quality Checks (Moisture % and Product Ratio %) "
        "conducted before and after unloading. Wazan deductions (Bata 1 & Bata 2) are manually assessed by the inspector.",
        body_style
    ))
    story.append(Spacer(1, 4))

    pvt_steps = [
        [
            Paragraph("Stage & Step", tbl_hdr),
            Paragraph("Physical & System Operation", tbl_hdr),
            Paragraph("Role Involved", tbl_hdr),
            Paragraph("Formulas & Output Produced", tbl_hdr)
        ],
        [
            Paragraph("<b>Stage 1</b><br/>Tier 1 QC & Bata 1", tbl_cell_bold),
            Paragraph("Following Mandi Note, Quality Inspector draws grain sample from loaded truck.", tbl_cell),
            Paragraph("Quality Inspector", tbl_cell),
            Paragraph("Inspector records:<br/>• <b>Tier 1 Moisture %</b> (e.g. 17.50%)<br/>• <b>Tier 1 Ratio %</b> (e.g. 68.25%)<br/>• <b>Manual Bata 1 (kg)</b> (e.g. 150 kg deduction)", tbl_cell)
        ],
        [
            Paragraph("<b>Stage 2</b><br/>Godown Unloading & Invoice 1", tbl_cell_bold),
            Paragraph("Truck is unloaded at godown by supervisor. Labor invoice generated identically.", tbl_cell),
            Paragraph("Supervisor & Accounts", tbl_cell),
            Paragraph("• Enters High-Let & Low-Let bag counts.<br/>• <b>Invoice 1 (Labor Invoice)</b> generated.<br/>Status: <code>GODOWN_UNLOADED</code>", tbl_cell)
        ],
        [
            Paragraph("<b>Stage 3</b><br/>Tier 2 Weighing", tbl_cell_bold),
            Paragraph("Empty truck is weighed on weighbridge to record Tare weight.", tbl_cell),
            Paragraph("Weighbridge Operator", tbl_cell),
            Paragraph("Captures: <b>Tier 2 Tare Weight (kg)</b>.<br/>Status: <code>TARE_WEIGHED</code>", tbl_cell)
        ],
        [
            Paragraph("<b>Stage 4</b><br/>Tier 2 QC & Bata 2", tbl_cell_bold),
            Paragraph("Inspector conducts secondary check on unloaded stock/remaining grain.", tbl_cell),
            Paragraph("Quality Inspector", tbl_cell),
            Paragraph("Inspector records:<br/>• <b>Tier 2 Moisture %</b> (e.g. 17.10%)<br/>• <b>Tier 2 Ratio %</b> (e.g. 68.75%)<br/>• <b>Manual Bata 2 (kg)</b> (e.g. 100 kg deduction)", tbl_cell)
        ],
        [
            Paragraph("<b>Stage 5</b><br/>Display Averages & Final Net Weight", tbl_cell_bold),
            Paragraph("System displays average quality parameters and computes final billable net weight.", tbl_cell),
            Paragraph("System Automated", tbl_cell),
            Paragraph("• <b>Avg Moisture</b> = (T1 Moist + T2 Moist) / 2 [Display]<br/>"
                      "• <b>Avg Ratio</b> = (T1 Ratio + T2 Ratio) / 2 [Display]<br/>"
                      "• <b>Final Net Weight</b> = Tier 1 - Tier 2 - Bata 1 - Bata 2", tbl_cell)
        ],
        [
            Paragraph("<b>Stage 6</b><br/>Invoice 2 Generation & Settlement", tbl_cell_bold),
            Paragraph("Vendor / Driver commercial invoice prepared. Accounts verifies and approves payout.", tbl_cell),
            Paragraph("Accounts Executive", tbl_cell),
            Paragraph("<b>Net Payable</b> = Final Net Weight × Purchase Price.<br/>"
                      "<b>Invoice 2 (Vendor Invoice)</b> generated with full editability.", tbl_cell)
        ]
    ]

    t_pvt = Table(pvt_steps, colWidths=[80, 160, 95, 188])
    t_pvt.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), c_teal),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('GRID', (0, 0), (-1, -1), 0.5, c_border),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, c_bg_light]),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    story.append(t_pvt)
    story.append(Spacer(1, 10))

    # Worked Example Box - Private
    ex_pvt = [
        [Paragraph("<b>Private Vendor Worked Example (Illustrative Real-World Figures):</b>", tbl_cell_bold)],
        [Paragraph(
            "• <b>Tier 1 QC:</b> Moisture = 17.50%, Ratio = 68.25% &nbsp;->&nbsp; <b>Manual Bata 1 = 150 kg</b><br/>"
            "• <b>Tier 2 QC:</b> Moisture = 17.10%, Ratio = 68.75% &nbsp;->&nbsp; <b>Manual Bata 2 = 100 kg</b><br/>"
            "• <b>Display Averages:</b> Average Moisture = <b>17.30%</b>, Average Ratio = <b>68.50%</b> (Informational Only)<br/>"
            "• <b>Weighbridge Weights:</b> Tier 1 Gross = 42,000 kg, Tier 2 Tare = 12,000 kg<br/>"
            "• <b>Final Billable Net Weight:</b> 42,000 - 12,000 - 150 (Bata 1) - 100 (Bata 2) = <b>29,750 kg</b><br/>"
            "• <b>Purchase Price:</b> Rs. 22.00 per kg &nbsp;->&nbsp; <b>Net Payable:</b> 29,750 kg × Rs. 22.00 = <b>Rs. 6,54,500 (Invoice 2)</b><br/>"
            "• <b>Unloading Labor:</b> 150 High-Let @ Rs. 15 + 50 Low-Let @ Rs. 5 = <b>Rs. 2,500 (Invoice 1)</b>",
            callout_style
        )]
    ]
    t_ex_pvt = Table(ex_pvt, colWidths=[523])
    t_ex_pvt.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor("#F0FDF4")),
        ('BOX', (0, 0), (-1, -1), 1, c_green),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ('RIGHTPADDING', (0, 0), (-1, -1), 8),
    ]))
    story.append(t_ex_pvt)

    # =========================================================================
    # PAGE 4: INVOICES SPECIFICATION, RBAC & TECHNICAL BLUEPRINT
    # =========================================================================
    story.append(PageBreak())

    story.append(Paragraph("5. Invoices Structure & Accounts Editability Model", h1_style))
    story.append(Paragraph(
        "Under the client's manual invoice operating rule, system invoices serve as intelligent pre-populated drafts. "
        "The system never hard-locks an invoice against reasonable manual business corrections.",
        body_style
    ))
    story.append(Spacer(1, 2))

    inv_comparison = [
        [
            Paragraph("Document Feature", tbl_hdr),
            Paragraph("Invoice 1: Unloading Labor Invoice", tbl_hdr),
            Paragraph("Invoice 2: Material / Vendor Invoice", tbl_hdr)
        ],
        [
            Paragraph("<b>Purpose & Scope</b>", tbl_cell_bold),
            Paragraph("Records internal godown unloading charges payable to the labor group/supervisor.", tbl_cell),
            Paragraph("Records total purchase liability / payment payable to the vendor or driver.", tbl_cell)
        ],
        [
            Paragraph("<b>Trigger Point</b>", tbl_cell_bold),
            Paragraph("Immediately after Godown Unloading bag counts are submitted.", tbl_cell),
            Paragraph("After Tier 2 Tare Weighment and Final QC/Shortage evaluation.", tbl_cell)
        ],
        [
            Paragraph("<b>Core Line Items</b>", tbl_cell_bold),
            Paragraph("• High-Let Bags Count & Rate per bag<br/>• Low-Let Bags Count & Rate per bag<br/>• Total Labor Amount (Rs.)", tbl_cell),
            Paragraph("• Tier 1 Gross & Tier 2 Tare Weights (kg)<br/>• Bata 1 & Bata 2 Deductions (Private only)<br/>• Net Weight (kg)<br/>• Price per kg (Rs.)<br/>• Total Cost / Net Payable (Rs.)", tbl_cell)
        ],
        [
            Paragraph("<b>Alert Badges</b>", tbl_cell_bold),
            Paragraph("None (Internal Cost Record).", tbl_cell),
            Paragraph("<b>Govt Tender:</b> Shortage / Excess vs Challan.<br/><b>Private:</b> Average Moisture% and Ratio% summary.", tbl_cell)
        ],
        [
            Paragraph("<b>Editable Fields (Accounts)</b>", tbl_cell_bold),
            Paragraph("High-Let Bags, Low-Let Bags, High-Let Rate, Low-Let Rate, Payee Name, Remarks.", tbl_cell),
            Paragraph("Tare Weight override, Bata 1, Bata 2, Rate per kg, Net Weight override, Final Total.", tbl_cell)
        ]
    ]

    t_inv = Table(inv_comparison, colWidths=[110, 205, 208])
    t_inv.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), c_navy),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('GRID', (0, 0), (-1, -1), 0.5, c_border),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, c_bg_light]),
        ('TOPPADDING', (0, 0), (-1, -1), 3),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
    ]))
    story.append(t_inv)
    story.append(Spacer(1, 4))

    story.append(Paragraph("6. Role-Based Access Control (RBAC) & Technical Blueprint", h1_style))
    story.append(Paragraph(
        "To ensure operational accountability, system roles and REST endpoints are strictly defined:",
        body_style
    ))
    story.append(Spacer(1, 2))

    rbac_data = [
        [
            Paragraph("Role", tbl_hdr),
            Paragraph("Allowed Operations & Permissions", tbl_hdr),
            Paragraph("Restricted Operations", tbl_hdr)
        ],
        [
            Paragraph("<b>Owner / Admin</b>", tbl_cell_bold),
            Paragraph("Master permissions. Configure labor rates, view alerts, edit invoices, approve payments, and view analytics.", tbl_cell),
            Paragraph("None (Full Access).", tbl_cell)
        ],
        [
            Paragraph("<b>Accounts</b>", tbl_cell_bold),
            Paragraph("Configure labor rates, view shortage alerts, review and edit Invoice 1 & Invoice 2, issue payout vouchers, and finalize inward entries.", tbl_cell),
            Paragraph("Cannot enter gate verification or weighbridge tare weighment directly.", tbl_cell)
        ],
        [
            Paragraph("<b>Supervisor</b>", tbl_cell_bold),
            Paragraph("Enter Mandi Note, submit godown bag counts (High-Let / Low-Let), update labor rates in system, and view Invoice 1.", tbl_cell),
            Paragraph("Cannot edit final commercial purchase prices or delete finalized invoices.", tbl_cell)
        ],
        [
            Paragraph("<b>Weighbridge</b>", tbl_cell_bold),
            Paragraph("Performs Tier 1 Gross Weighment and Tier 2 Tare Weighment. Prints computer slips.", tbl_cell),
            Paragraph("Cannot modify bag counts, quality bata, or billing prices.", tbl_cell)
        ],
        [
            Paragraph("<b>Quality Inspector</b>", tbl_cell_bold),
            Paragraph("Conducts Tier 1 & Tier 2 quality checks. Enters moisture %, ratio %, and manual Bata 1 & Bata 2 deductions.", tbl_cell),
            Paragraph("Cannot modify truck weights, bag counts, or labor invoices.", tbl_cell)
        ]
    ]

    t_rbac = Table(rbac_data, colWidths=[95, 260, 168])
    t_rbac.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), c_teal),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('GRID', (0, 0), (-1, -1), 0.5, c_border),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, c_bg_light]),
        ('TOPPADDING', (0, 0), (-1, -1), 3),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
    ]))
    story.append(t_rbac)
    story.append(Spacer(1, 4))

    api_data = [
        [
            Paragraph("HTTP & Endpoint URL", tbl_hdr),
            Paragraph("Target Role", tbl_hdr),
            Paragraph("Payload / Action", tbl_hdr),
            Paragraph("Resulting Status", tbl_hdr)
        ],
        [
            Paragraph("<b>POST</b> <code>/inward/{token}/unloading-bags</code>", tbl_cell_code),
            Paragraph("Supervisor, Accounts", tbl_cell),
            Paragraph("<code>{ high_let_bags: int, low_let_bags: int }</code> -> Computes labor & creates Invoice 1.", tbl_cell),
            Paragraph("<code>GODOWN_UNLOADED</code>", tbl_cell_bold)
        ],
        [
            Paragraph("<b>POST</b> <code>/inward/{token}/tier1-qc</code>", tbl_cell_code),
            Paragraph("Quality Inspector", tbl_cell),
            Paragraph("<code>{ moisture_pct: float, ratio_pct: float, bata_kg: float }</code>", tbl_cell),
            Paragraph("<code>TIER1_QC_DONE</code>", tbl_cell_bold)
        ],
        [
            Paragraph("<b>POST</b> <code>/inward/{token}/tier2-weighment</code>", tbl_cell_code),
            Paragraph("Weighbridge", tbl_cell),
            Paragraph("<code>{ tare_weight_kg: float, remarks: str }</code>", tbl_cell),
            Paragraph("<code>TARE_WEIGHED</code>", tbl_cell_bold)
        ],
        [
            Paragraph("<b>POST</b> <code>/inward/{token}/tier2-qc</code>", tbl_cell_code),
            Paragraph("Quality Inspector", tbl_cell),
            Paragraph("<code>{ moisture_pct: float, ratio_pct: float, bata_kg: float }</code>", tbl_cell),
            Paragraph("<code>TIER2_QC_DONE</code>", tbl_cell_bold)
        ],
        [
            Paragraph("<b>GET</b> <code>/inward/{token}/invoices</code>", tbl_cell_code),
            Paragraph("Supervisor, Accounts, Owner", tbl_cell),
            Paragraph("Returns Invoice 1 & Invoice 2 with shortage/excess alert and average quality metrics.", tbl_cell),
            Paragraph("—", tbl_cell)
        ],
        [
            Paragraph("<b>PATCH</b> <code>/inward/invoices/{inv_id}</code>", tbl_cell_code),
            Paragraph("Accounts, Owner", tbl_cell),
            Paragraph("Allows overriding bag counts, rates, weights, bata, or total amounts with audit reason.", tbl_cell),
            Paragraph("<code>INVOICE_EDITED</code>", tbl_cell_bold)
        ],
        [
            Paragraph("<b>POST</b> <code>/inward/{token}/finalize</code>", tbl_cell_code),
            Paragraph("Accounts, Owner", tbl_cell),
            Paragraph("Approves both invoices, locks transaction, and marks inward lifecycle finished.", tbl_cell),
            Paragraph("<code>INWARD_COMPLETED</code>", tbl_cell_bold)
        ]
    ]

    t_api = Table(api_data, colWidths=[155, 80, 200, 88])
    t_api.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), c_navy),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('GRID', (0, 0), (-1, -1), 0.5, c_border),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, c_bg_light]),
        ('TOPPADDING', (0, 0), (-1, -1), 2.5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 2.5),
    ]))
    story.append(t_api)
    story.append(Spacer(1, 4))

    story.append(Paragraph(
        "<b>Sign-off Note:</b> This document represents the approved operating specification for Tier 2 development. "
        "Upon confirmation, implementation will commence across database schema, services, routes, and automated tests.",
        body_style
    ))

    # Build Document
    doc.build(story, canvasmaker=NumberedCanvas)
    print(f"Successfully generated PDF at: {output_path}")

if __name__ == "__main__":
    out_dir = r"c:\Users\Pearl-Admin\CRM system kongos rice"
    pdf_path = os.path.join(out_dir, "Tier2_Process_Workflow_Specification.pdf")
    create_tier2_pdf(pdf_path)
