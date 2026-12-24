"""
generate_backend_changelog_docx.py
Generates a beautifully styled, comprehensive BACKEND_CHANGELOG.docx
in the project root based on DOC.md.
"""

import os
import docx
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn, nsdecls

# Palette definitions
COLOR_PRIMARY = RGBColor(0x1F, 0x4E, 0x79)       # Deep Navy
COLOR_SECONDARY = RGBColor(0x2F, 0x55, 0x97)     # Slate Blue
COLOR_DARK_TEXT = RGBColor(0x26, 0x26, 0x26)     # Charcoal
COLOR_MUTED = RGBColor(0x59, 0x59, 0x59)         # Gray
COLOR_CODE_TEXT = RGBColor(0x9C, 0x00, 0x06)     # Dark Red/Crimson for inline code
COLOR_SUCCESS = RGBColor(0x27, 0x6A, 0x3C)       # Forest Green
COLOR_WARNING = RGBColor(0x9C, 0x65, 0x00)       # Amber

HEX_PRIMARY = "1F4E79"
HEX_SECONDARY = "2F5597"
HEX_LIGHT_BG = "F2F5F8"
HEX_CODE_BG = "F8F9FA"
HEX_BORDER = "D3D3D3"
HEX_CALLOUT_BORDER = "1F4E79"
HEX_CALLOUT_BG = "EDF2F8"

def set_cell_background(cell, hex_color):
    """Sets background shading of a table cell."""
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    tc_pr.append(shd)

def set_cell_margins(cell, top=100, bottom=100, left=150, right=150):
    """Sets internal padding for a table cell."""
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = parse_xml(
        f'<w:tcMar {nsdecls("w")}>'
        f'<w:top w:w="{top}" w:type="dxa"/>'
        f'<w:bottom w:w="{bottom}" w:type="dxa"/>'
        f'<w:left w:w="{left}" w:type="dxa"/>'
        f'<w:right w:w="{right}" w:type="dxa"/>'
        f'</w:tcMar>'
    )
    tc_pr.append(tc_mar)

def set_cell_border(cell, **kwargs):
    """
    kwargs can be top, bottom, left, right.
    value is dict(sz=12, val='single', color='FF0000')
    """
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_borders = parse_xml(f'<w:tcBorders {nsdecls("w")}/>')
    for edge in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
        edge_data = kwargs.get(edge)
        if edge_data:
            tag = f'<w:{edge} {nsdecls("w")} w:val="{edge_data.get("val", "single")}" w:sz="{edge_data.get("sz", "4")}" w:space="0" w:color="{edge_data.get("color", "auto")}"/>'
            tc_borders.append(parse_xml(tag))
        else:
            tag = f'<w:{edge} {nsdecls("w")} w:val="none"/>'
            tc_borders.append(parse_xml(tag))
    tc_pr.append(tc_borders)

def add_header_styled(doc, text, level):
    p = doc.add_paragraph()
    p.paragraph_format.keep_with_next = True
    run = p.add_run(text)
    run.bold = True
    
    if level == 1:
        run.font.size = Pt(18)
        run.font.color.rgb = COLOR_PRIMARY
        p.paragraph_format.space_before = Pt(16)
        p.paragraph_format.space_after = Pt(6)
        # Add bottom border/accent line
        p_pr = p._p.get_or_add_pPr()
        p_bdr = parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="12" w:space="4" w:color="{HEX_PRIMARY}"/></w:pBdr>')
        p_pr.append(p_bdr)
    elif level == 2:
        run.font.size = Pt(14)
        run.font.color.rgb = COLOR_SECONDARY
        p.paragraph_format.space_before = Pt(12)
        p.paragraph_format.space_after = Pt(4)
    elif level == 3:
        run.font.size = Pt(12)
        run.font.color.rgb = COLOR_DARK_TEXT
        p.paragraph_format.space_before = Pt(8)
        p.paragraph_format.space_after = Pt(2)
    return p

def add_body_p(doc, text="", space_after=4, bold_prefix=None):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.15
    if bold_prefix:
        r_pre = p.add_run(bold_prefix)
        r_pre.bold = True
        r_pre.font.size = Pt(10)
        r_pre.font.color.rgb = COLOR_DARK_TEXT
    if text:
        r = p.add_run(text)
        r.font.size = Pt(10)
        r.font.color.rgb = COLOR_DARK_TEXT
    return p

def add_bullet_p(doc, text, bold_prefix=None, space_after=3):
    p = doc.add_paragraph(style='List Bullet')
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.15
    if bold_prefix:
        r_pre = p.add_run(bold_prefix)
        r_pre.bold = True
        r_pre.font.size = Pt(10)
        r_pre.font.color.rgb = COLOR_DARK_TEXT
    r = p.add_run(text)
    r.font.size = Pt(10)
    r.font.color.rgb = COLOR_DARK_TEXT
    return p

