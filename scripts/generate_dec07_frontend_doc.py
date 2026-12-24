"""
Generates a styled Word document (.docx) in the project root for the
December 7, 2026 Frontend Integration Guide:
  1. Department & Designation Master + Employee Mapping
  2. HR Hiring & Profile KYC (Cloudinary) + Bank Details
  3. 3 x 8-Hour Editable Shifts (HR & Admin) + Overnight Attendance
"""

import os
from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from docx.shared import Inches, Pt, RGBColor

COLOR_PRIMARY = RGBColor(0x1F, 0x4E, 0x79)
COLOR_SECONDARY = RGBColor(0x2F, 0x55, 0x97)
COLOR_DARK_TEXT = RGBColor(0x26, 0x26, 0x26)
COLOR_MUTED = RGBColor(0x59, 0x59, 0x59)

HEX_PRIMARY = "1F4E79"
HEX_LIGHT_BG = "F2F5F8"
HEX_CODE_BG = "F6F8FA"
HEX_BORDER = "D0D7DE"
HEX_CALLOUT_BG = "EDF2F8"


def set_cell_background(cell, hex_color):
    cell._tc.get_or_add_tcPr().append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>'))


def set_cell_margins(cell, top=85, bottom=85, left=120, right=120):
    cell._tc.get_or_add_tcPr().append(
        parse_xml(
            f'<w:tcMar {nsdecls("w")}>'
            f'<w:top w:w="{top}" w:type="dxa"/>'
            f'<w:bottom w:w="{bottom}" w:type="dxa"/>'
            f'<w:left w:w="{left}" w:type="dxa"/>'
            f'<w:right w:w="{right}" w:type="dxa"/>'
            f"</w:tcMar>"
        )
    )


def set_cell_borders(cell, color=HEX_BORDER, sz="4"):
    borders = parse_xml(f'<w:tcBorders {nsdecls("w")}/>')
    for edge in ("top", "left", "bottom", "right"):
        borders.append(
            parse_xml(f'<w:{edge} {nsdecls("w")} w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>')
        )
    cell._tc.get_or_add_tcPr().append(borders)


def add_heading(doc, text, level=1):
    p = doc.add_paragraph()
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    r.bold = True
    if level == 1:
        r.font.size = Pt(16)
        r.font.color.rgb = COLOR_PRIMARY
        p.paragraph_format.space_before = Pt(14)
        p.paragraph_format.space_after = Pt(6)
        p._p.get_or_add_pPr().append(
            parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="10" w:space="4" w:color="{HEX_PRIMARY}"/></w:pBdr>')
        )
    elif level == 2:
        r.font.size = Pt(13)
        r.font.color.rgb = COLOR_SECONDARY
        p.paragraph_format.space_before = Pt(10)
        p.paragraph_format.space_after = Pt(4)
    else:
        r.font.size = Pt(11)
        r.font.color.rgb = COLOR_DARK_TEXT
        p.paragraph_format.space_before = Pt(7)
        p.paragraph_format.space_after = Pt(2)
    return p


def add_para(doc, text="", bold_prefix=None, space_after=4):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.15
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        rb.bold = True
        rb.font.size = Pt(10)
        rb.font.color.rgb = COLOR_DARK_TEXT
    if text:
        r = p.add_run(text)
        r.font.size = Pt(10)
        r.font.color.rgb = COLOR_DARK_TEXT
    return p


def add_bullet(doc, text, bold_prefix=None):
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.line_spacing = 1.15
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        rb.bold = True
        rb.font.size = Pt(10)
        rb.font.color.rgb = COLOR_DARK_TEXT
    r = p.add_run(text)
    r.font.size = Pt(10)
    r.font.color.rgb = COLOR_DARK_TEXT
    return p


def add_callout(doc, title, body):
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.cell(0, 0)
    cell.width = Inches(6.7)
    set_cell_background(cell, HEX_CALLOUT_BG)
    set_cell_margins(cell, top=100, bottom=100, left=150, right=140)
    cell._tc.get_or_add_tcPr().append(
        parse_xml(
            f'<w:tcBorders {nsdecls("w")}>'
            f'<w:left w:val="single" w:sz="24" w:space="0" w:color="{HEX_PRIMARY}"/>'
            f'<w:top w:val="none"/><w:right w:val="none"/><w:bottom w:val="none"/>'
            f"</w:tcBorders>"
        )
    )
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(2)
    rt = p.add_run(f"{title}\n")
    rt.bold = True
    rt.font.size = Pt(10)
    rt.font.color.rgb = COLOR_PRIMARY
    rb = p.add_run(body)
    rb.font.size = Pt(9.5)
    rb.font.color.rgb = COLOR_DARK_TEXT
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def add_code_block(doc, code_text):
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.cell(0, 0)
    cell.width = Inches(6.7)
    set_cell_background(cell, HEX_CODE_BG)
    set_cell_margins(cell, top=85, bottom=85, left=120, right=120)
    set_cell_borders(cell, color=HEX_BORDER, sz="4")
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.08
    r = p.add_run(code_text.strip())
    r.font.name = "Consolas"
    r.font.size = Pt(8.5)
    r.font.color.rgb = RGBColor(0x1F, 0x23, 0x28)
    doc.add_paragraph().paragraph_format.space_after = Pt(3)


