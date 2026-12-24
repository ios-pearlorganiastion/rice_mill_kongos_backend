import json
import os


def url_obj(path_parts, query=None):
    raw_path = "/".join(path_parts)
    raw = f"{{{{base_url}}}}/{raw_path}"
    obj = {
        "raw": raw,
        "host": ["{{base_url}}"],
        "path": path_parts,
    }
    if query:
        active_qs = "&".join(f"{q['key']}={q['value']}" for q in query if not q.get("disabled"))
        if active_qs:
            obj["raw"] = f"{raw}?{active_qs}"
        obj["query"] = query
    return obj


def json_request(name, method, path_parts, body=None, query=None, description="", test_script=None):
    headers = [{"key": "Authorization", "value": "Bearer {{access_token}}", "type": "text"}]
    req = {
        "method": method,
        "header": headers,
        "url": url_obj(path_parts, query=query),
        "description": description,
    }
    if body is not None:
        headers.append({"key": "Content-Type", "value": "application/json", "type": "text"})
        req["body"] = {
            "mode": "raw",
            "raw": json.dumps(body, indent=2),
            "options": {"raw": {"language": "json"}},
        }
    item = {"name": name, "request": req}
    if test_script:
        item["event"] = [{"listen": "test", "script": {"type": "text/javascript", "exec": test_script}}]
    return item


def formdata_request(name, method, path_parts, formdata, description=""):
    return {
        "name": name,
        "request": {
            "method": method,
            "header": [{"key": "Authorization", "value": "Bearer {{access_token}}", "type": "text"}],
            "body": {
                "mode": "formdata",
                "formdata": formdata,
            },
            "url": url_obj(path_parts),
            "description": description,
        },
    }


SAMPLE_1PX_JPEG_DATA_URI = (
    "data:image/jpeg;base64,/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8U"
    "HRofHh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/wAALCAABAAEBAREA/8QAFAABAAAAAAAAAAAAAAAAAAAACf"
    "/EABQQAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQEAAD8AVN//2Q=="
)

SAVE_STAFF_USER_ID = [
    "if (pm.response.code === 200 || pm.response.code === 201) {",
    "    var d = pm.response.json();",
    "    if (d.id) pm.collectionVariables.set('staff_user_id', String(d.id));",
    "}",
]

SAVE_DEPT_ID = [
    "if (pm.response.code === 200 || pm.response.code === 201) {",
    "    var d = pm.response.json();",
    "    if (d.id) pm.collectionVariables.set('department_id', String(d.id));",
    "}",
]

SAVE_DESG_ID = [
    "if (pm.response.code === 200 || pm.response.code === 201) {",
    "    var d = pm.response.json();",
    "    if (d.id) pm.collectionVariables.set('designation_id', String(d.id));",
    "}",
]

SAVE_ASSIGNMENT_ID = [
    "if (pm.response.code === 200 || pm.response.code === 201) {",
    "    var d = pm.response.json();",
    "    if (d.assignment_id) pm.collectionVariables.set('assignment_id', String(d.assignment_id));",
    "}",
]