def add_code_block(doc, code_str):
    """Adds a shaded, monospaced code block with a border."""
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.cell(0, 0)
    cell.width = Inches(6.5)
    set_cell_background(cell, HEX_CODE_BG)
    set_cell_margins(cell, top=80, bottom=80, left=120, right=120)
    set_cell_border(cell, 
                    top=dict(val='single', sz=4, color=HEX_BORDER),
                    bottom=dict(val='single', sz=4, color=HEX_BORDER),
                    left=dict(val='single', sz=12, color=HEX_PRIMARY),
                    right=dict(val='single', sz=4, color=HEX_BORDER))
    
    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.05
    
    lines = code_str.strip().split("\n")
    for i, line in enumerate(lines):
        run = p.add_run(line)
        run.font.name = 'Consolas'
        run.font.size = Pt(8.5)
        run.font.color.rgb = RGBColor(0x33, 0x33, 0x33)
        if i < len(lines) - 1:
            p.add_run("\n")
    
    doc.add_paragraph().paragraph_format.space_after = Pt(4)

def add_callout(doc, text, title="NOTE", callout_type="NOTE"):
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.cell(0, 0)
    cell.width = Inches(6.5)
    
    border_color = HEX_PRIMARY if callout_type == "NOTE" else "9C6500"
    bg_color = HEX_CALLOUT_BG if callout_type == "NOTE" else "FFF8E7"
    
    set_cell_background(cell, bg_color)
    set_cell_margins(cell, top=100, bottom=100, left=140, right=140)
    set_cell_border(cell,
                    top=dict(val='none'),
                    bottom=dict(val='none'),
                    left=dict(val='single', sz=24, color=border_color),
                    right=dict(val='none'))
    
    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    
    r_title = p.add_run(f"[{title}] ")
    r_title.bold = True
    r_title.font.size = Pt(9.5)
    r_title.font.color.rgb = COLOR_PRIMARY if callout_type == "NOTE" else COLOR_WARNING
    
    r_text = p.add_run(text)
    r_text.font.size = Pt(9.5)
    r_text.font.color.rgb = COLOR_DARK_TEXT
    
    doc.add_paragraph().paragraph_format.space_after = Pt(4)

def style_table_header(row, col_widths, headers):
    for i, title in enumerate(headers):
        cell = row.cells[i]
        cell.width = col_widths[i]
        set_cell_background(cell, HEX_PRIMARY)
        set_cell_margins(cell, top=100, bottom=100, left=120, right=120)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        run = p.add_run(title)
        run.bold = True
        run.font.size = Pt(9.5)
        run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

def populate_table_row(row, col_widths, data, is_even=False):
    bg_color = HEX_LIGHT_BG if is_even else "FFFFFF"
    for i, text in enumerate(data):
        cell = row.cells[i]
        cell.width = col_widths[i]
        set_cell_background(cell, bg_color)
        set_cell_margins(cell, top=80, bottom=80, left=120, right=120)
        set_cell_border(cell,
                        top=dict(val='single', sz=2, color=HEX_BORDER),
                        bottom=dict(val='single', sz=2, color=HEX_BORDER),
                        left=dict(val='single', sz=2, color=HEX_BORDER),
                        right=dict(val='single', sz=2, color=HEX_BORDER))
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.15
        run = p.add_run(text)
        run.font.size = Pt(9)
        run.font.color.rgb = COLOR_DARK_TEXT

