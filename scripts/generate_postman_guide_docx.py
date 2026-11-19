import os
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls

def set_cell_background(cell, fill_hex):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    tcPr.append(shd)

def set_cell_margins(cell, top=100, bottom=100, left=150, right=150):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = parse_xml(f'<w:tcMar {nsdecls("w")}><w:top w:w="{top}" w:type="dxa"/><w:bottom w:w="{bottom}" w:type="dxa"/><w:left w:w="{left}" w:type="dxa"/><w:right w:w="{right}" w:type="dxa"/></w:tcMar>')
    tcPr.append(tcMar)

def create_postman_guide():
    doc = Document()

    # Page Margins: 0.75 in
    for section in doc.sections:
        section.top_margin = Inches(0.75)
        section.bottom_margin = Inches(0.75)
        section.left_margin = Inches(0.75)
        section.right_margin = Inches(0.75)

    COLOR_PRIMARY = RGBColor(24, 76, 120)     # Deep Navy
    COLOR_SECONDARY = RGBColor(41, 128, 185)  # Steel Blue
    COLOR_DARK = RGBColor(44, 62, 80)         # Charcoal
    COLOR_MUTED = RGBColor(127, 140, 141)     # Gray
    HEX_HEADER_BG = "1F4E79"
    HEX_ROW_ALT = "F2F5F8"

    # Title
    p_title = doc.add_paragraph()
    p_title.paragraph_format.space_before = Pt(0)
    p_title.paragraph_format.space_after = Pt(4)
    r_title = p_title.add_run("KONGOS RICE MILL CRM")
    r_title.font.name = "Calibri"
    r_title.font.size = Pt(24)
    r_title.font.bold = True
    r_title.font.color.rgb = COLOR_PRIMARY

    # Subtitle
    p_sub = doc.add_paragraph()
    p_sub.paragraph_format.space_before = Pt(0)
    p_sub.paragraph_format.space_after = Pt(16)
    r_sub = p_sub.add_run("HR Staff Hiring & Onboarding — Step-by-Step Postman Testing Guide & API Explanation")
    r_sub.font.name = "Calibri"
    r_sub.font.size = Pt(14)
    r_sub.font.color.rgb = COLOR_SECONDARY

    # Metadata Box
    meta_table = doc.add_table(rows=5, cols=2)
    meta_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    meta_data = [
        ("Base URL (Render Production):", "https://rice-mill-kongos-backend.onrender.com"),
        ("Postman Collection Name:", "Kongos Rice Mill - HR Staff Hiring & Onboarding"),
        ("Postman Schema Version:", "Collection v2.1.0"),
        ("Document Version / Date:", "v2.0 (November 2026)"),
        ("Target Stakeholders:", "QA Engineers, Frontend Developers, HR Operations, Mill IT Admins"),
    ]
    for i, (k, v) in enumerate(meta_data):
        row = meta_table.rows[i]
        c0, c1 = row.cells[0], row.cells[1]
        c0.width = Inches(2.5)
        c1.width = Inches(4.5)
        set_cell_background(c0, "EBF1F5")
        set_cell_background(c1, "F8F9FA")
        set_cell_margins(c0, top=70, bottom=70, left=120, right=120)
        set_cell_margins(c1, top=70, bottom=70, left=120, right=120)

        r0 = c0.paragraphs[0].add_run(k)
        r0.font.name = "Calibri"
        r0.font.bold = True
        r0.font.size = Pt(9.5)
        r0.font.color.rgb = COLOR_DARK

        r1 = c1.paragraphs[0].add_run(v)
        r1.font.name = "Calibri"
        r1.font.size = Pt(9.5)
        r1.font.color.rgb = COLOR_PRIMARY if "https" in v else COLOR_DARK

    doc.add_paragraph().paragraph_format.space_after = Pt(10)

    def add_h1(text):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(16)
        p.paragraph_format.space_after = Pt(6)
        p.paragraph_format.keep_with_next = True
        r = p.add_run(text)
        r.font.name = "Calibri"
        r.font.size = Pt(15)
        r.font.bold = True
        r.font.color.rgb = COLOR_PRIMARY

    def add_h2(text):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(12)
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.keep_with_next = True
        r = p.add_run(text)
        r.font.name = "Calibri"
        r.font.size = Pt(12.5)
        r.font.bold = True
        r.font.color.rgb = COLOR_SECONDARY

    def add_h3(text):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(8)
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.keep_with_next = True
        r = p.add_run(text)
        r.font.name = "Calibri"
        r.font.size = Pt(10.5)
        r.font.bold = True
        r.font.color.rgb = COLOR_DARK

    def add_body(text, bold_prefix=None):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(4)
        if bold_prefix:
            rb = p.add_run(bold_prefix)
            rb.font.name = "Calibri"
            rb.font.size = Pt(9.5)
            rb.font.bold = True
            rb.font.color.rgb = COLOR_DARK
        r = p.add_run(text)
        r.font.name = "Calibri"
        r.font.size = Pt(9.5)
        r.font.color.rgb = COLOR_DARK
        return p

    def add_code_block(code_text):
        tbl = doc.add_table(rows=1, cols=1)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        cell = tbl.rows[0].cells[0]
        cell.width = Inches(7.0)
        set_cell_background(cell, "F4F6F7")
        set_cell_margins(cell, top=90, bottom=90, left=140, right=140)
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(code_text)
        r.font.name = "Consolas"
        r.font.size = Pt(8.5)
        r.font.color.rgb = RGBColor(33, 37, 41)
        doc.add_paragraph().paragraph_format.space_after = Pt(6)

    def style_table_header(row, headers, widths=None):
        for idx, text in enumerate(headers):
            cell = row.cells[idx]
            if widths and idx < len(widths):
                cell.width = Inches(widths[idx])
            set_cell_background(cell, HEX_HEADER_BG)
            set_cell_margins(cell, top=90, bottom=90, left=120, right=120)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            r = p.add_run(text)
            r.font.name = "Calibri"
            r.font.bold = True
            r.font.size = Pt(9.5)
            r.font.color.rgb = RGBColor(255, 255, 255)

    def add_table_row(row, values, is_alt=False, widths=None):
        for idx, text in enumerate(values):
            cell = row.cells[idx]
            if widths and idx < len(widths):
                cell.width = Inches(widths[idx])
            if is_alt:
                set_cell_background(cell, HEX_ROW_ALT)
            set_cell_margins(cell, top=70, bottom=70, left=120, right=120)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            r = p.add_run(str(text))
            r.font.name = "Calibri"
            r.font.size = Pt(9)
            r.font.color.rgb = COLOR_DARK

    # =========================================================================
    # SECTION 1: INTRODUCTION & AUTOMATION ARCHITECTURE
    # =========================================================================
    add_h1("1. Postman Collection Overview & Test Automation Architecture")
    add_body(
        "Is document ka maqsad 'Kongos Rice Mill - HR Staff Hiring & Onboarding' Postman collection ke har ek request, "
        "uske underlying business logic, aur step-by-step testing sequence ko detail me samjhana hai. "
        "Collection me total 5 logical folders hain jo HR hiring se lekar employee ke first login aur account suspension tak ke pure lifecycle ko cover karte hain."
    )
    add_body(
        "Smart Auto-Chaining (Manual Copy-Paste Ki Zarurat Nahi):",
        "Collection Automation: "
    )
    add_body("  1. Token Auto-Extraction: Folder 1 me jaise hi '1.2 Verify OTP - HR Manager' execute hota hai, Postman Test Script response me se JWT Access Token nikaal kar 'token_hr' collection variable me save kar deta hai.")
    add_body("  2. User ID & Mobile Auto-Extraction: Folder 2 me jaise hi '2.1 Hire Supervisor' execute hota hai, naye bane supervisor ki 'id' aur 'mobile' automatically 'hired_user_id' aur 'hired_mobile' variable me store ho jati hai.")
    add_body("  3. Downstream Propagation: Folder 4 (Department Management) aur Folder 5 (New Staff Login) seedha inhi variables ko use karte hain. Tester ko manually koi bhi ID ya token copy-paste nahi karna padta.")

    # Collection Variables Table
    add_h2("1.1 Collection Variables Reference Table")
    v_table = doc.add_table(rows=5, cols=4)
    v_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    v_widths = [1.6, 2.0, 1.8, 1.6]
    style_table_header(v_table.rows[0], ["Variable Name", "Default Value / Source", "Auto-Set Script", "Where It Is Used"], v_widths)
    v_rows = [
        ("baseUrl", "https://rice-mill-kongos-backend.onrender.com", "Manual configuration", "All 18 API requests"),
        ("token_hr", "Empty (initially)", "1.2 Verify OTP Test Script", "Folder 2, Folder 3, Folder 4 Authorization"),
        ("hired_user_id", "3 (Dynamic)", "2.1 Hire Supervisor Test Script", "Folder 4 (Get, Deactivate, Reactivate)"),
        ("hired_mobile", "9876543220 (Dynamic)", "2.1 Hire Supervisor Test Script", "Folder 5 (Send OTP & Verify OTP)"),
    ]
    for i, vr in enumerate(v_rows):
        add_table_row(v_table.rows[i+1], vr, is_alt=(i % 2 == 1), widths=v_widths)

    doc.add_paragraph().paragraph_format.space_after = Pt(8)

    # =========================================================================
    # SECTION 2: FOLDER 1 - HR AUTHENTICATION
    # =========================================================================
    add_h1("2. Folder 1: HR Authentication (Unified OTP Login)")
    add_body(
        "Kongos Rice Mill CRM sabhi roles ke liye ek hi Single Unified OTP API use karta hai. "
        "HR Manager apne registered mobile number ke zariye OTP mangwata hai aur verify karke Bearer Token prapt karta hai."
    )

    add_h2("Request 1.1: Send OTP - HR Manager")
    add_body("POST {{baseUrl}}/auth/send-otp", "Method & URL: ")
    add_body("Headers: Content-Type: application/json")
    add_body("Description: HR Manager ke registered mobile number (9876543219) par OTP generate karta hai. Backend user record se role auto-detect karta hai.")
    add_code_block('// Request Body\n{\n    "mobile": "9876543219"\n}\n\n// Expected Response (200 OK)\n{\n    "detail": "OTP successfully sent to 9876543219",\n    "mobile": "9876543219",\n    "role": "hr",\n    "role_display": "HR",\n    "otp": "123456"\n}')

    add_h2("Request 1.2: Verify OTP - HR Manager")
    add_body("POST {{baseUrl}}/auth/verify-otp", "Method & URL: ")
    add_body("Headers: Content-Type: application/json")
    add_body("Description: OTP '123456' verify karke HR Manager ke liye JWT Access Token generate karta hai.")
    add_body("Postman Test Script Execution: Response ka 'access_token' automatically collection variable 'token_hr' me save ho jata hai.")
    add_code_block('// Request Body\n{\n    "mobile": "9876543219",\n    "otp": "123456"\n}\n\n// Expected Response (200 OK)\n{\n    "access_token": "eyJhbGciOiJIUzI1NiIsIn...",\n    "token_type": "bearer",\n    "role": "hr",\n    "role_display": "HR",\n    "user": {\n        "id": 10,\n        "username": "hr_pooja",\n        "full_name": "Pooja Malhotra (HR)",\n        "mobile": "9876543219",\n        "role": "hr"\n    }\n}')

    # =========================================================================
    # SECTION 3: FOLDER 2 - CENTRALIZED HR HIRING
    # =========================================================================
    add_h1("3. Folder 2: Centralized HR Hiring (Single API for All Roles)")
    add_body(
        "Pehle frontend ko har ek department ke liye alag-alag URL integrate karna padta tha. "
        "Humne ek powerful centralized hiring API develop ki hai: POST /staff/hr/hire-json. "
        "HR sirf candidate ki details aur 'role' key bhejta hai; backend automatically matching service ko call karke user account aur role profile create kar deta hai."
    )

    add_h2("Request 2.1: Hire Supervisor (New Module Verification)")
    add_body("POST {{baseUrl}}/staff/hr/hire-json", "Method & URL: ")
    add_body("Headers: Authorization: Bearer {{token_hr}}, Content-Type: application/json")
    add_body("Description: Naye Supervisor ko hire karta hai. Backend me 'users' table me entry banti hai aur newly developed 'supervisor_profiles' table me link hoti hai.")
    add_body("Postman Test Script Execution: Response se supervisor ki 'id' -> 'hired_user_id' aur 'mobile' -> 'hired_mobile' me auto-save ho jati hai.")
    add_code_block('// Request Body\n{\n    "role": "supervisor",\n    "name": "Vikram Rathore",\n    "mobile": "9876543220",\n    "address": "Mandi Yard Area, Karnal, Haryana",\n    "email": "vikram.supervisor@kongosrice.com",\n    "password": "Super@123"\n}\n\n// Expected Response (201 Created)\n{\n    "id": 11,\n    "name": "Vikram Rathore",\n    "email": "vikram.supervisor@kongosrice.com",\n    "mobile": "9876543220",\n    "address": "Mandi Yard Area, Karnal, Haryana",\n    "profile_pic_url": null,\n    "role": "supervisor",\n    "role_display": "Supervisor",\n    "is_active": true\n}')

    add_h2("Request 2.2 to 2.6: Other Department Hiring Endpoints")
    add_body("Same centralized API POST /staff/hr/hire-json use karke baki sabhi roles ko hire kiya jata hai:")
    add_body("  • 2.2 Hire Weighbridge Operator: role = 'weighbridge', mobile = '9876543213'. User + WeighbridgeProfile banta hai.")
    add_body("  • 2.3 Hire Gate Guard: role = 'gate_guard', mobile = '9876543212'. User + GateGuardProfile banta hai.")
    add_body("  • 2.4 Hire Godown Incharge: role = 'godown_incharge', mobile = '9876543215'. User + GodownInchargeProfile banta hai.")
    add_body("  • 2.5 Hire Quality Checker: role = 'checker', mobile = '9876543214'. User + CheckerProfile banta hai.")
    add_body("  • 2.6 Hire Accounts Staff: role = 'accounts', mobile = '9876543216'. User + AccountsProfile banta hai.")

    add_h3("Backend Safety Feature: Duplicate Mobile Number Block")
    add_body("Agar HR galti se kisi existing active staff ka mobile number dobara enter karega, to backend turant 400 Bad Request dega: 'This mobile number already exists'. Duplicate users banana impossible hai.")

    # =========================================================================
    # SECTION 4: FOLDER 3 - HR MASTER STAFF LIST & SEARCH
    # =========================================================================
    add_h1("4. Folder 3: HR Master Staff List & Advanced Search")
    add_body(
        "HR dashboard par pure mill ke sabhi departments ke staff ko ek sath dekhne, filter karne aur search karne ke liye "
        "GET /staff/hr/all endpoint develop kiya gaya hai."
    )

    add_h2("Request 3.1: Get All Mill Staff (Master View)")
    add_body("GET {{baseUrl}}/staff/hr/all?skip=0&limit=100", "Method & URL: ")
    add_body("Headers: Authorization: Bearer {{token_hr}}")
    add_body("Description: Pure mill ke sabhi 8 departments ke staff ko ek master JSON array me return karta hai with total count.")
    add_code_block('// Expected Response (200 OK)\n{\n    "total": 6,\n    "items": [\n        {\n            "user_id": 11,\n            "username": "sp_9a12c8b7e4",\n            "full_name": "Vikram Rathore",\n            "role": "supervisor",\n            "role_display": "Supervisor",\n            "mobile": "9876543220",\n            "email": "vikram.supervisor@kongosrice.com",\n            "address": "Mandi Yard Area, Karnal, Haryana",\n            "profile_pic_url": null,\n            "is_active": true,\n            "created_at": "2026-11-17T11:00:00+00:00"\n        },\n        ...\n    ]\n}')

    add_h2("Request 3.2: Filter by Department / Role")
    add_body("GET {{baseUrl}}/staff/hr/all?role=supervisor", "Method & URL: ")
    add_body("Description: Filter query param pass karne par sirf wahi staff aata hai jo us specific role me hain (e.g. supervisor, weighbridge, gate_guard).")

    add_h2("Request 3.3: Search Staff by Keyword")
    add_body("GET {{baseUrl}}/staff/hr/all?search=Vikram", "Method & URL: ")
    add_body("Description: Search query param pass karne par backend name, mobile, username, email aur role_display me LIKE '%keyword%' search karta hai.")

    # =========================================================================
    # SECTION 5: FOLDER 4 - DEPARTMENT MANAGEMENT & KILL-SWITCH
    # =========================================================================
    add_h1("5. Folder 4: Department-Specific Management & Security Kill-Switch")
    add_body(
        "Naye Supervisor module aur existing staff routers me HR role ko full management authority di gayi hai. "
        "HR kisi bhi staff ki profile dekh sakta hai aur emergency me uska account suspend (deactivate) kar sakta hai."
    )

    add_h2("Request 4.1 & 4.2: Department Listing & Profile Fetch")
    add_body("GET {{baseUrl}}/staff/supervisor — Sabhi supervisors ki list return karta hai.")
    add_body("GET {{baseUrl}}/staff/supervisor/{{hired_user_id}} — Specific supervisor ki detailed profile return karta hai.")

    add_h2("Request 4.3: Deactivate / Suspend Staff (Security Kill-Switch)")
    add_body("PATCH {{baseUrl}}/staff/supervisor/{{hired_user_id}}/status", "Method & URL: ")
    add_body("Headers: Authorization: Bearer {{token_hr}}, Content-Type: application/json")
    add_body("Description: Staff ka is_active status False set karta hai. Ye security kill-switch hai.")
    add_code_block('// Request Body\n{\n    "is_active": false\n}\n\n// Expected Response (200 OK)\n{\n    "id": 11,\n    "name": "Vikram Rathore",\n    "mobile": "9876543220",\n    "is_active": false\n}')

    add_h3("Kill-Switch Verification Impact")
    add_body("Jaise hi is_active = false hota hai:")
    add_body("  1. Staff ka active JWT session turant invalidate ho jata hai (deps.py check karta hai user.is_active).")
    add_body("  2. Agar staff dobara OTP se login karne ki koshish karega, to backend 400 Bad Request throw karega: 'Account is inactive, please contact the admin'.")

    add_h2("Request 4.4: Reactivate Staff")
    add_body("PATCH {{baseUrl}}/staff/supervisor/{{hired_user_id}}/status with payload {'is_active': true}. Staff account turant unblock ho jata hai aur wo normal login kar sakta hai.")

    # =========================================================================
    # SECTION 6: FOLDER 5 - NEW STAFF FIRST-TIME LOGIN
    # =========================================================================
    add_h1("6. Folder 5: Newly Hired Staff First-Time Login Verification")
    add_body(
        "HR dwara hire kiye gaye staff ka real-world login verify karne ke liye ye folder banaya gaya hai. "
        "Ye verify karta hai ki naya staff bina kisi password ke direct single unified OTP se login kar sakta hai."
    )

    add_h2("Request 5.1: Send OTP to Hired Staff")
    add_body("POST {{baseUrl}}/auth/send-otp", "Method & URL: ")
    add_body("Body: {'mobile': '{{hired_mobile}}'}")
    add_body("Description: Variable {{hired_mobile}} automatically pick karta hai. Response me OTP '123456' return hota hai.")

    add_h2("Request 5.2: Verify OTP & Issue Role Token")
    add_body("POST {{baseUrl}}/auth/verify-otp", "Method & URL: ")
    add_body("Body: {'mobile': '{{hired_mobile}}', 'otp': '123456'}")
    add_body("Expected Result: Naye staff ko uska personal Bearer Access Token mil jata hai jisme uska assigned role (e.g. 'supervisor') encoded hota hai.")

    # =========================================================================
    # SECTION 7: STEP-BY-STEP TESTING WORKFLOW EXECUTION
    # =========================================================================
    add_h1("7. Recommended Postman Testing Sequence (Quick Checklist)")
    add_body("Postman me testing shuru karne ke liye in steps ko kramashah (in order) execute karein:")
    add_body("  Step 1: Folder 01 kholein $\\rightarrow$ Run '1.1 Send OTP' $\\rightarrow$ Run '1.2 Verify OTP'. Check karein ki 'token_hr' variable set ho gaya.")
    add_body("  Step 2: Folder 02 kholein $\\rightarrow$ Run '2.1 Hire Supervisor'. Check karein ki Status 201 Created aaya aur 'hired_user_id' save ho gayi.")
    add_body("  Step 3: Run '2.2' se '2.6' tak (Weighbridge, Gate Guard, Godown, Checker, Accounts). Sabhi roles successfully hire ho jayenge.")
    add_body("  Step 4: Folder 03 kholein $\\rightarrow$ Run '3.1 Get All Mill Staff'. Check karein ki master list me sabhi 6 naye staff dikh rahe hain.")
    add_body("  Step 5: Run '3.2 Filter by Role' (role=supervisor) aur '3.3 Search Staff' (search=Vikram) check karein.")
    add_body("  Step 6: Folder 04 kholein $\\rightarrow$ Run '4.2 Get Single Supervisor' $\\rightarrow$ Run '4.3 Deactivate Staff' (is_active = false).")
    add_body("  Step 7: Folder 05 kholein $\\rightarrow$ Run '5.1 Send OTP' $\\rightarrow$ Run '5.2 Verify OTP'. Verify karein ki deactivated staff login block ho raha hai ('Account is inactive').")
    add_body("  Step 8: Wapas Folder 04 me jakar '4.4 Reactivate Staff' run karein $\\rightarrow$ Folder 05 me '5.2 Verify OTP' dobara chalayein $\\rightarrow$ Login successfully ho jayega!")

    # Save document
    out_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    out_path = os.path.join(out_dir, "Kongos_Rice_Mill_HR_Postman_Testing_Guide.docx")
    doc.save(out_path)
    print(f"Document successfully created at: {out_path}")

if __name__ == "__main__":
    create_postman_guide()