collection = {
    "info": {
        "_postman_id": "kongos-crm-dec07-hr-kyc-dept-desg-shifts-2026",
        "name": "Kongos Rice Mill CRM - Dec 07 Updates (HR KYC/Bank Cloudinary, Dept/Designation & 3x8h Shifts)",
        "description": (
            "Covers ONLY December 7, 2026 changes & developments:\n"
            "1. HR Hiring & Profile CRUD with Aadhar/PAN/Profile Cloudinary Upload + Bank Details\n"
            "2. Department & Designation Master CRUD + Employee Mapping\n"
            "3. 3 x 8-Hour Editable Shifts (HR & Admin), Shift Assignments & Shift-Aware Overnight Attendance"
        ),
        "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
    },
    "variable": [
        {"key": "base_url", "value": "http://localhost:8000", "type": "string"},
        {"key": "access_token", "value": "", "type": "string"},
        {"key": "staff_user_id", "value": "14", "type": "string"},
        {"key": "department_id", "value": "1", "type": "string"},
        {"key": "designation_id", "value": "1", "type": "string"},
        {"key": "shift_id", "value": "1", "type": "string"},
        {"key": "assignment_id", "value": "1", "type": "string"},
    ],
    "item": [
        {
            "name": "1. HR Hiring & Profile KYC (Cloudinary) + Bank Details",
            "item": [
                json_request(
                    "POST Hire Employee JSON (KYC + Bank + Dept/Desg + Cloudinary)",
                    "POST",
                    ["staff", "hr", "hire-json"],
                    body={
                        "role": "gate_guard",
                        "name": "Raju Guard",
                        "mobile": "9876500002",
                        "address": "Mill Gate Colony",
                        "email": "raju.guard@kongos.com",
                        "profile_pic": SAMPLE_1PX_JPEG_DATA_URI,
                        "aadhar_image": SAMPLE_1PX_JPEG_DATA_URI,
                        "pan_card_image": SAMPLE_1PX_JPEG_DATA_URI,
                        "bank_name": "State Bank of India",
                        "account_number": "30456789123",
                        "ifsc_code": "SBIN0001234",
                        "department_id": 1,
                        "designation_id": 1,
                    },
                    description="Accepts Base64/data-URI (or HTTPS URL) for profile_pic, aadhar_image, pan_card_image -> uploads to Cloudinary and validates IFSC/Account No.",
                    test_script=SAVE_STAFF_USER_ID,
                ),
                formdata_request(
                    "POST Hire Employee Multipart Form (Files -> Cloudinary)",
                    "POST",
                    ["staff", "hr", "hire"],
                    formdata=[
                        {"key": "role", "value": "weighbridge", "type": "text"},
                        {"key": "name", "value": "Mohan Operator", "type": "text"},
                        {"key": "mobile", "value": "9876500003", "type": "text"},
                        {"key": "address", "value": "Weighbridge Colony", "type": "text"},
                        {"key": "email", "value": "mohan.wb@kongos.com", "type": "text"},
                        {"key": "bank_name", "value": "Punjab National Bank", "type": "text"},
                        {"key": "account_number", "value": "998877665544", "type": "text"},
                        {"key": "ifsc_code", "value": "PUNB0123400", "type": "text"},
                        {"key": "department_id", "value": "{{department_id}}", "type": "text"},
                        {"key": "designation_id", "value": "{{designation_id}}", "type": "text"},
                        {"key": "profile_pic", "type": "file", "src": ""},
                        {"key": "aadhar_image", "type": "file", "src": ""},
                        {"key": "pan_card_image", "type": "file", "src": ""},
                    ],
                    description="Multipart form hiring endpoint uploading profile_pic, aadhar_image, and pan_card_image to Cloudinary.",
                ),
                json_request(
                    "GET Master Staff List (with KYC, Bank & Dept/Desg Filters)",
                    "GET",
                    ["staff", "hr", "all"],
                    query=[
                        {"key": "role", "value": "", "disabled": True},
                        {"key": "is_active", "value": "true", "disabled": True},
                        {"key": "search", "value": "", "disabled": True},
                        {"key": "department_id", "value": "{{department_id}}", "disabled": True},
                        {"key": "designation_id", "value": "{{designation_id}}", "disabled": True},
                        {"key": "skip", "value": "0"},
                        {"key": "limit", "value": "100"},
                    ],
                    description="Returns all employees with aadhar_image_url, pan_card_image_url, bank_name, account_number, ifsc_code, department_name, and designation_name.",
                ),
                json_request(
                    "GET Single Staff Detail (KYC + Bank + Dept/Desg)",
                    "GET",
                    ["staff", "hr", "{{staff_user_id}}"],
                    description="Returns full staff detail including Cloudinary KYC URLs, bank details, department, and designation.",
                ),
                json_request(
                    "PATCH Update Staff JSON (KYC + Bank + Dept/Desg)",
                    "PATCH",
                    ["staff", "hr", "{{staff_user_id}}"],
                    body={
                        "bank_name": "HDFC Bank",
                        "account_number": "50100234567890",
                        "ifsc_code": "HDFC0000123",
                        "pan_card_image": SAMPLE_1PX_JPEG_DATA_URI,
                        "department_id": 1,
                        "designation_id": 1,
                    },
                    description="Partial JSON update supporting Base64 KYC/profile images (replaces old asset on Cloudinary), bank details, department_id, and designation_id.",
                ),
                formdata_request(
                    "PATCH Update Staff Multipart Form (KYC + Bank + Dept/Desg)",
                    "PATCH",
                    ["staff", "hr", "{{staff_user_id}}", "form"],
                    formdata=[
                        {"key": "bank_name", "value": "ICICI Bank", "type": "text"},
                        {"key": "ifsc_code", "value": "ICIC0000456", "type": "text"},
                        {"key": "department_id", "value": "{{department_id}}", "type": "text"},
                        {"key": "designation_id", "value": "{{designation_id}}", "type": "text"},
                        {"key": "aadhar_image", "type": "file", "src": ""},
                        {"key": "pan_card_image", "type": "file", "src": ""},
                    ],
                    description="Multipart update for staff profile, Aadhar/PAN files, bank info, and department/designation.",
                ),
            ],
        },
        {
            "name": "2. Department & Designation Master + Staff Mapping",
            "item": [
                json_request(
                    "GET All Departments (Auto-Seeds 8 Defaults)",
                    "GET",
                    ["staff", "hr", "departments"],
                    query=[{"key": "active_only", "value": "true"}],
                    description="Returns all departments (auto-seeds 8 standard rice mill departments if empty).",
                ),
                json_request(
                    "POST Create Department",
                    "POST",
                    ["staff", "hr", "departments"],
                    body={
                        "name": "Lab & Moisture",
                        "code": "DEPT_LAB",
                        "description": "Grain moisture and laboratory testing",
                    },
                    description="Creates a new department (HR, Admin, Owner).",
                    test_script=SAVE_DEPT_ID,
                ),
                json_request(
                    "PATCH Update Department",
                    "PATCH",
                    ["staff", "hr", "departments", "{{department_id}}"],
                    body={
                        "name": "Lab & Moisture Testing",
                        "is_active": True,
                    },
                    description="Updates department name, code, description, or active status.",
                ),
                json_request(
                    "DELETE Soft-Delete Department",
                    "DELETE",
                    ["staff", "hr", "departments", "{{department_id}}"],
                    description="Soft-deletes and deactivates a department.",
                ),
                json_request(
                    "GET Designations (Optional ?department_id Filter)",
                    "GET",
                    ["staff", "hr", "designations"],
                    query=[
                        {"key": "department_id", "value": "{{department_id}}", "disabled": True},
                        {"key": "active_only", "value": "true"},
                    ],
                    description="Returns all designations (auto-seeds 9 defaults if empty). Pass ?department_id= for cascading dropdowns.",
                ),
                json_request(
                    "POST Create Designation",
                    "POST",
                    ["staff", "hr", "designations"],
                    body={
                        "name": "Senior Lab Analyst",
                        "code": "DESG_SR_LAB",
                        "department_id": 1,
                        "description": "Senior grain moisture analyst",
                    },
                    description="Creates a new designation optionally linked to a department.",
                    test_script=SAVE_DESG_ID,
                ),
                json_request(
                    "PATCH Update Designation",
                    "PATCH",
                    ["staff", "hr", "designations", "{{designation_id}}"],
                    body={
                        "name": "Lead Lab Analyst",
                        "is_active": True,
                    },
                    description="Updates designation name, code, department_id, or active status.",
                ),
                json_request(
                    "DELETE Soft-Delete Designation",
                    "DELETE",
                    ["staff", "hr", "designations", "{{designation_id}}"],
                    description="Soft-deletes and deactivates a designation.",
                ),
                json_request(
                    "PATCH Map Employee to Department & Designation",
                    "PATCH",
                    ["staff", "hr", "{{staff_user_id}}", "mapping"],
                    body={
                        "department_id": 1,
                        "designation_id": 1,
                    },
                    description="Quickly assigns or updates Department and Designation for any existing staff member.",
                ),
            ],
        },
        {
            "name": "3. 3x8h Editable Shifts, Assignments & Overnight Attendance",
            "item": [
                json_request(
                    "GET All Shifts (3 x 8-Hour Shifts)",
                    "GET",
                    ["attendance", "hr", "shifts"],
                    description="Lists Morning (06:00-14:00), Evening (14:00-22:00), and Night (22:00-06:00, is_overnight=true) 8-hour shifts.",
                ),
                json_request(
                    "PATCH Edit Shift (HR & Admin)",
                    "PATCH",
                    ["attendance", "hr", "shifts", "{{shift_id}}"],
                    body={
                        "name": "Morning Shift A (8h)",
                        "start_time": "06:00",
                        "end_time": "14:00",
                        "is_overnight": False,
                        "grace_period_minutes": 15,
                        "break_duration_minutes": 0,
                        "full_day_minimum_minutes": 480,
                        "half_day_minimum_minutes": 240,
                        "is_active": True,
                    },
                    description="Allows HR, Admin, or Owner to edit any shift timings, grace, break, or minimum minutes.",
                ),
                json_request(
                    "GET Shift Assignments List",
                    "GET",
                    ["attendance", "hr", "shift-assignments"],
                    query=[
                        {"key": "user_id", "value": "{{staff_user_id}}", "disabled": True},
                        {"key": "shift_id", "value": "{{shift_id}}", "disabled": True},
                    ],
                    description="Lists employee shift assignments (HR, Admin, Owner).",
                ),
                json_request(
                    "POST Assign Shift to Employee (Auto-Expires Prior Shift)",
                    "POST",
                    ["attendance", "hr", "shift-assignments"],
                    body={
                        "user_id": 14,
                        "shift_id": 1,
                        "effective_from": "2026-12-07",
                        "effective_to": None,
                    },
                    description="Assigns a shift to any role/worker and automatically closes previous open-ended assignments.",
                    test_script=SAVE_ASSIGNMENT_ID,
                ),
                json_request(
                    "DELETE Remove Shift Assignment (Reverts to Shift-Free)",
                    "DELETE",
                    ["attendance", "hr", "shift-assignments", "{{assignment_id}}"],
                    description="Removes shift assignment and reverts employee back to Shift-Free mode.",
                ),
                json_request(
                    "GET Attendance Dashboard (Shift-Aware & Overnight Safe)",
                    "GET",
                    ["attendance", "dashboard"],
                    description="Shows assigned shift_name/timings, keeps Night Shift ON_DUTY past 12 AM IST until shift end + 4h buffer, and resets Day/Shift-Free at 12 AM IST.",
                ),
                json_request(
                    "POST Punch In (Applies Assigned Shift Late Rules)",
                    "POST",
                    ["attendance", "punch-in"],
                    body={"method": "SELF_BUTTON", "device_meta": "Web Browser"},
                    description="Calculates late_minutes against assigned shift (including overnight Night Shift).",
                ),
                json_request(
                    "POST Punch Out (Calculates 8h Shift PRESENT / HALF_DAY / OT)",
                    "POST",
                    ["attendance", "punch-out"],
                    body={"method": "SELF_BUTTON", "device_meta": "Web Browser"},
                    description="Closes active shift (including overnight past midnight) and calculates PRESENT/HALF_DAY & overtime.",
                ),
            ],
        },
    ],
}


output_path = os.path.abspath(
    os.path.join(
        os.path.dirname(__file__),
        "..",
        "Kongos_Rice_Mill_CRM_-_Dec07_HR_KYC_Dept_Desg_&_Shifts.postman_collection.json",
    )
)
with open(output_path, "w", encoding="utf-8") as f:
    json.dump(collection, f, indent=2)

total_requests = sum(len(folder["item"]) for folder in collection["item"])
print(f"Generated {output_path} with {len(collection['item'])} folders and {total_requests} endpoints!")