def add_table(doc, headers, rows, col_widths=None):
    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    for idx, h_text in enumerate(headers):
        cell = tbl.cell(0, idx)
        if col_widths:
            cell.width = Inches(col_widths[idx])
        set_cell_background(cell, HEX_PRIMARY)
        set_cell_margins(cell, top=75, bottom=75, left=95, right=95)
        set_cell_borders(cell, color=HEX_PRIMARY, sz="4")
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p = cell.paragraphs[0]
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(h_text)
        r.bold = True
        r.font.size = Pt(8.8)
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    for r_idx, row_vals in enumerate(rows):
        bg = "FFFFFF" if r_idx % 2 == 0 else HEX_LIGHT_BG
        for c_idx, val in enumerate(row_vals):
            cell = tbl.cell(r_idx + 1, c_idx)
            if col_widths:
                cell.width = Inches(col_widths[c_idx])
            set_cell_background(cell, bg)
            set_cell_margins(cell, top=65, bottom=65, left=95, right=95)
            set_cell_borders(cell, color=HEX_BORDER, sz="4")
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            r = p.add_run(val)
            r.font.size = Pt(8.6)
            r.font.color.rgb = COLOR_DARK_TEXT
    doc.add_paragraph().paragraph_format.space_after = Pt(4)


def build_doc(output_path: str):
    doc = Document()
    for section in doc.sections:
        section.top_margin = Inches(0.7)
        section.bottom_margin = Inches(0.7)
        section.left_margin = Inches(0.75)
        section.right_margin = Inches(0.75)

    title_p = doc.add_paragraph()
    title_p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    title_p.paragraph_format.space_after = Pt(2)
    rt = title_p.add_run("Kongos Rice Mill CRM\n")
    rt.bold = True
    rt.font.size = Pt(22)
    rt.font.color.rgb = COLOR_PRIMARY
    rs = title_p.add_run("Frontend Step-by-Step Integration Guide (Dec 7 Updates)\n")
    rs.bold = True
    rs.font.size = Pt(14)
    rs.font.color.rgb = COLOR_SECONDARY
    rm = title_p.add_run(
        "Scope: HR KYC/Bank (Cloudinary), Department & Designation Mapping, and 3 x 8-Hour Editable Shifts\n"
        "Date: December 7, 2026  |  Auth Header: Authorization: Bearer <access_token>"
    )
    rm.font.size = Pt(9.5)
    rm.font.color.rgb = COLOR_MUTED

    add_callout(
        doc,
        "Matching Postman Collection (23 Endpoints)",
        "Import file: Kongos_Rice_Mill_CRM_-_Dec07_HR_KYC_Dept_Desg_&_Shifts.postman_collection.json\n"
        "Contains all 23 verified endpoints grouped into 3 folders matching every section below.",
    )

    add_heading(doc, "Complete API Index (23 Endpoints)", level=1)
    add_table(
        doc,
        ["Section", "Method", "Endpoint", "Roles", "Purpose"],
        [
            ["HR KYC/Bank", "POST", "/staff/hr/hire-json", "hr, admin, owner", "JSON hire + Base64 KYC (Cloudinary) + bank"],
            ["HR KYC/Bank", "POST", "/staff/hr/hire", "hr, admin, owner", "Multipart hire + file uploads (Cloudinary)"],
            ["HR KYC/Bank", "GET", "/staff/hr/all", "hr, admin, owner", "Master list (?department_id=, ?designation_id=)"],
            ["HR KYC/Bank", "GET", "/staff/hr/{user_id}", "hr, admin, owner", "Single staff detail (KYC, bank, dept, desg)"],
            ["HR KYC/Bank", "PATCH", "/staff/hr/{user_id}", "hr, admin, owner", "JSON update (Base64 KYC, bank, dept/desg)"],
            ["HR KYC/Bank", "PATCH", "/staff/hr/{user_id}/form", "hr, admin, owner", "Multipart update (KYC files, bank, dept/desg)"],
            ["Department", "GET", "/staff/hr/departments", "hr, admin, owner", "List departments (auto-seeds 8 defaults)"],
            ["Department", "POST", "/staff/hr/departments", "hr, admin, owner", "Create department"],
            ["Department", "PATCH", "/staff/hr/departments/{dept_id}", "hr, admin, owner", "Edit/toggle department"],
            ["Department", "DELETE", "/staff/hr/departments/{dept_id}", "hr, admin, owner", "Soft-delete department"],
            ["Designation", "GET", "/staff/hr/designations", "hr, admin, owner", "List designations (?department_id= filter)"],
            ["Designation", "POST", "/staff/hr/designations", "hr, admin, owner", "Create designation"],
            ["Designation", "PATCH", "/staff/hr/designations/{desg_id}", "hr, admin, owner", "Edit/toggle designation"],
            ["Designation", "DELETE", "/staff/hr/designations/{desg_id}", "hr, admin, owner", "Soft-delete designation"],
            ["Mapping", "PATCH", "/staff/hr/{user_id}/mapping", "hr, admin, owner", "Quick assign department_id & designation_id"],
            ["Shifts", "GET", "/attendance/hr/shifts", "hr, admin, owner", "List 3 x 8h shifts (06-14, 14-22, 22-06)"],
            ["Shifts", "PATCH", "/attendance/hr/shifts/{shift_id}", "hr, admin, owner", "Edit shift timings, grace, break, min hrs"],
            ["Shifts", "GET", "/attendance/hr/shift-assignments", "hr, admin, owner", "List active shift assignments"],
            ["Shifts", "POST", "/attendance/hr/shift-assignments", "hr, admin, owner", "Assign shift (auto-expires prior open shift)"],
            ["Shifts", "DELETE", "/attendance/hr/shift-assignments/{id}", "hr, admin, owner", "Unassign shift (reverts to Shift-Free)"],
            ["Attendance", "GET", "/attendance/dashboard", "Any role", "Shift-aware dashboard (Night Shift safe)"],
            ["Attendance", "POST", "/attendance/punch-in", "Any role", "Applies assigned shift grace & late mins"],
            ["Attendance", "POST", "/attendance/punch-out", "Any role", "Closes day or overnight shift (PRESENT/HALF)"],
        ],
        col_widths=[0.9, 0.65, 2.25, 1.15, 1.95],
    )

    # Part 1
    add_heading(doc, "Part 1: Department & Designation Master + Cascading Dropdowns", level=1)
    add_para(doc, "Load Departments and Designations first so Hire/Edit Staff forms can render cascading dropdowns.")
    add_code_block(
        doc,
        "// Step 1: Load active departments (auto-seeds 8 defaults on first call)\n"
        "GET {{base_url}}/staff/hr/departments?active_only=true\n\n"
        "// Step 2: Load designations filtered by selected department\n"
        "GET {{base_url}}/staff/hr/designations?department_id=1&active_only=true\n\n"
        "// Step 3: Manage masters (HR / Admin / Owner)\n"
        "POST   /staff/hr/departments         { \"name\": \"Lab & Moisture\", \"code\": \"DEPT_LAB\" }\n"
        "PATCH  /staff/hr/departments/{id}    { \"name\": \"Lab & Moisture Testing\", \"is_active\": true }\n"
        "DELETE /staff/hr/departments/{id}\n"
        "POST   /staff/hr/designations        { \"name\": \"Senior Lab Analyst\", \"department_id\": 1 }\n"
        "PATCH  /staff/hr/designations/{id}   { \"name\": \"Lead Lab Analyst\", \"is_active\": true }\n"
        "DELETE /staff/hr/designations/{id}",
    )

    # Part 2
    add_heading(doc, "Part 2: HR Hiring & Profile KYC (Cloudinary) + Bank Details", level=1)
    add_heading(doc, "Option A: Using JSON (POST /staff/hr/hire-json)", level=2)
    add_para(
        doc,
        "Convert selected image files (profile_pic, aadhar_image, pan_card_image) to Base64 Data URIs. "
        "Backend validates image magic bytes (JPG/PNG/WEBP, <= 2 MB) and uploads them directly to Cloudinary.",
    )
    add_code_block(
        doc,
        "export function fileToDataUrl(file: File): Promise<string> {\n"
        "  return new Promise((resolve, reject) => {\n"
        "    const reader = new FileReader();\n"
        "    reader.onload = () => resolve(String(reader.result));\n"
        "    reader.onerror = () => reject(new Error('Failed to read image file'));\n"
        "    reader.readAsDataURL(file);\n"
        "  });\n"
        "}",
    )
    add_heading(doc, "Request Payload (POST /staff/hr/hire-json)", level=3)
    add_code_block(
        doc,
        '{\n'
        '  "role": "gate_guard",\n'
        '  "name": "Raju Guard",\n'
        '  "mobile": "9876500002",\n'
        '  "address": "Mill Gate Colony",\n'
        '  "email": "raju.guard@kongos.com",\n'
        '  "profile_pic": "data:image/jpeg;base64,...",\n'
        '  "aadhar_image": "data:image/jpeg;base64,...",\n'
        '  "pan_card_image": "data:image/jpeg;base64,...",\n'
        '  "bank_name": "State Bank of India",\n'
        '  "account_number": "30456789123",\n'
        '  "ifsc_code": "SBIN0001234",\n'
        '  "department_id": 1,\n'
        '  "designation_id": 1\n'
        '}',
    )
    add_heading(doc, "Response Payload (201 Created)", level=3)
    add_code_block(
        doc,
        '{\n'
        '  "id": 25,\n'
        '  "name": "Raju Guard",\n'
        '  "mobile": "9876500002",\n'
        '  "profile_pic_url": "https://res.cloudinary.com/.../kognos_crm/staff_profiles/abc.jpg",\n'
        '  "aadhar_image_url": "https://res.cloudinary.com/.../kognos_crm/staff_kyc/def.jpg",\n'
        '  "pan_card_image_url": "https://res.cloudinary.com/.../kognos_crm/staff_kyc/ghi.jpg",\n'
        '  "bank_name": "State Bank of India",\n'
        '  "account_number": "30456789123",\n'
        '  "ifsc_code": "SBIN0001234",\n'
        '  "department_id": 1,\n'
        '  "department_name": "Gate Security",\n'
        '  "designation_id": 1,\n'
        '  "designation_name": "Security Guard",\n'
        '  "role": "gate_guard",\n'
        '  "is_active": true\n'
        '}',
    )
    add_bullet(doc, "Send FormData with profile_pic, aadhar_image, pan_card_image files + text fields.", "Option B (Multipart POST /staff/hr/hire): ")
    add_bullet(doc, "GET /staff/hr/all?department_id=1&designation_id=1 and GET /staff/hr/{user_id} expose all Cloudinary URLs, bank details, and department/designation.", "Directory & Detail: ")
    add_bullet(doc, "PATCH /staff/hr/{user_id} (JSON), PATCH /staff/hr/{user_id}/form (Multipart), or PATCH /staff/hr/{user_id}/mapping ({ department_id, designation_id }). Replacing an image auto-deletes the old asset from Cloudinary.", "Update & Remapping: ")
    add_bullet(doc, "ifsc_code must match ^[A-Z]{4}0[A-Z0-9]{6}$ (11 chars, auto-uppercased); account_number 6-30 alphanumeric chars.", "Validation Rules: ")

    # Part 3
    add_heading(doc, "Part 3: 3 x 8-Hour Editable Shifts & Overnight Attendance", level=1)
    add_bullet(doc, "SHIFT_MORNING (06:00-14:00), SHIFT_EVENING (14:00-22:00), and SHIFT_NIGHT (22:00-06:00, is_overnight: true). All default to 480 mins full day / 240 mins half day.", "3 Default 8-Hour Shifts: ")
    add_bullet(doc, "PATCH /attendance/hr/shifts/{shift_id} lets HR, Admin, or Owner edit name, start_time, end_time, grace_period_minutes, break_duration_minutes, full_day_minimum_minutes, half_day_minimum_minutes, and is_active.", "Editable Shifts (HR & Admin): ")
    add_code_block(
        doc,
        "// Assign shift to any role/worker (auto-closes previous open-ended assignment):\n"
        "POST /attendance/hr/shift-assignments\n"
        '{ "user_id": 14, "shift_id": 1, "effective_from": "2026-12-07", "effective_to": null }\n\n'
        "// List assignments & unassign (reverts worker to Shift-Free mode):\n"
        "GET    /attendance/hr/shift-assignments?user_id=14\n"
        "DELETE /attendance/hr/shift-assignments/{assignment_id}",
    )
    add_heading(doc, "Shift-Aware 12:00 AM IST Reset Behavior", level=2)
    add_bullet(doc, "Auto-resets daily at 12:00 AM IST Midnight; forgotten ON_DUTY sessions close as INCOMPLETE.", "Morning, Evening & Shift-Free: ")
    add_bullet(doc, "Stays ON_DUTY past 12:00 AM IST until shift_end + 4 hours (10:00 AM IST) so workers can punch out cleanly at 06:00 AM.", "Night Shift (22:00 - 06:00): ")
    add_bullet(doc, "late_minutes is calculated against shift.start_time + grace_period_minutes; net hours >= full_day_minimum_minutes (480) = PRESENT (+ overtime), < 480 = HALF_DAY.", "Calculation Rules: ")

    doc.save(output_path)


if __name__ == "__main__":
    out_file = os.path.abspath(
        os.path.join(
            os.path.dirname(__file__),
            "..",
            "Kongos_Rice_Mill_CRM_Dec07_HR_KYC_Dept_Desg_&_Shifts_Frontend_Guide.docx",
        )
    )
    build_doc(out_file)
    print(f"Generated Word document: {out_file}")