def build_changelog_document():
    doc = Document()
    
    # Configure 0.75-inch margins
    sections = doc.sections
    for section in sections:
        section.top_margin = Inches(0.75)
        section.bottom_margin = Inches(0.75)
        section.left_margin = Inches(0.75)
        section.right_margin = Inches(0.75)
        section.header.is_linked_to_previous = False
        section.footer.is_linked_to_previous = False
        
        # Header setup
        hp = section.header.paragraphs[0]
        hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        hrun = hp.add_run("Kongos Rice Mill CRM — Backend Changelog & Frontend Integration Guide")
        hrun.font.size = Pt(8.5)
        hrun.font.color.rgb = COLOR_MUTED
        
        # Footer setup
        fp = section.footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        frun = fp.add_run("Confidential — For Internal Engineering Use Only • v2.2 (November 2026)")
        frun.font.size = Pt(8.5)
        frun.font.color.rgb = COLOR_MUTED

    # Document Header / Title
    p_title = doc.add_paragraph()
    p_title.paragraph_format.space_before = Pt(0)
    p_title.paragraph_format.space_after = Pt(2)
    r_title = p_title.add_run("Backend Changelog & Frontend Integration Guide")
    r_title.bold = True
    r_title.font.size = Pt(22)
    r_title.font.color.rgb = COLOR_PRIMARY

    p_sub = doc.add_paragraph()
    p_sub.paragraph_format.space_after = Pt(12)
    r_sub = p_sub.add_run("Centralized HR Hiring, Supervisor Department, Security Kill-Switch & Revised Inward Entry Lifecycle")
    r_sub.font.size = Pt(12)
    r_sub.font.color.rgb = COLOR_SECONDARY
    
    # Metadata Box
    meta_table = doc.add_table(rows=4, cols=2)
    meta_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    meta_widths = [Inches(2.2), Inches(4.3)]
    meta_data = [
        ("System Architecture", "FastAPI • PostgreSQL / SQLAlchemy 2.0+ • Pydantic v2"),
        ("Production Base URL", "https://rice-mill-kongos-backend.onrender.com"),
        ("Target Audience", "Flutter App Developers, React Web Developers, QA Engineers"),
        ("Changelog Version / Date", "Release v2.2 • November 2026")
    ]
    for idx, (label, val) in enumerate(meta_data):
        row = meta_table.rows[idx]
        for col_idx, text in enumerate([label, val]):
            cell = row.cells[col_idx]
            cell.width = meta_widths[col_idx]
            set_cell_background(cell, HEX_LIGHT_BG)
            set_cell_margins(cell, top=60, bottom=60, left=100, right=100)
            set_cell_border(cell,
                            top=dict(val='single', sz=2, color=HEX_BORDER),
                            bottom=dict(val='single', sz=2, color=HEX_BORDER),
                            left=dict(val='none'),
                            right=dict(val='none'))
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            run = p.add_run(text)
            run.font.size = Pt(9)
            if col_idx == 0:
                run.bold = True
                run.font.color.rgb = COLOR_PRIMARY
            else:
                run.font.color.rgb = COLOR_DARK_TEXT
                
    doc.add_paragraph().paragraph_format.space_after = Pt(10)

    # =========================================================================
    # SECTION 1: CHANGE SUMMARY
    # =========================================================================
    add_header_styled(doc, "1. Change Summary", level=1)
    
    add_header_styled(doc, "1.1 What Was Changed in the Backend", level=2)
    add_bullet_p(doc, 
                 " Implemented a single centralized onboarding endpoint that accepts candidate profile data along with a target role parameter. The backend handles dynamic dispatch to the appropriate underlying department service across all 8 mill roles.",
                 bold_prefix="Centralized HR Staff Hiring API (POST /staff/hr/hire-json & /hire):")
    add_bullet_p(doc,
                 " Created the complete Supervisor infrastructure, including the database table (supervisor_profiles), Pydantic schemas, service layer, and management router (/staff/supervisor/*).",
                 bold_prefix="Complete Supervisor Staff Module (app/staff/supervisor/):")
    add_bullet_p(doc,
                 " Updated permission guards across all staff routers from require_roles(\"owner\", \"admin\") to require_roles(\"owner\", \"admin\", \"hr\"), allowing HR Managers to manage staff without 403 Forbidden errors.",
                 bold_prefix="HR Role Permission Grants Across Staff Modules:")
    add_bullet_p(doc,
                 " Introduced a centralized employee directory endpoint supporting multi-field keyword search (Name, Mobile, Email, Username), role filtering, and active/inactive status filtering.",
                 bold_prefix="Master Staff Directory API (GET /staff/hr/all):")
    add_bullet_p(doc,
                 " Implemented an instantaneous deactivation toggle (is_active: false) on all staff profiles. Toggling this immediately invalidates existing JWT sessions and blocks OTP login attempts.",
                 bold_prefix="Security Kill-Switch (PATCH /staff/{role}/{user_id}/status):")
    add_bullet_p(doc,
                 " Real-world mill operations require trucks to weigh gross load first before physical yard entry. The workflow was reordered: Step 1: Weighbridge Operator registers gross weight -> Step 2: Gate Guard verifies and marks entry -> Step 3: Supervisor assigns Mandi name.",
                 bold_prefix="Inverted Truck Inward Entry Lifecycle:")

    add_header_styled(doc, "1.2 Why the Change Was Required", level=2)
    add_bullet_p(doc, 
                 "Previously, the frontend had to implement and maintain 8 separate registration endpoints for different staff roles. A single unified API simplifies frontend code to a single reusable form.",
                 bold_prefix="Frontend Complexity Elimination: ")
    add_bullet_p(doc, 
                 "Supervisor was previously only a seeded string in the users table without a profile model or management endpoints. HR could not register or manage supervisors.",
                 bold_prefix="Missing Supervisor Infrastructure: ")
    add_bullet_p(doc, 
                 "HR managers were previously blocked with HTTP 403 Forbidden because staff registration routes were restricted strictly to owner and admin.",
                 bold_prefix="Access Control Defect (403 Forbidden): ")
    add_bullet_p(doc, 
                 "Physical mill security requires instantaneous employee deactivation upon resignation or suspension, prevention of duplicate phone numbers, and full audit tracking.",
                 bold_prefix="Mill Operational Security & Audit Compliance: ")

    # =========================================================================
    # SECTION 2: BEFORE VS AFTER ARCHITECTURE
    # =========================================================================
    add_header_styled(doc, "2. Before vs. After Architecture", level=1)
    
    add_body_p(doc, "The following comparison highlights the architectural enhancements between the previous fragmented implementation and the current unified system:")

    comp_table = doc.add_table(rows=7, cols=3)
    comp_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    comp_widths = [Inches(1.5), Inches(2.5), Inches(2.5)]
    comp_headers = ["Dimension", "Previous Implementation", "Current Implementation"]
    style_table_header(comp_table.rows[0], comp_widths, comp_headers)

    comp_rows_data = [
        ("Hiring Endpoints", "8 distinct department URLs (/staff/weighbridge/register, /staff/gate_guard/register, etc.).", "1 Single Centralized API: POST /staff/hr/hire-json across all 8 roles."),
        ("HR Permissions", "require_roles(\"owner\", \"admin\"). HR manager got HTTP 403 Forbidden.", "require_roles(\"owner\", \"admin\", \"hr\"). HR has full onboarding & editing access."),
        ("Supervisor Role", "No profile table or management router. Only a seeded name in users table.", "Full SupervisorProfile database model, schemas, service, and router (/staff/supervisor/*)."),
        ("Staff Directory", "Fragmented per-department lists (/staff/gate_guard, /staff/weighbridge, etc.).", "GET /staff/hr/all: Centralized directory across all 8 roles with live search & filters."),
        ("Employee Login", "Manual password setup or inconsistent credential management.", "Unified OTP Login: Single /auth/send-otp and /auth/verify-otp across all roles."),
        ("Deactivation", "Inconsistent across roles; inactive users could sometimes maintain sessions.", "Standard Kill-Switch: PATCH /staff/{role}/{id}/status; instant token revocation & login lock.")
    ]

    for idx, row_data in enumerate(comp_rows_data):
        populate_table_row(comp_table.rows[idx + 1], comp_widths, row_data, is_even=(idx % 2 == 1))

    doc.add_paragraph().paragraph_format.space_after = Pt(8)

    # =========================================================================
    # SECTION 3: STEP-BY-STEP HR HIRING LIFECYCLE (THE 5 STEPS)
    # =========================================================================
    add_header_styled(doc, "3. Step-by-Step HR Hiring Lifecycle (The 5 Steps)", level=1)
    
    add_body_p(doc, "This end-to-end lifecycle guides the frontend implementation of the HR portal and newly recruited employee experience:")

    # Step 1
    add_header_styled(doc, "Step 1: HR Manager Login (Unified OTP Authentication)", level=2)
    add_body_p(doc, "The HR Manager authenticates via mobile OTP to obtain an authorized JWT session:", bold_prefix="Process Flow: ")
    add_bullet_p(doc, "HR Manager enters registered 10-digit mobile number (e.g. 9876543219). Backend issues OTP 123456.", bold_prefix="1.1 Request (Send OTP): ")
    add_bullet_p(doc, "HR enters OTP. Backend verifies credentials and returns a Bearer Access Token with role='hr'.", bold_prefix="1.2 Request (Verify OTP): ")
    add_callout(doc, "The frontend must store access_token and inject it into the 'Authorization: Bearer <token>' header of all subsequent API calls.", title="FRONTEND ACTION ITEM")

    # Step 2
    add_header_styled(doc, "Step 2: Onboard New Staff (Centralized Single API)", level=2)
    add_body_p(doc, "HR enters candidate details into a single unified onboarding form. There is no need to switch URLs for different roles:", bold_prefix="Process Flow: ")
    add_bullet_p(doc, "Candidate Full Name, 10-Digit Mobile Number (acts as login ID), Residential Address, and Role (selected from dropdown). Email and password are completely optional.", bold_prefix="Required Form Fields: ")
    add_bullet_p(doc, "POST /staff/hr/hire-json (or multipart form POST /staff/hr/hire).", bold_prefix="API Submission: ")
    add_bullet_p(doc, "Backend validates mobile uniqueness, provisions the user record, assigns a prefixed username (sp_..., wb_..., etc.), links the role-specific profile model, and stamps created_by.", bold_prefix="Backend Processing: ")

    # Step 3
    add_header_styled(doc, "Step 3: HR Master Staff Directory & Live Search", level=2)
    add_body_p(doc, "HR views and manages all mill personnel from a single unified directory screen:", bold_prefix="Process Flow: ")
    add_bullet_p(doc, "Frontend invokes GET /staff/hr/all to populate the staff table.", bold_prefix="Master Directory Request: ")
    add_bullet_p(doc, "Append ?role=supervisor to filter by department.", bold_prefix="Role Filter: ")
    add_bullet_p(doc, "Append ?search=Vikram or ?search=9876543220 for instant search across Name, Mobile, Email, and Username.", bold_prefix="Keyword Search: ")

    # Step 4
    add_header_styled(doc, "Step 4: Department Management & Security Kill-Switch", level=2)
    add_body_p(doc, "HR maintains full administrative authority over staff status across their lifecycle:", bold_prefix="Process Flow: ")
    add_bullet_p(doc, "Open employee details via GET /staff/{role}/{user_id}.", bold_prefix="Profile Inspection: ")
    add_bullet_p(doc, "If an employee resigns, is suspended, or goes on leave, HR toggles their active status to false via PATCH /staff/{role}/{user_id}/status with body {\"is_active\": false}.", bold_prefix="Instant Kill-Switch (Deactivation): ")
    add_bullet_p(doc, "Toggling to false immediately revokes the active JWT session and blocks subsequent OTP verification with HTTP 400. Setting is_active: true instantly re-enables access.", bold_prefix="Security Enforcement: ")

    # Step 5
    add_header_styled(doc, "Step 5: Newly Hired Staff First-Time Login Check", level=2)
    add_body_p(doc, "Verifies passwordless mobile OTP onboarding for new employees:", bold_prefix="Process Flow: ")
    add_bullet_p(doc, "Employee opens login page, enters mobile number. Backend issues OTP.", bold_prefix="5.1 Staff Send OTP: ")
    add_bullet_p(doc, "Employee enters OTP. Backend verifies credentials and returns access token with role and profile.", bold_prefix="5.2 Staff Verify OTP: ")
    add_bullet_p(doc, "Frontend reads user.role and automatically redirects staff to their respective workspace (Gate Guard to Gate Screen, Weighbridge Operator to Weighment Screen, Supervisor to Inspection Screen).", bold_prefix="5.3 Role-Based Redirection: ")
    add_bullet_p(doc, "If the staff member was deactivated in Step 4, verification immediately returns HTTP 400: 'Account is inactive, please contact the admin'.", bold_prefix="5.4 Kill-Switch Verification: ")

    # =========================================================================
    # SECTION 4: COMPLETE API ENDPOINTS REFERENCE
    # =========================================================================
    add_header_styled(doc, "4. Complete API Endpoints Reference", level=1)

    # 4.1 Auth
    add_header_styled(doc, "4.1 Authentication Endpoints (Single Unified Flow for All Roles)", level=2)
    
    add_header_styled(doc, "POST /auth/send-otp", level=3)
    add_bullet_p(doc, "Public (No Authorization header required).", bold_prefix="Auth Requirement: ")
    add_bullet_p(doc, "Generates and dispatches a 6-digit OTP to the employee's registered mobile number.", bold_prefix="Purpose: ")
    add_body_p(doc, "Request Body (JSON):", bold_prefix="")
    add_code_block(doc, '{\n  "mobile": "9876543219"\n}')
    add_body_p(doc, "Response (200 OK):", bold_prefix="")
    add_code_block(doc, '{\n  "detail": "OTP successfully sent to 9876543219",\n  "mobile": "9876543219",\n  "role": "hr",\n  "role_display": "HR",\n  "otp": "123456"\n}')

    add_header_styled(doc, "POST /auth/verify-otp", level=3)
    add_bullet_p(doc, "Public (No Authorization header required).", bold_prefix="Auth Requirement: ")
    add_bullet_p(doc, "Verifies the 6-digit OTP and issues a signed JWT Bearer Token.", bold_prefix="Purpose: ")
    add_body_p(doc, "Request Body (JSON):", bold_prefix="")
    add_code_block(doc, '{\n  "mobile": "9876543219",\n  "otp": "123456"\n}')
    add_body_p(doc, "Response (200 OK):", bold_prefix="")
    add_code_block(doc, '{\n  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMCIsInJvbGUiOiJociJ9...",\n  "token_type": "bearer",\n  "role": "hr",\n  "role_display": "HR",\n  "must_change_password": false,\n  "user": {\n    "id": 10,\n    "username": "hr_pooja",\n    "full_name": "Pooja Malhotra (HR)",\n    "email": "hr@kongosrice.com",\n    "mobile": "9876543219",\n    "role": "hr",\n    "role_display": "HR",\n    "is_active": true\n  },\n  "profile": {\n    "id": 10,\n    "name": "Pooja Malhotra (HR)",\n    "email": "hr@kongosrice.com",\n    "mobile": "9876543219",\n    "address": "Admin Block, Kongos Mill",\n    "profile_pic_url": null,\n    "role": "hr",\n    "is_active": true\n  }\n}')

    # 4.2 HR Hiring & Staff Management
    add_header_styled(doc, "4.2 Centralized HR Hiring & Staff Management Endpoints", level=2)

    add_header_styled(doc, "POST /staff/hr/hire-json (JSON) / POST /staff/hr/hire (Multipart)", level=3)
    add_bullet_p(doc, "Bearer Token (Allowed roles: owner, admin, hr).", bold_prefix="Auth Requirement: ")
    add_bullet_p(doc, "Centralized recruitment endpoint for onboarding staff into any department.", bold_prefix="Purpose: ")
    add_bullet_p(doc, "supervisor, weighbridge, gate_guard, godown_incharge, checker, accounts, packaging, sales_dispatch_incharge.", bold_prefix="Supported Role Keys: ")
    add_body_p(doc, "Request Body (JSON):", bold_prefix="")
    add_code_block(doc, '{\n  "role": "supervisor",\n  "name": "Vikram Rathore",\n  "mobile": "9876543220",\n  "address": "Mandi Yard Area, Karnal, Haryana",\n  "email": "vikram.supervisor@kongosrice.com",\n  "password": "Super@123"\n}')
    add_body_p(doc, "Response (201 Created):", bold_prefix="")
    add_code_block(doc, '{\n  "id": 11,\n  "name": "Vikram Rathore",\n  "email": "vikram.supervisor@kongosrice.com",\n  "mobile": "9876543220",\n  "address": "Mandi Yard Area, Karnal, Haryana",\n  "profile_pic_url": null,\n  "role": "supervisor",\n  "role_display": "Supervisor",\n  "is_active": true\n}')
    add_body_p(doc, "Error Response (400 Bad Request — Duplicate Mobile):", bold_prefix="")
    add_code_block(doc, '{\n  "detail": "This mobile number already exists"\n}')

    add_header_styled(doc, "GET /staff/hr/all", level=3)
    add_bullet_p(doc, "Bearer Token (Allowed roles: owner, admin, hr).", bold_prefix="Auth Requirement: ")
    add_bullet_p(doc, "Centralized directory listing of all employees across all 8 departments.", bold_prefix="Purpose: ")
    add_bullet_p(doc, "role (string, optional), is_active (boolean, optional), search (string, optional), skip (int, default 0), limit (int, default 100, max 200).", bold_prefix="Query Parameters: ")
    add_body_p(doc, "Response (200 OK):", bold_prefix="")
    add_code_block(doc, '{\n  "total": 3,\n  "items": [\n    {\n      "user_id": 11,\n      "username": "sp_a8f12c9b4d",\n      "full_name": "Vikram Rathore",\n      "role": "supervisor",\n      "role_display": "Supervisor",\n      "mobile": "9876543220",\n      "email": "vikram.supervisor@kongosrice.com",\n      "address": "Mandi Yard Area, Karnal, Haryana",\n      "profile_pic_url": null,\n      "is_active": true,\n      "created_at": "2026-11-18T10:00:00+00:00"\n    },\n    {\n      "user_id": 12,\n      "username": "wb_3c7e11f0a2",\n      "full_name": "Virender Sharma",\n      "role": "weighbridge",\n      "role_display": "Weighbridge Incharge",\n      "mobile": "9876543213",\n      "email": "virender.wb@kongosrice.com",\n      "address": "House 42, GT Road, Karnal",\n      "profile_pic_url": null,\n      "is_active": true,\n      "created_at": "2026-11-18T10:05:00+00:00"\n    }\n  ]\n}')

    add_header_styled(doc, "PATCH /staff/hr/status/{user_id} (Universal Single Kill-Switch)", level=3)
    add_bullet_p(doc, "Bearer Token (Allowed roles: owner, admin, hr).", bold_prefix="Auth Requirement: ")
    add_bullet_p(doc, "Single centralized endpoint to activate or deactivate (suspend) ANY staff member across all 8 departments (supervisor, weighbridge, gate_guard, checker, godown, accounts, packaging, sales_dispatch) using only user_id.", bold_prefix="Purpose: ")
    add_body_p(doc, "Request Body (JSON):", bold_prefix="")
    add_code_block(doc, '{\n  "is_active": false\n}')
    add_body_p(doc, "Response (200 OK):", bold_prefix="")
    add_code_block(doc, '{\n  "user_id": 11,\n  "name": "Vikram Rathore",\n  "username": "sp_a8f12c9b4d",\n  "role": "supervisor",\n  "role_display": "Supervisor",\n  "mobile": "9876543220",\n  "email": "vikram.supervisor@kongosrice.com",\n  "is_active": false,\n  "detail": "Staff member \'Vikram Rathore\' (Supervisor) has been successfully deactivated."\n}')
    add_bullet_p(doc, "Submit {\"is_active\": true} to the exact same URL to instantly restore access.", bold_prefix="Reactivation: ")
    add_bullet_p(doc, "Legacy role-specific endpoints (e.g. PATCH /staff/supervisor/{user_id}/status) remain active for backward compatibility.", bold_prefix="Backward Compatibility: ")

    add_header_styled(doc, "GET /staff/hr/{user_id} (Universal Get Staff by ID)", level=3)
    add_bullet_p(doc, "Bearer Token (Allowed roles: owner, admin, hr).", bold_prefix="Auth Requirement: ")
    add_bullet_p(doc, "Fetches complete profile details of any employee across all 8 mill roles by user_id.", bold_prefix="Purpose: ")
    add_body_p(doc, "Response (200 OK):", bold_prefix="")
    add_code_block(doc, '{\n  "user_id": 11,\n  "name": "Vikram Rathore",\n  "username": "sp_a8f12c9b4d",\n  "role": "supervisor",\n  "role_display": "Supervisor",\n  "mobile": "9876543220",\n  "email": "vikram.supervisor@kongosrice.com",\n  "address": "Mandi Yard Area, Karnal, Haryana",\n  "profile_pic_url": null,\n  "is_active": true,\n  "created_at": "2026-11-18T10:00:00+00:00",\n  "updated_at": "2026-11-19T14:00:00+00:00"\n}')

    add_header_styled(doc, "PATCH /staff/hr/{user_id} (Universal Update Staff)", level=3)
    add_bullet_p(doc, "Bearer Token (Allowed roles: owner, admin, hr).", bold_prefix="Auth Requirement: ")
    add_bullet_p(doc, "Universal endpoint to edit personal details, mobile, address, email, or password for any staff member.", bold_prefix="Purpose: ")
    add_body_p(doc, "Request Body (JSON):", bold_prefix="")
    add_code_block(doc, '{\n  "name": "Vikram Singh Rathore",\n  "mobile": "9876543299",\n  "address": "Sector 12, Karnal, Haryana",\n  "email": "vikram.rathore@kongosrice.com",\n  "password": "NewSecretPassword@123"\n}')
    add_body_p(doc, "Response (200 OK):", bold_prefix="")
    add_code_block(doc, '{\n  "user_id": 11,\n  "name": "Vikram Singh Rathore",\n  "username": "sp_a8f12c9b4d",\n  "role": "supervisor",\n  "role_display": "Supervisor",\n  "mobile": "9876543299",\n  "email": "vikram.rathore@kongosrice.com",\n  "address": "Sector 12, Karnal, Haryana",\n  "profile_pic_url": null,\n  "is_active": true,\n  "created_at": "2026-11-18T10:00:00+00:00",\n  "updated_at": "2026-11-19T14:15:00+00:00"\n}')

    add_header_styled(doc, "DELETE /staff/hr/{user_id} (Universal Delete Staff)", level=3)
    add_bullet_p(doc, "Bearer Token (Allowed roles: owner, admin, hr).", bold_prefix="Auth Requirement: ")
    add_bullet_p(doc, "Soft-deletes employee account across any department, immediately revokes access, and frees up their mobile number and email.", bold_prefix="Purpose: ")
    add_bullet_p(doc, "HR cannot delete Owner or Admin accounts. Users cannot delete their own accounts.", bold_prefix="Safety Guards: ")
    add_body_p(doc, "Response (200 OK):", bold_prefix="")
    add_code_block(doc, '{\n  "detail": "Staff member \'Bahadur Singh\' (Gate Guard) deleted successfully"\n}')

    # 4.3 Inward Workflow
    add_header_styled(doc, "4.3 Revised Truck Inward Lifecycle Endpoints", level=2)

    add_header_styled(doc, "POST /weighbridge/inward/register (Step 1: Gross Weighment)", level=3)
    add_bullet_p(doc, "Bearer Token (Allowed roles: weighbridge, supervisor, admin, owner).", bold_prefix="Auth Requirement: ")
    add_bullet_p(doc, "First official record of incoming truck. Captures vehicle number, driver, material, channel, and gross weight.", bold_prefix="Purpose: ")
    add_body_p(doc, "Request Body (JSON):", bold_prefix="")
    add_code_block(doc, '{\n  "vehicle_number": "UP32AB1234",\n  "driver_name": "Rajesh Kumar",\n  "material_type": "Basmati 1121 Paddy",\n  "expected_quantity_unit": "Metric Tons",\n  "arrival_date_time": "2026-11-18T10:00:00Z",\n  "transporter_name": "Jai Hind Logistics",\n  "procurement_channel": "Government",\n  "gross_weight": 35450.00,\n  "remarks": "Clean tarp cover",\n  "challan_number": "GOV-CH-887711",\n  "private_procurement_details": null\n}')
    add_body_p(doc, "Response (201 Created):", bold_prefix="")
    add_code_block(doc, '{\n  "gate_token": "GIN-20261118-0001",\n  "vehicle_number": "UP32AB1234",\n  "gross_slip_number": "WB-GR-20261118-0001",\n  "status": "WEIGHBRIDGE_REGISTERED",\n  "gross_weight": 35450.00,\n  "barcode_base64": "iVBORw0KGgoAAAANSUhEUgAA...",\n  "created_at": "2026-11-18T10:00:00Z"\n}')

    add_header_styled(doc, "POST /gate/inward/entry (Step 2: Gate Entry Verification)", level=3)
    add_bullet_p(doc, "Bearer Token (Allowed roles: gate_guard, supervisor, admin, owner).", bold_prefix="Auth Requirement: ")
    add_bullet_p(doc, "Gate Guard verifies vehicle physically upon entry against weighbridge gross record.", bold_prefix="Purpose: ")
    add_body_p(doc, "Request Body (JSON):", bold_prefix="")
    add_code_block(doc, '{\n  "vehicle_number": "UP32AB1234",\n  "remarks": "Physical verification completed at Main Gate"\n}')
    add_body_p(doc, "Response (200 OK):", bold_prefix="")
    add_code_block(doc, '{\n  "gate_token": "GIN-20261118-0001",\n  "vehicle_number": "UP32AB1234",\n  "status": "GATE_ENTRY_COMPLETED",\n  "gate_entry_date_time": "2026-11-18T10:05:00Z",\n  "gate_verified_by": "Ramesh Gate Guard"\n}')
    add_body_p(doc, "Rejection Codes:", bold_prefix="")
    add_bullet_p(doc, "HTTP 404 Not Found: Vehicle UP32AB1234 is not registered at Weighbridge.", bold_prefix="Unregistered Vehicle: ")
    add_bullet_p(doc, "HTTP 400 Bad Request: Gate entry already completed for this vehicle.", bold_prefix="Duplicate Entry: ")

    add_header_styled(doc, "PATCH /supervisor/inward/{token}/mandi (Step 3: Mandi Allocation)", level=3)
    add_bullet_p(doc, "Bearer Token (Allowed roles: supervisor, admin, owner).", bold_prefix="Auth Requirement: ")
    add_bullet_p(doc, "Supervisor inspects cargo and links Mandi Yard details to the existing inward entry.", bold_prefix="Purpose: ")
    add_bullet_p(doc, "Accepts gate_token (GIN-...) or vehicle_number.", bold_prefix="Path Parameter {token}: ")
    add_body_p(doc, "Request Body (JSON):", bold_prefix="")
    add_code_block(doc, '{\n  "mandi_name": "Karnal Grain Mandi Yard No. 4",\n  "remarks": "Lot MSP 2026 Paddy Verified"\n}')
    add_body_p(doc, "Response (200 OK):", bold_prefix="")
    add_code_block(doc, '{\n  "gate_token": "GIN-20261118-0001",\n  "vehicle_number": "UP32AB1234",\n  "status": "SUPERVISOR_UPDATED",\n  "mandi_name": "Karnal Grain Mandi Yard No. 4",\n  "mandi_updated_by": "Vikram Rathore",\n  "mandi_updated_at": "2026-11-18T10:10:00Z"\n}')

    # =========================================================================
    # SECTION 5: FRONTEND IMPACT & MIGRATION ACTION ITEMS
    # =========================================================================
    add_header_styled(doc, "5. Frontend Impact & Migration Action Items", level=1)
    add_body_p(doc, "The frontend engineering team (Flutter and React) must apply the following integration updates:")

    add_header_styled(doc, "5.1 HR Staff Management Portal (Flutter / React)", level=2)
    add_bullet_p(doc, "Consolidate previous multi-page department forms into a single \"Add Employee\" modal submitting to POST /staff/hr/hire-json.", bold_prefix="[ ] Universal Onboarding Form: ")
    add_bullet_p(doc, "Provide a standard selector containing all 8 valid roles: supervisor, weighbridge, gate_guard, godown_incharge, checker, accounts, packaging, sales_dispatch_incharge.", bold_prefix="[ ] Department Role Dropdown: ")
    add_bullet_p(doc, "Bind the primary staff table to GET /staff/hr/all.", bold_prefix="[ ] Master Staff Directory: ")
    add_bullet_p(doc, "Implement debounced text input calling ?search={query} and department pills calling ?role={roleKey}.", bold_prefix="[ ] Live Keyword Search & Filter: ")
    add_bullet_p(doc, "Add an active/inactive toggle switch calling PATCH /staff/{role}/{user_id}/status. Update UI row state optimistically or on 200 response.", bold_prefix="[ ] Security Kill-Switch Toggle: ")

    add_header_styled(doc, "5.2 Authentication & Post-Login Redirection Flow", level=2)
    add_bullet_p(doc, "Inspect response.data.role upon successful OTP verification and redirect user directly to their department view:", bold_prefix="[ ] Role-Based Route Dispatcher: ")
    add_bullet_p(doc, "hr -> Master Staff Directory Screen", bold_prefix="  • ")
    add_bullet_p(doc, "gate_guard -> Gate Inward Verification Screen", bold_prefix="  • ")
    add_bullet_p(doc, "weighbridge -> Gross/Tare Weighment Inward Screen", bold_prefix="  • ")
    add_bullet_p(doc, "supervisor -> Mandi Allocation & Lot Inspection Screen", bold_prefix="  • ")
    add_bullet_p(doc, "Display user-friendly banner: \"Account is inactive, please contact the admin\" when backend returns HTTP 400 on inactive login.", bold_prefix="[ ] Inactive Account Error Handling: ")

    add_header_styled(doc, "5.3 Weighbridge Operator Screen Updates", level=2)
    add_bullet_p(doc, "Replace fixed enums with open text fields allowing custom paddy varieties (e.g. Basmati 1121, PR-126).", bold_prefix="[ ] Open Material & Unit Fields: ")
    add_bullet_p(doc, "Show challan_number when procurement_channel == \"Government\"; show private_procurement_details when \"Private\".", bold_prefix="[ ] Dynamic Channel Inputs: ")

    add_header_styled(doc, "5.4 Gate Guard Screen Updates", level=2)
    add_bullet_p(doc, "Simplify gate guard input to only vehicle_number and remarks. Remove redundant driver and cargo fields.", bold_prefix="[ ] Streamlined Gate Form: ")
    add_bullet_p(doc, "If backend returns 404 Not Found, show modal: \"Vehicle not registered at Weighbridge. Please send vehicle to Kanta first.\"", bold_prefix="[ ] 404 Weighbridge Redirection Alert: ")

    # =========================================================================
    # SECTION 6: DEVELOPER NOTES, VALIDATIONS & ERROR CODES
    # =========================================================================
    add_header_styled(doc, "6. Developer Notes, Validations & Error Codes", level=1)

    add_header_styled(doc, "6.1 Business Validation Rules", level=2)
    add_bullet_p(doc, "Every staff mobile number must be exactly 10 digits and unique across the entire mill. Attempting duplicate registration returns HTTP 400 with {\"detail\": \"This mobile number already exists\"}.", bold_prefix="Mobile Number Uniqueness: ")
    add_bullet_p(doc, "When is_active is toggled to false, all active JWT bearer tokens for that user are immediately invalidated by auth dependency guards. Any subsequent request with the old token yields HTTP 401 Unauthorized.", bold_prefix="Instantaneous Token Invalidation: ")
    add_bullet_p(doc, "Endpoints validate roles strictly. Accessing an endpoint outside the user's role yields HTTP 403 Forbidden with clear diagnostic feedback.", bold_prefix="Role-Based Access Control (RBAC): ")

    add_header_styled(doc, "6.2 Standard Testing Credentials Reference", level=2)
    
    cred_table = doc.add_table(rows=5, cols=4)
    cred_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    cred_widths = [Inches(1.5), Inches(1.5), Inches(1.2), Inches(2.3)]
    cred_headers = ["Department / Role", "Mobile Number", "Default OTP", "Authorized Operations"]
    style_table_header(cred_table.rows[0], cred_widths, cred_headers)

    cred_rows = [
        ("HR Manager (hr)", "9876543219", "123456", "Centralized Hiring, Master Directory, Kill-Switch"),
        ("Weighbridge Operator (weighbridge)", "9876543213", "123456", "Step 1 Gross Inward Register, Tare Weighment"),
        ("Gate Guard (gate_guard)", "9876543212", "123456", "Step 2 Inward Gate Entry, Physical Verification"),
        ("Supervisor (supervisor)", "9876543220", "123456", "Step 3 Mandi Linking, Inspection, Quality Check")
    ]
    for idx, row_data in enumerate(cred_rows):
        populate_table_row(cred_table.rows[idx + 1], cred_widths, row_data, is_even=(idx % 2 == 1))

    doc.add_paragraph().paragraph_format.space_after = Pt(12)
    
    add_callout(doc, 
                "All test accounts are pre-seeded in the database. When testing locally or on staging, use OTP 123456 for instant verification.",
                title="TESTING ADVISORY", callout_type="NOTE")

    # Save document
    output_path = os.path.join(os.getcwd(), "BACKEND_CHANGELOG.docx")
    doc.save(output_path)
    print(f"Document successfully created at: {output_path}")

if __name__ == "__main__":
    build_changelog_document()
